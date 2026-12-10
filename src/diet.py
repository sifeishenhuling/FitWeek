"""食堂搭配、同类替换、实际饮食记录和按可食部克数计算的营养估算。"""
import json
from copy import deepcopy
from datetime import date as calendar_date
from datetime import timedelta
from decimal import Decimal, DecimalException, ROUND_HALF_UP
from pathlib import Path

from .models import DietRecord


FOODS_PATH = str(Path(__file__).with_name("data") / "canteen_foods.json")
_NUTRIENTS = {"calories": "calories_per_100g", "protein": "protein",
              "carb": "carb", "fat": "fat"}
_MEAL_TYPES = ("breakfast", "lunch", "dinner", "snack")


def _food_index(foods):
    if not isinstance(foods, list):
        raise ValueError("食物库 foods 必须是列表")
    index = {}
    for food in foods:
        if not isinstance(food, dict):
            raise ValueError("食物库中的每项食物必须是字典")
        for key in ("id", "name", "category"):
            if not isinstance(food.get(key), str) or not food[key].strip():
                raise ValueError(f"食物字段 {key} 必须是非空文本")
        food_id = food["id"]
        if food_id in index:
            raise ValueError(f"食物 id 重复：{food_id}")
        tags = food.get("tags")
        if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
            raise ValueError(f"食物 {food_id} 的 tags 必须是文本列表")
        for key in _NUTRIENTS.values():
            value = food.get(key)
            if type(value) not in (int, float) or not 0 <= value < float("inf"):
                raise ValueError(f"食物 {food_id} 的 {key} 必须是有限的非负数")
        index[food_id] = food
    return index


def load_foods(path: str = FOODS_PATH) -> list[dict]:
    """从 path 读取并校验 UTF-8 食物库，默认使用核对过来源的食堂库。失败抛 ValueError。"""
    try:
        with open(path, encoding="utf-8") as stream:
            foods = json.load(stream)
    except (OSError, TypeError, ValueError) as exc:
        raise ValueError(f"食物库 path 读取失败：{path}") from exc
    _food_index(foods)
    return foods


def load_record_foods() -> list[dict]:
    """合并食堂食物与早期样例库，供按原 ID 读取历史记录；库损坏或 ID 冲突时抛 ValueError。"""
    sample_path = Path(FOODS_PATH).with_name("foods.json")
    combined = load_foods() + load_foods(sample_path)
    _food_index(combined)
    return combined


def _day(value):
    try:
        day = calendar_date.fromisoformat(value)
        if day.isoformat() == value:
            return day
    except (TypeError, ValueError):
        pass
    raise ValueError("日期 date 必须是有效的 YYYY-MM-DD")


def _preference(profile):
    if not isinstance(profile, dict):
        raise ValueError("档案 profile 必须是字典")
    value = profile.get("diet_preference", "omnivore")
    if value not in ("omnivore", "vegetarian", "low_carb"):
        raise ValueError("饮食偏好 diet_preference 必须是 omnivore、vegetarian 或 low_carb")
    return value


def _matches_preference(food, preference):
    return preference != "vegetarian" or "vegetarian" in food["tags"]


def _portions(foods, index):
    if not isinstance(foods, list):
        raise ValueError("餐中食材 foods 必须是列表")
    result = []
    for entry in foods:
        if not isinstance(entry, dict):
            raise ValueError("餐中食材 foods 的每一项必须是字典")
        food_id = entry.get("food_id")
        if not isinstance(food_id, str) or food_id not in index:
            raise ValueError(f"食材 food_id 在食物库中不存在：{food_id}")
        grams = entry.get("grams")
        if type(grams) is not int or grams <= 0:
            raise ValueError(f"食材 {food_id} 的份量 grams 必须是正整数克")
        result.append({"food_id": food_id, "grams": grams})
    return result


