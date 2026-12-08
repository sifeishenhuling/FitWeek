"""按单餐碳水和蛋白质目标从离线食堂菜单中选食材与份量。"""

from math import isfinite

from . import diet


# Health Canada DRI 成人维持能量公式，常数、年龄（岁）、身高（厘米）、体重（千克）。
_EER = {
    "男": {"不活跃": (753.07, -10.83, 6.50, 14.10), "低活动": (581.47, -10.83, 8.30, 14.94),
          "活跃": (1004.82, -10.83, 6.52, 15.91), "高活动": (-517.88, -10.83, 15.61, 19.11)},
    "女": {"不活跃": (584.90, -7.01, 5.72, 11.71), "低活动": (575.77, -7.01, 6.60, 12.14),
          "活跃": (710.25, -7.01, 6.54, 12.34), "高活动": (511.83, -7.01, 9.07, 12.56)},
}
_SHARE = {"breakfast": 0.30, "lunch": 0.40, "dinner": 0.30}
_LABELS = {"carb": "碳水", "protein": "蛋白质"}


def _number(value, label, *, allow_zero=False):
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(f"请填写有效的{label}。") from None
    if isinstance(value, bool) or not isfinite(number) or number < 0 or (number == 0 and not allow_zero):
        raise ValueError(f"{label}须为{'非负' if allow_zero else '大于零的'}有限数值。")
    return number


def meal_targets(meal_type, preference, *, demographics=None, carb=None, protein=None):
    """返回本餐目标和可选的维持能量估算。自定模式可仅填一项；错误输入抛 ValueError。"""
    if meal_type not in (*_SHARE, "snack"):
        raise ValueError("餐次无效。")
    diet._preference({"diet_preference": preference})
    grams = {}
    for key, value in (("carb", carb), ("protein", protein)):
        if value is not None and value != "":
            grams[key] = _number(value, _LABELS[key] + "克数", allow_zero=True)
    targets = {"grams": grams}
    if demographics is None:
        if not grams:
            raise ValueError("自定目标至少填写一项本餐克数。")
        return targets
    if meal_type == "snack":
        raise ValueError("加餐没有固定分配比例，请选择自定本餐目标。")
    if not isinstance(demographics, dict):
        raise ValueError("个人估算资料必须包含年龄、身高、体重、性别和活动水平。")
    age = _number(demographics.get("age"), "年龄")
    height = _number(demographics.get("height_cm"), "身高（厘米）")
    weight = _number(demographics.get("weight_kg"), "体重（千克）")
    if not age.is_integer() or age < 19:
        raise ValueError("此维持能量公式适用于年满 19 岁的成人，年龄请填整数。")
    sex, activity = demographics.get("sex"), demographics.get("activity")
    if sex not in _EER or activity not in _EER[sex]:
        raise ValueError("请选择公式所用性别和日常活动水平。")
    base, a, h, w = _EER[sex][activity]
    daily = base + a * age + h * height + w * weight
    if not isfinite(daily) or daily < 1 or daily > 10000:
        raise ValueError("估算超出本配餐器的范围，请核对年龄、身高和体重单位。")
    energy = daily * _SHARE[meal_type]
    grams.setdefault("carb", round(energy * (0.50 if preference == "low_carb" else 0.55) / 4, 1))
    grams.setdefault("protein", round(energy * 0.15 / 4, 1))
    targets.update(daily_kcal=round(daily), meal_kcal=round(energy))
    return targets


# 每行的前两项可调克数，其余为食堂示例配菜，油量单列。主食、蛋白质来源均有素食选项。
_BREAKFAST = (
    ("C058", "C005", (("C032", 200), ("C017", 100))),
    ("C049", "C005", (("C007", 150), ("C050", 100))),
    ("C059", "C004", (("C031", 150), ("C051", 100))),
    ("C006", "C005", (("C019", 200), ("C008", 80))),
    ("C061", "C005", (("C019", 200), ("C051", 100))),
    ("C048", "C014", (("C032", 160), ("C021", 100))),
)
_MAIN = (
    ("C058", "C041", (("C003", 150),)),
    ("C001", "C045", (("C053", 170),)),
    ("C047", "C044", (("C009", 150),)),
    ("C012", "C004", (("C052", 170),)),
    ("C059", "C043", (("C056", 150),)),
    ("C046", "C042", (("C053", 150),)),
    ("C048", "C014", (("C015", 150),)),
    ("C058", "C005", (("C009", 150),)),
    ("C012", "C002", (("C057", 150),)),
    ("C060", "C037", (("C003", 150),)),
)
_SNACK = (
    ("C021", "C031", ()), ("C008", "C007", ()), ("C058", "C032", ()),
    ("C023", "C019", ()), ("C049", "C005", ()),
)


def _weights(food, *, reduced):
    """食堂演示的份量搜索网格和常用份量，单位为克。"""
    category = food["category"]
    if food["id"] == "C005":
        return range(50, 151, 50), 50
    if category == "乳制品":
        return range(80, 351, 10), 180
    if category == "水果":
        return range(50, 301, 10), 120
    if category == "蛋白":
        return range(40, 251, 5), 100
    if "dry" in food["tags"]:
        return range(20, 101, 5), 35 if reduced else 45
    if food["carb"] >= 35:
        return range(30, 251, 5), 75 if reduced else 100
    return range(50, 401, 10), 100 if reduced else 150


