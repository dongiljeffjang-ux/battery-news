"""검토 CLI: AI 점수 상위 기사부터 보여 주고 사용자의 고름·거름을 선호에 쌓는다.

키: p = 좋음 · P = 특별히 좋음 · s = 거름 · enter = 보류(기록 안 함) · q = 저장하고 끝.
결정은 한 건마다 prefs.json 에 바로 저장된다 — 중간에 끊겨도 잃지 않는다.
"""

import json
from pathlib import Path

import prefs as prefmod

ROOT = Path(__file__).resolve().parents[1]
NEWS_PATH = ROOT / "data" / "news.json"
RANKED_PATH = ROOT / "data" / "ranked.json"
TOP_N = 10  # 한 번에 보여 줄 기사 수


def _load_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def queue(articles: list, ranked: dict, prefs: dict) -> list:
    """결정 안 된 기사를 AI 점수 내림차순으로 · 점수 없는 기사는 뒤로."""
    done = prefmod.decided_ids(prefs)
    rows = [a for a in articles if a["id"] not in done]
    rows.sort(key=lambda a: ranked.get(a["id"], {}).get("score", 0), reverse=True)
    return rows[:TOP_N]


def show(a: dict, ranked: dict, i: int) -> None:
    r = ranked.get(a["id"], {})
    print(f"\n[{i}] AI {r.get('score', '-')}/10  {a.get('title', '')}")
    print(f"    {r.get('reason', '')}")
    print(f"    {(a.get('summary') or '')[:160]}")


def review() -> None:
    articles = _load_json(NEWS_PATH, {"articles": []})["articles"]
    ranked = _load_json(RANKED_PATH, {})
    prefs = prefmod.load_prefs()
    batch = queue(articles, ranked, prefs)
    if not batch:
        print("검토할 기사가 없다. 먼저 score.py 로 채점한다.")
        return
    for i, a in enumerate(batch, 1):
        show(a, ranked, i)
        key = input("\n고름 p / 특별히 좋음 P / 거름 s / 보류 enter / 끝 q > ").strip()
        if key == "q":
            break
        if key == "P":
            prefmod.record(prefs, a, "pick", strength=2)
        elif key == "p":
            prefmod.record(prefs, a, "pick", strength=1)
        elif key == "s":
            prefmod.record(prefs, a, "skip")
        else:
            continue
        prefmod.save_prefs(prefs)
    print(f"\n선호 기록 {len(prefs['decisions'])}건 → data/prefs.json")


if __name__ == "__main__":
    review()
