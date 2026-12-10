"""个人档案表单和空闲时段输入。"""

from datetime import date, timedelta
import re
import tkinter as tk
from tkinter import ttk

from ..profile import validate_profile


_WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
_CHOICES = {
    "goal": {"fat_loss": "减脂", "muscle_gain": "增肌", "maintain": "维持"},
    "experience": {"beginner": "初学", "intermediate": "有一定经验", "advanced": "进阶"},
    "diet_preference": {"omnivore": "杂食", "vegetarian": "蛋奶素", "low_carb": "减少主食份量"},
}
_EQUIPMENT = {
    "bodyweight": "徒手",
    "dumbbell": "哑铃",
    "gym": "健身房器械",
    "none": "未指定器械",
}


class ProfilePage(ttk.Frame):
    """编辑档案字段，交由档案模块校验后供主窗口保存。"""

    def __init__(self, parent):
        super().__init__(parent, padding=22, style="Surface.TFrame")
        self._fields = {}
        self._slots = [tk.StringVar(self) for _ in _WEEKDAYS]
        self._equipment = {code: tk.BooleanVar(self) for code in _EQUIPMENT}
        self.columnconfigure((0, 1), weight=1, uniform="profile_groups")
        ttk.Label(self, text="个人档案", style="PageTitle.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(self, text="填写基本资料和每周空闲时间，再生成适合当前安排的七天计划。",
                  style="Muted.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", pady=(5, 22))
        self._build_details()
        self._build_slots()

    def _build_details(self):
        details = ttk.Frame(self)
        details.grid(row=2, column=0, sticky="nsew", padx=(0, 26))
        details.columnconfigure(1, weight=1)
        ttk.Label(details, text="基本资料", style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )
        fields = (
            ("name", "姓名"),
            ("start_date", "计划起始日"),
            ("height_cm", "身高（厘米）"),
            ("weight_kg", "当前体重（公斤）"),
            ("target_weight_kg", "目标体重（公斤，可选）"),
            ("goal", "健身目标"),
            ("experience", "训练经验"),
            ("diet_preference", "饮食偏好"),
        )
        for row, (key, label) in enumerate(fields, start=1):
            field = tk.StringVar(self)
            self._fields[key] = field
            ttk.Label(details, text=label).grid(
                row=row, column=0, sticky="w", padx=(0, 16), pady=5
            )
            if key in _CHOICES:
                widget = ttk.Combobox(
                    details, textvariable=field, values=tuple(_CHOICES[key].values()),
                    state="readonly", width=18,
                )
            else:
                widget = ttk.Entry(details, textvariable=field, width=18)
            widget.grid(row=row, column=1, sticky="ew", pady=5)

        equipment_row = len(fields) + 1
        ttk.Label(details, text="可用器械").grid(
            row=equipment_row, column=0, sticky="nw", pady=(12, 0)
        )
        equipment = ttk.Frame(details)
        equipment.grid(row=equipment_row, column=1, sticky="w", pady=(8, 0))
        for index, (code, label) in enumerate(_EQUIPMENT.items()):
            row, column = divmod(index, 2)
            ttk.Checkbutton(equipment, text=label, variable=self._equipment[code]).grid(
                row=row, column=column, sticky="w", padx=(0, 12), pady=2
            )

    def _build_slots(self):
        slots = ttk.Frame(self)
        slots.grid(row=2, column=1, sticky="nsew", padx=(16, 0))
        slots.columnconfigure(1, weight=1)
        ttk.Label(slots, text="每周空闲时段", style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )
        for index, weekday in enumerate(_WEEKDAYS):
            ttk.Label(slots, text=weekday).grid(
                row=index + 1, column=0, sticky="w", padx=(0, 16), pady=5
            )
            ttk.Entry(slots, textvariable=self._slots[index], width=24).grid(
                row=index + 1, column=1, sticky="ew", pady=5
            )
        ttk.Label(
            slots, text="例如 19:00-20:00\n多个时段用逗号分隔，留空表示当天不安排训练。\n计划起始日使用 YYYY-MM-DD 格式。",
            style="Muted.TLabel", justify="left", wraplength=400,
        ).grid(row=len(_WEEKDAYS) + 1, column=0, columnspan=2, sticky="w", pady=(16, 0))

    def read_profile(self) -> dict:
        """读取并规范化表单；无效数据抛出中文 ValueError。"""
        data = {key: field.get() for key, field in self._fields.items()}
        for key, labels in _CHOICES.items():
            data[key] = next((code for code, label in labels.items() if label == data[key]), "")
        data["equipment"] = [key for key, field in self._equipment.items() if field.get()]
        data["free_slots"] = self._read_slots()
        return validate_profile(data)

    def _read_slots(self) -> list[dict]:
        slots = []
        for day, field in enumerate(self._slots):
            for period in re.split(r"[,，;；]", field.get()):
                start, _, end = period.partition("-")
                slots.append({"day": day, "start": start, "end": end})
        return slots

    def set_profile(self, profile: dict):
        """在表单中显示档案数据，包括同一天的全部空闲时段。"""
        for key, field in self._fields.items():
            value = profile.get(key)
            if key in _CHOICES:
                value = _CHOICES[key].get(value, "")
            field.set("" if value is None else str(value))
        equipment = profile.get("equipment", [])
        for key, field in self._equipment.items():
            field.set(key in equipment)
        slots = profile.get("free_slots", [])
        for day, field in enumerate(self._slots):
            field.set(", ".join(
                f"{slot['start']}-{slot['end']}" for slot in slots if slot["day"] == day
            ))


def build(parent, app_state):
    """构建可编辑的个人档案页面，优先显示保存的档案。"""
    page = ProfilePage(parent)
    today = date.today()
    page.set_profile(app_state.get("profile") or {
        "goal": "maintain",
        "experience": "beginner",
        "diet_preference": "omnivore",
        "equipment": ["bodyweight"],
        "start_date": (today - timedelta(days=today.weekday())).isoformat(),
    })
    return page
