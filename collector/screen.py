"""수집 선별: 후보 기사가 전력 배터리·에너지 주제(이차전지·EV·ESS·AIDC 등)와 관련 있는지 묻는다.

받는 것: 규칙 단계(기간 · URL 중복 · 제외 매체)를 지난 후보 기사 목록(title · desc).
내는 것: 같은 목록에 screened 를 붙인 것 — relevant · irrelevant · unknown.
기사는 지우지 않는다. irrelevant 는 화면 기본 목록과 메일에서만 빠지고 검색으로는 나온다.
unknown(호출 실패 · 응답 누락)은 기본 목록에 남긴다 — 잘못 가리는 쪽이 더 되돌리기 어렵다.
LLM 호출은 adapters.llm_gateway.complete() 로만 한다. 프롬프트는 .futurem-prompts/news/screen.yaml.
"""

import json
import sys
from pathlib import Path

import yaml
from pydantic import BaseModel

from adapters import llm_gateway

ROOT = Path(__file__).resolve().parents[1]
PROMPT_PATH = ROOT / ".futurem-prompts" / "news" / "screen.yaml"
BATCH = 8            # 한 호출당 기사 수 — 출력(true/false 목록)이 상한 안에 들도록 작게 둔다
DESC_CHARS = 300


class Verdict(BaseModel):
    n: str
    relevant: bool


class VerdictBatch(BaseModel):
    verdicts: list[Verdict]


def _fmt(n: int, a: dict) -> str:
    return json.dumps({"n": str(n), "title": a["title"],
                       "summary": (a.get("desc") or a.get("summary") or "")[:DESC_CHARS]},
                      ensure_ascii=False)


def screen(articles: list[dict]) -> list[dict]:
    """각 기사에 screened 를 붙여 돌려준다 — 값은 relevant · irrelevant · unknown 이다.
    기사는 지우지 않는다. irrelevant 는 화면 기본 목록과 메일에서만 빠지고, 검색하면 나온다.
    unknown 은 판정이 실패했거나 응답에 빠진 기사다 — 기본 목록에 남긴다."""
    prompt = yaml.safe_load(PROMPT_PATH.read_text(encoding="utf-8"))
    counts = {"relevant": 0, "irrelevant": 0, "unknown": 0}
    for i in range(0, len(articles), BATCH):
        batch = articles[i:i + BATCH]
        user = prompt["user"].replace(
            "{candidates}", "\n".join(_fmt(i + j, a) for j, a in enumerate(batch)))
        verdict = None
        try:
            res = llm_gateway.complete(prompt["system"], user, VerdictBatch, max_tokens=1500)
            verdict = {v.n: v.relevant for v in res.verdicts}
        except Exception as e:
            print(f"[screen] 판정 실패 — 이 묶음 {len(batch)}건은 unknown: {e}", file=sys.stderr)
        for j, a in enumerate(batch):
            key = str(i + j)
            if verdict is None or key not in verdict:
                a["screened"] = "unknown"
            else:
                a["screened"] = "relevant" if verdict[key] else "irrelevant"
            counts[a["screened"]] += 1
    print(f"[screen] 후보 {len(articles)} → 관련 {counts['relevant']} / 무관 {counts['irrelevant']} / 미판정 {counts['unknown']}")
    return articles
