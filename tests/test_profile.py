"""个人档案测试，覆盖小组统一样例和界面输入的校验边界。"""
import json
import unittest
from pathlib import Path

from src.models import Profile
from src.profile import parse_free_slots, validate_profile


SAMPLE_PATH = Path(__file__).resolve().parents[1] / "docs" / "演示样例" / "样例档案.json"


class ProfileTest(unittest.TestCase):
    def setUp(self):
        self.sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))

    def test_team_sample_round_trips(self):
        validated = validate_profile(self.sample)
        self.assertEqual(Profile(**validated).to_dict(), self.sample)

    def test_form_values_are_normalized(self):
        data = {
            **self.sample,
            "name": " 样例学生 ",
            "height_cm": "170.0",
            "weight_kg": "68",
            "target_weight_kg": " ",
            "start_date": " 2026-12-07 ",
            "equipment": ["bodyweight", "dumbbell", "bodyweight"],
            "free_slots": [],
        }
        self.assertEqual(
            validate_profile(data),
            {**self.sample, "target_weight_kg": None, "free_slots": []},
        )
        data["equipment"] = []
        self.assertEqual(validate_profile(data)["equipment"], [])

    def test_profile_rejects_invalid_values(self):
        cases = (
            ("name", " ", "姓名"),
            ("height_cm", "0", "身高"),
            ("height_cm", True, "身高"),
            ("weight_kg", "nan", "体重"),
            ("target_weight_kg", "inf", "目标体重"),
            ("start_date", "2026-2-03", "日期"),
            ("start_date", "2026-02-30", "日期"),
            ("goal", "other", "目标"),
            ("experience", "other", "经验"),
            ("diet_preference", "other", "饮食偏好"),
            ("equipment", ["bike"], "器械"),
        )
        for field, value, message in cases:
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, message):
                validate_profile({**self.sample, field: value})

    def test_free_slots_support_multiple_ranges_and_skip_blank_rows(self):
        evening = {"day": 0, "start": "19:00", "end": "20:00"}
        morning = {"day": 0, "start": "08:00", "end": "09:30"}
        result = parse_free_slots({"free_slots": [
            evening, {"day": 1, "start": "", "end": ""}, {**morning, "day": "0"}, evening,
        ]})
        self.assertEqual(result, [morning, evening])

    def test_free_slots_reject_partial_and_invalid_ranges(self):
        valid = {"day": 0, "start": "09:00", "end": "10:00"}
        for changes in (
            {"day": 7},
            {"day": True},
            {"start": "9:00"},
            {"end": ""},
            {"end": "24:00"},
            {"end": "09:00"},
            {"end": "08:30"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                parse_free_slots({"free_slots": [{**valid, **changes}]})

    def test_free_slots_merge_overlapping_and_adjacent_ranges(self):
        result = parse_free_slots({"free_slots": [
            {"day": 0, "start": "18:00", "end": "18:15"},
            {"day": 0, "start": "18:10", "end": "18:25"},
            {"day": 0, "start": "18:25", "end": "18:30"},
            {"day": 0, "start": "19:00", "end": "19:10"},
        ]})
        self.assertEqual(result, [
            {"day": 0, "start": "18:00", "end": "18:30"},
            {"day": 0, "start": "19:00", "end": "19:10"},
        ])
