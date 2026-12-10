"""验收同一主窗口内的训练与饮食联动、保存和重开。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import storage
from src.ui import app


MONDAY = "2026-12-07"
TUESDAY = "2026-12-08"
WEDNESDAY = "2026-12-09"


class IntegratedFlowTest(unittest.TestCase):
    """通过主程序入口和实际 Tk 控件验证跨页面操作。"""

    def setUp(self):
        if app.tk is None:
            self.skipTest("本机没有 Tkinter")
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.db_path = Path(work.name) / "fitweek.db"
        self.window = None
        self.addCleanup(self._close_window)
        try:
            self.ui = self._open_window()
        except app.tk.TclError as error:
            if self.window is None:
                self.skipTest(f"无法创建 Tk 窗口：{error}")
            raise

    def _open_window(self):
        self.window = app.tk.Tk()
        ui = app.build(self.window, db_path=self.db_path).fitweek
        self.window.update_idletasks()
        error_dialog = patch.object(ui, "_error", side_effect=self.fail)
        error_dialog.start()
        self.addCleanup(error_dialog.stop)
        return ui

    def _close_window(self):
        if self.window is not None:
            self.window.destroy()
            self.window = None

    def _generate(self, preference="omnivore", start_date=MONDAY):
        profile = {
            "name": "联动验收学生",
            "height_cm": 170.0,
            "weight_kg": 68.0,
            "target_weight_kg": None,
            "goal": "maintain",
            "experience": "beginner",
            "free_slots": [{"day": day, "start": "18:00", "end": "19:00"} for day in (0, 2)],
            "equipment": ["bodyweight"],
            "diet_preference": preference,
            "start_date": start_date,
        }
        self.ui.profile_page.set_profile(profile)
        self.ui.on_generate()
        self.assertEqual(self.ui.state["profile"], profile)

    def _check_in(self, day):
        from src.ui import dialogs

        record = {"date": day, "duration_min": 18, "weight_kg": 67.5, "note": "联动打卡"}
        with patch.object(dialogs, "record_checkin", return_value=record) as dialog:
            self.ui.on_checkin(day)
        dialog.assert_called_once()
        self.assertIn(record, self.ui.state["checkins"])
        return record

    def test_training_and_meal_saves_share_one_restorable_state(self):
        """保存一键配餐不覆盖训练，后续再生成和打卡也保留该餐。"""
        self._generate()
        monday_checkin = self._check_in(MONDAY)
        before_meal = storage.load_state(self.db_path)

        self.assertTrue(self.ui.on_view_meal(MONDAY))
        page = self.ui.diet_page
        page.generate_plan({"mode": "manual", "carb": "60", "protein": "30", "person": {}}, variant=0)
        self.assertIn("碳水 60 克", page.total.get())
        page.note.set("实际午餐，重开后核对")
        page.on_save()

        after_meal = storage.load_state(self.db_path)
        self.assertEqual(len(after_meal["diet_records"]), 1)
        meal = after_meal["diet_records"][0]
        self.assertEqual((meal["date"], meal["meal_type"], meal["note"]),
                         (MONDAY, "lunch", "实际午餐，重开后核对"))
        self.assertEqual(meal["foods"], page.draft)
        for field in ("profile", "plan", "checkins"):
            self.assertEqual(after_meal[field], before_meal[field])
        self.assertTrue(self.ui.on_view_training(MONDAY))
        self.window.update_idletasks()
        self.assertIn("已记 1 餐", self.ui.calendar._day_label.cget("text"))

        self.ui.on_generate()
        wednesday_checkin = self._check_in(WEDNESDAY)
        after_training = storage.load_state(self.db_path)
        self.assertEqual(after_training["diet_records"], [meal])
        self.assertEqual(after_training["checkins"], [monday_checkin, wednesday_checkin])

        self._close_window()
        reopened = self._open_window()
        self.assertEqual(reopened.state, after_training)
        self.assertTrue(reopened.on_view_meal(MONDAY))
        history = reopened.diet_page.history
        rows = history.get_children()
        self.assertEqual(len(rows), 1)
        self.assertEqual(history.set(rows[0], "date"), MONDAY)
        history.selection_set(rows[0])
        reopened.diet_page.on_edit()
        self.assertEqual(reopened.diet_page.draft, meal["foods"])

    def test_diet_and_calendar_follow_dates_and_saved_profile_preference(self):
        """从周历打开同一天配餐，周菜单标出训练日，可按餐次日期返回周历。"""
        self._generate("vegetarian")
        self._check_in(MONDAY)
        self.ui.calendar.select_date(WEDNESDAY)
        self.assertEqual(self.ui.calendar.selected_date, WEDNESDAY)
        self.ui.calendar._meal.invoke()
        self.window.update_idletasks()
        page = self.ui.diet_page
        self.assertEqual(self.ui.tabs.select(), str(page))
        self.assertEqual(page.date.get(), WEDNESDAY)
        self.assertEqual(page.preference_code(), "vegetarian")
        self.assertIn("训练日", page.context.get())

        menu = page.on_week()
        self.assertEqual(len(menu.table.get_children()), 21)
        weekdays = {}
        for row in menu.table.get_children():
            day = menu.table.set(row, "day")
            weekdays.setdefault(day, set()).add(menu.table.set(row, "training"))
        self.assertEqual(weekdays[MONDAY], {"训练日"})
        self.assertEqual(weekdays[TUESDAY], {"—"})
        self.assertEqual(weekdays[WEDNESDAY], {"训练日"})
        tuesday_lunch = next(row for row in menu.table.get_children()
                             if menu.table.set(row, "day") == TUESDAY
                             and menu.table.set(row, "meal") == "午餐")
        menu.table.selection_set(tuesday_lunch)
        menu.on_use()
        self.assertEqual(page.date.get(), TUESDAY)
        self.assertEqual(page.context.get(), "休息日")
        self.assertTrue(page.draft)
        self.assertTrue(all("vegetarian" in page.by_id[item["food_id"]]["tags"] for item in page.draft))
        self.assertTrue(page.on_calendar())
        self.window.update_idletasks()
        self.assertEqual(self.ui.tabs.select(), str(self.ui.calendar))
        self.assertEqual(self.ui.calendar.selected_date, TUESDAY)
        self.assertEqual(storage.load_state(self.db_path)["diet_records"], [])

    def test_week_menu_matches_training_week_with_non_monday_start(self):
        """自选起始日时，饮食周菜单与训练周历仍显示相同的七天。"""
        self._generate(start_date="2026-12-10")
        self.assertTrue(self.ui.on_view_meal("2026-12-14"))
        menu = self.ui.diet_page.on_week()
        self.addCleanup(lambda: menu.destroy() if menu.winfo_exists() else None)
        days = [menu.table.set(row, "day") for row in menu.table.get_children()]
        self.assertEqual(len(days), 21)
        self.assertEqual((days[0], days[-1]), ("2026-12-10", "2026-12-16"))
