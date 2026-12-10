"""验证周历操作、共同样例和 SQLite 恢复。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import storage
from src.ui import app, dialogs


class CalendarFlowTest(unittest.TestCase):
    def setUp(self):
        if app.tk is None:
            self.skipTest("本机没有 Tkinter")
        try:
            self.window = app.tk.Tk()
        except app.tk.TclError as error:
            self.skipTest(f"无法创建 Tk 窗口：{error}")
        self.addCleanup(self.window.destroy)
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.db_path = Path(work.name) / "fitweek.db"

    def _personal_week(self, equipment):
        ui = app.build(self.window, db_path=self.db_path, demo=False).fitweek
        profile = {
            "name": "个人体验",
            "height_cm": 175.0,
            "weight_kg": 66.0,
            "target_weight_kg": None,
            "goal": "muscle_gain",
            "experience": "beginner",
            "free_slots": [{"day": 0, "start": "12:00", "end": "14:00"}],
            "equipment": equipment,
            "diet_preference": "omnivore",
            "start_date": "2026-12-07",
        }
        ui.profile_page.set_profile(profile)
        error_dialog = patch.object(ui, "_error", side_effect=self.fail)
        error_dialog.start()
        self.addCleanup(error_dialog.stop)
        ui.on_generate()
        self.assertEqual(ui.state["profile"], profile)
        return ui, profile

    def test_personal_gym_plan_offers_other_back_exercises_and_saves_replacement(self):
        """个人档案可生成仅限健身房器械的训练，并将选中的替换动作保存到周历。"""
        ui, profile = self._personal_week(["gym"])
        monday = profile["start_date"]
        exercise_by_id = {exercise["id"]: exercise for exercise in ui.exercises}
        original = ui._day_items(monday)
        self.assertTrue(original)
        self.assertTrue(all(item["status"] == "planned" for item in original))
        self.assertEqual({exercise_by_id[item["exercise_id"]]["equipment"] for item in original}, {"gym"})
        self.assertLessEqual(sum(item["duration_min"] for item in original), 120)
        back_items = [item for item in original if exercise_by_id[item["exercise_id"]]["body_part"] == "背部"]
        self.assertTrue(back_items)
        item = back_items[0]
        remaining = 120 - sum(entry["duration_min"] for entry in original if entry["id"] != item["id"])
        named_back_exercises = {"坐姿划船（绳索）", "高位下拉", "胸托器械划船"}

        def choose(_parent, _day, choices):
            return next((exercise for exercise in choices if exercise["name"] in named_back_exercises), None)

        with patch.object(dialogs, "choose_exercise", side_effect=choose) as dialog:
            ui.on_replace(monday, item["id"])
        dialog.assert_called_once()
        _, day, choices = dialog.call_args.args
        self.assertEqual(day, monday)
        self.assertGreaterEqual(len(choices), 2)
        self.assertEqual({exercise["equipment"] for exercise in choices}, {"gym"})
        self.assertTrue(all(exercise["difficulty"] == "beginner" for exercise in choices))
        self.assertTrue(all(exercise["duration_min"] <= remaining for exercise in choices))
        self.assertNotIn(item["exercise_id"], {exercise["id"] for exercise in choices})
        selected = choose(None, day, choices)
        self.assertIsNotNone(selected)

        updated = next(entry for entry in ui._day_items(monday) if entry["id"] == item["id"])
        self.assertEqual((updated["exercise_id"], updated["name"]), (selected["id"], selected["name"]))
        self.assertIn(updated, storage.load_state(self.db_path)["plan"]["items"])

    def test_personal_mixed_equipment_can_restrict_a_day_to_twenty_minutes_in_dorm(self):
        """混合器械可作为替换选项，单日宿舍调整仅保留徒手动作。"""
        ui, profile = self._personal_week(["bodyweight", "gym"])
        monday = profile["start_date"]
        items = ui._day_items(monday)
        self.assertTrue(items)
        with patch.object(dialogs, "choose_exercise", return_value=None) as dialog:
            ui.on_replace(monday, items[0]["id"])
        dialog.assert_called_once()
        _, _, choices = dialog.call_args.args
        self.assertEqual({exercise["equipment"] for exercise in choices}, {"gym", "bodyweight"})

        constraint = {"date": monday, "start": "12:00", "available_minutes": 20,
                      "equipment": ["bodyweight"], "location": "dorm"}
        with patch.object(dialogs, "adjust_day", return_value=constraint):
            ui.on_adjust(monday)
        exercise_equipment = {exercise["id"]: exercise["equipment"] for exercise in ui.exercises}
        adjusted = [item for item in ui._day_items(monday) if item["status"] == "rescheduled"]
        self.assertTrue(adjusted)
        self.assertEqual({exercise_equipment[item["exercise_id"]] for item in adjusted}, {"bodyweight"})
        self.assertLessEqual(sum(item["duration_min"] for item in adjusted), 20)
        self.assertEqual(storage.load_state(self.db_path)["profile"], profile)

    def test_demo_week_remains_editable_and_restores_checkin_and_override(self):
        """走通过换动作、打卡、周三调整和恢复，并确认档案时段保持原样。"""
        ui = app.build(self.window, db_path=self.db_path, demo=True).fitweek
        monday, wednesday = "2026-12-07", "2026-12-09"
        original_profile = ui.profile_page.read_profile()
        ui.on_generate()
        self.assertEqual(len(ui.calendar._buttons), 7)
        self.assertIn("休息日", ui.calendar._buttons[1].cget("text"))

        item = ui._day_items(monday)[0]
        with patch.object(dialogs, "choose_exercise", side_effect=lambda _parent, _day, choices: choices[0]):
            ui.on_replace(monday, item["id"])
        self.assertNotEqual(ui._day_items(monday)[0]["exercise_id"], item["exercise_id"])

        record = {"date": monday, "duration_min": 16, "weight_kg": 67.8, "note": "课程样例"}
        with patch.object(dialogs, "record_checkin", return_value=record):
            ui.on_checkin(monday)
        finished = ui._day_items(monday)
        self.assertTrue(all(item["status"] == "done" for item in finished))

        constraint = {"date": wednesday, "start": "19:30", "available_minutes": 20,
                      "equipment": ["bodyweight"], "location": "dorm"}
        with patch.object(dialogs, "adjust_day", return_value=constraint):
            ui.on_adjust(wednesday)
        exercises = {entry["id"]: entry["equipment"] for entry in ui.exercises}
        adjusted = ui._day_items(wednesday)
        self.assertGreater(len(adjusted), 0)
        self.assertTrue(all(item["status"] == "rescheduled" for item in adjusted))
        self.assertTrue(all(exercises[item["exercise_id"]] == "bodyweight" for item in adjusted))
        self.assertLessEqual(sum(item["duration_min"] for item in adjusted), 20)

        reopened = app.tk.Toplevel(self.window)
        restored = app.build(reopened, db_path=self.db_path, demo=True).fitweek
        self.assertEqual(restored.state["profile"], original_profile)
        self.assertEqual(restored.state["checkins"], [record])
        self.assertEqual(restored._day_items(monday), finished)
        self.assertEqual(restored._day_items(wednesday), adjusted)
        with patch.object(dialogs, "adjust_day", return_value=None) as dialog:
            restored.on_adjust(wednesday)
        _, day, slots, equipment, location = dialog.call_args.args
        self.assertEqual((day, equipment, location), (wednesday, ["bodyweight"], "dorm"))
        self.assertEqual(slots, [{"day": 2, "start": "19:30", "end": "19:50"}])

        no_match = {**constraint, "equipment": ["dumbbell"], "location": "home"}
        with patch.object(dialogs, "adjust_day", return_value=no_match):
            restored.on_adjust(wednesday)
        self.assertTrue(all(item["status"] == "pending" and "器械" in item["note"]
                            for item in restored._day_items(wednesday)))

        with patch.object(dialogs, "adjust_day", return_value={**constraint, "available_minutes": 0, "start": ""}):
            restored.on_adjust(wednesday)
        pending = restored._day_items(wednesday)
        self.assertTrue(all(item["status"] == "pending" and "无空闲时段" in item["note"] for item in pending))
        self.assertEqual(storage.load_state(self.db_path)["checkins"], [record])
