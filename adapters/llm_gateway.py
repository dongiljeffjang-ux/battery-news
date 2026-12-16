"""P-GPT 게이트웨이 호출. LLM 호출은 이 모듈의 complete() 하나로만 한다.

받는 것: AI_GW_URL(바닥 주소 · 끝의 /v1 은 떼고 쓴다), AI_GW_TOKEN(.env).
내는 것: output_model 로 검증된 Pydantic 객체. 잘림(max_tokens) · JSON 파싱 실패는 예외.
안 하는 것: 스트리밍 · 도구 호출. 짧은 판정 호출 전용.
"""

import json
import re
import ssl
import urllib.request
from pathlib import Path

import truststore
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = "claude-haiku-5.5"   # 게이트웨이 철자는 점 표기다(하이픈은 404)
MAX_TOKENS_CAP = 4000                # 이 값을 넘는 요청은 거절한다 — 상한 없는 생성 금지
TIMEOUT_SEC = 120


def load_env(path=ROOT / ".env"):
    env = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def _extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError(f"JSON 객체가 없다: {text[:200]!r}")
    return json.loads(m.group(0))


def complete(system: str, user: str, output_model: type[BaseModel], *,
             model: str = DEFAULT_MODEL, max_tokens: int = 1500) -> BaseModel:
    if not 1 <= max_tokens <= MAX_TOKENS_CAP:
        raise ValueError(f"max_tokens 는 1~{MAX_TOKENS_CAP} 이어야 한다: {max_tokens}")
    env = load_env()
    base = env.get("AI_GW_URL", "").rstrip("/")
    token = env.get("AI_GW_TOKEN", "")
    if not base or not token:
        raise RuntimeError(".env 에 AI_GW_URL · AI_GW_TOKEN 이 없다")

    body = json.dumps({
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }).encode("utf-8")
    req = urllib.request.Request(
        base + "/v1/messages", data=body, method="POST",
        headers={"Authorization": "Bearer " + token,
                 "content-type": "application/json",
                 "anthropic-version": "2023-06-01"})
    ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # 사내 CA 는 OS 저장소가 쥔다
    with urllib.request.urlopen(req, timeout=TIMEOUT_SEC, context=ctx) as r:
        data = json.load(r)

    if data.get("stop_reason") == "max_tokens":
        raise RuntimeError("출력이 max_tokens 에서 잘렸다 — 입력을 줄이거나 상한을 올린다")
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    try:
        return output_model.model_validate(_extract_json(text))
    except (ValueError, json.JSONDecodeError) as e:
        raise RuntimeError(f"출력 스키마 불일치: {e}") from e
