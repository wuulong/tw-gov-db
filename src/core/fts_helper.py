# -*- coding: utf-8 -*-
"""
DGS v2.0 共用中文 FTS5 安全查詢與分詞 Helper。

解決 SQLite `unicode61` tokenizer 對無空白中文詞（如「旅博」、「科技」）
執行 `MATCH` 常回傳空結果的問題，提供：
1. `tokenize_cjk_bigrams(text)`：建置索引時將 CJK 字元轉為 bigram 空白分隔。
2. `safe_fts5_search(...)`：先執行 FTS5 MATCH，若結果為空或語法異常，
   自動發出 WARNING 告警並安全回退至 `LIKE '%query%'`。
"""

import logging
import re
import sqlite3
from typing import Any, Dict, List, Sequence, Tuple

logger = logging.getLogger(__name__)

_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")


def tokenize_cjk_bigrams(text: str) -> str:
    """
    將字串中的連續中文轉換為 bigram 空白分隔，以相容 SQLite unicode61 tokenizer。
    非中文部分（英數、符號）保留原樣。
    """
    if not text:
        return ""
    tokens: List[str] = []
    cjk_buf: List[str] = []

    def _flush_cjk() -> None:
        if not cjk_buf:
            return
        if len(cjk_buf) == 1:
            tokens.append(cjk_buf[0])
        else:
            for i in range(len(cjk_buf) - 1):
                tokens.append(cjk_buf[i] + cjk_buf[i + 1])
        cjk_buf.clear()

    other_buf: List[str] = []

    def _flush_other() -> None:
        if other_buf:
            word = "".join(other_buf).strip()
            if word:
                tokens.append(word)
            other_buf.clear()

    for ch in text:
        if _CJK_CHAR_RE.match(ch):
            _flush_other()
            cjk_buf.append(ch)
        else:
            _flush_cjk()
            if ch.isspace():
                _flush_other()
            else:
                other_buf.append(ch)

    _flush_cjk()
    _flush_other()
    return " ".join(tokens)


def safe_fts5_search(
    conn: sqlite3.Connection,
    fts_table: str,
    base_table: str,
    columns: Sequence[str],
    query: str,
    *,
    select_columns: str = "*",
    join_key: str = "rowid",
    limit: int = 20,
    where_extra: str = "",
    params_extra: Tuple[Any, ...] = (),
) -> List[Dict[str, Any]]:
    """
    安全執行 FTS5 查詢；若 MATCH 回傳空結果或語法錯誤，發出 WARNING 並回退至 LIKE。

    Args:
        conn: sqlite3.Connection (建議已設定 row_factory = sqlite3.Row)
        fts_table: FTS5 虛擬表名稱
        base_table: 對應的主資料表名稱
        columns: 回退 LIKE 查詢時要搜尋的欄位清單
        query: 使用者查詢關鍵字
        select_columns: 回傳欄位 (預設 '*')
        join_key: FTS5 與主表關聯鍵 (預設 'rowid')
        limit: 筆數上限
        where_extra: 額外 SQL WHERE 條件 (不含 AND)
        params_extra: 額外 SQL WHERE 參數
    """
    q = (query or "").strip()
    if not q:
        return []

    old_factory = conn.row_factory
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    extra_sql = f" AND ({where_extra})" if where_extra else ""
    results: List[Dict[str, Any]] = []

    # 1. 嘗試 FTS5 MATCH
    try:
        fts_sql = (
            f"SELECT b.{select_columns} FROM {base_table} b "
            f"JOIN {fts_table} f ON b.{join_key} = f.{join_key} "
            f"WHERE {fts_table} MATCH ?{extra_sql} LIMIT ?"
        )
        cursor.execute(fts_sql, (q, *params_extra, limit))
        results = [dict(row) for row in cursor.fetchall()]
    except sqlite3.OperationalError as exc:
        logger.warning(
            "FTS5 MATCH 查詢失敗 (%s)，將回退至 LIKE 安全查詢: %s",
            exc,
            q,
        )
        results = []

    # 2. 若 FTS5 無結果，自動告警並回退至 LIKE
    if not results and columns:
        logger.warning(
            "FTS5 MATCH 對關鍵字 %r 回傳空結果（常見於 unicode61 無空白中文分詞限制），"
            "已自動啟用 LIKE 安全回退查詢。",
            q,
        )
        like_clauses = " OR ".join(f"{col} LIKE ?" for col in columns)
        like_pattern = f"%{q}%"
        like_params = tuple(like_pattern for _ in columns)
        like_sql = (
            f"SELECT {select_columns} FROM {base_table} "
            f"WHERE ({like_clauses}){extra_sql} LIMIT ?"
        )
        cursor.execute(like_sql, (*like_params, *params_extra, limit))
        results = [dict(row) for row in cursor.fetchall()]

    conn.row_factory = old_factory
    return results
