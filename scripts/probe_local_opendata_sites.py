"""
[metadata]
name: probe_local_opendata_sites
cgs_version: 2.6
spec: docs/specs/SPEC_local_gov_org_tree.md
manual: docs/manuals/probe_local_opendata_sites.md
description: 輕量探勘 22 縣市開放資料網站架構 (CKAN / REST-JSON / SSR-HTML / DATA-GOV-TW)，將分類結果寫回 local_gov_org.db 並產出盤點報告。
"""
import argparse
import json
import re
import sqlite3
import ssl
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

__cli_spec_version__ = "2.6"

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "local_gov_org.db"
REPORT_PATH = BASE_DIR / "docs" / "reports" / "地方政府_開放資料網站架構盤點.md"

SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE


def http_get(url: str, timeout: int = 6) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
        raw = resp.read(200_000).decode("utf-8", errors="ignore")
        return resp.status, raw


def probe_site(url: str) -> dict:
    if not url:
        return {"site_type": "UNKNOWN", "http_status": 0, "note": "無 URL"}
    if "data.gov.tw" in url:
        return {"site_type": "TYPE-DATA-GOV-TW", "http_status": 200, "search_api": "https://data.gov.tw/api/v2/rest/dataset", "note": "依附中央平台"}

    # 1. 測試 CKAN
    ckan_url = urljoin(url.rstrip("/") + "/", "api/3/action/status_show")
    try:
        st, body = http_get(ckan_url, timeout=4)
        if st == 200 and '"success": true' in body.lower():
            return {
                "site_type": "TYPE-CKAN",
                "http_status": 200,
                "search_api": urljoin(url.rstrip("/") + "/", "api/3/action/package_search"),
                "catalog_url": urljoin(url.rstrip("/") + "/", "api/3/action/package_list"),
                "note": "標準 CKAN API",
            }
    except Exception:
        pass

    # 2. 抓首頁判斷 REST/SPA 或 SSR-HTML
    try:
        st, html = http_get(url, timeout=6)
        low = html.lower()
        if any(k in low for k in ("__next_data__", "ng-version", "data-reactroot", "id=\"app\"", "swagger")):
            site_type = "TYPE-REST-JSON"
            note = "SPA / 現代前後端分離架構"
        else:
            site_type = "TYPE-SSR-HTML"
            note = "傳統伺服器渲染 HTML"
        has_search = "search" in low or "搜尋" in html or "查詢" in html
        return {"site_type": site_type, "http_status": st, "has_search": has_search, "note": note}
    except Exception as e:
        return {"site_type": "UNREACHABLE", "http_status": 0, "note": str(e)[:80]}


def main():
    parser = argparse.ArgumentParser(description="探勘 22 縣市開放資料網站架構")
    parser.add_argument("-j", "--json", action="store_true", help="JSON 輸出")
    args = parser.parse_args()

    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT node_id, county_city, opendata_url, attribute_json FROM local_gov_nodes ORDER BY node_id").fetchall()

    report_lines = [
        "# 地方政府開放資料網站架構盤點報告",
        "",
        "| 縣市 | 網站 URL | 架構分類 | HTTP | 備註 |",
        "| :--- | :--- | :--- | :---: | :--- |",
    ]
    summary = {}

    for node_id, city, url, attr_raw in rows:
        attr = json.loads(attr_raw or "{}")
        res = probe_site(url)
        attr["site_probe"] = res
        conn.execute("UPDATE local_gov_nodes SET attribute_json = ? WHERE node_id = ?", (json.dumps(attr, ensure_ascii=False), node_id))

        stype = res["site_type"]
        summary[stype] = summary.get(stype, 0) + 1
        report_lines.append(f"| {city} | {url} | `{stype}` | {res.get('http_status', 0)} | {res.get('note', '')} |")

    conn.commit()
    conn.close()

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    out = {"total": len(rows), "summary": summary, "report_path": str(REPORT_PATH)}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(out)


if __name__ == "__main__":
    main()
