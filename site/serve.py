"""사이트 서버: 저장소 루트의 정적 파일을 내고, 화면의 입력을 받는다.

  POST /api/prefs   {"id", "decision": "pick"|"skip"|"clear", "strength": 0|1|2}  → data/prefs.json 에 쓴다
                    {"id", "decision": "note", "note": "<의견>"}  → 이미 판정한 기사에 의견을 붙인다(빈 문자열이면 지움)
  POST /api/favorites {"id", "starred": true|false}  → data/favorites.json 에 별표를 달고 뗀다(AI 학습과 무관)
  POST /api/digest  {"ids": [...]}  → P-GPT 로 슬라이드 문체 요약을 받는다 (site/digest_api.py)
  POST /api/refresh → collector/run.py --no-mail 을 백그라운드로 띄운다 (이미 돌면 그 상태를 낸다)
  GET  /api/refresh/status → {"state": "idle"|"running"|"done"|"failed", "returncode", "tail"}

쓰기는 collector/prefs.py · favorites.py 의 함수만 쓴다. 갱신은 collector/run.py 만 띄운다.
127.0.0.1 에만 묶는다 — 이 PC 밖에서는 쓸 수 없다.
실행: python site/serve.py  →  http://127.0.0.1:8000/site/
"""

import json
import subprocess
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "collector"))
sys.path.insert(0, str(ROOT))  # adapters 패키지를 찾는다
import prefs as prefmod  # noqa: E402
import favorites as favmod  # noqa: E402
import digest_api  # noqa: E402  (같은 폴더 — 표준 라이브러리 site 와 이름이 겹쳐 패키지로 부르지 않는다)

NEWS_PATH = ROOT / "data" / "news.json"
RUN_PATH = ROOT / "collector" / "run.py"
PORT = 8000
REFRESH_TIMEOUT_SEC = 1800

_refresh_lock = threading.Lock()
_refresh = {"state": "idle", "returncode": None, "tail": ""}


def _run_refresh():
    """collector/run.py --no-mail 을 한 번 돌리고 결과를 _refresh 에 남긴다. 메일은 보내지 않는다."""
    try:
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", str(RUN_PATH), "--no-mail"],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=REFRESH_TIMEOUT_SEC)
        tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-20:])
        state = "done" if proc.returncode == 0 else "failed"
        result = {"state": state, "returncode": proc.returncode, "tail": tail}
    except Exception as e:  # 시간 초과 · 실행 파일 없음 등은 화면에 그대로 알린다
        result = {"state": "failed", "returncode": None, "tail": str(e)}
    with _refresh_lock:
        _refresh.update(result)


def start_refresh() -> dict:
    """이미 도는 중이면 새로 띄우지 않고 현재 상태를 돌려준다."""
    with _refresh_lock:
        if _refresh["state"] == "running":
            return dict(_refresh)
        _refresh.update(state="running", returncode=None, tail="")
    threading.Thread(target=_run_refresh, daemon=True).start()
    with _refresh_lock:
        return dict(_refresh)


def find_article(article_id: str) -> dict | None:
    data = json.loads(NEWS_PATH.read_text(encoding="utf-8"))
    return next((a for a in data["articles"] if a["id"] == article_id), None)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def _send_json(self, code: int, body: dict):
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        if self.path == "/api/refresh/status":
            with _refresh_lock:
                return self._send_json(200, dict(_refresh))
        return super().do_GET()

    def do_POST(self):
        if self.path == "/api/prefs":
            return self._prefs()
        if self.path == "/api/favorites":
            return self._favorites()
        if self.path == "/api/digest":
            return self._digest()
        if self.path == "/api/refresh":
            return self._send_json(202, start_refresh())
        return self._send_json(404, {"error": "not_found"})

    def _digest(self):
        try:
            ids = [str(i) for i in self._read_json()["ids"]]
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return self._send_json(400, {"error": "bad_request"})
        try:
            items = digest_api.digest(ids)
        except Exception as e:  # 게이트웨이 오류는 화면에 그대로 알린다
            return self._send_json(502, {"error": "digest_failed", "detail": str(e)})
        return self._send_json(200, {"items": items})

    def _favorites(self):
        try:
            req = self._read_json()
            article_id = str(req["id"])
            starred = bool(req["starred"])
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return self._send_json(400, {"error": "bad_request"})
        favs = favmod.load_favorites()
        if starred:
            article = find_article(article_id)
            if article is None:
                return self._send_json(404, {"error": "unknown_article"})
            favmod.star(favs, article)
        else:
            favmod.unstar(favs, article_id)
        favmod.save_favorites(favs)
        return self._send_json(200, {"ok": True, "count": len(favs["items"])})

    def _prefs(self):
        try:
            req = self._read_json()
            article_id = str(req["id"])
            decision = req["decision"]
            strength = int(req.get("strength", 0))
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return self._send_json(400, {"error": "bad_request"})

        prefs = prefmod.load_prefs()
        if decision == "clear":
            prefs["decisions"].pop(article_id, None)
        elif decision == "note":
            if not prefmod.set_note(prefs, article_id, str(req.get("note", ""))):
                return self._send_json(404, {"error": "not_decided"})
        elif decision in ("pick", "skip"):
            article = find_article(article_id)
            if article is None:
                return self._send_json(404, {"error": "unknown_article"})
            prefmod.record(prefs, article, decision, strength if decision == "pick" else 0)
        else:
            return self._send_json(400, {"error": "bad_decision"})
        prefmod.save_prefs(prefs)
        return self._send_json(200, {"ok": True, "count": len(prefs["decisions"])})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"http://127.0.0.1:{PORT}/site/  (Ctrl+C 로 끔)")
    server.serve_forever()
