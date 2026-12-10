"""周历的调整、替换动作和打卡窗口，返回经过校验的表单数据。"""

import math
import re
import tkinter as tk
from tkinter import simpledialog, ttk


LOCATION_LABELS = {
    "dorm": "宿舍",
    "gym": "健身房",
    "outdoor": "室外",
    "home": "家中",
}
EQUIPMENT_LABELS = {
    "bodyweight": "徒手",
    "dumbbell": "哑铃",
    "gym": "健身房器械",
    "none": "无器械",
}
_ADJUSTMENT_PREFIX = "当日安排｜"


def adjustment_note(change):
    """将当日条件写成周历可读的备注，供 SQLite 随计划保存。"""
    minutes = change["available_minutes"]
    period = "无空闲时段"
    if minutes:
        end = _clock_minutes(change["start"]) + minutes
        period = f"{change['start']}–{end // 60:02d}:{end % 60:02d}"
    equipment = "、".join(EQUIPMENT_LABELS[code] for code in change["equipment"])
    return f"{_ADJUSTMENT_PREFIX}{period}｜{LOCATION_LABELS[change['location']]}｜{equipment}"


def read_adjustment(items):
    """从已保存的当日安排恢复时段、地点和器械，忽略排程模块的其他备注。"""
    locations = {label: code for code, label in LOCATION_LABELS.items()}
    equipment_codes = {label: code for code, label in EQUIPMENT_LABELS.items()}
    for item in items:
        for line in (item.get("note") or "").splitlines():
            if not line.startswith(_ADJUSTMENT_PREFIX):
                continue
            try:
                period, place, equipment = line.removeprefix(_ADJUSTMENT_PREFIX).split("｜")
                start, end = period.split("–") if period != "无空闲时段" else ("", "")
                return {
                    "start": start, "end": end, "location": locations[place],
                    "equipment": [equipment_codes[label] for label in equipment.split("、")],
                }
            except (KeyError, ValueError):
                continue
    return None


def scheduler_note(note):
    """从动作备注中取回排程模块生成的内容。"""
    return "\n".join(line for line in note.splitlines() if not line.startswith(_ADJUSTMENT_PREFIX))


def _clock_minutes(value):
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError("开始时间须为 HH:MM，例如 19:30。")
    hours, minutes = map(int, value.split(":"))
    return hours * 60 + minutes


def _slot_minutes(slot):
    return _clock_minutes(slot["end"]) - _clock_minutes(slot["start"])


class _DayDialog(simpledialog.Dialog):
    def __init__(self, parent, title, date_iso, submit_label):
        self.date_iso = date_iso
        self.submit_label = submit_label
        super().__init__(parent, title)

    def body(self, master):
        """在日期与错误提示之间构建具体的表单。"""
        background = ttk.Style(self).lookup("Surface.TFrame", "background")
        if background:
            master.configure(background=background)
            self.configure(background=background)
        panel = ttk.Frame(master, style="Surface.TFrame", padding=(18, 16))
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text=self.date_iso, style="Section.TLabel").pack(anchor="w")
        fields = ttk.Frame(panel, style="Surface.TFrame")
        fields.pack(fill="both", expand=True, pady=(14, 0))
        fields.columnconfigure(1, weight=1)
        focus = self._fields(fields)
        self.error = tk.StringVar(self)
        ttk.Label(panel, textvariable=self.error, style="Field.TLabel",
                  foreground="#9F3129", wraplength=390).pack(anchor="w", pady=(3, 0))
        return focus

    def buttonbox(self):
        """提供保存、取消以及 Enter 和 Escape 快捷键。"""
        buttons = ttk.Frame(self, style="Surface.TFrame", padding=(23, 0, 23, 18))
        buttons.pack(fill="x")
        ttk.Button(buttons, text=self.submit_label, style="Accent.TButton", command=self.ok).pack(side="right")
        ttk.Button(buttons, text="取消", command=self.cancel).pack(side="right", padx=6)
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

    def validate(self):
        """在通过校验后保存表单结果；错误显示在同一窗口。"""
        try:
            self.result = self._read()
        except ValueError as error:
            self.error.set(str(error))
            return False
        return True

    @staticmethod
    def _row(parent, row, label, widget):
        ttk.Label(parent, text=label, style="Field.TLabel").grid(
            row=row, column=0, sticky="w", padx=(0, 8), pady=2
        )
        widget.grid(row=row, column=1, sticky="ew", pady=2)
        return widget


