"""检验食堂搭配、偏好替换、份量换算与实际饮食记录。"""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from src import diet
from src.models import DietRecord


class DietTest(unittest.TestCase):
    def setUp(self):
        self.foods = diet.load_foods()
        self.index = {item["id"]: item for item in self.foods}
        profile_path = Path(__file__).resolve().parents[1] / "docs/演示样例/样例档案.json"
        self.profile = json.loads(profile_path.read_text(encoding="utf-8"))
        self.day = self.profile["start_date"]
        self.meals = diet.recommend_meals(self.profile, self.foods, self.day)

    def test_sample_meals_are_reproducible_and_have_portions(self):
        self.assertEqual([m["meal_type"] for m in self.meals], ["breakfast", "lunch", "dinner"])
        reordered = diet.recommend_meals(self.profile, list(reversed(self.foods)), self.day)
        self.assertEqual(self.meals, reordered)
        for meal in self.meals:
            self.assertEqual(set(meal), {"meal_type", "foods", "note"})
            self.assertTrue(all(f["food_id"] in self.index and f["grams"] > 0 for f in meal["foods"]))
        self.assertEqual([f["food_id"] for f in self.meals[1]["foods"]], ["C001", "C002", "C003"])

    def test_vegetarian_meals_and_replacements_use_tagged_foods(self):
        profile = dict(self.profile, diet_preference="vegetarian")
        for day in ("2026-12-07", "2026-12-08", "2026-12-09"):
            for meal in diet.recommend_meals(profile, self.foods, day):
                for item in meal["foods"]:
                    self.assertIn("vegetarian", self.index[item["food_id"]]["tags"])
        candidates = diet.list_substitutes(profile, self.meals[1], "C002", self.foods)
        self.assertEqual({f["id"] for f in candidates}, {"C004", "C005", "C014", "C037", "C055"})

    def test_lower_carb_preferences_change_servings_and_filter_replacements(self):
        profile = dict(self.profile, diet_preference="low_carb")
        lower = diet.recommend_meals(profile, self.foods, self.day)
        for normal_meal, lower_meal in zip(self.meals, lower):
            normal_total = diet.estimate_nutrition(normal_meal["foods"], self.foods)
            lower_total = diet.estimate_nutrition(lower_meal["foods"], self.foods)
            self.assertLess(lower_total["carb"], normal_total["carb"])
            self.assertEqual(normal_meal["foods"][1:], lower_meal["foods"][1:])
        candidates = diet.list_substitutes(profile, lower[1], "C001", self.foods)
        self.assertEqual([f["id"] for f in candidates],
                         ["C010", "C012", "C020", "C036", "C046", "C047", "C048", "C062", "C063"])

    def test_substitution_is_independent_and_keeps_same_grams(self):
        lunch = self.meals[1]
        original = deepcopy(lunch)
        new = diet.substitute_food(lunch, "C002", "C004", self.foods)
        self.assertEqual(new["foods"][1], {"food_id": "C004", "grams": 100})
        self.assertNotEqual(diet.estimate_nutrition(lunch["foods"], self.foods),
                            diet.estimate_nutrition(new["foods"], self.foods))
        new["foods"][0]["grams"] = 20
        self.assertEqual(lunch, original)
        for old, new, field in (("missing", "C002", "old_id"), ("C002", "missing", "new_id")):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                diet.substitute_food(lunch, old, new, self.foods)

    def test_same_weight_options_keep_dry_and_cooked_staples_separate(self):
        lunch_options = diet.list_substitutes(self.profile, self.meals[1], "C001", self.foods)
        self.assertEqual([food["id"] for food in lunch_options if food["id"] <= "C020"],
                         ["C010", "C012", "C020"])
        self.assertTrue(all("dry" not in item["tags"] for item in lunch_options))
        dry_staple = {"foods": [{"food_id": "C006", "grams": 45}]}
        self.assertEqual(diet.list_substitutes(self.profile, dry_staple, "C006", self.foods), [])

    def test_energy_candidates_compare_rounded_portions_and_keep_dry_weight_separate(self):
        profile = dict(self.profile, diet_preference="low_carb")
        meal = {"foods": [{"food_id": "C001", "grams": 80}, {"food_id": "C001", "grams": 20}]}
        old = self.index["C001"]
        alternatives = diet.list_energy_substitutes(profile, meal, "C001", self.foods)
        self.assertTrue(alternatives)
        self.assertNotIn("C010", {food["id"] for food in alternatives})
        self.assertTrue(all("dry" not in food["tags"] for food in alternatives))
        for food in alternatives:
            weight = diet.exchange_grams(100, old, food)
            self.assertLessEqual(weight * food["carb"], 100 * old["carb"])
        dry_staple = {"foods": [{"food_id": "C006", "grams": 45}]}
        self.assertEqual(diet.list_energy_substitutes(profile, dry_staple, "C006", self.foods), [])

    def test_fruit_choices_give_distinct_edible_weights(self):
        fruit = {"foods": [{"food_id": "C017", "grams": 150}]}
        options = diet.list_energy_substitutes(self.profile, fruit, "C017", self.foods)
        ids = {f["id"] for f in options}
        self.assertEqual(len(ids), 12)
        for fid, grams in (("C021", 147), ("C018", 136), ("C023", 220), ("C008", 79), ("C025", 235)):
            with self.subTest(food=fid):
                self.assertIn(fid, ids)
                self.assertEqual(diet.exchange_grams(150, self.index["C017"], self.index[fid]), grams)
        fruit["foods"].append({"food_id": "C018", "grams": 40})
        options = diet.list_energy_substitutes(self.profile, fruit, "C017", self.foods)
        self.assertNotIn("C018", [food["id"] for food in options])

    def test_exchange_validates_energy_and_rounds_to_whole_grams(self):
        for value in (0, -1, float("inf"), float("nan")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                diet.exchange_grams(100, self.index["C017"], {"calories_per_100g": value})
        self.assertEqual(diet.exchange_grams(1, {"calories_per_100g": 3}, {"calories_per_100g": 2}), 2)

    def test_compute_per_100g_and_round_only_final_sum(self):
        verified = diet.estimate_nutrition([{"food_id": "C001", "grams": 150}], self.foods)
        self.assertEqual(verified, {"calories": 195.0, "protein": 4.0, "carb": 42.3, "fat": 0.4})
        food = dict(self.foods[0], id="test", protein=0.05)
        parts = [{"food_id": "test", "grams": 50}, {"food_id": "test", "grams": 50}]
        self.assertEqual(diet.estimate_nutrition(parts, [food])["protein"], 0.1)
        self.assertEqual(diet.estimate_nutrition([], self.foods), dict.fromkeys(verified, 0.0))

    def test_week_crosses_year_boundary_and_uses_same_daily_menus(self):
        week = diet.recommend_week(self.profile, self.foods, "2027-01-01")
        self.assertEqual(len(week), 21)
        self.assertEqual((week[0]["date"], week[-1]["date"]), ("2026-12-28", "2027-01-03"))
        for i in range(0, 21, 3):
            day = week[i]["date"]
            expected = diet.recommend_meals(self.profile, self.foods, day)
            self.assertEqual(week[i:i+3], [dict(m, date=day) for m in expected])
        with self.assertRaisesRegex(ValueError, "date"):
            diet.recommend_week(self.profile, self.foods, "9999-12-31")

    def test_week_offers_different_foods_and_honors_vegetarian_preference(self):
        def weekly_ids(preference):
            week = diet.recommend_week(dict(self.profile, diet_preference=preference), self.foods, self.day)
            return {f["food_id"] for meal in week for f in meal["foods"]}
        omnivore = weekly_ids("omnivore")
        self.assertTrue({"C012", "C013", "C014", "C015", "C017", "C019"} <= omnivore)
        vegetarian = weekly_ids("vegetarian")
        self.assertTrue(all("vegetarian" in self.index[f]["tags"] for f in vegetarian))
        self.assertNotIn("C013", vegetarian)

    def test_new_soybean_entry_uses_edible_weight_and_usda_csv_precision(self):
        amounts = diet.estimate_nutrition([{"food_id": "C014", "grams": 200}], self.foods)
        self.assertEqual(amounts, {"calories": 282.0, "protein": 24.7, "carb": 22.1, "fat": 12.8})

    def test_actual_record_can_differ_from_suggested_meals(self):
        portions = [{"food_id": "C008", "grams": 85}, {"food_id": "C007", "grams": 120}]
        record = diet.make_diet_record(self.day, "snack", portions, "课间加餐", self.foods)
        self.assertEqual(record, DietRecord(self.day, "snack", portions, "课间加餐").to_dict())
        portions.clear()
        self.assertEqual(len(record["foods"]), 2)

    def test_bad_input_gives_field_specific_errors(self):
        portions = self.meals[1]["foods"]
        for grams in (-1, 0, 1.2, True, "15", 10 ** 80):
            with self.subTest(grams=grams), self.assertRaisesRegex(ValueError, "grams"):
                diet.estimate_nutrition([{"food_id": "C001", "grams": grams}], self.foods)
        for field, args in [
            ("date", ("2026-02-30", "lunch", portions, "")),
            ("meal_type", (self.day, "all", portions, "")),
            ("foods", (self.day, "dinner", [], "")),
            ("note", (self.day, "dinner", portions, None)),
            ("food_id", (self.day, "snack", [{"food_id": "missing", "grams": 60}], "")),
            ("grams", (self.day, "lunch", [{"food_id": "C001", "grams": 10 ** 80}], "")),
        ]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                diet.make_diet_record(*args, self.foods)
        with self.assertRaisesRegex(ValueError, "diet_preference"):
            diet.recommend_meals({"diet_preference": "other"}, self.foods, self.day)
        with self.assertRaisesRegex(ValueError, "主食"):
            diet.recommend_meals(self.profile, [], self.day)

    def test_load_custom_and_reject_invalid_database(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "foods.json")
            path.write_text(json.dumps(self.foods[:1]), encoding="utf-8")
            self.assertEqual(diet.load_foods(path), self.foods[:1])
            path.write_text("[]?", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "path"):
                diet.load_foods(path)
        with self.assertRaisesRegex(ValueError, "id"):
            diet.estimate_nutrition([], [self.foods[0], self.foods[0]])
        with self.assertRaisesRegex(ValueError, "protein"):
            diet.estimate_nutrition([], [dict(self.foods[0], protein=float("nan"))])

    def test_legacy_ids_keep_their_original_nutrition(self):
        both = diet.load_record_foods()
        for food_id, kcal in (("F001", 116.0), ("C001", 130.0)):
            portions = [{"food_id": food_id, "grams": 100}]
            self.assertEqual(diet.estimate_nutrition(portions, both)["calories"], kcal)
        self.assertNotIn("F001", self.index)
