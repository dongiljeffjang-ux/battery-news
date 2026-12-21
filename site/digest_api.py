"""선택 기사 요약: 기사 URL 을 받아 본문을 읽고, P-GPT 가 슬라이드 문체로 요약한다.

받는 것: 기사 id 목록(data/news.json 에서 찾는다). 내는 것: items [{id, head, points, note, url, date, section}].
본문은 URL 에서 직접 받아 텍스트로 만든다. 받기가 실패하면 저장된 요약(summary)으로 대신하고 note 에 그 사실을 적는다.
LLM 호출은 adapters.llm_gateway.complete() 만 쓴다. 프롬프트는 .futurem-prompts/news/digest.yaml.
"""

import json
from pathlib import Path

import requests
import truststore
import yaml
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

truststore.inject_into_ssl()  # 회사 CA 를 OS 저장소에서 받는다 (llm_gateway 와 같은 방식)

from adapters import llm_gateway  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NEWS_PATH = ROOT / "data" / "news.json"
PROMPT_PATH = ROOT / ".futurem-prompts" / "news" / "digest.yaml"
MAX_ARTICLES = 10
BATCH = 3            # 한 호출당 기사 수 — 본문이 길어 작게 둔다
BODY_CHARS = 5000    # 기사 본문을 이 길이에서 자른다
FETCH_TIMEOUT = 15
UA = {"User-Agent": "Mozilla/5.0"}


class DigestItem(BaseModel):
    id: str
    head: str = Field(max_length=120)
    points: list[str] = Field(max_length=3)
    note: str = Field(default="", max_length=80)


class DigestBatch(BaseModel):
    items: list[DigestItem]


def fetch_body(url: str) -> str:
    """기사 URL 의 본문 텍스트. 실패하면 빈 문자열."""
    try:
        r = requests.get(url, headers=UA, timeout=FETCH_TIMEOUT)
        r.raise_for_status()
    except requests.RequestException:
        return ""
    soup = BeautifulSoup(r.content, "lxml")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside", "form"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ").split())
    return text[:BODY_CHARS]


def _section(a: dict) -> str:
    automaker = any(c.get("stage") == "Automaker" for c in (a.get("companies") or []))
    return "OEM/ESS 동향" if automaker or a.get("application") == "ESS" else "Cell/소재/산업 동향"


def digest(article_ids: list[str]) -> list[dict]:
    articles = {a["id"]: a for a in json.loads(NEWS_PATH.read_text(encoding="utf-8"))["articles"]}
    picked = [articles[i] for i in article_ids[:MAX_ARTICLES] if i in articles]
    if not picked:
        return []
    prompt = yaml.safe_load(PROMPT_PATH.read_text(encoding="utf-8"))
    out = []
    for i in range(0, len(picked), BATCH):
        group = picked[i:i + BATCH]
        bodies = {a["id"]: fetch_body(a["url"]) for a in group}
        blocks = []
        for a in group:
            body = bodies[a["id"]]
            if not body:
                body = f"(본문을 가져오지 못함 — 저장된 요약: {a.get('summary') or '없음'})"
            blocks.append(json.dumps({"id": a["id"], "title": a["title"], "body": body},
                                     ensure_ascii=False))
        user = prompt["user"].replace("{articles}", "\n".join(blocks))
        res = llm_gateway.complete(prompt["system"], user, DigestBatch, max_tokens=3000)
        by_id = {a["id"]: a for a in group}
        for it in res.items:
            a = by_id.get(it.id)
            if a is None:
                continue
            note = it.note
            if not bodies[a["id"]]:
                note = (note + " " if note else "") + "본문 미수신, 저장된 요약 기준"
            out.append({"id": it.id, "head": it.head, "points": it.points, "note": note,
                        "url": a["url"], "date": (a.get("published") or "")[:10],
                        "section": _section(a)})
    return out