class _AdjustDialog(_DayDialog):
    def __init__(self, parent, date_iso, slots, equipment, location):
        self.slot = max(slots, key=_slot_minutes, default=None)
        self.equipment = set(equipment or ["bodyweight"])
        if "none" in self.equipment:
            self.equipment.add("bodyweight")
        self.initial_location = location or ("gym" if "gym" in self.equipment else "dorm")
        super().__init__(parent, "调整训练时间", date_iso, "应用调整")

    def _fields(self, parent):
        self.start = tk.StringVar(self, self.slot["start"] if self.slot else "19:00")
        self.minutes = tk.StringVar(self, str(_slot_minutes(self.slot)) if self.slot else "0")
        self.location = tk.StringVar(self, LOCATION_LABELS[self.initial_location])
        self.equipment_vars = {
            code: tk.BooleanVar(self, code in self.equipment)
            for code in ("bodyweight", "dumbbell", "gym")
        }
        start = self._row(parent, 0, "开始时间（HH:MM）",
                          ttk.Entry(parent, textvariable=self.start, width=25))
        self._row(parent, 1, "可用时长（分钟）", ttk.Entry(parent, textvariable=self.minutes))
        self._row(parent, 2, "训练地点", ttk.Combobox(
            parent, values=list(LOCATION_LABELS.values()), textvariable=self.location,
            state="readonly"
        ))
        equipment_row = ttk.Frame(parent, style="Surface.TFrame")
        for code, chosen in self.equipment_vars.items():
            ttk.Checkbutton(equipment_row, text=EQUIPMENT_LABELS[code], variable=chosen).pack(
                side="left", padx=(0, 12)
            )
        self._row(parent, 3, "可用器械", equipment_row)
        ttk.Label(parent, text="只勾选徒手即可设为无器械。时长填 0 表示当天无空闲时段。",
                  style="Muted.TLabel", wraplength=390).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(5, 3)
        )
        ttk.Label(parent, text="调整适用于所选日期，已打卡记录会保留。",
                  style="Muted.TLabel").grid(row=5, column=0, columnspan=2, sticky="w")
        start.selection_range(0, "end")
        return start

    def _read(self):
        try:
            minutes = int(self.minutes.get().strip())
        except ValueError:
            raise ValueError("可用时长必须是 0 到 1440 之间的整数。") from None
        if not 0 <= minutes <= 1440:
            raise ValueError("可用时长必须是 0 到 1440 之间的整数。")
        start = self.start.get().strip() if minutes else ""
        if minutes and _clock_minutes(start) + minutes > 23 * 60 + 59:
            raise ValueError("结束时间必须在当天 23:59 之前或等于 23:59。")
        equipment = [code for code, chosen in self.equipment_vars.items() if chosen.get()]
        location = next(code for code, name in LOCATION_LABELS.items() if name == self.location.get())
        return {
            "date": self.date_iso,
            "available_minutes": minutes,
            "start": start,
            "equipment": equipment or ["bodyweight"],
            "location": location,
        }


