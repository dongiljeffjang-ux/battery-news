"""선택 AI: 후보 기사에 선호 예시를 넣어 1~10 점수를 매긴다.

받는 것: data/news.json 의 기사 목록, data/prefs.json 의 선호.
내는 것: data/ranked.json (id → score · reason · 채점 시각). 이미 결정한 기사는 채점하지 않는다.
LLM 호출은 adapters.llm_gateway.complete() 로만 한다. 프롬프트는 .futurem-prompts/news/score.yaml.
"""

import json
import datetime as dt
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from adapters import llm_gateway
import prefs as prefmod

ROOT = Path(__file__).resolve().parents[1]
NEWS_PATH = ROOT / "data" / "news.json"
RANKED_PATH = ROOT / "data" / "ranked.json"
PROMPT_PATH = ROOT / ".futurem-prompts" / "news" / "score.yaml"
KST = dt.timezone(dt.timedelta(hours=9))
BATCH = 8   # 한 호출당 기사 수 — 출력(점수+이유)이 상한 안에 들도록 작게 둔다
SAVE_EVERY = 40   # 이 건수마다 ranked.json 을 저장한다 — 중간에 실패해도 앞 점수를 잃지 않는다
SUMMARY_CHARS = 300


class Score(BaseModel):
    id: str
    score: int = Field(ge=1, le=10)
    reason: str = Field(max_length=80)


class ScoreBatch(BaseModel):
    scores: list[Score]


def _load_prompt() -> dict:
    return yaml.safe_load(PROMPT_PATH.read_text(encoding="utf-8"))


def _fmt_example(r: dict) -> str:
    tag = "고름(강)" if r["decision"] == "pick" and r["strength"] >= 2 else (
        "고름" if r["decision"] == "pick" else "거름")
    note = f"\n  사용자 의견: {r['note']}" if r.get("note") else ""
    return f"- [{tag}] {r['title']} :: {r['summary'][:SUMMARY_CHARS]}{note}"


def _fmt_candidate(a: dict) -> str:
    return json.dumps({"id": a["id"], "title": a["title"],
                       "summary": (a.get("summary") or "")[:SUMMARY_CHARS]},
                      ensure_ascii=False)


def rank(articles: list, prefs: dict) -> dict:
    """결정 안 된 기사만 배치로 채점한다. 반환값은 id → {score, reason, scored_at}."""
    picks, skips = prefmod.examples(prefs)
    ex_text = "\n".join(_fmt_example(r) for r in picks + skips) or "(아직 선호 예시 없음)"
    prompt = _load_prompt()
    todo = [a for a in articles if a["id"] not in prefmod.decided_ids(prefs)]
    out = {}
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        user = prompt["user"].replace("{examples}", ex_text).replace(
            "{candidates}", "\n".join(_fmt_candidate(a) for a in batch))
        res = llm_gateway.complete(prompt["system"], user, ScoreBatch, max_tokens=3000)
        now = dt.datetime.now(KST).isoformat()
        for s in res.scores:
            out[s.id] = {"score": s.score, "reason": s.reason, "scored_at": now}
    return out


def load_ranked() -> dict:
    return json.loads(RANKED_PATH.read_text(encoding="utf-8")) if RANKED_PATH.exists() else {}


def update_ranked(articles: list, prefs: dict) -> int:
    """점수가 아직 없는 기사만 채점해 ranked.json 에 더한다. 기존 점수는 그대로 둔다.
    SAVE_EVERY 건마다 저장하므로 중간에 실패해도 앞의 점수는 남는다. 반환값은 누적 건수."""
    ranked = load_ranked()
    todo = [a for a in articles if a["id"] not in ranked]
    for i in range(0, len(todo), SAVE_EVERY):
        ranked.update(rank(todo[i:i + SAVE_EVERY], prefs))
        RANKED_PATH.write_text(json.dumps(ranked, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(ranked)


def main():
    articles = json.loads(NEWS_PATH.read_text(encoding="utf-8"))["articles"]
    total = update_ranked(articles, prefmod.load_prefs())
    print(f"채점 누적 {total}건 → {RANKED_PATH.name}")


if __name__ == "__main__":
    main()
