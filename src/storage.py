"""用 SQLite 中一行 JSON 保存 FitWeek 整体状态。每次调用都关闭连接。"""
import json
import math
import os
import sqlite3
import sys
from contextlib import closing, contextmanager
from dataclasses import asdict, fields
from pathlib import Path

from .models import AppState


def _default_database_path() -> Path:
    if getattr(sys, "frozen", False):
        app_data = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return app_data / "FitWeek" / "fitweek.db"
    return Path(__file__).resolve().parent / "data" / "fitweek.db"


DB_PATH = str(_default_database_path())
_STATE_KEYS = tuple(field.name for field in fields(AppState))
_CREATE_TABLE = (
    "CREATE TABLE IF NOT EXISTS app_state "
    "(id INTEGER PRIMARY KEY CHECK (id=1), payload TEXT NOT NULL)"
)


def _db_file(path: str) -> Path:
    if not isinstance(path, (str, os.PathLike)) or not os.fspath(path):
        raise ValueError("数据库路径 path 必须是非空文件路径")
    filename = Path(path)
    if "\x00" in str(filename) or filename.is_dir():
        raise ValueError("数据库路径 path 必须指向文件")
    return filename


@contextmanager
def _connection(filename: Path, *, read_only: bool = False):
    try:
        if read_only:
            target = filename.resolve().as_uri() + "?mode=ro"
        else:
            filename.parent.mkdir(parents=True, exist_ok=True)
            target = str(filename)
        with closing(sqlite3.connect(target, uri=read_only)) as conn, conn:
            if not read_only:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
    except (sqlite3.Error, OSError) as exc:
        raise ValueError(f"无法访问数据库 {filename}：{exc}") from exc


def _check_json(value, field: str) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{field} 的字段名必须是字符串")
            _check_json(item, f"{field}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _check_json(item, f"{field}[{index}]")
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{field} 的数值必须有限")
    elif value is not None and not isinstance(value, (str, int, bool)):
        raise ValueError(f"{field} 的值必须可以无损保存为 JSON")


def _check_state(state: dict) -> None:
    if not isinstance(state, dict):
        raise ValueError("整体状态 state 必须是字典")
    missing = [key for key in _STATE_KEYS if key not in state]
    if missing:
        raise ValueError("整体状态 state 缺少字段：" + "、".join(missing))
    for key in ("profile", "plan"):
        if state[key] is not None and not isinstance(state[key], dict):
            raise ValueError(f"state.{key} 必须是字典或空值")
    for key in ("diet_records", "checkins"):
        if not isinstance(state[key], list):
            raise ValueError(f"state.{key} 必须是列表")
    if state["last_saved"] is not None and not isinstance(state["last_saved"], str):
        raise ValueError("state.last_saved 必须是字符串或空值")
    try:
        _check_json(state, "state")
    except RecursionError as exc:
        raise ValueError("整体状态 state 存在循环引用或嵌套过深") from exc


def init_db(path: str = DB_PATH) -> None:
    """在 path 创建目录和状态表，重复调用保留已有记录。路径不可用时抛 ValueError。"""
    with _connection(_db_file(path)) as conn:
        conn.execute(_CREATE_TABLE)


def save_state(state: dict, path: str = DB_PATH) -> None:
    """把完整 state 快照写入 path，首次保存自动建库，成功后返回 None。

    接受包含 AppState 全部字段的字典或项目的 AppState 实例。
    last_saved 原样保留，由调用方设置。
    字段或路径无效、写入失败时抛 ValueError；失败的事务不会替换上次保存。
    """
    if isinstance(state, AppState):
        state = asdict(state)
    _check_state(state)
    payload = json.dumps(state, ensure_ascii=False, allow_nan=False)
    with _connection(_db_file(path)) as conn:
        conn.execute(_CREATE_TABLE)
        conn.execute(
            "INSERT INTO app_state (id, payload) VALUES (1, ?) "
            "ON CONFLICT(id) DO UPDATE SET payload = excluded.payload",
            (payload,),
        )


def load_state(path: str = DB_PATH) -> dict | None:
    """只读打开 path 并返回完整状态字典；缺库、无表或无记录时返回 None。

    可识别的旧快照缺少字段时使用 AppState 默认值（记录为空列表，其他为空值），
    保留扩展字段。数据库不可读、已损坏或保存内容无效时抛 ValueError。
    """
    filename = _db_file(path)
    if not filename.exists():
        return None
    with _connection(filename, read_only=True) as conn:
        table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='app_state'"
        ).fetchone()
        if table is None:
            return None
        row = conn.execute("SELECT payload FROM app_state WHERE id=1").fetchone()
    if row is None:
        return None
    try:
        state = json.loads(row[0])
    except (ValueError, TypeError, RecursionError) as exc:
        raise ValueError("数据库 app_state.payload 不是有效的 JSON 状态") from exc
    if isinstance(state, dict) and any(key in state for key in _STATE_KEYS):
        state = AppState().to_dict() | state
    _check_state(state)
    return state
