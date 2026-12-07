"""饮食搭配推荐、食材替换与营养估算。负责人：饮食与存储组。"""
import json


def load_foods(path: str) -> list:
    """从 JSON 文件读取食物库，返回食物 dict 列表。"""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def recommend_meals(profile: dict, foods: list, date: str) -> list:
    """按饮食偏好给出当日建议搭配。

    返回：[{meal_type, foods:[{food_id, grams}], note}, ...]
    TODO(饮食与存储组)：实现；偏好 omnivore/vegetarian/low_carb 分别处理。
    """
    raise NotImplementedError("请饮食与存储组实现 recommend_meals，详见接口规范.md 3.3")


def substitute_food(meal: dict, old_id: str, new_id: str, foods: list) -> dict:
    """替换搭配中的食材，返回新 meal dict，不修改入参。

    TODO(饮食与存储组)：实现；找不到 old_id 时抛 ValueError。
    """
    raise NotImplementedError("请饮食与存储组实现 substitute_food，详见接口规范.md 3.3")


def estimate_nutrition(foods: list, foods_db: list) -> dict:
    """按份量估算营养，返回 {calories, protein, carb, fat}，保留一位小数。

    TODO(饮食与存储组)：实现；份量克数按每 100g 营养值换算。
    """
    raise NotImplementedError("请饮食与存储组实现 estimate_nutrition，详见接口规范.md 3.3")
