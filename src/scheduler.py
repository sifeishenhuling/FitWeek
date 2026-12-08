"""按目标模板安排一周训练，并按指定日期的变化重排计划。

经验、器械和时长决定动作能否使用，训练目标决定部位优先级。
每个训练日使用一个连续时段，同一天最多安排三个动作，优先使用本周未选过的动作。
"""

import json
from copy import deepcopy
from datetime import date as Date
from datetime import time, timedelta
from heapq import nsmallest

from .models import PlanItem, WeekPlan


GOAL_TEMPLATES = {
    "fat_loss": (3, ("有氧", "腿部", "核心", "胸部", "背部", "肩部")),
    "muscle_gain": (4, ("腿部", "背部", "胸部", "肩部", "核心", "有氧")),
    "maintain": (3, ("核心", "腿部", "背部", "胸部", "有氧", "肩部")),
}
LEVELS = {"beginner": 0, "intermediate": 1, "advanced": 2}
EQUIPMENT = {"bodyweight", "dumbbell", "gym", "none"}
MAX_DAILY_EXERCISES = 3


def _parse_date(value: str, field: str) -> Date:
    try:
        day = Date.fromisoformat(value)
        if day.isoformat() == value:
            return day
    except (TypeError, ValueError):
        pass
    raise ValueError(f"{field} 必须使用 YYYY-MM-DD 格式")


def _minutes(value: int, field: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{field} 必须是大于或等于 {minimum} 的整数分钟数")
    return value


def _clock_minutes(value: str, field: str) -> int:
    try:
        clock = time.fromisoformat(value)
        if clock.isoformat(timespec="minutes") == value:
            return 60 * clock.hour + clock.minute
    except (TypeError, ValueError):
        pass
    raise ValueError(f"空闲时段 {field} 必须使用 HH:MM 格式")


def _daily_minutes(slots: list[dict]) -> list[int]:
    """合并相连或重叠的时段，取每天最长的连续空闲时段。"""
    if not isinstance(slots, list):
        raise ValueError("空闲时段 free_slots 必须是列表")
    days = [[] for _ in range(7)]
    for slot in slots:
        weekday = slot.get("day") if isinstance(slot, dict) else None
        if type(weekday) is not int or not 0 <= weekday <= 6:
            raise ValueError("空闲时段 day 必须是 0 到 6 的整数")
        start = _clock_minutes(slot.get("start"), "start")
        end = _clock_minutes(slot.get("end"), "end")
        if end <= start:
            raise ValueError("空闲时段 end 必须晚于 start")
        days[weekday].append((start, end))

    longest = [0] * 7
    for weekday, windows in enumerate(days):
        block_start = block_end = 0
        for start, end in sorted(windows):
            if start > block_end:
                block_start = start
            block_end = max(block_end, end)
            longest[weekday] = max(longest[weekday], block_end - block_start)
    return longest


def _available_equipment(values: list[str]) -> set[str]:
    if not isinstance(values, list) or any(
        not isinstance(value, str) or value not in EQUIPMENT for value in values
    ):
        raise ValueError("器械 equipment 必须是由 bodyweight、dumbbell、gym、none 组成的列表")
    return {"bodyweight", "none", *values}


def _validate_exercises(exercises: list[dict]) -> None:
    if not isinstance(exercises, list):
        raise ValueError("动作库 exercises 必须是列表")
    seen_ids = set()
    for exercise in exercises:
        if not isinstance(exercise, dict):
            raise ValueError("动作库中的每个动作必须是字典")
        for field in ("id", "name", "body_part", "equipment", "difficulty"):
            value = exercise.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"动作库字段 {field} 必须是非空字符串")
        exercise_id = exercise["id"]
        if exercise_id in seen_ids:
            raise ValueError(f"动作库 id 重复：{exercise_id}")
        seen_ids.add(exercise_id)
        if exercise["difficulty"] not in LEVELS:
            raise ValueError(f"动作 {exercise_id} 的训练难度 difficulty 无效")
        _minutes(exercise.get("duration_min"), f"动作 {exercise_id} 的 duration_min", 1)


