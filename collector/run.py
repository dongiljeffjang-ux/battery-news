#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""파이프라인 진입점: 수집 → DB 누적 → 메일 발송."""

import truststore
truststore.inject_into_ssl()  # 사내 CA 는 OS 저장소가 쥔다 — 다른 import 보다 먼저

import argparse
import os
import sys
import yaml
import datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)  # adapters 패키지를 찾는다 (score 가 씀)


def _load_dotenv(path=os.path.join(ROOT, ".env")):
    """.env 의 값을 환경변수에 채운다. 이미 있는 환경변수는 덮지 않는다(GitHub Actions Secrets 우선)."""
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
import db as dbmod
import mailer
import prefs as prefmod
import score
import screen as screenmod

KST = dt.timezone(dt.timedelta(hours=9))


def main():
    ap = argparse.ArgumentParser(description="수집 → 누적 → (채점) → (메일)")
    ap.add_argument("--no-mail", action="store_true", help="메일을 보내지 않는다 (사이트 갱신 버튼용)")
    args = ap.parse_args()

    with open(os.path.join(ROOT, "config.yaml"), "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    json_path = os.path.join(ROOT, cfg["output"]["json_db"])
    md_path = os.path.join(ROOT, cfg["output"]["md_archive"])
    index_path = os.path.join(ROOT, cfg["output"]["group_index"])

    candidates = core.collect(cfg)
    database = dbmod.load_db(json_path)
    fresh = dbmod.merge(database, candidates)   # 같은 사건은 여기서 버린다
    screenmod.screen(fresh)                     # 주제 선별은 새 기사에만 — 판정 결과는 기사에 붙는다
    dbmod.save_db(json_path, database)
    dbmod.save_group_index(index_path, database)
    dbmod.append_markdown(md_path, fresh)

    print(f"수집 후보 {len(candidates)} / 신규 누적 {len(fresh)} / "
          f"총 {len(database['articles'])}건")

    # 이번에 새로 누적되고 무관으로 가려지지 않은 기사만 채점한다 — 옛 기사 백필은 `python collector/score.py` 가 따로 한다.
    # 채점 실패는 수집 결과를 되돌리지 않는다 — 그 기사는 점수 없이 남는다.
    try:
        relevant = [a for a in fresh if a.get("screened") != "irrelevant"]
        total = score.update_ranked(relevant, prefmod.load_prefs())
        print(f"채점 누적 {total}건")
    except Exception as e:
        print(f"[score] 채점 실패(수집은 저장됨): {e}", file=sys.stderr)

    if not args.no_mail:
        try:
            mailer.send_digest(cfg, [a for a in fresh if a.get("screened") != "irrelevant"])
        except Exception as e:
            print(f"[mail] 발송 실패: {e}", file=sys.stderr)

    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a") as f:
            f.write(f"new_count={len(fresh)}\n")


if __name__ == "__main__":
    main()
