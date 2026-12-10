"""验证周报真实统计口径、跨周过滤及体重数据合并。"""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.report import weekly_summary


class WeeklySummaryTests(unittest.TestCase):
    def test_week_filters_dates_counts_pending_and_uses_actual_minutes(self):
        plan = {"start_date": "2026-12-30", "items": [
            {"date": "2026-12-30", "status": "done", "duration_min": 10},
            {"date": "2026-12-30", "status": "done", "duration_min": 10},
            {"date": "2027-01-01", "status": "rescheduled", "duration_min": 10},
            {"date": "2027-01-03", "status": "pending", "duration_min": 10},
            {"date": "2027-01-06", "status": "done", "duration_min": 10},
        ]}
        checkins = [
            {"date": "2026-12-29", "duration_min": 99, "weight_kg": 70},
            {"date": "2026-12-30", "duration_min": 25, "weight_kg": 69},
            {"date": "2027-01-05", "duration_min": 15, "weight_kg": None},
            {"date": "2027-01-06", "duration_min": 99, "weight_kg": 68},
        ]
        before = deepcopy((plan, checkins))
        result = weekly_summary(plan, checkins, [], target_weight_kg=65)
        self.assertEqual(result, {"completion_rate": 0.5, "total_minutes": 40,
                                 "weight_series": [{"date": "2026-12-30", "weight_kg": 69.0}],
                                 "target_line": 65.0})
        self.assertEqual((plan, checkins), before)

    def test_weight_merge_is_sorted_and_latest_same_day_checkin_is_counted_once(self):
        plan = {"start_date": "2026-12-07", "items": []}
        checkins = [
            {"date": "2026-12-09", "duration_min": 15, "weight_kg": 66},
            {"date": "2026-12-09", "duration_min": 20, "weight_kg": 65.8},
        ]
        weights = [{"date": "2026-12-09", "weight_kg": 65.7},
                   {"date": "2026-12-07", "weight_kg": 66.2},
                   {"date": "2026-12-07", "weight_kg": None},
                   {"date": "2026-12-14", "weight_kg": 64.8}]
        result = weekly_summary(plan, checkins, weights)
        self.assertEqual(result["total_minutes"], 20)
        self.assertEqual(result["weight_series"], [
            {"date": "2026-12-07", "weight_kg": 66.2},
            {"date": "2026-12-09", "weight_kg": 65.7}])
        self.assertEqual(result["completion_rate"], 0)
        self.assertIsNone(result["target_line"])

    def test_missing_plan_is_empty_and_does_not_divide_by_zero(self):
        for plan in (None, {}):
            self.assertEqual(weekly_summary(plan, [], []), {
                "completion_rate": 0, "total_minutes": 0,
                "weight_series": [], "target_line": None})

    def test_invalid_statistics_input_has_readable_errors(self):
        plan = {"start_date": "2026-12-07", "items": []}
        for field, args, kwargs in [
            ("起始日", ({"start_date": "2026-12-7", "items": []}, [], []), {}),
            ("分钟", (plan, [{"date": "2026-12-07", "duration_min": -1}], []), {}),
            ("体重", (plan, [], [{"date": "2026-12-07", "weight_kg": float("nan")}]), {}),
            ("目标体重", (plan, [], []), {"target_weight_kg": float("inf")}),
        ]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                weekly_summary(*args, **kwargs)


if __name__ == "__main__":
    unittest.main()
