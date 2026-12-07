"""骨架冒烟测试：验证模块可导入、样例数据可读取、数据结构可序列化。"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src import diet, scheduler, storage  # noqa: E402
from src.models import AppState, Profile  # noqa: E402


class SmokeTest(unittest.TestCase):
    def test_sample_data_loadable(self):
        exercises = scheduler.load_exercises(os.path.join(ROOT, "src", "data", "exercises.json"))
        foods = diet.load_foods(os.path.join(ROOT, "src", "data", "foods.json"))
        self.assertGreaterEqual(len(exercises), 5)
        self.assertGreaterEqual(len(foods), 5)
        self.assertTrue(all("id" in e and "duration_min" in e for e in exercises))
        self.assertTrue(all("id" in f and "calories_per_100g" in f for f in foods))

    def test_models_serializable(self):
        profile = Profile(name="样例学生", height_cm=170, weight_kg=65,
                          target_weight_kg=60, goal="fat_loss", experience="beginner",
                          start_date="2026-12-07")
        state = AppState(profile=profile)
        payload = json.dumps(state.to_dict(), ensure_ascii=False)
        self.assertIn("样例学生", payload)

    def test_storage_init_db_idempotent(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            db = os.path.join(tmp, "test.db")
            storage.init_db(db)
            storage.init_db(db)  # 重复调用不报错
            self.assertTrue(os.path.exists(db))


if __name__ == "__main__":
    unittest.main()
