"""统计当前七天计划的完成率、实际训练时长和体重趋势，不修改原始记录。"""

import math
from datetime import date, timedelta


def _date(value, field):
    """读取严格的 ISO 日期，字段无效时给出中文错误。"""
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    except (TypeError, ValueError):
        pass
    raise ValueError(f"{field} 必须使用 YYYY-MM-DD 格式")


def _weight(value, field):
    """体重为空时保留空值，其余值必须是正的有限数。"""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} 必须是正数或空值")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{field} 必须是正的有限数")
    return float(value)


def _records(value, field):
    """校验记录列表及每条记录的日期，返回日期和原记录。"""
    if not isinstance(value, list):
        raise ValueError(f"{field} 必须是列表")
    records = []
    for index, record in enumerate(value):
        if not isinstance(record, dict):
            raise ValueError(f"{field}[{index}] 必须是字典")
        records.append((_date(record.get("date"), f"{field}[{index}].date"), record))
    return records


def weekly_summary(plan: dict, checkins: list, weights: list, *, target_weight_kg=None) -> dict:
    """返回当前计划起始日起七天的周报字典。

    参数：plan 为 WeekPlan 字典或 None；checkins 为实际训练打卡记录；
    weights 为可选的独立体重记录（date、weight_kg）。target_weight_kg 为档案中的
    可选目标体重，不传时不画目标线。前三个参数沿用接口规范，可单独调用。

    返回：completion_rate 是当周 done 动作数占全部计划动作数的比例，待安排动作
    仍计入分母；total_minutes 累计当周打卡的实际时长，不使用动作的预计用时。
    同一天的重复打卡取列表中最后一条，避免重复计算。weight_series 为按日期
    升序的 {date, weight_kg} 列表，先读取打卡体重，再以 weights 中的同日值覆盖。
    空体重不清除已有数值。target_line 为目标体重或 None。

    无计划时完成率和训练时长为 0，体重序列为空。参数无效时抛中文 ValueError。
    函数不修改 plan、checkins 或 weights。
    """
    target = _weight(target_weight_kg, "目标体重 target_weight_kg")
    result = {"completion_rate": 0.0, "total_minutes": 0,
              "weight_series": [], "target_line": target}
    if plan is None or plan == {}:
        return result
    if not isinstance(plan, dict):
        raise ValueError("周计划 plan 必须是字典或空值")
    start = _date(plan.get("start_date"), "计划起始日 start_date")
    if start > date.max - timedelta(days=6):
        raise ValueError("计划起始日 start_date 之后必须有连续七天可用日期")
    end = start + timedelta(days=6)
    items = _records(plan.get("items"), "计划项 items")
    current_items = []
    for day, item in items:
        status = item.get("status")
        if status not in {"planned", "done", "rescheduled", "pending"}:
            raise ValueError("计划项 status 必须是 planned、done、rescheduled 或 pending")
        if start <= day <= end:
            current_items.append(item)
    if current_items:
        result["completion_rate"] = sum(item["status"] == "done" for item in current_items) / len(current_items)

    daily_checkins = {}
    for day, record in _records(checkins, "打卡记录 checkins"):
        minutes = record.get("duration_min")
        if type(minutes) is not int or minutes < 0:
            raise ValueError("打卡记录 duration_min 必须是大于或等于 0 的整数分钟数")
        _weight(record.get("weight_kg"), "打卡体重 weight_kg")
        if start <= day <= end:
            daily_checkins[day] = record
    result["total_minutes"] = sum(record["duration_min"] for record in daily_checkins.values())

    by_date = {}
    for day, record in daily_checkins.items():
        value = _weight(record.get("weight_kg"), "打卡体重 weight_kg")
        if value is not None:
            by_date[day] = value
    for day, record in _records(weights, "体重记录 weights"):
        value = _weight(record.get("weight_kg"), "体重记录 weight_kg")
        if start <= day <= end and value is not None:
            by_date[day] = value
    result["weight_series"] = [
        {"date": day.isoformat(), "weight_kg": by_date[day]}
        for day in sorted(by_date)
    ]
    return result
