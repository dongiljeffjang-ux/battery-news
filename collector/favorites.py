"""즐겨찾기 저장소: 사용자가 별표한 기사를 data/favorites.json 에 쌓는다.

나중에 다시 보려는 표시일 뿐 AI 학습과 무관하다 — 학습 원본인 prefs.json 과 섞지 않는다.
기사의 제목·요약·링크를 함께 넣어, 뉴스 목록에서 기사가 밀려나도 별표 페이지가 그대로 보이게 한다.
"""

import json
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAVORITES_PATH = ROOT / "data" / "favorites.json"
KST = dt.timezone(dt.timedelta(hours=9))


def load_favorites(path=FAVORITES_PATH) -> dict:
    if not path.exists():
        return {"items": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_favorites(favs: dict, path=FAVORITES_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(favs, ensure_ascii=False, indent=2), encoding="utf-8")


def star(favs: dict, article: dict) -> None:
    """별표를 단다. 이미 달려 있으면 처음 단 시각을 그대로 둔다."""
    prev = favs["items"].get(article["id"], {})
    favs["items"][article["id"]] = {
        "title": article["title"],
        "summary": article.get("summary", ""),
        "url": article.get("url", ""),
        "source": article.get("source", ""),
        "published": article.get("published"),
        "starred_at": prev.get("starred_at") or dt.datetime.now(KST).isoformat(),
    }


def unstar(favs: dict, article_id: str) -> None:
    favs["items"].pop(article_id, None)
