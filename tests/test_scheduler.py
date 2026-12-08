"""验证动作筛选、七天计划与剩余训练重排的边界和统一演示场景。"""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from src import scheduler
from src.models import PlanItem, WeekPlan


ROOT = Path(__file__).resolve().parents[1]
MONDAY = "2026-12-07"
WEDNESDAY = "2026-12-09"


class SchedulerTest(unittest.TestCase):
    def setUp(self):
        sample_path = ROOT / "docs" / "演示样例" / "样例档案.json"
        self.profile = json.loads(sample_path.read_text(encoding="utf-8"))
        self.exercises = scheduler.load_exercises(str(ROOT / "src" / "data" / "exercises.json"))
        self.by_id = {exercise["id"]: exercise for exercise in self.exercises}

    def test_filter_combines_equipment_experience_and_duration(self):
        profile = dict(self.profile, equipment=["bodyweight", "dumbbell"])
        beginner = scheduler.filter_exercises(self.exercises, profile, 12)
        self.assertTrue(beginner)
        self.assertTrue(all(exercise["equipment"] == "bodyweight" for exercise in beginner))
        intermediate = dict(profile, experience="intermediate")
        fitting = scheduler.filter_exercises(self.exercises, intermediate, 12)
        self.assertIn("E004", {exercise["id"] for exercise in fitting})
        shorter = scheduler.filter_exercises(self.exercises, intermediate, 11)
        self.assertNotIn("E004", {exercise["id"] for exercise in shorter})
        self.assertTrue(all(exercise["duration_min"] <= 11 for exercise in shorter))

    def test_filter_none_means_bodyweight_exercises_are_available(self):
        profile = dict(self.profile, equipment=["none"], experience="advanced")
        matching = scheduler.filter_exercises(self.exercises, profile, 20)
        self.assertTrue(matching)
        self.assertTrue(all(exercise["equipment"] == "bodyweight" for exercise in matching))

    def test_filter_respects_explicit_equipment_without_bodyweight(self):
        profile = dict(self.profile, equipment=["dumbbell"], experience="intermediate")
        matching = scheduler.filter_exercises(self.exercises, profile, 20)
        self.assertEqual({exercise["equipment"] for exercise in matching}, {"dumbbell"})

    def test_reschedule_accepts_unassigned_items_saved_by_the_demo_scheduler(self):
        original = PlanItem("offline-item", WEDNESDAY, "", "训练待安排", 0)
        plan = WeekPlan(MONDAY, [original]).to_dict()
        constraint = {"date": WEDNESDAY, "available_minutes": 8, "equipment": ["none"]}
        revised, reasons = scheduler.reschedule_remaining(plan, self.profile, constraint, [self.by_id["E008"]])
        self.assertEqual(reasons, [])
        updated = revised["items"][0]
        self.assertEqual((updated["id"], updated["exercise_id"], updated["status"]),
                         ("offline-item", "E008", "rescheduled"))

    def test_filter_uses_training_goal_to_rank_eligible_exercises(self):
        exercises = [self.by_id["E002"], self.by_id["E008"]]
        fat_loss = dict(self.profile, goal="fat_loss")
        muscle_gain = dict(self.profile, goal="muscle_gain")
        self.assertEqual(scheduler.filter_exercises(exercises, fat_loss, 10)[0]["id"], "E008")
        self.assertEqual(scheduler.filter_exercises(exercises, muscle_gain, 10)[0]["id"], "E002")

    def test_week_uses_calendar_weekdays_and_leaves_unschedulable_days_empty(self):
        profile = dict(self.profile, free_slots=[
            {"day": 0, "start": "18:00", "end": "18:10"},
            {"day": 1, "start": "18:00", "end": "18:10"},
            {"day": 2, "start": "18:00", "end": "18:01"},
        ])
        plan = scheduler.generate_plan(profile, self.exercises, WEDNESDAY)
        self.assertEqual(plan["start_date"], WEDNESDAY)
        self.assertEqual({item["date"] for item in plan["items"]}, {"2026-12-14", "2026-12-15"})
        self.assertTrue(all(item["status"] == "planned" for item in plan["items"]))
        for day in ("2026-12-14", "2026-12-15"):
            total = sum(item["duration_min"] for item in plan["items"] if item["date"] == day)
            self.assertLessEqual(total, 10)
        self.assertEqual(len({item["id"] for item in plan["items"]}), len(plan["items"]))
        self.assertEqual(json.loads(json.dumps(plan)), plan)

    def test_week_does_not_combine_separated_windows_for_one_exercise(self):
        profile = dict(self.profile, free_slots=[
            {"day": 0, "start": "10:00", "end": "10:06"},
            {"day": 0, "start": "11:00", "end": "11:06"},
        ])
        plan = scheduler.generate_plan(profile, [self.by_id["E001"]], MONDAY)
        self.assertEqual(plan["items"], [])

    def test_week_without_slots_or_matching_equipment_has_no_items(self):
        for profile, exercises in (
            (dict(self.profile, free_slots=[]), self.exercises),
            (dict(self.profile, equipment=["none"]), [self.by_id["E007"]]),
        ):
            with self.subTest(profile=profile):
                self.assertEqual(scheduler.generate_plan(profile, exercises, MONDAY)["items"], [])

    def test_demo_keeps_monday_check_in_when_wednesday_moves_to_the_dorm(self):
        plan = scheduler.generate_plan(self.profile, self.exercises, MONDAY)
        monday = next(item for item in plan["items"] if item["date"] == MONDAY)
        monday.update(status="done", note="周一已打卡")
        before = deepcopy(plan)
        profile_before = deepcopy(self.profile)
        constraint = {"date": WEDNESDAY, "available_minutes": 20,
                      "equipment": ["bodyweight"], "location": "dorm"}
        revised, explanations = scheduler.reschedule_remaining(plan, self.profile, constraint, self.exercises)

        self.assertEqual(plan, before)
        self.assertEqual(self.profile, profile_before)
        self.assertEqual(revised["start_date"], MONDAY)
        self.assertEqual({item["id"] for item in before["items"]}, {item["id"] for item in revised["items"]})
        self.assertEqual([item for item in revised["items"] if item["date"] != WEDNESDAY],
                         [item for item in before["items"] if item["date"] != WEDNESDAY])
        wednesday = [item for item in revised["items"] if item["date"] == WEDNESDAY]
        active = [item for item in wednesday if item["status"] in {"planned", "rescheduled"}]
        self.assertTrue(active)
        self.assertLessEqual(sum(item["duration_min"] for item in active), 20)
        self.assertTrue(all(self.by_id[item["exercise_id"]]["equipment"] == "bodyweight" for item in active))
        for item in wednesday:
            if item["status"] == "pending":
                self.assertTrue(item["note"])
                self.assertTrue(any(item["note"] in reason or reason in item["note"] for reason in explanations))

    def test_replan_keeps_done_pending_and_rescheduled_items(self):
        fixed = [
            PlanItem(f"WN-{status}", WEDNESDAY, "E001", "徒手深蹲", 10, status, f"原备注 {status}")
            for status in ("done", "pending", "rescheduled")
        ]
        planned = PlanItem("WN-planned", WEDNESDAY, "E001", "徒手深蹲", 10)
        plan = WeekPlan(MONDAY, fixed + [planned]).to_dict()
        constraint = {"date": WEDNESDAY, "available_minutes": 0, "equipment": ["none"]}
        revised, reasons = scheduler.reschedule_remaining(plan, self.profile, constraint, self.exercises)
        items = {item["id"]: item for item in revised["items"]}
        for original in fixed:
            self.assertEqual(items[original.id], original.to_dict())
        updated = items[planned.id]
        self.assertEqual(updated["status"], "pending")
        self.assertEqual(updated["date"], WEDNESDAY)
        self.assertTrue(updated["note"])
        self.assertTrue(reasons)

    def test_replan_replaces_an_exercise_that_no_longer_fits(self):
        original = PlanItem("WN-1", WEDNESDAY, "E007", "跑步机慢跑", 20)
        plan = WeekPlan(MONDAY, [original]).to_dict()
        constraint = {"date": WEDNESDAY, "available_minutes": 8, "equipment": ["none"]}
        exercises = [self.by_id["E007"], self.by_id["E008"]]
        revised, reasons = scheduler.reschedule_remaining(plan, self.profile, constraint, exercises)
        self.assertEqual(reasons, [])
        self.assertEqual(len(revised["items"]), 1)
        updated = revised["items"][0]
        self.assertEqual((updated["id"], updated["date"]), (original.id, WEDNESDAY))
        self.assertEqual((updated["exercise_id"], updated["duration_min"], updated["status"]), ("E008", 6, "rescheduled"))

    def test_replan_marks_training_pending_when_equipment_is_unavailable(self):
        original = PlanItem("WN-1", WEDNESDAY, "E007", "跑步机慢跑", 20)
        plan = WeekPlan(MONDAY, [original]).to_dict()
        constraint = {"date": WEDNESDAY, "available_minutes": 20,
                      "equipment": ["none"], "location": "dorm"}
        revised, reasons = scheduler.reschedule_remaining(plan, self.profile, constraint, [self.by_id["E007"]])
        self.assertEqual(len(revised["items"]), 1)
        updated = revised["items"][0]
        self.assertEqual((updated["id"], updated["date"], updated["status"]), (original.id, WEDNESDAY, "pending"))
        self.assertTrue(updated["note"])
        self.assertTrue(reasons)

    def test_replan_explains_when_there_are_too_few_compatible_exercises(self):
        plan = WeekPlan(MONDAY, [
            PlanItem("WN-1", WEDNESDAY, "E004", "哑铃划船", 12),
            PlanItem("WN-2", WEDNESDAY, "E005", "哑铃推举", 10),
        ]).to_dict()
        constraint = {"date": WEDNESDAY, "available_minutes": 25, "equipment": ["none"]}
        revised, reasons = scheduler.reschedule_remaining(plan, self.profile, constraint, [self.by_id["E008"]])
        self.assertCountEqual([item["status"] for item in revised["items"]], ["rescheduled", "pending"])
        pending = next(item for item in revised["items"] if item["status"] == "pending")
        self.assertRegex(pending["note"], "数量|不同|重复")
        self.assertNotIn("时段不足", pending["note"])
        self.assertEqual(len(reasons), 1)
        self.assertRegex(reasons[0], "数量|不同|重复")

    def test_same_day_check_in_reserves_time_and_exercise(self):
        done = PlanItem("WN-done", WEDNESDAY, "E008", "开合跳", 6, "done")
        planned = PlanItem("WN-planned", WEDNESDAY, "E007", "跑步机慢跑", 20)
        plan = WeekPlan(MONDAY, [done, planned]).to_dict()
        exercises = [self.by_id[exercise_id] for exercise_id in ("E008", "E007", "E002")]

        for minutes, expected_status, expected_exercise in (
            (12, "pending", "E007"),
            (14, "rescheduled", "E002"),
        ):
            with self.subTest(minutes=minutes):
                constraint = {"date": WEDNESDAY, "available_minutes": minutes, "equipment": ["none"]}
                revised, _ = scheduler.reschedule_remaining(plan, self.profile, constraint, exercises)
                self.assertEqual(revised["items"][0], done.to_dict())
                updated = revised["items"][1]
                self.assertEqual((updated["status"], updated["exercise_id"]),
                                 (expected_status, expected_exercise))

    def test_repeating_the_same_replan_keeps_the_plan_and_version(self):
        original = PlanItem("WN-1", WEDNESDAY, "E007", "跑步机慢跑", 20)
        plan = WeekPlan(MONDAY, [original]).to_dict()
        constraint = {"date": WEDNESDAY, "available_minutes": 8, "equipment": ["none"]}
        exercises = [self.by_id["E007"], self.by_id["E008"]]
        revised, _ = scheduler.reschedule_remaining(plan, self.profile, constraint, exercises)
        self.assertEqual(revised["version"], plan["version"] + 1)
        retried, reasons = scheduler.reschedule_remaining(revised, self.profile, constraint, exercises)
        self.assertEqual(retried, revised)
        self.assertEqual(reasons, [])


if __name__ == "__main__":
    unittest.main()
