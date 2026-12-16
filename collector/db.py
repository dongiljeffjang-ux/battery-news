#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""JSON DB + Markdown 아카이브 누적."""

import os
import json
import datetime as dt

import core

KST = dt.timezone(dt.timedelta(hours=9))


def load_db(json_path):
    if not os.path.exists(json_path):
        return {"updated_at": None, "articles": []}
    with open(json_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _dedup_key(item):
    nt = core.normalize_title(item["title"])
    sig, comp = core.event_signature(item["title"])
    return nt, sig, comp


def merge(db, new_items):
    """저장된 기사와 같은 사건(URL 동일 · 제목 유사 · 같은 회사+핵심어)은 버린다.
    배치 안에서도 먼저 온 기사가 대표가 되고 네이버를 우선한다. 추가된 기사 목록을 반환한다."""
    ids = {a["id"] for a in db["articles"]}
    pool = [(a, *_dedup_key(a)) for a in db["articles"]]
    fresh = []
    for it in sorted(new_items, key=lambda x: core._source_rank(x["source"])):
        if it["id"] in ids:
            continue
        nt, sig, comp = _dedup_key(it)
        if any(core.is_same_event(it["title"], nt, sig, comp,
                                  p["title"], pn, ps, pc)
               for p, pn, ps, pc in pool):
            continue
        ids.add(it["id"])
        pool.append((it, nt, sig, comp))
        fresh.append(it)
    db["articles"].extend(fresh)
    db["articles"].sort(key=lambda a: a.get("published") or "", reverse=True)
    db["updated_at"] = dt.datetime.now(KST).isoformat()
    return fresh


def group_index(db):
    """분류별 기사 id 목록. news.json 에서 파생하는 색인이며 기사 본문은 복사하지 않는다."""
    keys = ("application", "material", "region")
    index = {k: {} for k in keys}
    for a in db["articles"]:
        for k in keys:
            index[k].setdefault(a.get(k) or "Etc", []).append(a["id"])
    return index


def save_group_index(path, db):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"updated_at": db["updated_at"], "groups": group_index(db)},
                  f, ensure_ascii=False, indent=2)


def save_db(json_path, db):
    os.makedirs(os.path.dirname(json_path), exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


def append_markdown(md_path, fresh):
    if not fresh:
        return
    new_file = not os.path.exists(md_path)
    os.makedirs(os.path.dirname(md_path), exist_ok=True)

    region_ko = {"Korea": "한국", "China": "중국", "Japan": "일본",
                 "NorthAmerica": "북미", "Europe": "유럽", "Global": "글로벌"}
    app_ko = {"EV": "전기차", "ESS": "ESS", "SmallIT": "소형·IT",
              "Micromobility": "e-모빌리티", "Etc": "기타"}
    mat_ko = {"Cathode": "양극재", "Anode": "음극재", "ElyteSep": "전해질·분리막",
              "CellPack": "셀·팩", "RawMaterial": "원자재", "Etc": "기타"}

    with open(md_path, "a", encoding="utf-8") as f:
        if new_file:
            f.write("# 배터리 뉴스 아카이브\n\n")
            f.write("| 일시 | 점수 | 권역 | Application | 소재 | 출처 | 제목 | 요약 |\n")
            f.write("|---|---|---|---|---|---|---|---|\n")
        for a in fresh:
            pub = (a.get("published") or "")[:16].replace("T", " ")
            title = a["title"].replace("|", "\\|")
            summ = (a.get("summary") or "").replace("|", "\\|")
            score = a.get("score", "")
            region = region_ko.get(a.get("region", ""), a.get("region", ""))
            appl = app_ko.get(a.get("application", ""), a.get("application", ""))
            mat = mat_ko.get(a.get("material", ""), a.get("material", ""))
            f.write(f"| {pub} | {score} | {region} | {appl} | {mat} | "
                    f"{a['source']} | [{title}]({a['url']}) | {summ} |\n")