def _fit(staple, main, sides, targets, preference, oil):
    base = [sum(f[field] * g / 100 for f, g in sides)
            for field in ("carb", "protein", "calories_per_100g")]
    amounts, typical = _weights(staple, reduced=preference == "low_carb")
    proteins, typical_main = _weights(main, reduced=False)
    carb, protein = targets["grams"].get("carb"), targets["grams"].get("protein")
    energy = targets.get("meal_kcal")
    best_rank = (True, float("inf"))
    for first in amounts:
        c0 = base[0] + staple["carb"] * first / 100
        p0 = base[1] + staple["protein"] * first / 100
        e0 = base[2] + staple["calories_per_100g"] * first / 100
        for second in proteins:
            c = c0 + main["carb"] * second / 100
            p = p0 + main["protein"] * second / 100
            e = e0 + main["calories_per_100g"] * second / 100
            c_err = 0 if carb is None else abs(c - carb) / max(3, 0.08 * carb)
            p_err = 0 if protein is None else abs(p - protein) / max(2, 0.10 * protein)
            oil_g = 0
            if oil:
                oil_g = 5 if energy is None else min((0, 5, 10), key=lambda g: abs(e + g * oil["calories_per_100g"] / 100 - energy))
                e += oil_g * oil["calories_per_100g"] / 100
            kcal_err = 0 if energy is None else abs(e - energy) / (0.15 * energy)
            portion_cost = abs(first - typical) / typical + abs(second - typical_main) / typical_main
            score = c_err + p_err + 0.40 * kcal_err + 0.04 * portion_cost
            within = max(c_err, p_err, kcal_err) <= 1
            rank = (not within, score)
            if rank < best_rank:
                best_rank = rank
                best = first, second, oil_g
    first, second, oil_g = best
    parts = [(staple, first), (main, second), *sides]
    if oil_g:
        parts.append((oil, oil_g))
    return not best_rank[0], best_rank[1], [{"food_id": f["id"], "grams": g} for f, g in parts]


def plan_meal(foods, date, meal_type, preference, targets, variant=0):
    """按餐次和饮食偏好匹配目标，返回可编辑餐单。variant 切换相近候选；缺少可用组合抛 ValueError。"""
    weekday = diet._day(date).weekday()
    index = diet._food_index(foods)
    diet._preference({"diet_preference": preference})
    if meal_type not in (*_SHARE, "snack"):
        raise ValueError("餐次无效。")
    if not isinstance(targets, dict) or not isinstance(targets.get("grams"), dict):
        raise ValueError("本餐目标缺少碳水或蛋白质克数。")
    grams = targets["grams"]
    if not grams or grams.keys() - _LABELS.keys():
        raise ValueError("本餐目标仅支持碳水和蛋白质克数，至少填写一项。")
    targets = dict(targets, grams={k: _number(v, _LABELS[k], allow_zero=True) for k, v in grams.items()})
    if "meal_kcal" in targets:
        targets["meal_kcal"] = _number(targets["meal_kcal"], "本餐能量")
    if type(variant) is not int or variant < 0:
        raise ValueError("备选搭配序号须为非负整数。")
    recipes = _BREAKFAST if meal_type == "breakfast" else _SNACK if meal_type == "snack" else _MAIN
    offset = (weekday + (3 if meal_type == "dinner" else 0)) % len(recipes)
    options = []
    for first, second, sides in recipes[offset:] + recipes[:offset]:
        ids = [first, second, *(key for key, _ in sides)]
        if any(key not in index or not diet._matches_preference(index[key], preference) for key in ids):
            continue
        oil = index.get("C011") if meal_type in ("lunch", "dinner") else None
        side_foods = [(index[k], g) for k, g in sides]
        portions = _fit(index[first], index[second], side_foods, targets, preference, oil)
        if meal_type in ("lunch", "dinner") and "meal_kcal" in targets and not portions[0]:
            # 对较高能量目标，也尝试加一份鲜果和少量坚果，保留同一主菜中更接近目标的组合。
            if "C017" in index and "C066" in index:
                with_sides = side_foods + [(index["C017"], 140), (index["C066"], 15)]
                enriched = _fit(index[first], index[second], with_sides, targets, preference, oil)
                portions = min((portions, enriched), key=lambda result: (not result[0], result[1]))
        options.append(portions)
    if not options:
        raise ValueError("食物库中没有符合本餐次和偏好的组合。")
    close = [result for result in options if result[0]]
    pool = close or sorted(options, key=lambda result: result[1])
    within, _, portions = pool[variant % len(pool)]
    note = "本餐目标：" + "、".join(f"{_LABELS[k]} {v:g} 克" for k, v in targets["grams"].items())
    return {"meal_type": meal_type, "foods": portions, "note": note}, within
