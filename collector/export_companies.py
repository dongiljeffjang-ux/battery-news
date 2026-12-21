"""기업 목록 내보내기: config.yaml 의 companies(단계) · company_country(국가)를 합쳐 data/companies.json 을 만든다.

받는 것: config.yaml. 내는 것: data/companies.json ({"companies": [{name, stage, country}]}).
페이지(site/index.html)는 이 파일만 읽는다 — 기업 목록을 화면 코드에 적지 않는다.
국가가 빠진 기업이 있으면 멈춘다.
"""

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config.yaml"
OUT_PATH = ROOT / "data" / "companies.json"


def build() -> dict:
    cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    country = cfg.get("company_country", {})
    rows, missing = [], []
    for stage, companies in (cfg.get("companies") or {}).items():
        for name in companies:
            if name not in country:
                missing.append(name)
                continue
            rows.append({"name": name, "stage": stage, "country": country[name]})
    if missing:
        raise SystemExit(f"company_country 에 국가가 없는 기업: {', '.join(missing)}")
    return {"companies": rows}


def main():
    OUT_PATH.write_text(json.dumps(build(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"기업 {len(build()['companies'])}곳 → {OUT_PATH.name}")


if __name__ == "__main__":
    main()
