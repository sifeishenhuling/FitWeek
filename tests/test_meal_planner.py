"""核对维持能量示例、餐次目标、食材标签、配餐结果与可调整范围。"""
import unittest

from src import diet, meal_planner as planner


class MealPlannerTest(unittest.TestCase):
    def setUp(self):
        self.foods = diet.load_foods()
        self.person = dict(age=22, height_cm=170, weight_kg=68, sex="男", activity="低活动")

    def pair(self, meal, pref, targets, variant=0):
        return planner.plan_meal(self.foods, "2026-12-07", meal, pref, targets, variant)

    def test_adult_equations_and_three_meal_distribution(self):
        for sex, sedentary, daily in (("男", "低活动", 2770), ("女", "不活跃", 2199)):
            person = dict(self.person, sex=sex, activity=sedentary)
            for meal, share in (("breakfast", .3), ("lunch", .4), ("dinner", .3)):
                t = planner.meal_targets(meal, "omnivore", demographics=person)
                self.assertEqual(t["daily_kcal"], daily)
                self.assertAlmostEqual(t["meal_kcal"], daily * share, delta=1)
                self.assertAlmostEqual(t["grams"]["protein"], daily * share * .15 / 4, delta=.1)
                self.assertAlmostEqual(t["grams"]["carb"], daily * share * .55 / 4, delta=.1)
        original = planner.meal_targets("lunch", "omnivore", demographics=self.person)
        for field, changed in (("height_cm", 180), ("weight_kg", 80), ("activity", "活跃")):
            other = planner.meal_targets("lunch", "omnivore", demographics=dict(self.person, **{field: changed}))
            self.assertGreater(other["daily_kcal"], original["daily_kcal"])

    def test_estimate_and_manual_overrides(self):
        standard = planner.meal_targets("dinner", "omnivore", demographics=self.person)
        reduced = planner.meal_targets("dinner", "low_carb", demographics=self.person, protein="22")
        self.assertLess(reduced["grams"]["carb"], standard["grams"]["carb"])
        self.assertEqual(reduced["grams"]["protein"], 22)
        only = planner.meal_targets("snack", "omnivore", protein="15")
        self.assertEqual(only, {"grams": {"protein": 15}})
        meal, ok = self.pair("snack", "omnivore", only)
        self.assertTrue(ok)
        self.assertAlmostEqual(diet.estimate_nutrition(meal["foods"], self.foods)["protein"], 15, delta=2)

    def test_target_validation(self):
        for changed in (dict(age=18), dict(height_cm=0), dict(weight_kg="nan"),
                        dict(activity=""), dict(sex=""), dict(age=21.5)):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                planner.meal_targets("lunch", "omnivore", demographics=dict(self.person, **changed))
        for value in ("", -1, float("inf"), True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                planner.meal_targets("dinner", "vegetarian", carb=value)
        with self.assertRaises(ValueError):
            planner.meal_targets("snack", "omnivore", demographics=self.person)
        with self.assertRaises(ValueError):
            self.pair("lunch", "omnivore", {"grams": {}})

    def test_classic_lunch_and_alternate_match_targets(self):
        targets = planner.meal_targets("lunch", "omnivore", carb=60, protein=30)
        first, within = self.pair("lunch", "omnivore", targets)
        self.assertTrue(within)
        self.assertEqual(first["foods"][:2], [{"food_id": "C058", "grams": 110}, {"food_id": "C041", "grams": 55}])
        self.assertEqual(diet.estimate_nutrition(first["foods"], self.foods),
                         {"calories": 447.3, "carb": 61.0, "protein": 29.3, "fat": 10.7})
        second, within = self.pair("lunch", "omnivore", targets, 1)
        self.assertTrue(within)
        self.assertNotEqual(first["foods"][0:2], second["foods"][0:2])

    def test_estimated_lunch_and_vegetarian_combinations(self):
        index = {f["id"]: f for f in self.foods}
        for pref in ("omnivore", "vegetarian", "low_carb"):
            targets = planner.meal_targets("lunch", pref, demographics=self.person)
            meal, within = self.pair("lunch", pref, targets)
            self.assertTrue(within, pref)
            total = diet.estimate_nutrition(meal["foods"], self.foods)
            self.assertAlmostEqual(total["calories"], targets["meal_kcal"], delta=targets["meal_kcal"] * .15)
            if pref == "vegetarian":
                self.assertTrue(all("vegetarian" in index[p["food_id"]]["tags"] for p in meal["foods"]))
        self.assertNotIn("vegetarian", index["C061"]["tags"])

    def test_impractical_targets_are_flagged_at_bounded_portions(self):
        targets = planner.meal_targets("lunch", "omnivore", carb=500, protein=200)
        meal, within = self.pair("lunch", "omnivore", targets)
        self.assertFalse(within)
        self.assertTrue(all(0 < item["grams"] <= 400 for item in meal["foods"]))
