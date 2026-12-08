"""用真实 Tk 控件验证建议、替换、记录、窗口重开，以及保存失败的行为。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

try:
    import tkinter as tk
except ImportError:
    tk = None

from src import storage


@unittest.skipIf(tk is None, "当前 Python 没有 Tk")
class DietPageTest(unittest.TestCase):
    def setUp(self):
        from examples import diet_storage

        self.demo = diet_storage
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "验收.db"
        try:
            self.root, self.page = diet_storage.open_demo(self.path)
        except tk.TclError as error:
            self.skipTest(f"无法创建 Tk 窗口：{error}")
        self.addCleanup(lambda: self.root.destroy())
        self.root.withdraw()
        self.root.update_idletasks()

    def test_replace_save_reopen_and_edit(self):
        page = self.page
        page.on_recommend()
        old = next(item["food_id"] for item in page.draft if page.by_id[item["food_id"]]["category"] == "蛋白")
        page.items.selection_set(old)
        dialog = page.on_ingredient()
        new = "C004"
        dialog.options.selection_set(new)
        dialog.on_select()
        previous_total = page.total.get()
        dialog.on_apply()
        self.assertIn({"food_id": new, "grams": 199}, page.draft)
        self.assertNotEqual(page.total.get(), previous_total)
        page.note.set("实吃克数，重新开窗核对")
        page.on_save()
        expected = page.state["diet_records"][0]
        self.assertEqual(expected["note"], page.note.get())
        self.root.update_idletasks()
        self.root.destroy()
        self.root, self.page = self.demo.open_demo(self.path)
        self.root.withdraw()
        self.root.update_idletasks()
        page = self.page
        self.assertEqual(page.state["diet_records"], [expected])
        sample = self.demo.sample_state()
        for key in ("profile", "plan", "checkins"):
            self.assertEqual(page.state[key], sample[key])
        page.history.selection_set("0")
        page.on_edit()
        self.assertEqual(page.draft, expected["foods"])
        page.items.selection_set(new)
        dialog = page.on_ingredient()
        dialog.grams.set("75")
        dialog.on_apply()
        page.on_save()
        saved = storage.load_state(self.path)["diet_records"]
        self.assertEqual(len(saved), 1)
        self.assertIn({"food_id": new, "grams": 75}, saved[0]["foods"])

    def test_fruit_search_preview_and_manual_weight(self):
        page = self.page
        page.on_new()
        dialog = page.on_add()
        dialog.query.set("不存在的食材")
        self.assertEqual(dialog.options.get_children(), ())
        dialog.on_apply()
        self.assertTrue(dialog.winfo_exists())
        dialog.query.set("橙")
        self.assertEqual(dialog.options.selection(), ("C017",))
        dialog.grams.set("150")
        dialog.on_apply()
        dialog = page.on_ingredient()
        self.assertEqual(len(dialog.options.get_children()), 13)
        dialog.options.selection_set("C021")
        dialog.on_select()
        self.assertEqual(dialog.grams.get(), "147")
        self.assertIn("70.6 千卡", dialog.preview.get())
        self.assertIn("18.8 克", dialog.preview.get())
        dialog.grams.set("0")
        dialog.on_apply()
        self.assertTrue(dialog.winfo_exists())
        dialog.destroy()
        self.assertEqual(page.draft, [{"food_id": "C017", "grams": 150}])
        dialog = page.on_ingredient()
        dialog.options.selection_set("C021")
        dialog.on_select()
        dialog.grams.set("135")
        dialog.on_apply()
        page.on_save()
        self.assertEqual(storage.load_state(self.path)["diet_records"][0]["foods"],
                         [{"food_id": "C021", "grams": 135}])

    def test_condition_updates_suggestion_and_preserves_manual_edits(self):
        page = self.page
        page.date.set("2026-12-08")
        page.meal_type.set("早餐")
        page.on_condition()
        self.assertIn("C017", page.items.get_children())
        page.items.selection_set("C017")
        dialog = page.on_ingredient()
        dialog.on_remove()
        original = page.draft.copy()
        page.preference.set("蛋奶素")
        page.on_condition()
        self.assertEqual(page.draft, original)

    def test_shared_context_sync_and_intentional_navigation_preserve_unsaved_edits(self):
        page = self.page
        wednesday, tuesday = "2026-12-09", "2026-12-08"
        self.assertIn("已打卡", page.context.get())
        page.state["plan"]["items"].append({"date": wednesday, "status": "planned", "duration_min": 24})
        page.state["profile"].update(diet_preference="low_carb", height_cm=172.5, weight_kg=67.0)
        page.preference.set("蛋奶素")
        page.note.set("手动备注")
        with patch.object(self.demo.messagebox, "askyesno", return_value=False) as confirm:
            self.assertTrue(page.refresh_context())
            confirm.assert_not_called()
            self.assertEqual(page.preference.get(), "蛋奶素")
            self.assertEqual(page.planner_person["height_cm"], 172.5)
            self.assertEqual(page.planner_person["weight_kg"], 67.0)
            self.assertFalse(page.refresh_context(day=wednesday))
            confirm.assert_called_once()
            self.assertEqual(page.date.get(), "2026-12-07")
            self.assertEqual(page.note.get(), "手动备注")
        with patch.object(self.demo.messagebox, "askyesno", return_value=True):
            self.assertTrue(page.refresh_context(day=wednesday))
        self.assertEqual(page.date.get(), wednesday)
        self.assertIn("训练日 · 预计 24 分钟", page.context.get())
        self.assertEqual(page.state["diet_records"], [])
        self.assertTrue(page.refresh_context(day=tuesday))
        self.assertEqual(page.context.get(), "休息日")
        callback = Mock(return_value=True)
        page.set_calendar_action(callback)
        page.calendar_button.invoke()
        callback.assert_called_once_with(tuesday)
        page.date.set("2026-2-30")
        self.assertFalse(page.on_calendar())
        callback.assert_called_once()

    def test_history_with_unsaved_edits_is_not_redated_through_date_entry(self):
        page = self.page
        page.on_save()
        old_date = page.date.get()
        saved = page.state["diet_records"][0]
        page.note.set("尚未保存")
        page.date.set("2026-12-09")
        with patch.object(self.demo.messagebox, "askyesno", return_value=False):
            page.on_condition()
        self.assertEqual(page.date.get(), old_date)
        self.assertEqual(page.note.get(), "尚未保存")
        self.assertEqual(page.state["diet_records"][0], saved)

    def test_failed_save_keeps_form_and_existing_state(self):
        def fail_write(_):
            raise OSError("测试写入失败")

        self.page.on_recommend()
        self.page.persist = fail_write
        self.page.on_save()
        self.assertTrue(self.page.draft)
        self.assertEqual(self.page.state["diet_records"], [])
        self.assertIn("保存失败", self.page.status.get())
        self.assertFalse(self.path.exists())

    def test_week_selection_and_close_only_change_records_after_saving(self):
        page = self.page
        page.state["plan"]["items"].append({"date": "2026-12-08", "status": "pending", "duration_min": 10})
        page.state["checkins"].append({"date": "2026-12-09", "duration_min": 15})
        page.on_recommend()
        original = page.draft.copy()
        window = page.on_week()
        self.assertEqual(len(window.table.get_children()), 21)
        self.assertEqual(window.table.set("0", "training"), "训练日")
        self.assertEqual(window.table.set("3", "training"), "—")
        self.assertEqual(window.table.set("6", "training"), "训练日")
        self.assertIn("运动后", window.guidance.get())
        window.destroy()
        self.assertEqual(page.draft, original)
        page.preference.set("蛋奶素")
        window = page.on_week()
        window.table.selection_set("4")
        window.on_select()
        self.assertIn("全谷物", window.guidance.get())
        window.on_use()
        self.assertEqual((page.date.get(), page.meal_type.get()), ("2026-12-08", "午餐"))
        self.assertEqual(page.state["diet_records"], [])
        self.assertTrue(all("vegetarian" in page.by_id[item["food_id"]]["tags"] for item in page.draft))
        page.on_save()
        self.assertEqual(storage.load_state(self.path)["diet_records"][0]["foods"], page.draft)

    def test_old_record_with_two_portions_of_same_food(self):
        page = self.page
        page.state["diet_records"].append({
            "date": "2026-12-07", "meal_type": "lunch", "note": "旧样例",
            "foods": [{"food_id": "F001", "grams": 100}, {"food_id": "F001", "grams": 50}],
        })
        page._refresh_history()
        page.history.selection_set("0")
        page.on_edit()
        self.assertEqual(page.draft, [{"food_id": "F001", "grams": 150}])
        self.assertIn("174.0 千卡", page.total.get())
        page.on_save()
        self.assertEqual(storage.load_state(self.path)["diet_records"][0]["foods"], page.draft)

    def test_one_click_custom_adjust_save_and_reopen(self):
        page = self.page
        original = page.draft.copy()
        dialog = page.on_plan()
        dialog.mode.set("manual")
        dialog.refresh()
        dialog.submit()
        self.assertTrue(dialog.winfo_exists())
        self.assertEqual(original, page.draft)
        dialog.fields["carb"].set("60")
        dialog.fields["protein"].set("30")
        dialog.submit()
        self.assertEqual(page.draft[0], {"food_id": "C058", "grams": 110})
        self.assertIn("碳水 60 克", page.total.get())
        page.items.selection_set("C041")
        edit = page.on_ingredient()
        edit.options.selection_set("C004")
        edit.on_select()
        edit.grams.set("150")
        edit.on_apply()
        self.assertIn("差", page.total.get())
        page.on_save()
        self.root.destroy()
        self.root, self.page = self.demo.open_demo(self.path)
        saved = self.page.state["diet_records"][0]
        self.assertIn({"food_id": "C004", "grams": 150}, saved["foods"])
        self.assertIn("蛋白质 30 克", saved["note"])
        self.assertEqual(len(self.page.state["checkins"]), 1)

    def test_estimated_breakfast_to_lunch_and_custom_scope(self):
        page = self.page
        page.meal_type.set("早餐")
        dialog = page.on_plan()
        self.assertEqual(float(dialog.fields["height_cm"].get()), 170)
        self.assertEqual(float(dialog.fields["weight_kg"].get()), 68)
        for key, value in (("age", "22"), ("sex", "男"), ("activity", "低活动")):
            dialog.fields[key].set(value)
        dialog.submit()
        self.assertEqual(page.active_targets["meal_kcal"], 831)
        page.meal_type.set("午餐")
        page.on_condition()
        self.assertEqual(page.active_targets["meal_kcal"], 1108)
        first = page.draft.copy()
        page.on_plan()
        self.assertNotEqual(page.draft, first)
        page.meal_type.set("加餐")
        page.on_condition()
        self.assertIsNone(page.active_targets)
        dialog = page.on_plan()
        self.assertEqual(dialog.mode.get(), "manual")
        dialog.destroy()
