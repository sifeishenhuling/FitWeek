"""用真实 Tk 控件验证建议、替换、记录、窗口重开，以及保存失败的行为。"""

import tempfile
import unittest
from pathlib import Path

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

    def test_replace_save_reopen_and_edit(self):
        page = self.page
        page.on_recommend()
        old = next(item["food_id"] for item in page.draft if page.by_id[item["food_id"]]["category"] == "蛋白")
        page.items.selection_set(old)
        page.on_select()
        new = page.by_name[page.replacement.get()]
        previous_grams = next(i["grams"] for i in page.draft if i["food_id"] == old)
        previous_total = page.total.get()
        page.on_replace()
        self.assertIn({"food_id": new, "grams": previous_grams}, page.draft)
        self.assertNotEqual(page.total.get(), previous_total)
        page.note.set("实吃克数，重新开窗核对")
        page.on_save()
        expected = page.state["diet_records"][0]
        self.assertEqual(expected["note"], page.note.get())
        self.root.destroy()
        self.root, self.page = self.demo.open_demo(self.path)
        self.root.withdraw()
        page = self.page
        self.assertEqual(page.state["diet_records"], [expected])
        sample = self.demo.sample_state()
        for key in ("profile", "plan", "checkins"):
            self.assertEqual(page.state[key], sample[key])
        page.history.selection_set("0")
        page.on_edit()
        self.assertEqual(page.draft, expected["foods"])
        page.items.selection_set(new)
        page.on_select()
        page.grams.set("75")
        page.on_portion()
        page.on_save()
        saved = storage.load_state(self.path)["diet_records"]
        self.assertEqual(len(saved), 1)
        self.assertIn({"food_id": new, "grams": 75}, saved[0]["foods"])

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
