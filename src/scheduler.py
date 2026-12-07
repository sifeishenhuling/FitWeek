"""动作筛选、七天计划生成与剩余训练重排。负责人：动作库与排程组。"""
import json


def load_exercises(path: str) -> list:
    """从 JSON 文件读取动作库，返回动作 dict 列表。"""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def filter_exercises(exercises: list, profile: dict, minutes: int, date: str = None) -> list:
    """按目标、经验、器械与可用时长筛选动作，返回按适配度排序的列表。

    TODO(动作库与排程组)：实现筛选规则，并在模块顶部注释说明规则。
    """
    raise NotImplementedError("请动作库与排程组实现 filter_exercises，详见接口规范.md 3.2")


def generate_plan(profile: dict, exercises: list, start_date: str) -> dict:
    """生成七天计划，返回 WeekPlan 的 dict；无空闲时段那天不安排动作。

    TODO(动作库与排程组)：实现；注意同一周内动作尽量不重复、时长不超过空闲窗口。
    """
    raise NotImplementedError("请动作库与排程组实现 generate_plan，详见接口规范.md 3.2")


def reschedule_remaining(plan: dict, profile: dict, constraint: dict, exercises: list) -> tuple:
    """只重排 status == 'planned' 的项目，done 的原样保留。

    constraint 形如 {'date':'2026-12-09','available_minutes':20,
                     'equipment':['bodyweight'],'location':'dorm'}。
    返回 (新的 plan dict, 无法安排的说明列表)；无合适时段时把训练标为 pending 并写 note。

    TODO(动作库与排程组)：实现；这是老师最可能追问的功能，请保留清晰注释。
    """
    raise NotImplementedError("请动作库与排程组实现 reschedule_remaining，详见接口规范.md 3.2")
