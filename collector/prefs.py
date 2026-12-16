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


def load_prefs(path=PREFS_PATH) -> dict:
    if not path.exists():
        return {"decisions": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_prefs(prefs: dict, path=PREFS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(prefs, ensure_ascii=False, indent=2), encoding="utf-8")


def record(prefs: dict, article: dict, decision: str, strength: int = 0) -> None:
    """decision 은 'pick' 또는 'skip'. 기사의 제목·요약을 함께 넣어 예시로 쓸 수 있게 한다."""
    if decision not in ("pick", "skip"):
        raise ValueError(f"decision 은 pick|skip: {decision}")
    prefs["decisions"][article["id"]] = {
        "decision": decision,
        "strength": strength if decision == "pick" else 0,
        "title": article["title"],
        "summary": article.get("summary", ""),
        "url": article.get("url", ""),
        "decided_at": dt.datetime.now(KST).isoformat(),
    }


def examples(prefs: dict, max_picks: int = 30, max_skips: int = 15) -> tuple[list, list]:
    """프롬프트에 넣을 예시. 강한 pick 이 먼저, 최근 결정이 먼저 든다."""
    rows = list(prefs["decisions"].values())
    picks = sorted((r for r in rows if r["decision"] == "pick"),
                   key=lambda r: (r["strength"], r["decided_at"]), reverse=True)[:max_picks]
    skips = sorted((r for r in rows if r["decision"] == "skip"),
                   key=lambda r: r["decided_at"], reverse=True)[:max_skips]
    return picks, skips


def decided_ids(prefs: dict) -> set:
    return set(prefs["decisions"].keys())
