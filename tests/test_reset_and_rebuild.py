"""验证重置到初始状态、改档案联动重建以及取消操作不破坏数据。"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import storage
from src.ui import app, dialogs


MONDAY = "2026-12-07"


class ResetAndRebuildTest(unittest.TestCase):
    """通过真实主窗口验证样例复用、档案联动与重置。"""

    def setUp(self):
        if app.tk is None:
            self.skipTest("本机没有 tkinter")
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.db_path = Path(work.name) / "fitweek.db"
        self.window = None
        self.addCleanup(self._close_window)

    def _close_window(self):
        if self.window is not None:
            # 先排空饮食页注册的 after_idle 刷新回调，再销毁窗口。
            self.window.update()
            self.window.destroy()
            self.window = None

    def _open(self, demo=False):
        self.window = app.tk.Tk()
        ui = app.build(self.window, db_path=self.db_path, demo=demo).fitweek
        self.window.update_idletasks()
        patch.object(ui, "_error", side_effect=self.fail).start()
        self.addCleanup(patch.stopall)
        return ui

    def _profile(self, goal="fat_loss", equipment=None):
        return {
            "name": "重置测试",
            "height_cm": 170.0,
            "weight_kg": 68.0,
            "target_weight_kg": 62.0,
            "goal": goal,
            "experience": "beginner",
            "free_slots": [{"day": 0, "start": "19:00", "end": "20:00"}],
            "equipment": equipment if equipment is not None else ["bodyweight"],
            "diet_preference": "omnivore",
            "start_date": MONDAY,
        }

    def _seed_history(self, ui):
        """生成计划、打卡并存一条饮食记录，制造'玩过一次'的状态。"""
        ui.profile_page.set_profile(self._profile())
        with patch.object(dialogs, "record_checkin", return_value={
            "date": MONDAY, "duration_min": 12, "weight_kg": 67.5, "note": "",
        }):
            ui.on_generate()
            ui.on_checkin(MONDAY)
        ui.diet_page.generate_plan(
            {"mode": "manual", "carb": "60", "protein": "30", "person": {}}, variant=0)
        ui.diet_page.note.set("历史记录")
        ui.diet_page.on_save()
        self.assertTrue(ui._has_history())

    def test_reset_clears_everything_and_persists(self):
        """重置清空计划、打卡和饮食，写回数据库，解除打卡锁定。"""
        ui = self._open()
        self._seed_history(ui)
        with patch.object(app.messagebox, "askyesno", return_value=True) as confirm:
            ui.on_reset()
        confirm.assert_called_once()
        self.assertFalse(ui._has_history())
        self.assertIsNone(ui.state["plan"])
        self.assertIsNone(ui.state["profile"])
        saved = storage.load_state(self.db_path)
        self.assertIsNone(saved["plan"])
        self.assertEqual(saved["checkins"], [])
        self.assertEqual(saved["diet_records"], [])

        # 重置后可重新生成计划，且不再被旧打卡锁定。
        ui.profile_page.set_profile(self._profile())
        ui.on_generate()
        self.assertTrue(ui.state["plan"])
        self.assertFalse(ui._day_locked(MONDAY))

    def test_reset_cancelled_keeps_progress(self):
        """取消重置时全部进度保持不变。"""
        ui = self._open()
        self._seed_history(ui)
        before = storage.load_state(self.db_path)
        with patch.object(app.messagebox, "askyesno", return_value=False):
            ui.on_reset()
        self.assertTrue(ui._has_history())
        self.assertEqual(storage.load_state(self.db_path), before)

    def test_demo_reset_restores_sample_profile(self):
        """示例模式重置后恢复样例档案，而不是清空为空。"""
        ui = self._open(demo=True)
        sample = json.loads(app.SAMPLE_PROFILE.read_text(encoding="utf-8"))
        # 改成别的档案并生成计划、打卡。
        changed = self._profile(goal="muscle_gain", equipment=["gym"])
        changed["name"] = "被改坏的样例"
        ui.profile_page.set_profile(changed)
        with patch.object(dialogs, "record_checkin", return_value={
            "date": MONDAY, "duration_min": 12, "weight_kg": 68.0, "note": "",
        }):
            ui.on_generate()
            ui.on_checkin(MONDAY)
        self.assertEqual(ui.state["profile"]["name"], "被改坏的样例")

        with patch.object(app.messagebox, "askyesno", return_value=True):
            ui.on_reset()
        self.assertEqual(ui.state["profile"]["name"], sample["name"])
        self.assertEqual(ui.state["profile"]["goal"], sample["goal"])
        self.assertIsNone(ui.state["plan"])
        self.assertEqual(ui.state["checkins"], [])
        self.assertEqual(storage.load_state(self.db_path)["profile"]["name"], sample["name"])

    def test_save_profile_rebuilds_when_confirmed(self):
        """改档案选'是'时按新档案重建计划，并清空旧打卡与饮食。"""
        ui = self._open()
        self._seed_history(ui)
        old_plan = ui.state["plan"]
        new_profile = self._profile(goal="muscle_gain")
        new_profile["name"] = "联动后的档案"
        ui.profile_page.set_profile(new_profile)
        with patch.object(app.messagebox, "askyesnocancel", return_value=True):
            ui.on_save_profile()
        self.assertEqual(ui.state["profile"]["name"], "联动后的档案")
        self.assertEqual(ui.state["checkins"], [])
        self.assertEqual(ui.state["diet_records"], [])
        self.assertNotEqual(ui.state["plan"], old_plan)
        self.assertEqual(storage.load_state(self.db_path)["checkins"], [])
        self.assertFalse(ui._day_locked(MONDAY))

    def test_save_profile_without_rebuild_keeps_history(self):
        """改档案选'否'时只更新档案，保留现有计划与记录。"""
        ui = self._open()
        self._seed_history(ui)
        plan_before = ui.state["plan"]
        new_profile = self._profile()
        new_profile["name"] = "只改档案"
        ui.profile_page.set_profile(new_profile)
        with patch.object(app.messagebox, "askyesnocancel", return_value=False):
            ui.on_save_profile()
        self.assertEqual(ui.state["profile"]["name"], "只改档案")
        self.assertEqual(ui.state["plan"], plan_before)
        self.assertTrue(ui._has_history())

    def test_save_profile_cancelled_keeps_profile(self):
        """改档案选'取消'时连档案也不改。"""
        ui = self._open()
        self._seed_history(ui)
        old_name = ui.state["profile"]["name"]
        new_profile = self._profile()
        new_profile["name"] = "不该被保存"
        ui.profile_page.set_profile(new_profile)
        with patch.object(app.messagebox, "askyesnocancel", return_value=None):
            ui.on_save_profile()
        self.assertEqual(ui.state["profile"]["name"], old_name)

    def test_save_profile_without_history_does_not_prompt(self):
        """没有后续数据时保存档案无需弹窗。"""
        ui = self._open()
        profile = self._profile()
        ui.profile_page.set_profile(profile)
        with patch.object(app.messagebox, "askyesnocancel") as prompt:
            ui.on_save_profile()
        prompt.assert_not_called()
        self.assertEqual(ui.state["profile"], profile)


if __name__ == "__main__":
    unittest.main()
