"""显示七天训练周历，并将训练操作与查看配餐交给主窗口。"""

from collections import Counter
from datetime import date, timedelta
import tkinter as tk
from tkinter import ttk


WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
STATUS_LABELS = {
    "planned": "待训练",
    "rescheduled": "已调整",
    "pending": "待安排",
    "done": "已完成",
}
EDITABLE = {"planned", "rescheduled"}


class CalendarPage(ttk.Frame):
    """可选择日期并查看当日动作与打卡记录的周历页面。"""

    def __init__(self, parent):
        super().__init__(parent, style="Surface.TFrame", padding=22)
        self._days = ()
        self._items_by_day = {}
        self._checkins_by_day = {}
        self._meal_counts = Counter()
        self._selected_day = None
        self._day_items = []
        self._day_choice = tk.StringVar(self)
        self._on_adjust = self._on_replace = self._on_checkin = self._on_meal = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)

        intro = ttk.Frame(self)
        intro.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        ttk.Label(intro, text="训练周历", style="PageTitle.TLabel").pack(side="left")
        ttk.Label(intro, text="选择一天，查看动作、调整安排或完成打卡。",
                  style="Muted.TLabel").pack(side="left", padx=(20, 0))

        self._week = ttk.LabelFrame(self, text="七天训练表", padding=(10, 10))
        self._week.grid(row=1, column=0, sticky="ew", pady=(0, 18))
        self._week.columnconfigure(0, weight=1)
        self._empty = ttk.Label(self._week, padding=(2, 6))
        self._empty.grid(row=0, column=0, sticky="ew")

        self._cards = ttk.Frame(self._week)
        self._cards.grid(row=0, column=0, sticky="ew")
        self._buttons = []
        for index in range(7):
            self._cards.columnconfigure(index, weight=1, uniform="day")
            button = ttk.Radiobutton(
                self._cards, variable=self._day_choice, command=self._select_day, style="Day.TRadiobutton",
            )
            button.grid(row=0, column=index, sticky="ew", padx=(0 if index == 0 else 4, 0))
            self._buttons.append(button)

        heading = ttk.Frame(self, style="Surface.TFrame")
        heading.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        self._day_label = ttk.Label(heading, style="Section.TLabel")
        self._day_label.pack(side="left")
        actions = ttk.Frame(self)
        actions.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        self._replace = ttk.Button(actions, text="替换选中动作", command=self._replace_item)
        self._replace.pack(side="left")
        self._adjust = ttk.Button(actions, text="调整时间与器械", command=self._adjust_day)
        self._adjust.pack(side="left", padx=(8, 0))
        self._meal = ttk.Button(actions, text="查看当日配餐", command=self._show_meal)
        self._meal.pack(side="right")
        self._checkin = ttk.Button(
            actions, text="完成训练并打卡", style="Accent.TButton", command=self._checkin_day,
        )
        self._checkin.pack(side="right", padx=(0, 8))

        table_frame = ttk.Frame(self, style="Surface.TFrame")
        table_frame.grid(row=4, column=0, sticky="nsew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self._table = ttk.Treeview(
            table_frame, columns=("name", "minutes", "status"), show="headings",
            selectmode="browse", height=4,
        )
        self._table.heading("name", text="动作", anchor="w")
        self._table.heading("minutes", text="预计用时", anchor="center")
        self._table.heading("status", text="状态", anchor="center")
        self._table.column("name", width=460, minwidth=100)
        self._table.column("minutes", width=102, anchor="center", stretch=False)
        self._table.column("status", width=96, anchor="center", stretch=False)
        self._table.grid(row=0, column=0, sticky="nsew")
        self._table_scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self._table.yview)
        self._table_scrollbar.grid(row=0, column=1, sticky="ns")
        self._table.configure(yscrollcommand=self._table_scrollbar.set)
        self._table.bind("<<TreeviewSelect>>", self._show_selected_item)
        self._empty_day = ttk.Label(table_frame, style="Muted.TLabel", anchor="center", justify="center", padding=24)

        self._details = ttk.Frame(self, style="Surface.TFrame")
        self._details.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        self._details.columnconfigure(0, weight=1)
        style = ttk.Style(self)
        self._notes = tk.Text(
            self._details, height=3, width=1, padx=10, pady=8, wrap="word",
            font="TkDefaultFont", relief="flat", borderwidth=0, state="disabled",
        )
        for option, value in (("foreground", style.lookup("Treeview", "foreground")),
                              ("background", style.lookup("Treeview", "fieldbackground"))):
            if value:
                self._notes.configure(**{option: value})
        self._notes.grid(row=0, column=0, sticky="ew")
        note_scrollbar = ttk.Scrollbar(self._details, command=self._notes.yview, orient="vertical")
        note_scrollbar.grid(row=0, column=1, sticky="ns")
        self._notes.configure(yscrollcommand=note_scrollbar.set)

    def set_actions(self, on_adjust, on_replace, on_checkin, on_meal=None):
        """注册调时、换动作、打卡与可选配餐回调，换动作另接收动作 ID。"""
        self._on_adjust, self._on_replace, self._on_checkin = on_adjust, on_replace, on_checkin
        self._on_meal = on_meal
        self._update_actions()

    @property
    def selected_date(self) -> str | None:
        """返回当前选中的 ISO 日期，当前无周计划时返回 None。"""
        return self._selected_day

    def select_date(self, day: str) -> bool:
        """选择当周的 ISO 日期，成功返回 True，周外日期保留当前选择。"""
        if not any(current.isoformat() == day for current in self._days):
            return False
        self._selected_day = day
        self._day_choice.set(day)
        self._render_day()
        return True

    def render(self, app_state):
        """从 AppState 字典显示当周计划，尽量保留当前选中的日期。"""
        state = app_state or {}
        plan = state.get("plan")
        self._items_by_day = {}
        self._checkins_by_day = {entry["date"]: entry for entry in state.get("checkins", [])}
        self._meal_counts = Counter(entry["date"] for entry in state.get("diet_records", []))
        tip = "保存个人档案后生成七天计划，即可在这里查看和调整训练。"
        self._days = ()
        if plan:
            try:
                start = date.fromisoformat(plan["start_date"])
                self._days = tuple(start + timedelta(days=offset) for offset in range(7))
            except (KeyError, TypeError, ValueError, OverflowError):
                tip = "训练计划的起始日期无效，请在个人档案中重新生成。"

        if not self._days:
            self._week.configure(text="七天训练表")
            self._selected_day = None
            self._day_choice.set("")
            self._cards.grid_remove()
            self._empty.configure(text=tip)
            self._empty.grid()
            self._render_day()
            return

        for item in plan["items"]:
            self._items_by_day.setdefault(item["date"], []).append(item)
        self._week.configure(text=f"七天训练表  {self._days[0]:%Y.%m.%d} 至 {self._days[-1]:%Y.%m.%d}")
        self._cards.grid()
        self._empty.grid_remove()
        dates = [day.isoformat() for day in self._days]
        selected = self._selected_day
        if selected not in dates:
            selected = next((day for day in dates if self._items_by_day.get(day)), dates[0])
        self._render_cards()
        self.select_date(selected)

    def _select_day(self):
        self.select_date(self._day_choice.get())

    def _render_cards(self):
        today = date.today()
        for day, button in zip(self._days, self._buttons):
            day_key = day.isoformat()
            items = self._items_by_day.get(day_key, ())
            statuses = {item["status"] for item in items}
            scheduled = [item for item in items if item["status"] != "pending"]
            if day_key in self._checkins_by_day:
                state = "已打卡"
            elif "pending" in statuses:
                state = "待安排"
            elif statuses == {"done"}:
                state = "已完成"
            elif "rescheduled" in statuses:
                state = "已调整"
            else:
                state = "待训练" if items else "休息日"
            if day == today:
                state += " · 今天"
            summary = ""
            if scheduled:
                minutes = sum(item["duration_min"] for item in scheduled)
                summary = f"{minutes} 分钟"
            button.configure(
                text=f"{WEEKDAYS[day.weekday()]}  {day:%m.%d}\n{state}\n{summary}",
                value=day_key,
            )

    def _render_day(self):
        selected = self._selected_item()
        self._day_items = self._items_by_day.get(self._selected_day, [])
        self._table.delete(*self._table.get_children())
        day = self._selected_day
        if not day:
            heading = "当日训练"
        else:
            current = date.fromisoformat(day)
            heading = f"{current.month}月{current.day}日 · {WEEKDAYS[current.weekday()]}"
            if not self._day_items and day not in self._checkins_by_day:
                heading += " · 休息日"
            if self._meal_counts[day]:
                heading += f" · 已记 {self._meal_counts[day]} 餐"
        self._day_label.configure(text=heading)

        row_to_select = "0"
        for index, item in enumerate(self._day_items):
            status = item["status"]
            minutes = "—" if status == "pending" else f"{item['duration_min']} 分钟"
            self._table.insert(
                "", "end", iid=str(index),
                values=(item["name"], minutes, STATUS_LABELS.get(status, status)),
            )
            if selected and (item["id"], item["date"]) == (selected["id"], selected["date"]):
                row_to_select = str(index)
        if self._day_items:
            self._empty_day.grid_remove()
            self._table.grid()
            self._table_scrollbar.grid()
            self._table.selection_set(row_to_select)
            self._table.focus(row_to_select)
        else:
            self._table.grid_remove()
            self._table_scrollbar.grid_remove()
            self._empty_day.configure(text=("这是休息日，暂无训练动作。\n可以查看当天配餐或选择其他日期。"
                                            if day else "先在个人档案中生成七天计划。"))
            self._empty_day.grid(row=0, column=0, sticky="nsew")
        self._show_selected_item()

    def _selected_item(self):
        selection = self._table.selection()
        return self._day_items[int(selection[0])] if selection else None

    def _show_selected_item(self, _event=None):
        item = self._selected_item()
        lines = []
        if item:
            item_note = item.get("note")
            if item_note:
                lines.append(f"{item['name']} · {item_note}")
            elif len(item["name"]) > 24:
                lines.append(item["name"])
        entry = self._checkins_by_day.get(self._selected_day)
        if entry is not None:
            metrics = [f"已打卡 · 实际训练 {entry['duration_min']} 分钟"]
            if entry.get("weight_kg") is not None:
                metrics.append(f"体重 {entry['weight_kg']:g} kg")
            if entry.get("note"):
                metrics.append(entry["note"])
            lines.insert(0, " · ".join(metrics))
        self._notes.configure(state="normal")
        self._notes.delete("1.0", "end")
        self._notes.insert("1.0", "\n".join(lines))
        self._notes.configure(state="disabled")
        if lines:
            self._details.grid()
        else:
            self._details.grid_remove()
        self._update_actions()

    def _update_actions(self):
        item = self._selected_item()
        statuses = {entry["status"] for entry in self._day_items}
        selected = self._selected_day is not None
        checked_in = self._selected_day in self._checkins_by_day or statuses == {"done"}
        available = selected and not checked_in
        can_adjust = available and bool(statuses - {"done"})
        self._adjust.state(["!disabled" if can_adjust and self._on_adjust else "disabled"])
        can_checkin = available and bool(statuses & EDITABLE)
        self._checkin.state(["!disabled" if can_checkin and self._on_checkin else "disabled"])
        can_replace = available and item is not None and item["status"] in EDITABLE
        self._replace.state(["!disabled" if can_replace and self._on_replace else "disabled"])
        self._meal.state(["!disabled" if selected and self._on_meal else "disabled"])

    def _adjust_day(self):
        self._on_adjust(self._selected_day)

    def _replace_item(self):
        self._on_replace(self._selected_day, self._selected_item()["id"])

    def _checkin_day(self):
        self._on_checkin(self._selected_day)

    def _show_meal(self):
        self._on_meal(self._selected_day)


def build(parent, app_state):
    """从给定状态构建周历页面，返回可嵌入父窗口的 ttk.Frame。"""
    page = CalendarPage(parent)
    page.render(app_state)
    return page
