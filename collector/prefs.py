"""선호 저장소: 사용자가 고른(pick) · 거른(skip) 기사를 data/prefs.json 에 쌓는다.

한 기사의 마지막 결정이 이긴다(같은 id 는 덮어쓴다). strength 는 pick 의 강도다:
  2 = 특별히 좋음('P'), 1 = 좋음('p'), skip 은 0.
이 파일이 선택 AI 의 학습 원본이다. 사본을 따로 두지 않는다.
"""

import json
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFS_PATH = ROOT / "data" / "prefs.json"
KST = dt.timezone(dt.timedelta(hours=9))
NOTE_MAX_CHARS = 200   # 의견 한 건의 길이 상한 — 프롬프트 예시가 길어지지 않게 한다


def load_prefs(path=PREFS_PATH) -> dict:
    if not path.exists():
        return {"decisions": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_prefs(prefs: dict, path=PREFS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(prefs, ensure_ascii=False, indent=2), encoding="utf-8")


def record(prefs: dict, article: dict, decision: str, strength: int = 0) -> None:
    """decision 은 'pick' 또는 'skip'. 기사의 제목·요약을 함께 넣어 예시로 쓸 수 있게 한다.
    판정을 바꿔도 이전에 쓴 의견(note)은 그대로 이어진다."""
    if decision not in ("pick", "skip"):
        raise ValueError(f"decision 은 pick|skip: {decision}")
    prev = prefs["decisions"].get(article["id"], {})
    prefs["decisions"][article["id"]] = {
        "decision": decision,
        "strength": strength if decision == "pick" else 0,
        "title": article["title"],
        "summary": article.get("summary", ""),
        "url": article.get("url", ""),
        "note": prev.get("note", ""),
        "decided_at": dt.datetime.now(KST).isoformat(),
    }


def set_note(prefs: dict, article_id: str, note: str) -> bool:
    """이미 판정한 기사에 사용자 의견을 붙인다(빈 문자열이면 지운다). 판정이 없으면 False."""
    row = prefs["decisions"].get(article_id)
    if row is None:
        return False
    row["note"] = note.strip()[:NOTE_MAX_CHARS]
    return True


def examples(prefs: dict, max_picks: int = 30, max_skips: int = 15) -> tuple[list, list]:
    """프롬프트에 넣을 예시. 의견이 달린 것이 먼저(상한에 밀려 빠지지 않게), 이어 강한 pick · 최근 결정 순."""
    rows = list(prefs["decisions"].values())
    picks = sorted((r for r in rows if r["decision"] == "pick"),
                   key=lambda r: (bool(r.get("note")), r["strength"], r["decided_at"]),
                   reverse=True)[:max_picks]
    skips = sorted((r for r in rows if r["decision"] == "skip"),
                   key=lambda r: (bool(r.get("note")), r["decided_at"]),
                   reverse=True)[:max_skips]
    return picks, skips


def decided_ids(prefs: dict) -> set:
    return set(prefs["decisions"].keys())