def recommend_meals(profile: dict, foods: list[dict], date: str) -> list[dict]:
    """按档案偏好和日期选早午晚餐的示例份量。字段无效或食物库缺少搭配食材时抛 ValueError。"""
    preference = _preference(profile)
    weekday = _day(date).weekday()
    categories = {}
    for food in sorted(_food_index(foods).values(), key=lambda item: item["id"]):
        if _matches_preference(food, preference):
            categories.setdefault(food["category"], []).append(food)

    def pick(category, offset, meal_type):
        choices = categories.get(category, [])
        if not choices:
            raise ValueError(f"食物库缺少符合饮食偏好的{category}食材")
        if category == "主食":
            if meal_type == "breakfast":
                preferred = [f for f in choices if "breakfast" in f["tags"]]
            else:
                preferred = [f for f in choices if "dry" not in f["tags"]]
            choices = preferred or choices
        return choices[(weekday + offset) % len(choices)]

    meals = []
    for offset, meal_type in ((0, "breakfast"), (0, "lunch"), (1, "dinner")):
        staple = pick("主食", offset, meal_type)
        staple_grams = 45 if "dry" in staple["tags"] else 150
        if preference == "low_carb":
            # 保持其余食材一致，缩小同一主食的份量，便于比较碳水合计。
            staple_grams = staple_grams * 2 // 3
        items = [{"food_id": staple["id"], "grams": staple_grams}]
        if meal_type == "breakfast":
            sides = [("乳制品", 180), ("水果", 100)]
        else:
            sides = [("蛋白", 100), ("蔬菜", 150)]
        for category, grams in sides:
            food = pick(category, offset, meal_type)
            items.append({"food_id": food["id"], "grams": grams})
        note = "食堂单餐搭配示例，记录时按实际食材和可食份量调整。"
        if preference == "low_carb":
            note += "此搭配比普通版少三分之一主食。"
        meals.append({"meal_type": meal_type, "foods": items, "note": note})
    return meals


def recommend_week(profile: dict, foods: list[dict], date: str, *, start_date: str | None = None) -> list[dict]:
    """返回七天的 21 份搭配草稿，可按训练周起始日对齐。"""
    selected = _day(date)
    start = _day(start_date) if start_date is not None else selected - timedelta(days=selected.weekday())
    if (calendar_date.max - start).days < 6:
        raise ValueError("日期 date 所在的周超出可表示的范围")
    meals = []
    for offset in range(7):
        day = (start + timedelta(days=offset)).isoformat()
        meals.extend(dict(meal, date=day) for meal in recommend_meals(profile, foods, day))
    return meals


def _meal_ids(meal, old_id, index):
    if not isinstance(meal, dict):
        raise ValueError("搭配 meal 必须是字典")
    ids = {item["food_id"] for item in _portions(meal.get("foods"), index)}
    if not isinstance(old_id, str) or old_id not in ids:
        raise ValueError(f"搭配中没有要替换的 old_id：{old_id}")
    return ids


def _substitute_options(profile, meal, old_id, foods):
    index = _food_index(foods)
    existing = _meal_ids(meal, old_id, index)
    preference = _preference(profile)
    old = index[old_id]
    options = [food for food in sorted(foods, key=lambda item: item["id"])
               if food["category"] == old["category"] and food["id"] not in existing
               and (old["category"] != "主食" or ("dry" in food["tags"]) == ("dry" in old["tags"]))
               and _matches_preference(food, preference)]
    return old, options, preference


def list_substitutes(profile: dict, meal: dict, old_id: str, foods: list[dict]) -> list[dict]:
    """列出同类且符合偏好的未选食物。主食区分干重，少碳水选项等重替换后碳水不增加。字段无效抛 ValueError。"""
    old, options, preference = _substitute_options(profile, meal, old_id, foods)
    return [deepcopy(food) for food in options
            if preference != "low_carb" or food["carb"] <= old["carb"]]


