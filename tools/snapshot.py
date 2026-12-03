"""휴대폰(공개) 버전에 넣을 스냅숏을 만든다.

브라우저에서 바로 받을 수 없는 자료(KPDC CCTV 목록·기지 실측, 아라온호, 항공기상,
KPDC 데이터 목록, KOPRI 보고서)와 한글 번역·논문 그림을 한 묶음 JSON으로 모은다.
대시보드 server.py의 함수와 캐시(translations.json, figures.json)를 그대로 쓴다.
"""
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
DASH = APP.parent / "sejong-dashboard"
sys.path.insert(0, str(DASH))
import server  # noqa: E402  (sejong-dashboard/server.py)

UA = {"User-Agent": "sejong-dashboard/1.0"}


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def dot(d):
    return d.strftime("%Y.%m.%d")


def build_snapshot():
    now = datetime.now(timezone.utc)
    relay, errors = {}, []

    def put(key, url):
        try:
            relay[key] = get_json(url)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{key}: {e}")

    K = "https://kpdc.kopri.re.kr/live-data"
    for st in ("ksj", "jbg", "dsn"):
        put(f"/kpdc/live-data/cctv/{st}/recent", f"{K}/cctv/{st}/recent")
        put(f"/kpdc/live-data/weather/{st}/recent", f"{K}/weather/{st}/recent")
    put("/kpdc/live-data/weather/ksj?range", f"{K}/weather/ksj?from={dot(now - timedelta(days=2))}&to={dot(now)}")
    put("/kpdc/live-data/weather/ara?range", f"{K}/weather/ara?from={dot(now - timedelta(days=30))}&to={dot(now)}")
    A = "https://aviationweather.gov/api/data"
    put("/awc/api/data/metar?ids=SCRM,SCCI&format=json&hours=3", f"{A}/metar?ids=SCRM,SCCI&format=json&hours=3")
    put("/awc/api/data/taf?ids=SCRM,SCCI&format=json", f"{A}/taf?ids=SCRM,SCCI&format=json")
    for key, fn in (("/api/kpdc-datasets", server.kpdc_datasets), ("/api/kopri-reports", server.kopri_reports)):
        try:
            relay[key] = fn()
        except Exception as e:  # noqa: BLE001
            errors.append(f"{key}: {e}")

    # 기본 탭의 논문 제목·그림을 미리 번역·검색해 캐시를 채운다
    titles, figs = [], []
    try:
        oa = get_json("https://api.openalex.org/works?filter=institutions.id:I4210093716,to_publication_date:"
                      + now.strftime("%Y-%m-%d") + "&sort=publication_date:desc&per_page=15&select=ids,doi,title")
        for w in oa.get("results", []):
            titles.append(w.get("title") or "")
            figs.append({"doi": (w.get("doi") or "").replace("https://doi.org/", ""),
                         "pmcid": str((w.get("ids") or {}).get("pmcid") or "").rsplit("/", 1)[-1]})
    except Exception as e:  # noqa: BLE001
        errors.append(f"openalex: {e}")
    try:
        term = ('(Antarctic*[tiab] OR Arctic[tiab] OR polar[tiab]) AND (expedition*[tiab] OR overwinter*[tiab] OR '
                'winter-over[tiab] OR "research station"[tiab]) AND (health[tiab] OR medic*[tiab] OR physiolog*[tiab] OR '
                'psycholog*[tiab] OR sleep[tiab] OR immun*[tiab])')
        E = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
        ids = get_json(f"{E}esearch.fcgi?db=pubmed&retmode=json&sort=pub_date&retmax=15&tool=sejong-dashboard&term="
                       + urllib.parse.quote(term))["esearchresult"]["idlist"]
        sm = get_json(f"{E}esummary.fcgi?db=pubmed&retmode=json&tool=sejong-dashboard&id=" + ",".join(ids))["result"]
        for i in ids:
            r = sm.get(i) or {}
            import re as _re
            titles.append(_re.sub(r"<[^>]+>", "", r.get("title") or "").rstrip("."))
            aid = {a.get("idtype"): a.get("value") for a in r.get("articleids", [])}
            figs.append({"doi": aid.get("doi", ""), "pmcid": aid.get("pmc", "")})
    except Exception as e:  # noqa: BLE001
        errors.append(f"pubmed: {e}")
    for coll in (relay.get("/api/kpdc-datasets") or [], relay.get("/api/kopri-reports") or []):
        titles += [x.get("title", "") for x in coll]
    try:
        server.translate_many([t for t in titles if t])
        server.figures_many([f for f in figs if f["doi"] or f["pmcid"]])
    except Exception as e:  # noqa: BLE001
        errors.append(f"translate/figures: {e}")

    return {
        "built": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "relay": relay,
        "translations": dict(server.TR_CACHE),
        "figures": {k: v for k, v in server.FIG_CACHE.items() if v.get("img")},
        "errors": errors,
    }


if __name__ == "__main__":
    snap = build_snapshot()
    print(json.dumps({"built": snap["built"], "relay": sorted(snap["relay"]), "translations": len(snap["translations"]),
                      "figures": len(snap["figures"]), "errors": snap["errors"]}, ensure_ascii=False, indent=1))
