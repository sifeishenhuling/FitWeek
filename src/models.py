"""FitWeek 公共数据结构定义。

所有跨模块数据均使用这里的字段结构；字段名由组长统一维护，不得擅自修改。
每个结构都提供 to_dict()，便于存入 SQLite 的 JSON 列。
"""
from dataclasses import asdict, dataclass, field
from typing import Optional


def _to_dict(obj) -> dict:
    """把 dataclass 实例转成 JSON 可序列化的 dict。"""
    return asdict(obj)


@dataclass
class Profile:
    """个人档案。goal: fat_loss/muscle_gain/maintain；experience: beginner/intermediate/advanced。"""
    name: str
    height_cm: float
    weight_kg: float
    target_weight_kg: Optional[float]
    goal: str
    experience: str
    free_slots: list = field(default_factory=list)      # [{day:0-6, start:"HH:MM", end:"HH:MM"}]
    equipment: list = field(default_factory=list)       # bodyweight/dumbbell/gym/none
    diet_preference: str = "omnivore"                   # omnivore/vegetarian/low_carb
    start_date: str = ""                                # YYYY-MM-DD

    def to_dict(self) -> dict:
        return _to_dict(self)


@dataclass
class Exercise:
    """动作资料。"""
    id: str
    name: str
    body_part: str
    equipment: str
    difficulty: str
    duration_min: int
    description: str = ""

    def to_dict(self) -> dict:
        return _to_dict(self)


@dataclass
class PlanItem:
    """计划项。status: planned/done/rescheduled/pending。"""
    id: str
    date: str
    exercise_id: str
    name: str
    duration_min: int
    status: str = "planned"
    note: str = ""

    def to_dict(self) -> dict:
        return _to_dict(self)


@dataclass
class WeekPlan:
    """七天训练计划。"""
    start_date: str
    items: list = field(default_factory=list)           # [PlanItem]
    version: int = 1

    def to_dict(self) -> dict:
        d = _to_dict(self)
        d["items"] = [x.to_dict() if hasattr(x, "to_dict") else x for x in self.items]
        return d


@dataclass
class Food:
    """食物资料，营养值按每 100 克计。"""
    id: str
    name: str
    category: str
    calories_per_100g: float
    protein: float
    carb: float
    fat: float
    tags: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return _to_dict(self)


@dataclass
class DietRecord:
    """一条饮食记录。meal_type: breakfast/lunch/dinner/snack。"""
    date: str
    meal_type: str
    foods: list = field(default_factory=list)           # [{food_id, grams}]
    note: str = ""

    def to_dict(self) -> dict:
        return _to_dict(self)


@dataclass
class CheckIn:
    """一条训练打卡。"""
    date: str
    duration_min: int
    weight_kg: Optional[float] = None
    note: str = ""

    def to_dict(self) -> dict:
        return _to_dict(self)


@dataclass
class AppState:
    """程序整体状态，保存/恢复以它为单位。"""
    profile: Optional[Profile] = None
    plan: Optional[WeekPlan] = None
    diet_records: list = field(default_factory=list)
    checkins: list = field(default_factory=list)
    last_saved: Optional[str] = None

    def to_dict(self) -> dict:
        d = _to_dict(self)
        if self.profile:
            d["profile"] = self.profile.to_dict()
        if self.plan:
            d["plan"] = self.plan.to_dict()
        return d