def exchange_grams(grams: int, old_food: dict, new_food: dict) -> int:
    """根据每百克能量换算近似等能量的可食整数克数，最少 1 克。"""
    if type(grams) is not int or grams <= 0:
        raise ValueError("原食物份量 grams 必须是正整数")
    densities = []
    for food in (old_food, new_food):
        value = food.get("calories_per_100g") if isinstance(food, dict) else None
        if type(value) not in (int, float) or not 0 < value < float("inf"):
            raise ValueError("等能量换算要求两种食物的每百克能量为正数")
        densities.append(Decimal(str(value)))
    try:
        equivalent = Decimal(grams) * densities[0] / densities[1]
        return max(1, int(equivalent.to_integral_value(rounding=ROUND_HALF_UP)))
    except (DecimalException, OverflowError) as exc:
        raise ValueError("份量 grams 超出可换算范围") from exc


def list_energy_substitutes(profile: dict, meal: dict, old_id: str, foods: list[dict]) -> list[dict]:
    """列出可等能量换算的同类食物。减少主食时按换算后的份量比较碳水总克数。"""
    old, options, preference = _substitute_options(profile, meal, old_id, foods)
    if not old["calories_per_100g"]:
        return []
    grams = sum(item["grams"] for item in meal["foods"] if item["food_id"] == old_id)
    original_carb = grams * Decimal(str(old["carb"]))
    choices = []
    for food in options:
        if not food["calories_per_100g"]:
            continue
        if preference == "low_carb":
            portion = exchange_grams(grams, old, food)
            if portion * Decimal(str(food["carb"])) > original_carb:
                continue
        choices.append(deepcopy(food))
    return choices


def substitute_food(meal: dict, old_id: str, new_id: str, foods: list[dict]) -> dict:
    """以相同克数替换 meal 中的 old_id，返回独立副本。食材或份量无效时抛 ValueError。"""
    index = _food_index(foods)
    _meal_ids(meal, old_id, index)
    if not isinstance(new_id, str) or new_id not in index:
        raise ValueError(f"食物库中没有替换食材 new_id：{new_id}")
    updated = deepcopy(meal)
    for item in updated["foods"]:
        if item["food_id"] == old_id:
            item["food_id"] = new_id
    return updated


def estimate_nutrition(foods: list[dict], foods_db: list[dict]) -> dict:
    """按每 100 克数据累加各份食材，返回 kcal 和三种营养素克数，最终四舍五入至一位。字段无效抛 ValueError。"""
    index = _food_index(foods_db)
    totals = dict.fromkeys(_NUTRIENTS, Decimal(0))
    try:
        for item in _portions(foods, index):
            food = index[item["food_id"]]
            factor = Decimal(item["grams"]) / 100
            for key, column in _NUTRIENTS.items():
                totals[key] += Decimal(str(food[column])) * factor
        return {key: float(value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
                for key, value in totals.items()}
    except DecimalException as exc:
        raise ValueError("份量 grams 或营养合计超出可计算范围") from exc


def make_diet_record(date: str, meal_type: str, foods: list[dict], note: str,
                     foods_db: list[dict]) -> dict:
    """用日期、餐次、实际食材份量和备注构造独立的 DietRecord 字典。字段无效抛 ValueError。"""
    _day(date)
    if meal_type not in _MEAL_TYPES:
        raise ValueError("餐次 meal_type 必须是 breakfast、lunch、dinner 或 snack")
    # 入库前使用与界面相同的换算校验，保证记录在重开后也能显示。
    estimate_nutrition(foods, foods_db)
    if not foods:
        raise ValueError("饮食记录 foods 至少需要一项实际食材")
    if not isinstance(note, str):
        raise ValueError("备注 note 必须是文本")
    items = [{"food_id": item["food_id"], "grams": item["grams"]} for item in foods]
    return DietRecord(date=date, meal_type=meal_type, foods=items, note=note).to_dict()
