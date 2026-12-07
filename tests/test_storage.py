"""整体状态的持久化测试，在临时数据库中模拟退出、再次启动与写入失败。"""
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from src.models import AppState, CheckIn, DietRecord, PlanItem, Profile, WeekPlan
from src.storage import init_db, load_state, save_state


ROOT = Path(__file__).resolve().parents[1]


class StorageTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "食堂 #1.db"

    def test_missing_empty_and_initialized_database(self):
        nested = self.db.parent / "尚未建立" / "test.db"
        self.assertIsNone(load_state(nested))
        self.assertFalse(nested.parent.exists())
        self.db.touch()
        self.assertIsNone(load_state(self.db))
        init_db(nested)
        init_db(nested)
        self.assertIsNone(load_state(nested))

    def test_repeated_save_updates_one_row(self):
        state = AppState()
        save_state(state, self.db)
        state.checkins.append(CheckIn("2026-12-07", 10, 68.0, "周一已完成"))
        state.last_saved = "2026-12-07T20:15:00+08:00"
        save_state(state, self.db)
        init_db(self.db)
        self.assertEqual(load_state(self.db), state.to_dict())
        with closing(sqlite3.connect(self.db)) as conn:
            rows = conn.execute("SELECT id, payload FROM app_state").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], 1)
        self.assertIn("周一已完成", rows[0][1])

    def test_restart_in_another_process_with_team_profile(self):
        sample = ROOT / "docs" / "演示样例" / "样例档案.json"
        profile = Profile(**json.loads(sample.read_text(encoding="utf-8")))
        monday = profile.start_date
        item = PlanItem("P001", monday, "E001", "徒手深蹲", 10, "done")
        lunch = DietRecord(monday, "lunch", [{"food_id": "F004", "grams": 120}], "换成豆腐")
        state = AppState(
            profile=profile, plan=WeekPlan(monday, [item]), diet_records=[lunch],
            checkins=[CheckIn(monday, 10, 68.0, "周一完成")],
            last_saved="2026-12-07T20:15:00+08:00",
        ).to_dict()
        command = [sys.executable, "-B", "-X", "utf8", "-c"]
        write = (
            "import json, os, sys; from src.storage import save_state; "
            "os.chdir(sys.argv[1]); save_state(json.load(sys.stdin), sys.argv[2])"
        )
        subprocess.run(
            [*command, write, str(self.db.parent), self.db.name],
            input=json.dumps(state, ensure_ascii=False), encoding="utf-8",
            cwd=ROOT, check=True, timeout=20,
        )
        read = "import json, sys; from src.storage import load_state; print(json.dumps(load_state(sys.argv[1])))"
        recovered = subprocess.run(
            [*command, read, str(self.db)], cwd=ROOT, capture_output=True,
            encoding="utf-8", check=True, timeout=20,
        )
        self.assertEqual(json.loads(recovered.stdout), state)

    def test_invalid_state_keeps_previous_snapshot(self):
        original = AppState().to_dict()
        save_state(original, self.db)
        for field, invalid in (("checkins", {}), ("last_saved", 1), ("profile", ["错误"])):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                save_state({**original, field: invalid}, self.db)
        for invalid in (float("nan"), (10, 20), {1: 10}):
            with self.subTest(value=invalid), self.assertRaisesRegex(ValueError, "weight_kg"):
                save_state({**original, "profile": {"weight_kg": invalid}}, self.db)
        self.assertEqual(load_state(self.db), original)

    def test_partial_save_preserves_complete_snapshot(self):
        monday = "2026-12-07"
        state = AppState(
            plan=WeekPlan(monday, [PlanItem("P001", monday, "E001", "徒手深蹲", 10, "done")]),
            checkins=[CheckIn(monday, 10)],
        ).to_dict()
        save_state(state, self.db)
        with self.assertRaisesRegex(ValueError, "缺少字段.*plan"):
            save_state({"diet_records": []}, self.db)
        self.assertEqual(load_state(self.db), state)

    def test_legacy_partial_payload_keeps_extensions_and_gets_defaults(self):
        legacy = {"diet_records": [], "旧版备注": "第一周"}
        payload = json.dumps(legacy, ensure_ascii=False)
        init_db(self.db)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("INSERT INTO app_state VALUES (1, ?)", (payload,))
        state = load_state(self.db)
        self.assertEqual(state, AppState().to_dict() | legacy)
        save_state(state, self.db)
        self.assertEqual(load_state(self.db), state)

    def test_failed_database_write_keeps_previous_snapshot(self):
        original = AppState().to_dict()
        save_state(original, self.db)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute(
                "CREATE TRIGGER fail_update BEFORE UPDATE ON app_state "
                "BEGIN SELECT RAISE(ABORT, 'test'); END"
            )
        with self.assertRaisesRegex(ValueError, "数据库"):
            save_state({**original, "last_saved": "2026-12-08"}, self.db)
        self.assertEqual(load_state(self.db), original)

    def test_invalid_payload_and_damaged_database_report_errors(self):
        init_db(self.db)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("INSERT INTO app_state VALUES (1, 'bad json')")
        with self.assertRaisesRegex(ValueError, "payload"):
            load_state(self.db)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE app_state SET payload='[]' WHERE id=1")
        with self.assertRaisesRegex(ValueError, "state"):
            load_state(self.db)
        self.db.write_bytes(b"not a database")
        with self.assertRaisesRegex(ValueError, "数据库"):
            load_state(self.db)
        self.assertEqual(self.db.read_bytes(), b"not a database")
