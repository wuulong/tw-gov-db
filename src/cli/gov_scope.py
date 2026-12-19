#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
[metadata]
name: gov_scope.py
title: 台灣政府開放資料總樞紐 (tw-gov-db) 8-Tab 終端互動瞄準鏡
description: 遵循 tui-scope-architect 與 CGS v2.6 規範，支援 0~7 分頁直達、w 鍵子視圖切換、--snapshot 與協議 A/B 資產跳轉。
category: cli
spec: scripts/specs/gov_scope.spec.md
cgs_version: 2.6
"""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import termios
import tty
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

__cli_spec_version__ = "2.6"
__version__ = "1.0.0"

REPO_ROOT = Path(__file__).resolve().parents[2]

# 分頁定義: key -> (標籤名稱, [(顯示名稱, 相對DB路徑, SQLite表名), ...])
TAB_CONFIG: Dict[str, Tuple[str, List[Tuple[str, str, str]]]] = {
    "0": ("0:總覽雷達", []),
    "1": ("1:G10職掌", [
        ("機關系譜", "data/master_agencies.sqlite", "agency_genealogy"),
        ("部會職掌", "data/local_gov_org.db", "ministry_mandate_profiles"),
        ("機關任務", "data/master_agencies.sqlite", "agency_mandates"),
    ]),
    "2": ("2:G20空間", [
        ("行政區碼", "data/universal_keys.sqlite", "admin_codes"),
        ("郵遞區號", "data/universal_keys.sqlite", "zipcode_registry"),
    ]),
    "3": ("3:G30水文", [
        ("河川名錄", "data/universal_keys.sqlite", "river_registry"),
        ("水文測站", "data/universal_keys.sqlite", "station_registry"),
    ]),
    "4": ("4:G40法人", [
        ("公司登記", "data/universal_keys.sqlite", "corporate_registry"),
        ("NPO名錄", "data/universal_keys.sqlite", "npo_registry"),
    ]),
    "5": ("5:G50時序", [
        ("曆法對照", "data/universal_keys.sqlite", "calendar_registry"),
    ]),
    "6": ("6:G01報告", [
        ("研究報告", "src/ontology/report_index.sqlite", "report_index"),
        ("命名空間", "src/ontology/report_index.sqlite", "sys_namespace_status"),
    ]),
    "7": ("7:G99地方", [
        ("地方政府", "data/local_gov_org.db", "local_gov_nodes"),
        ("KG節點", "data/local_gov_org.db", "kg_nodes"),
    ]),
}


def read_key() -> str:
    """以 raw 模式讀取單一按鍵，結束後立即還原終端設定。"""
    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        return sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)


def query_table(
    db_rel: str, table: str, keyword: str = "", limit: int = 15, offset: int = 0
) -> Tuple[List[str], List[Tuple[Any, ...]], int]:
    """唯讀查詢指定 SQLite 資料表，回傳 (欄位名, 資料列, 總筆數)。"""
    db_path = REPO_ROOT / db_rel
    if not db_path.exists():
        return ["狀態"], [(f"找不到資料庫: {db_rel}",)], 0
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()]
        if not cols:
            return ["狀態"], [(f"找不到資料表: {table}",)], 0
        display_cols = cols[:6]
        col_sql = ", ".join(f'"{c}"' for c in display_cols)
        where_sql, params = "", []
        if keyword:
            likes = " OR ".join(f'CAST("{c}" AS TEXT) LIKE ?' for c in display_cols)
            where_sql = f"WHERE {likes}"
            params = [f"%{keyword}%"] * len(display_cols)
        total = conn.execute(f'SELECT COUNT(*) FROM "{table}" {where_sql}', params).fetchone()[0]
        rows = conn.execute(
            f'SELECT {col_sql} FROM "{table}" {where_sql} LIMIT ? OFFSET ?',
            params + [limit, offset],
        ).fetchall()
        return display_cols, rows, total
    finally:
        conn.close()


def collect_overview() -> List[Tuple[str, str, str, int]]:
    """彙整所有分頁對應資料表的筆數水位。"""
    summary = []
    for tab_key, (tab_name, sources) in TAB_CONFIG.items():
        if tab_key == "0":
            continue
        for label, db_rel, table in sources:
            db_path = REPO_ROOT / db_rel
            cnt = 0
            if db_path.exists():
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                try:
                    cnt = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                except sqlite3.Error as exc:
                    print(f"[WARN] {table}: {exc}", file=sys.stderr)
                    cnt = -1
                finally:
                    conn.close()
            summary.append((tab_name, label, table, cnt))
    return summary


class GovScopeApp:
    """tw-gov-db 8-Tab 終端瞄準鏡"""

    def __init__(self, initial_tab: str = "0", page_size: int = 15) -> None:
        self.tab = initial_tab if initial_tab in TAB_CONFIG else "0"
        self.sub_idx = 0
        self.cursor = 0
        self.page = 0
        self.page_size = page_size
        self.keyword = ""

    def current_source(self) -> Optional[Tuple[str, str, str]]:
        sources = TAB_CONFIG[self.tab][1]
        if not sources:
            return None
        return sources[self.sub_idx % len(sources)]

    def build_table(self) -> Tuple[Table, int]:
        if self.tab == "0":
            tbl = Table(title="tw-gov-db 全庫水位總覽", expand=True)
            for col in ("模組分頁", "子視圖", "資料表", "筆數"):
                tbl.add_column(col, no_wrap=True, overflow="ellipsis")
            rows = collect_overview()
            for idx, (tname, lbl, tbl_name, cnt) in enumerate(rows):
                style = "reverse" if idx == self.cursor else ""
                tbl.add_row(tname, lbl, tbl_name, str(cnt), style=style)
            return tbl, len(rows)

        label, db_rel, table = self.current_source()
        cols, rows, total = query_table(
            db_rel, table, keyword=self.keyword, limit=self.page_size, offset=self.page * self.page_size
        )
        kw_info = f" | 搜尋: {self.keyword}" if self.keyword else ""
        tbl = Table(title=f"{label} ({table}) - 共 {total} 筆{kw_info}", expand=True)
        for col in cols:
            tbl.add_column(col, no_wrap=True, overflow="ellipsis", max_width=28)
        for idx, row in enumerate(rows):
            style = "reverse" if idx == self.cursor else ""
            tbl.add_row(*(Text(str(v) if v is not None else "") for v in row), style=style)
        return tbl, len(rows)

    def render(self, console: Console) -> int:
        tabs_text = Text()
        for k, (name, _) in TAB_CONFIG.items():
            style = "bold black on cyan" if k == self.tab else "dim"
            tabs_text.append(f" {name} ", style=style)
        console.print(Panel(tabs_text, title="tw-gov-db Scope (CGS v2.6)", border_style="cyan"))

        tbl, row_count = self.build_table()
        console.print(tbl)

        footer = Text(
            "[0-7]切頁  [w]子視圖  [j/k]上下  [H/L]翻頁  [/]搜尋  [o]筆記  [p]開目錄  [r]重載  [q]退出",
            style="dim",
        )
        console.print(footer)
        return row_count

    def run(self) -> None:
        console = Console()
        dirty = True
        row_count = 0
        try:
            while True:
                if dirty:
                    console.clear()
                    row_count = self.render(console)
                    dirty = False
                ch = read_key()
                if ch in ("q", "\x03"):
                    break
                elif ch in TAB_CONFIG:
                    self.tab, self.sub_idx, self.cursor, self.page, dirty = ch, 0, 0, 0, True
                elif ch == "w":
                    self.sub_idx += 1
                    self.cursor, self.page, dirty = 0, 0, True
                elif ch == "j" and row_count > 0:
                    self.cursor = min(self.cursor + 1, row_count - 1)
                    dirty = True
                elif ch == "k" and row_count > 0:
                    self.cursor = max(self.cursor - 1, 0)
                    dirty = True
                elif ch == "L":
                    self.page += 1
                    self.cursor, dirty = 0, True
                elif ch == "H" and self.page > 0:
                    self.page -= 1
                    self.cursor, dirty = 0, True
                elif ch == "/":
                    console.print("\n搜尋關鍵字 (留空清除): ", end="")
                    try:
                        self.keyword = input().strip()
                    except (EOFError, KeyboardInterrupt):
                        pass
                    self.cursor, self.page, dirty = 0, 0, True
                elif ch == "o":
                    note_path = REPO_ROOT / "docs" / "scope_notes.md"
                    note_path.parent.mkdir(parents=True, exist_ok=True)
                    editor = os.environ.get("EDITOR", "nano")
                    subprocess.call([editor, str(note_path)])
                    dirty = True
                elif ch == "p":
                    subprocess.Popen(["open", str(REPO_ROOT / "data")])
                elif ch == "r":
                    dirty = True
        finally:
            console.clear()


def main() -> None:
    parser = argparse.ArgumentParser(description="tw-gov-db 8-Tab 終端互動瞄準鏡")
    parser.add_argument("--tab", default="0", help="起始分頁 (0~7)")
    parser.add_argument("--snapshot", action="store_true", help="輸出靜態渲染畫面後直接退出")
    parser.add_argument("-n", "--limit", type=int, default=15, help="每頁顯示筆數")
    parser.add_argument("-j", "--json", action="store_true", help="以 JSON 格式輸出總覽或版本資訊")
    parser.add_argument("command", nargs="?", default="tui", choices=["tui", "version"], help="執行模式")
    args = parser.parse_args()

    if args.command == "version":
        data = {"script": "gov_scope.py", "version": __version__, "cgs_version": __cli_spec_version__}
        print(json.dumps(data, ensure_ascii=False) if args.json else f"gov_scope.py v{__version__} (CGS v{__cli_spec_version__})")
        return

    app = GovScopeApp(initial_tab=args.tab, page_size=args.limit)
    if args.snapshot:
        app.render(Console())
        return
    app.run()


if __name__ == "__main__":
    main()