class _ExerciseDialog(_DayDialog):
    def __init__(self, parent, date_iso, candidates):
        self.candidates = candidates
        super().__init__(parent, "替换计划动作", date_iso, "替换动作")

    def _fields(self, parent):
        ttk.Label(parent, text=f"可替换动作（{len(self.candidates)} 项）", style="Field.TLabel").pack(anchor="w")
        table = ttk.Frame(parent, style="Surface.TFrame")
        table.pack(fill="both", expand=True, pady=(6, 8))
        columns = (
            ("name", "动作", 235, "w"),
            ("part", "训练部位", 105, "w"),
            ("equipment", "器械", 140, "w"),
            ("duration", "时长（分钟）", 104, "center"),
        )
        self.exercise = ttk.Treeview(
            table, columns=[key for key, *_ in columns], show="headings",
            selectmode="browse", height=min(8, len(self.candidates)), takefocus=True,
        )
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.exercise.yview)
        self.exercise.configure(yscrollcommand=scrollbar.set)
        self.exercise.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        for key, heading, width, anchor in columns:
            self.exercise.heading(key, text=heading, anchor=anchor)
            self.exercise.column(key, width=width, anchor=anchor, stretch=(key == "name"))
        for index, exercise in enumerate(self.candidates):
            equipment = exercise.get("equipment", "")
            self.exercise.insert("", "end", iid=str(index), values=(
                exercise["name"], exercise.get("body_part", ""),
                EQUIPMENT_LABELS.get(equipment, equipment), exercise["duration_min"],
            ))

        self.description = tk.StringVar(self)
        ttk.Label(parent, textvariable=self.description, style="Muted.TLabel",
                  wraplength=575, justify="left").pack(fill="x", anchor="w")
        self.exercise.bind("<<TreeviewSelect>>", self._show_description)
        self.exercise.selection_set("0")
        self.exercise.focus("0")
        self._show_description()
        return self.exercise

    def _show_description(self, _event=None):
        selected = self.exercise.selection()
        description = self.candidates[int(selected[0])].get("description", "") if selected else ""
        self.description.set(description)

    def _read(self):
        selected = self.exercise.selection()
        if not selected:
            raise ValueError("请选择一个替换动作。")
        return self.candidates[int(selected[0])]


class _CheckInDialog(_DayDialog):
    def __init__(self, parent, date_iso, minutes, weight_kg):
        self.initial_minutes = minutes
        self.initial_weight = weight_kg
        super().__init__(parent, "训练打卡", date_iso, "保存打卡")

    def _fields(self, parent):
        self.minutes = tk.StringVar(self, str(self.initial_minutes) if self.initial_minutes else "")
        self.weight = tk.StringVar(self, str(self.initial_weight) if self.initial_weight is not None else "")
        self.note = tk.StringVar(self)
        minutes = self._row(parent, 0, "实际训练时长（分钟）",
                            ttk.Entry(parent, textvariable=self.minutes, width=28))
        self._row(parent, 1, "体重（kg，可选）", ttk.Entry(parent, textvariable=self.weight))
        self._row(parent, 2, "备注（可选）", ttk.Entry(parent, textvariable=self.note))
        minutes.selection_range(0, "end")
        return minutes

    def _read(self):
        try:
            minutes = int(self.minutes.get().strip())
        except ValueError:
            raise ValueError("实际训练时长必须是正整数。") from None
        if minutes <= 0:
            raise ValueError("实际训练时长必须是正整数。")
        raw_weight = self.weight.get().strip()
        try:
            weight = float(raw_weight) if raw_weight else None
        except ValueError:
            raise ValueError("体重必须是正数，也可以留空。") from None
        if weight is not None and (not math.isfinite(weight) or weight <= 0):
            raise ValueError("体重必须是正数，也可以留空。")
        return {"date": self.date_iso, "duration_min": minutes,
                "weight_kg": weight, "note": self.note.get().strip()}


def adjust_day(parent, date_iso, slots, equipment, location=None) -> dict | None:
    """用所选日期的时段和器械打开调整窗口，确认时返回约束和开始时间。"""
    return _AdjustDialog(parent, date_iso, slots, equipment, location).result


def choose_exercise(parent, date_iso, candidates) -> dict | None:
    """展示已经筛选的动作并返回所选字典，取消或无候选时返回 None。"""
    if not candidates:
        return None
    return _ExerciseDialog(parent, date_iso, candidates).result


def record_checkin(parent, date_iso, minutes, weight_kg) -> dict | None:
    """预填时长和当前体重，返回 CheckIn 字典，取消时返回 None。"""
    return _CheckInDialog(parent, date_iso, minutes, weight_kg).result
