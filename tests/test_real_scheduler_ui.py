"""通过实际周历控件验收排程、打卡、改期和重启恢复。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import scheduler, storage
from src.ui import app, dialogs


MONDAY = "2026-12-07"
WEDNESDAY = "2026-12-09"


class SchedulerCalendarFlowTest(unittest.TestCase):
    def setUp(self):
        if app.tk is None:
            self.skipTest("本机没有 Tkinter")
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.db_path = Path(work.name) / "fitweek.db"
        self.window = None
        self.addCleanup(self._close_window)

    def _open_window(self):
        try:
            self.window = app.tk.Tk()
        except app.tk.TclError as error:
            self.skipTest(f"无法创建 Tk 窗口：{error}")
        self.window.withdraw()
        return app.build(self.window, db_path=self.db_path, demo=True).fitweek

    def _close_window(self):
        if self.window is not None:
            self.window.destroy()
            self.window = None

    def test_sample_calendar_replans_wednesday_and_restores_monday_checkin(self):
        ui = self._open_window()
        with patch.object(ui, "_error", side_effect=self.fail), patch.object(
            scheduler, "generate_plan", wraps=scheduler.generate_plan
        ) as generate:
            ui.on_generate()
        generate.assert_called_once()
        self.assertEqual(ui.state["profile"]["start_date"], MONDAY)
        self.assertTrue(ui.calendar.select_date(MONDAY))
        self.assertTrue(ui.calendar._checkin.instate(["!disabled"]))

        item = ui._day_items(MONDAY)[0]
        with patch.object(ui, "_error", side_effect=self.fail), patch.object(
            dialogs, "choose_exercise", side_effect=lambda parent, day, choices: choices[0]
        ), patch.object(scheduler, "filter_exercises", wraps=scheduler.filter_exercises) as filter_actions:
            ui.on_replace(MONDAY, item["id"])
        filter_actions.assert_called_once()
        updated = next(entry for entry in ui._day_items(MONDAY) if entry["id"] == item["id"])
        self.assertNotEqual(updated["exercise_id"], item["exercise_id"])

        record = {"date": MONDAY, "duration_min": 18, "weight_kg": 67.8, "note": "周一打卡"}
        with patch.object(dialogs, "record_checkin", return_value=record) as check_in:
            ui.calendar._checkin.invoke()
        check_in.assert_called_once()
        finished = ui._day_items(MONDAY)
        self.assertTrue(finished)
        self.assertEqual({item["status"] for item in finished}, {"done"})
        self.assertEqual(ui.report_page.summary["total_minutes"], 18)
        self.assertEqual(ui.report_page.summary["weight_series"], [{"date": MONDAY, "weight_kg": 67.8}])
        self.assertEqual(ui.report_page.summary["target_line"], 62.0)
        self.assertGreater(ui.report_page.summary["completion_rate"], 0.0)

        self.assertTrue(ui.calendar.select_date(WEDNESDAY))
        self.assertTrue(ui.calendar._adjust.instate(["!disabled"]))
        change = {"date": WEDNESDAY, "start": "19:30", "available_minutes": 20,
                  "equipment": ["bodyweight"], "location": "dorm"}
        with patch.object(ui, "_error", side_effect=self.fail), patch.object(
            dialogs, "adjust_day", return_value=change
        ), patch.object(scheduler, "reschedule_remaining", wraps=scheduler.reschedule_remaining) as reschedule:
            ui.calendar._adjust.invoke()
        reschedule.assert_called_once()

        adjusted = ui._day_items(WEDNESDAY)
        active = [item for item in adjusted if item["status"] == "rescheduled"]
        equipment = {exercise["id"]: exercise["equipment"] for exercise in ui.exercises}
        self.assertTrue(active)
        self.assertLessEqual(sum(item["duration_min"] for item in active), 20)
        self.assertEqual({equipment[item["exercise_id"]] for item in active}, {"bodyweight"})
        self.assertEqual(dialogs.read_adjustment(adjusted),
                         {"start": "19:30", "end": "19:50", "equipment": ["bodyweight"], "location": "dorm"})

        saved = storage.load_state(self.db_path)
        saved_summary = ui.report_page.summary.copy()
        self._close_window()
        reopened = self._open_window()
        self.assertEqual(reopened.state, saved)
        self.assertEqual(reopened.state["checkins"], [record])
        self.assertEqual(reopened._day_items(MONDAY), finished)
        self.assertEqual(reopened._day_items(WEDNESDAY), adjusted)
        self.assertEqual(reopened.report_page.summary, saved_summary)
