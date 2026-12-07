"""SQLite 持久化模块。负责人：饮食与存储组。"""
import json
import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(__file__), "data", "fitweek.db")


def init_db(path: str = DB_PATH) -> None:
    """建表并可重复调用；表 app_state 只有一行，存整个状态的 JSON。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS app_state (id INTEGER PRIMARY KEY CHECK (id=1), payload TEXT NOT NULL)"
        )
        conn.commit()
    finally:
        conn.close()


def save_state(state: dict, path: str = DB_PATH) -> None:
    """保存整个 AppState（dict）到数据库。

    TODO(饮食与存储组)：实现 upsert（id=1），写入 json.dumps(state, ensure_ascii=False)。
    """
    raise NotImplementedError("请饮食与存储组实现 save_state，详见接口规范.md 3.4")


def load_state(path: str = DB_PATH) -> dict | None:
    """读取状态 dict；数据库不存在或无记录时返回 None。

    TODO(饮食与存储组)：实现读取并 json.loads(payload)。
    """
    raise NotImplementedError("请饮食与存储组实现 load_state，详见接口规范.md 3.4")
