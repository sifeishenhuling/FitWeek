"""个人档案校验和空闲时段规范化。"""

from datetime import date, timedelta
from math import isfinite
import re


_TIME_PATTERN = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
_DAY_PATTERN = re.compile(r"[0-6]")
_WEEKDAYS = "一二三四五六日"
_GOALS = ("fat_loss", "muscle_gain", "maintain")
_EXPERIENCES = ("beginner", "intermediate", "advanced")
_DIET_PREFERENCES = ("omnivore", "vegetarian", "low_carb")
_EQUIPMENT = ("bodyweight", "dumbbell", "gym", "none")


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _positive_number(value, field: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{field}必须是正数") from None
    if isinstance(value, bool) or not isfinite(number) or number <= 0:
        raise ValueError(f"{field}必须是正数")
    return number


def _choice(value, options: tuple[str, ...], field: str) -> str:
    value = _text(value)
    if value not in options:
        raise ValueError(f"请选择有效的{field}")
    return value


def _equipment(value) -> list[str]:
    if not isinstance(value, list):
        raise ValueError("可用器械必须是选项列表")
    return list(dict.fromkeys(_choice(item, _EQUIPMENT, "器械") for item in value))


def validate_profile(data: dict) -> dict:
    """校验表单字典，返回可构造 Profile 的字典。无效字段抛出中文 ValueError。"""
    if not isinstance(data, dict):
        raise ValueError("个人档案必须是字典")
    name = _text(data.get("name"))
    if not name:
        raise ValueError("请填写姓名")
    start_date = _text(data.get("start_date"))
    try:
        parsed_date = date.fromisoformat(start_date)
    except ValueError:
        raise ValueError("计划起始日期必须是有效的 YYYY-MM-DD 日期") from None
    if parsed_date.isoformat() != start_date:
        raise ValueError("计划起始日期必须使用 YYYY-MM-DD 格式")
    if parsed_date > date.max - timedelta(days=6):
        raise ValueError("计划起始日期之后须能完整显示七天")

    target = data.get("target_weight_kg")
    if isinstance(target, str):
        target = target.strip() or None
    return {
        "name": name,
        "height_cm": _positive_number(data.get("height_cm"), "身高"),
        "weight_kg": _positive_number(data.get("weight_kg"), "当前体重"),
        "target_weight_kg": None if target is None else _positive_number(target, "目标体重"),
        "goal": _choice(data.get("goal"), _GOALS, "健身目标"),
        "experience": _choice(data.get("experience"), _EXPERIENCES, "训练经验"),
        "free_slots": parse_free_slots(data),
        "equipment": _equipment(data.get("equipment", [])),
        "diet_preference": _choice(
            data.get("diet_preference", "omnivore"), _DIET_PREFERENCES, "饮食偏好"
        ),
        "start_date": start_date,
    }


def parse_free_slots(data: dict) -> list[dict]:
    """读取 free_slots，剔除空项并合并连续时段。无效星期或时间抛出中文 ValueError。"""
    if not isinstance(data, dict):
        raise ValueError("空闲时段必须从档案字典读取")
    slots = data.get("free_slots")
    if slots is None:
        return []
    if not isinstance(slots, list):
        raise ValueError("空闲时段必须是列表")

    parsed = set()
    for number, slot in enumerate(slots, start=1):
        if slot is None:
            continue
        if not isinstance(slot, dict):
            raise ValueError(f"第 {number} 个空闲时段格式不正确")
        start, end = slot.get("start"), slot.get("end")
        if not all(value is None or isinstance(value, str) for value in (start, end)):
            raise ValueError(f"第 {number} 个空闲时段须使用 HH:MM 格式")
        start, end = _text(start), _text(end)
        if not (start or end):
            continue

        day = slot.get("day")
        if isinstance(day, str) and _DAY_PATTERN.fullmatch(day.strip()):
            day = int(day)
        if type(day) is not int or not 0 <= day <= 6:
            raise ValueError(f"第 {number} 个空闲时段的星期必须是周一至周日")
        weekday = f"周{_WEEKDAYS[day]}"
        if not _TIME_PATTERN.fullmatch(start) or not _TIME_PATTERN.fullmatch(end):
            raise ValueError(f"{weekday}空闲时段须填写 HH:MM 格式的开始和结束时间")
        if start >= end:
            raise ValueError(f"{weekday}空闲时段的开始时间必须早于结束时间")
        parsed.add((day, start, end))

    merged = []
    for day, start, end in sorted(parsed):
        if merged and merged[-1]["day"] == day and start <= merged[-1]["end"]:
            merged[-1]["end"] = max(end, merged[-1]["end"])
        else:
            merged.append({"day": day, "start": start, "end": end})
    return merged