def _rank_exercises(
    exercises: list[dict], profile: dict, equipment: set[str]
) -> tuple[int, list[dict]]:
    goal = profile.get("goal")
    level = profile.get("experience")
    if not isinstance(goal, str) or goal not in GOAL_TEMPLATES:
        raise ValueError("健身目标 goal 必须是 fat_loss、muscle_gain 或 maintain")
    if not isinstance(level, str) or level not in LEVELS:
        raise ValueError("训练经验 experience 必须是 beginner、intermediate 或 advanced")

    training_days, body_parts = GOAL_TEMPLATES[goal]
    priority = {part: index for index, part in enumerate(body_parts)}
    _validate_exercises(exercises)
    eligible = [
        exercise for exercise in exercises
        if exercise["equipment"] in equipment
        and LEVELS[exercise["difficulty"]] <= LEVELS[level]
    ]
    return training_days, sorted(
        eligible,
        key=lambda exercise: (
            priority.get(exercise["body_part"], len(priority)),
            -LEVELS[exercise["difficulty"]],
            exercise["id"],
        ),
    )


def _select_workout(candidates: list[dict], minutes: int, limit: int) -> list[dict]:
    """先确定最多能安排多少个动作，再尽可能沿用候选动作的优先顺序。"""
    count = 0
    remaining = minutes
    for duration in nsmallest(limit, (exercise["duration_min"] for exercise in candidates)):
        if duration > remaining:
            break
        remaining -= duration
        count += 1

    chosen = []
    for index, exercise in enumerate(candidates):
        if not count:
            break
        duration = exercise["duration_min"]
        tail = nsmallest(count - 1, (
            candidate["duration_min"] for candidate in candidates[index + 1:]
        ))
        if len(tail) == count - 1 and duration + sum(tail) <= minutes:
            chosen.append(exercise)
            minutes -= duration
            count -= 1
    return chosen


def load_exercises(path: str) -> list[dict]:
    """读取 path 指向的 UTF-8 动作库 JSON，返回校验后的动作字典列表。

    读取失败、JSON 格式错误或动作字段无效时抛出中文 ValueError。
    """
    try:
        with open(path, encoding="utf-8-sig") as source:
            exercises = json.load(source)
    except (OSError, TypeError, ValueError) as error:
        raise ValueError(f"无法读取动作库 path：{path}，请确认文件存在且是 UTF-8 JSON") from error
    _validate_exercises(exercises)
    return exercises


def filter_exercises(
    exercises: list[dict], profile: dict, minutes: int, date: str | None = None
) -> list[dict]:
    """返回符合档案经验、器械和指定分钟数的动作，按目标适配度排序。

    date 为可选的训练日期，minutes 由调用方按该次训练时段提供。
    参数无效时抛出中文 ValueError。
    """
    _minutes(minutes, "可用时长 minutes")
    if date is not None:
        _parse_date(date, "训练日期 date")
    if not isinstance(profile, dict):
        raise ValueError("个人档案 profile 必须是字典")
    equipment = _available_equipment(profile.get("equipment", []))
    _, ranked = _rank_exercises(exercises, profile, equipment)
    return [exercise for exercise in ranked if exercise["duration_min"] <= minutes]


def generate_plan(profile: dict, exercises: list[dict], start_date: str) -> dict:
    """依据档案、动作库和起始日期生成七天周计划字典，休息日没有计划项。

    优先选择隔天有空的日期，空闲时段不足时减少训练天数。
    参数无效时抛出中文 ValueError。
    """
    first_day = _parse_date(start_date, "计划起始日 start_date")
    if first_day > Date.max - timedelta(days=6):
        raise ValueError("计划起始日 start_date 之后必须有连续七天可用日期")
    if not isinstance(profile, dict):
        raise ValueError("个人档案 profile 必须是字典")
    daily_minutes = _daily_minutes(profile.get("free_slots", []))
    equipment = _available_equipment(profile.get("equipment", []))
    target_days, ranked = _rank_exercises(exercises, profile, equipment)
    shortest = min((exercise["duration_min"] for exercise in ranked), default=None)
    available_days = []
    if shortest is not None:
        for offset in range(7):
            day = first_day + timedelta(days=offset)
            if daily_minutes[day.weekday()] >= shortest:
                available_days.append(day)

    spaced_days = []
    for day in available_days:
        if not spaced_days or (day - spaced_days[-1]).days >= 2:
            spaced_days.append(day)
    adjacent_days = [day for day in available_days if day not in spaced_days]
    training_days = sorted((spaced_days + adjacent_days)[:target_days])

    used_ids = set()
    items = []
    for day in training_days:
        candidates = sorted(ranked, key=lambda exercise: exercise["id"] in used_ids)
        workout = _select_workout(candidates, daily_minutes[day.weekday()], MAX_DAILY_EXERCISES)
        for exercise in workout:
            items.append(PlanItem(
                id=f"{day.isoformat()}-{exercise['id']}",
                date=day.isoformat(),
                exercise_id=exercise["id"],
                name=exercise["name"],
                duration_min=exercise["duration_min"],
            ))
            used_ids.add(exercise["id"])
    return WeekPlan(start_date=start_date, items=items).to_dict()


def reschedule_remaining(
    plan: dict, profile: dict, constraint: dict, exercises: list[dict]
) -> tuple[dict, list[str]]:
    """按 constraint 的日期和新条件重排当天的 planned 项，返回新计划与待安排说明。

    available_minutes 和 equipment 缺省时沿用档案；dorm 排除健身房器械。
    时长为当天总预算，已打卡和已重排的项目保留并占用预算。计划变更时版本加一。
    参数无效时抛出中文 ValueError，输入计划保持原样。
    """
    if not isinstance(plan, dict) or not isinstance(plan.get("items"), list):
        raise ValueError("周计划 plan 必须包含 items 列表")
    if not isinstance(profile, dict):
        raise ValueError("个人档案 profile 必须是字典")
    if not isinstance(constraint, dict):
        raise ValueError("重排条件 constraint 必须是字典")
    first_day = _parse_date(plan.get("start_date"), "计划起始日 start_date")
    day = _parse_date(constraint.get("date"), "重排日期 date")
    if not 0 <= (day - first_day).days < 7:
        raise ValueError("重排日期 date 必须在当前七天计划内")
    day_text = day.isoformat()

    if "available_minutes" in constraint:
        capacity = _minutes(constraint["available_minutes"], "可用时长 available_minutes")
    else:
        daily_minutes = _daily_minutes(profile.get("free_slots", []))
        capacity = daily_minutes[day.weekday()]
    equipment = _available_equipment(constraint.get("equipment", profile.get("equipment", [])))
    location = constraint.get("location")
    if location is not None and not isinstance(location, str):
        raise ValueError("训练地点 location 必须是字符串")
    if location == "dorm":
        equipment.discard("gym")
    _, ranked = _rank_exercises(exercises, profile, equipment)

    new_plan = deepcopy(plan)
    planned = []
    reserved_ids = set()
    for item in new_plan["items"]:
        if not isinstance(item, dict):
            raise ValueError("周计划 items 中的项目必须是字典")
        if item.get("date") != day_text:
            continue
        if item.get("status") == "planned":
            for field in ("exercise_id", "name"):
                if not isinstance(item.get(field), str) or not item[field].strip():
                    raise ValueError(f"计划项 {field} 必须是非空字符串")
            planned.append(item)
        elif item.get("status") in ("done", "rescheduled"):
            capacity -= _minutes(item.get("duration_min"), "计划项 duration_min", 1)
            exercise_id = item.get("exercise_id")
            if isinstance(exercise_id, str):
                reserved_ids.add(exercise_id)
    if not planned:
        return new_plan, []

    original_ids = {item["exercise_id"] for item in planned}
    candidates = sorted(
        (exercise for exercise in ranked if exercise["id"] not in reserved_ids),
        key=lambda exercise: exercise["id"] not in original_ids,
    )
    workout = _select_workout(candidates, capacity, len(planned))
    retained = {exercise["id"]: exercise for exercise in workout if exercise["id"] in original_ids}
    replacements = iter(exercise for exercise in workout if exercise["id"] not in original_ids)
    if capacity <= 0:
        reason = "当天没有剩余空闲时段"
    elif not ranked:
        reason = "没有符合当前器械和训练经验的动作"
    elif len(workout) == len(candidates):
        reason = "符合当前器械和训练经验的动作数量不足，同一天不会重复安排同一动作"
    else:
        reason = f"{capacity} 分钟的剩余时段不足以安排更多符合条件的动作"

    explanations = []
    for item in planned:
        exercise = retained.pop(item["exercise_id"], None)
        if exercise is None:
            exercise = next(replacements, None)
        if exercise is None:
            item["status"] = "pending"
            item["note"] = f"{day_text}「{item['name']}」待安排：{reason}。"
            explanations.append(item["note"])
        else:
            item.update(
                exercise_id=exercise["id"],
                name=exercise["name"],
                duration_min=exercise["duration_min"],
                status="rescheduled",
                note="已按调整后的时段和器械重新安排。",
            )
    version = plan.get("version", 1)
    if type(version) is not int or version < 1:
        raise ValueError("周计划版本 version 必须是正整数")
    new_plan["version"] = version + 1
    return new_plan, explanations
