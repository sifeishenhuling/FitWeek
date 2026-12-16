"""饮食与存储组的离线验收窗口。仓库根目录运行 py -m examples.diet_storage。"""

import json
import sqlite3
import sys
import tkinter as tk
from datetime import date as calendar_date, datetime
from pathlib import Path
from tkinter import messagebox, ttk

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(ROOT))

from examples.ingredient_editor import IngredientEditor
from examples.meal_targets import TargetDialog
from src import diet, meal_planner, storage
from src.models import AppState, CheckIn, PlanItem, Profile, WeekPlan

MEALS = {"早餐": "breakfast", "午餐": "lunch", "晚餐": "dinner", "加餐": "snack"}
MEAL_NAMES = {code: name for name, code in MEALS.items()}
PREFERENCES = {"杂食": "omnivore", "蛋奶素": "vegetarian", "减少主食份量": "low_carb"}
PREFERENCE_NAMES = {code: name for name, code in PREFERENCES.items()}
DEMO_DB = Path(storage.DB_PATH).with_name("diet_demo.db")


def sample_state():
    """载入团队的虚构档案，附上用于检查恢复效果的一条计划和一次打卡。"""
    path = ROOT / "docs" / "演示样例" / "样例档案.json"
    profile = Profile(**json.loads(path.read_text(encoding="utf-8")))
    monday = profile.start_date
    item = PlanItem("demo-mon", monday, "E001", "徒手深蹲", 10, "done")
    return AppState(profile=profile, plan=WeekPlan(monday, [item]),
                    checkins=[CheckIn(monday, 10, profile.weight_kg, "周一已完成")]).to_dict()


def _table(parent, columns, height):
    # 表头、滚动条和双击编辑交互改编自 Calorie Tracker 的 LogView，许可证见 docs/licenses。
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True, pady=(8, 0))
    tree = ttk.Treeview(frame, columns=[key for key, _, _ in columns], show="headings",
                        height=height, selectmode="browse")
    for key, label, width in columns:
        anchor = "e" if key in {"grams", "kcal", "protein"} else "w"
        tree.heading(key, text=label, anchor=anchor)
        tree.column(key, width=width, minwidth=55, stretch=key in {"food", "foods", "note"}, anchor=anchor)
    bar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    tree.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    return tree


def _iso_day(value):
    try:
        day = calendar_date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError("日期请填写有效的 YYYY-MM-DD。") from None
    if day.isoformat() != value:
        raise ValueError("日期请填写有效的 YYYY-MM-DD。")
    return day


class WeekMenu(tk.Toplevel):
    """显示按日期和餐次组织的食堂搭配，选中的建议可载入实际用餐编辑区。"""

    def __init__(self, parent, meals, selected_date, training_dates):
        super().__init__(parent)
        self.title("本周食堂搭配")
        self.transient(parent.winfo_toplevel())
        self.geometry("1040x660")
        self.minsize(900, 540)
        self.meals = meals
        self.page = parent
        self.training_dates = training_dates
        panel = ttk.Frame(self, padding=22)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="本周食堂搭配", style="PageTitle.TLabel").pack(anchor="w")
        ttk.Label(panel, text=f"{meals[0]['date']} 至 {meals[-1]['date']}，{parent.preference.get()}。选中餐次可载入编辑。",
                  style="Muted.TLabel").pack(anchor="w", pady=(5, 12))
        bottom = ttk.Frame(panel)
        bottom.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Button(bottom, text="载入选中餐次", style="Accent.TButton", command=self.on_use).pack(side="right")
        ttk.Button(bottom, text="关闭", command=self.destroy).pack(side="right", padx=(0, 8))
        self.description = tk.StringVar(self)
        self.guidance = tk.StringVar(self)
        ttk.Label(panel, textvariable=self.guidance, style="Muted.TLabel", wraplength=970,
                  justify="left").pack(side="bottom", fill="x", pady=(7, 0))
        ttk.Label(panel, textvariable=self.description, wraplength=970,
                  justify="left").pack(side="bottom", fill="x", pady=(10, 0))
        self.table = _table(panel, [("day", "日期", 100), ("training", "训练安排", 80),
                                    ("meal", "餐次", 62), ("foods", "食材与示例份量", 430),
                                    ("kcal", "千卡", 75), ("protein", "蛋白质（克）", 110)], 10)
        for i, meal in enumerate(meals):
            totals = diet.estimate_nutrition(meal["foods"], parent.foods)
            parts = [f"{parent.by_id[f['food_id']]['name']} {f['grams']}克" for f in meal["foods"]]
            day = meal["date"]
            self.table.insert("", "end", iid=str(i), values=(
                day, "训练日" if day in training_dates else "—", MEAL_NAMES[meal["meal_type"]],
                "、".join(parts), f"{totals['calories']:.1f}", f"{totals['protein']:.1f}"))
            if day == selected_date and meal["meal_type"] == "lunch":
                self.table.selection_set(str(i))
                self.table.see(str(i))
        self.table.bind("<<TreeviewSelect>>", self.on_select)
        self.table.bind("<Double-1>", self.on_use)
        self.table.bind("<Return>", self.on_use)
        self.on_select()
        self.grab_set()

    def on_select(self, event=None):
        """按已排训练或实际打卡显示相应的膳食参考。"""
        selected = self.table.selection()
        if not selected:
            return
        meal = self.meals[int(selected[0])]
        self.description.set(self.table.set(selected[0], "foods"))
        if meal["date"] in self.training_dates:
            self.guidance.set("训练日参考：运动后可在正常餐中搭配主食、鱼蛋奶或豆制品，并注意补水。"
                              "（澳大利亚运动营养师协会）")
        else:
            self.guidance.set("日常搭配参考：主食可轮换全谷物，蔬果、豆制品和奶类可搭配着吃。"
                              "（中国营养学会）")

    def on_use(self, event=None):
        """把所选建议载入草稿，点击主窗口的保存按钮后才登记为实际用餐。"""
        selected = self.table.selection()
        if selected:
            meal = self.meals[int(selected[0])]
            if not self.page._confirm_discard(parent=self):
                return
            self.page.date.set(meal["date"])
            self.page._editor_day = meal["date"]
            self.page.meal_type.set(MEAL_NAMES[meal["meal_type"]])
            self.page._use_suggestion(meal)
            self.page.refresh_context()
            self.destroy()


class DietPage(ttk.Frame):
    """按建议或实际进食编辑一餐，把完整状态交给 persist 保存。"""

    def __init__(self, parent, app_state, persist):
        super().__init__(parent, padding=22)
        self.state = app_state
        self.persist = persist
        self.foods = diet.load_foods()
        self.record_foods = diet.load_record_foods()
        self.by_id = {f["id"]: f for f in self.record_foods}
        self.offered_ids = {f["id"] for f in self.foods}
        self.draft = []
        self.editing = None
        profile = app_state.get("profile") or {}
        self.date = tk.StringVar(self, profile.get("start_date") or datetime.now().date().isoformat())
        self._editor_day = self.date.get()
        self.meal_type = tk.StringVar(self, "午餐")
        self._profile_preference = profile.get("diet_preference", "omnivore")
        self.preference = tk.StringVar(self, PREFERENCE_NAMES.get(self._profile_preference, "杂食"))
        self.note = tk.StringVar(self)
        self.template_key = None
        self.planner_person = {k: profile[k] for k in ("height_cm", "weight_kg", "age", "sex", "activity")
                               if profile.get(k) is not None}
        self._profile_body = {key: profile.get(key) for key in ("height_cm", "weight_kg")}
        self.planner_settings = {}
        self.active_targets = None
        self.plan_key = None
        self.variant = 0
        self._baseline = self._draft_snapshot()
        self.total = tk.StringVar(self)
        self.status = tk.StringVar(self)
        self.context = tk.StringVar(self)
        self._calendar_action = None
        self._layout()
        self.on_recommend()
        self._refresh_history()
        self.refresh_context()

    def _layout(self):
        ttk.Label(self, textvariable=self.status, style="Muted.TLabel", wraplength=1000).pack(
            side="bottom", fill="x", pady=(10, 0)
        )
        ttk.Label(self, text="饮食配餐", style="PageTitle.TLabel").pack(anchor="w")
        ttk.Label(self, text="选择一餐，调整食材与份量，保存实际用餐记录。", style="Muted.TLabel").pack(
            anchor="w", pady=(5, 15)
        )
        self.tabs = ttk.Notebook(self, style="Sub.TNotebook")
        self.tabs.pack(fill="both", expand=True)
        editor = ttk.Frame(self.tabs, padding=(0, 14, 0, 0))
        history = ttk.Frame(self.tabs, padding=(0, 14, 0, 0))
        self.tabs.add(editor, text="记录一餐")
        self.tabs.add(history, text="历史记录")
        top = ttk.Frame(editor)
        top.pack(fill="x", pady=(0, 10))
        date_entry = ttk.Entry(top, textvariable=self.date, width=12)
        for title, control in (
            ("日期", date_entry),
            ("餐次", ttk.Combobox(top, textvariable=self.meal_type, values=list(MEALS), state="readonly", width=6)),
            ("偏好", ttk.Combobox(top, textvariable=self.preference, values=list(PREFERENCES), state="readonly", width=13)),
        ):
            ttk.Label(top, text=title).pack(side="left")
            control.pack(side="left", padx=(3, 10))
            control.bind("<<ComboboxSelected>>", self.on_condition)
        date_entry.bind("<Return>", self.on_condition)
        date_entry.bind("<FocusOut>", self.on_condition)
        choose = ttk.Menubutton(top, text="搭配与目标")
        menu = tk.Menu(choose, tearoff=False)
        menu.add_command(label="设置配餐目标…", command=self.on_targets)
        menu.add_command(label="按当前条件生成", command=self.on_recommend)
        menu.add_command(label="查看本周搭配", command=self.on_week)
        menu.add_separator()
        menu.add_command(label="新建空白记录", command=self.on_new)
        choose.configure(menu=menu)
        choose.pack(side="right")

        context_row = ttk.Frame(editor)
        context_row.pack(fill="x", pady=(0, 4))
        ttk.Label(context_row, textvariable=self.context, style="Muted.TLabel", wraplength=800).pack(side="left")
        self.calendar_button = ttk.Button(context_row, text="查看训练", command=self.on_calendar)

        toolbar = ttk.Frame(editor)
        toolbar.pack(fill="x", pady=(5, 0))
        ttk.Label(toolbar, text="本餐食材", style="Section.TLabel").pack(side="left")
        ttk.Button(toolbar, text="一键配餐", command=self.on_plan).pack(side="left", padx=10)
        self.edit_button = ttk.Button(toolbar, text="编辑 / 换食材", command=self.on_ingredient)
        self.edit_button.pack(side="right")
        ttk.Button(toolbar, text="添加食材", command=self.on_add).pack(side="right", padx=6)
        memo = ttk.Frame(editor)
        memo.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Label(memo, text="用餐备注").pack(side="left")
        ttk.Entry(memo, textvariable=self.note).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(memo, text="保存本餐", style="Accent.TButton", command=self.on_save).pack(side="right")
        ttk.Label(editor, textvariable=self.total, wraplength=1000).pack(side="bottom", anchor="w", pady=(12, 0))
        self.items = _table(editor, [("food", "食材与做法", 390), ("grams", "可食部（克）", 130),
                                     ("kcal", "能量（千卡）", 130)], 5)
        self.items.bind("<Double-1>", self.on_ingredient)
        self.items.bind("<Return>", self.on_ingredient)

        ttk.Label(history, text="双击一条用餐记录即可查看或修改。").pack(anchor="w")
        self.history = _table(history, [("date", "日期", 100), ("meal", "餐次", 60),
                                      ("kcal", "估算能量（千卡）", 120), ("note", "备注", 240)], 8)
        self.history.bind("<Double-1>", self.on_edit)
        self.history.bind("<Return>", self.on_edit)

    def preference_code(self):
        """返回当前所选饮食偏好的公共编号。"""
        return PREFERENCES[self.preference.get()]

    def _draft_snapshot(self):
        return (self.meal_type.get(), self.note.get(),
                tuple((item["food_id"], item["grams"]) for item in self.draft))

    def _has_pending_changes(self):
        draft = self._draft_snapshot()
        if self.editing is not None:
            return draft != self._baseline
        return draft[1:] != self._baseline[1:] or self.active_targets is not None

    def _confirm_discard(self, *, parent=None):
        if not self._has_pending_changes():
            return True
        return messagebox.askyesno("切换用餐记录", "这餐有尚未保存的编辑。要放弃编辑并切换吗？",
                                   parent=parent if parent is not None else self)

    def _move_to_day(self, day):
        if day == self._editor_day:
            self.date.set(day)
            return True
        if not self._confirm_discard():
            self.date.set(self._editor_day)
            return False
        self._editor_day = day
        self.date.set(day)
        self.on_new()
        if self.meal_type.get() != "加餐":
            self.on_recommend()
        return True

    def _sync_profile(self):
        profile = self.state.get("profile") or {}
        preference = profile.get("diet_preference", "omnivore")
        if preference != self._profile_preference:
            use_profile_preference = self.preference_code() == self._profile_preference
            self._profile_preference = preference
            if use_profile_preference:
                self.preference.set(PREFERENCE_NAMES.get(preference, "杂食"))
                if self.date.get() == self._editor_day and self.template_key and not self._has_pending_changes():
                    self.on_recommend()

        for key, old_value in self._profile_body.items():
            value = profile.get(key)
            if value != old_value:
                if value is None:
                    self.planner_person.pop(key, None)
                else:
                    self.planner_person[key] = value
                self._profile_body[key] = value

    def _refresh_day_note(self):
        value = self.date.get()
        try:
            day = _iso_day(value)
        except ValueError as error:
            self.context.set(str(error))
            self.calendar_button.state(["disabled"])
            return
        self.calendar_button.state(["!disabled"])
        checkin = next((entry for entry in self.state.get("checkins", []) if entry["date"] == value), None)
        if checkin is not None:
            self.context.set(f"已打卡 · 实际训练 {checkin['duration_min']} 分钟")
            return
        plan = self.state.get("plan") or {}
        items = [item for item in plan.get("items", []) if item["date"] == value]
        active = [item for item in items if item["status"] in {"planned", "rescheduled", "done"}]
        if active:
            minutes = sum(item["duration_min"] for item in active)
            label = "训练已完成" if all(item["status"] == "done" for item in active) else "训练日"
            self.context.set(f"{label} · 预计 {minutes} 分钟")
        elif any(item["status"] == "pending" for item in items):
            self.context.set("训练待安排")
        elif self._plan_start_for_day(day):
            self.context.set("休息日")
        else:
            self.context.set("当日暂无训练计划")

    def _plan_start_for_day(self, day):
        start = (self.state.get("plan") or {}).get("start_date")
        try:
            return start if 0 <= (day - _iso_day(start)).days < 7 else None
        except ValueError:
            return None

    def reset_view(self):
        """外部整体重置后清空草稿、历史显示与编辑状态，回到初始配餐建议。"""
        self.editing = None
        self.template_key = None
        self.plan_key = self.active_targets = None
        self.planner_settings = {}
        self.variant = 0
        self.draft = []
        self.note.set("")
        profile = self.state.get("profile") or {}
        today = profile.get("start_date") or datetime.now().date().isoformat()
        self.date.set(today)
        self._editor_day = today
        self._profile_preference = profile.get("diet_preference", "omnivore")
        self.preference.set(PREFERENCE_NAMES.get(self._profile_preference, "杂食"))
        self._baseline = self._draft_snapshot()
        self.tabs.select(0)
        self.on_recommend()
        self._refresh_history()
        self.refresh_context()
        self.status.set("已恢复到初始状态，可重新为一餐搭配食材。")

    def refresh_context(self, *, day=None) -> bool:
        """同步档案与训练状态。显式切换日期时保护未保存的编辑。"""
        if day is not None:
            try:
                _iso_day(day)
            except ValueError as error:
                self.status.set(str(error))
                return False
            if not self._move_to_day(day):
                return False
            self.tabs.select(0)
        self._sync_profile()
        self._refresh_day_note()
        return True

    def set_calendar_action(self, callback):
        """启用查看训练入口，回调接收本餐日期。"""
        self._calendar_action = callback
        if callback is None:
            self.calendar_button.pack_forget()
        else:
            self.calendar_button.pack(side="right")

    def on_calendar(self):
        """通过主窗口定位当前日期的周历。"""
        try:
            day = _iso_day(self.date.get()).isoformat()
        except ValueError as error:
            self.status.set(str(error))
            return False
        if self._calendar_action is None:
            return False
        result = self._calendar_action(day)
        if result is False:
            self.status.set("这个日期不在当前训练周内。")
        return result

    def on_condition(self, event=None):
        """只有正在浏览原始建议时才自动刷新，手动编辑的草稿由用户保存。"""
        try:
            day = _iso_day(self.date.get()).isoformat()
        except ValueError:
            self._refresh_day_note()
            return
        if day != self._editor_day:
            self.refresh_context(day=day)
            return
        self._refresh_day_note()
        current = (self.date.get(), self.meal_type.get(), self.preference.get())
        if self.template_key and self.template_key != current and self.note.get() == self.template_note:
            if self.active_targets and self._settings_ready():
                try:
                    self.generate_plan(self._settings(), variant=0)
                except ValueError as error:
                    self.status.set(str(error))
            elif self.meal_type.get() == "加餐":
                self.on_new()
            else:
                self.on_recommend()
        elif self.active_targets and self.plan_key != current:
            self.active_targets = None
            self.plan_key = None
            if self.note.get() == self.template_note:
                self.note.set("")
            self._refresh_draft()
            self.status.set("已保留手动编辑的食材。点击一键配餐可按新条件重新搭配。")

    def _settings(self):
        meal = MEALS[self.meal_type.get()]
        settings = self.planner_settings.get(meal, {"mode": "manual" if meal == "snack" else "auto"})
        return dict(settings, person=self.planner_person)

    def _settings_ready(self):
        settings = self._settings()
        try:
            self.resolve_targets(settings)
        except ValueError:
            return False
        return True

    def resolve_targets(self, settings):
        return meal_planner.meal_targets(MEALS[self.meal_type.get()], self.preference_code(),
                   demographics=settings["person"] if settings["mode"] == "auto" else None,
                   carb=settings.get("carb"), protein=settings.get("protein"))

    def on_targets(self):
        return TargetDialog(self, self._settings())

    def on_plan(self):
        if not self._settings_ready():
            return self.on_targets()
        key = (self.date.get(), self.meal_type.get(), self.preference.get())
        try:
            self.generate_plan(self._settings(), variant=self.variant + 1 if key == self.plan_key else 0)
        except ValueError as error:
            self.status.set(str(error))

    def generate_plan(self, settings, variant):
        targets = self.resolve_targets(settings)
        meal = MEALS[self.meal_type.get()]
        chosen, within = meal_planner.plan_meal(self.foods, self.date.get(), meal,
                                                self.preference_code(), targets, variant)
        if settings["mode"] == "auto":
            self.planner_person = settings["person"].copy()
        self.planner_settings[meal] = {k: settings.get(k, "") for k in ("mode", "carb", "protein")}
        self._use_suggestion(chosen, targets)
        self.plan_key, self.variant = self.template_key, variant
        message = "已生成本餐。" if within else "常见份量内未能同时满足所设目标，已列出近似搭配。"
        self.status.set(message + " 双击食材可调整，再点一键配餐可重选搭配。")

    def _refresh_draft(self, select=None):
        self.items.delete(*self.items.get_children())
        for item in self.draft:
            fid = item["food_id"]
            kcal = diet.estimate_nutrition([item], self.record_foods)["calories"]
            self.items.insert("", "end", iid=fid, values=(self.by_id[fid]["name"], item["grams"], f"{kcal:.1f}"))
        if self.draft:
            self.items.selection_set(select or self.draft[0]["food_id"])
            self.edit_button.state(["!disabled"])
        else:
            self.edit_button.state(["disabled"])
        values = diet.estimate_nutrition(self.draft, self.record_foods)
        summary = ("估算合计   {calories:.1f} 千卡     蛋白质 {protein:.1f} 克     "
                   "碳水 {carb:.1f} 克     脂肪 {fat:.1f} 克".format(**values))
        if self.active_targets:
            comparisons = []
            for key, label in (("carb", "碳水"), ("protein", "蛋白质")):
                if key in self.active_targets["grams"]:
                    target = self.active_targets["grams"][key]
                    comparisons.append(f"{label} {target:g} 克（差 {values[key] - target:+.1f} 克）")
            if "meal_kcal" in self.active_targets:
                comparisons.append(f"能量 {self.active_targets['meal_kcal']} 千卡")
            summary += "\n本餐目标   " + "    ".join(comparisons)
        self.total.set(summary)

    def _refresh_history(self):
        self.history.delete(*self.history.get_children())
        for i, record in enumerate(self.state["diet_records"]):
            kcal = diet.estimate_nutrition(record["foods"], self.record_foods)["calories"]
            self.history.insert("", "end", iid=str(i), values=(record["date"], MEAL_NAMES[record["meal_type"]],
                                                             f"{kcal:.1f}", record.get("note", "")))

    def on_new(self):
        """清空编辑区，开始一条实际饮食记录。"""
        self.editing = None
        self.template_key = None
        self.plan_key = self.active_targets = None
        self.draft = []
        self.note.set("")
        self._baseline = self._draft_snapshot()
        self.status.set("正在新建记录。可添加实际吃过的食物，或载入食堂搭配。")
        self._refresh_draft()

    def on_recommend(self):
        """用指定日期、餐次和偏好生成一条可编辑的新搭配。"""
        try:
            meals = diet.recommend_meals({"diet_preference": PREFERENCES[self.preference.get()]},
                                         self.foods, self.date.get())
            chosen = next((m for m in meals if m["meal_type"] == MEALS[self.meal_type.get()]), None)
            if chosen is None:
                raise ValueError("本餐次没有建议搭配，可新建空白记录后添加食物。")
        except ValueError as error:
            self.status.set(str(error))
            return
        self._use_suggestion(chosen)

    def _use_suggestion(self, chosen, targets=None):
        self.editing = None
        self.plan_key = None
        self.active_targets = targets
        self.draft = chosen["foods"]
        self.template_key = (self.date.get(), self.meal_type.get(), self.preference.get())
        self.template_note = chosen["note"]
        self.note.set(chosen["note"])
        self._baseline = self._draft_snapshot()
        self.status.set("选中食材可改份量或替换，确认后保存本餐。")
        self._refresh_draft()

    def on_week(self):
        """预览所选日期所在周的食堂搭配及已知训练日。"""
        try:
            day = _iso_day(self.date.get())
            meals = diet.recommend_week({"diet_preference": PREFERENCES[self.preference.get()]},
                                        self.foods, day.isoformat(), start_date=self._plan_start_for_day(day))
        except ValueError as error:
            self.status.set(str(error))
            return
        plan = self.state.get("plan") or {}
        dates = {item["date"] for item in plan.get("items", [])
                 if item.get("status") in ("planned", "done", "rescheduled") and item.get("duration_min", 0) > 0}
        dates.update(c["date"] for c in self.state.get("checkins", []) if c.get("duration_min", 0) > 0)
        return WeekMenu(self, meals, self.date.get(), dates)

    def on_ingredient(self, event=None):
        """打开选中食材的份量与替换窗口。"""
        selected = self.items.selection()
        if selected:
            return IngredientEditor(self, selected[0])

    def on_add(self):
        """打开食材选择窗口。"""
        return IngredientEditor(self)

    def apply_ingredient(self, old_id, portion):
        """验证新草稿后一次更新，手动录入的实际克数优先。"""
        draft = []
        replaced = False
        for item in self.draft:
            if item["food_id"] == old_id:
                if portion:
                    draft.append(portion.copy())
                replaced = True
            else:
                draft.append(item.copy())
        if portion and not replaced:
            existing = next((f for f in draft if f["food_id"] == portion["food_id"]), None)
            if existing:
                existing["grams"] += portion["grams"]
            else:
                draft.append(portion.copy())
        diet.estimate_nutrition(draft, self.record_foods)
        self.draft = draft
        self.template_key = None
        self._refresh_draft(portion["food_id"] if portion else None)
        self.status.set("本餐草稿已更新，保存后可在历史记录中查看。")

    def on_edit(self, event=None):
        """把选中的已保存记录复制到编辑区。"""
        selected = self.history.selection()
        if not selected:
            return
        if not self._confirm_discard():
            return
        self.tabs.select(0)
        self.template_key = None
        self.plan_key = self.active_targets = None
        self.editing = int(selected[0])
        record = self.state["diet_records"][self.editing]
        self.date.set(record["date"])
        self._editor_day = record["date"]
        self.meal_type.set(next(name for name, code in MEALS.items() if code == record["meal_type"]))
        # 旧记录可能把同一种食物分多次记入，编辑时按同一食物汇总克数。
        portions = {}
        for item in record["foods"]:
            fid = item["food_id"]
            portions[fid] = portions.get(fid, 0) + item["grams"]
        self.draft = [{"food_id": fid, "grams": grams} for fid, grams in portions.items()]
        self.note.set(record.get("note", ""))
        self._baseline = self._draft_snapshot()
        self.status.set("正在编辑所选记录，保存后会更新原记录。")
        self._refresh_draft()
        self.refresh_context()

    def on_save(self):
        """校验一条实际记录，整份状态写盘成功后再更新界面。"""
        if self.date.get() != self._editor_day:
            self.on_condition()
            return
        try:
            record = diet.make_diet_record(self.date.get(), MEALS[self.meal_type.get()],
                                           self.draft, self.note.get(), self.record_foods)
            records = list(self.state["diet_records"])
            idx = self.editing
            if idx is None:
                idx = len(records)
                records.append(record)
            else:
                records[idx] = record
            updated = dict(self.state, diet_records=records,
                           last_saved=datetime.now().astimezone().isoformat(timespec="seconds"))
            self.persist(updated)
        except (ValueError, sqlite3.Error, OSError) as error:
            self.status.set(f"保存失败，当前编辑仍保留。{error}")
            return
        self.state.update(updated)
        self.editing = idx
        self.template_key = None
        self._baseline = self._draft_snapshot()
        self._refresh_history()
        self.history.selection_set(str(idx))
        self.status.set("已保存。打开“历史记录”可查看这餐的食材和克数。")


def build(parent, app_state, *, persist=storage.save_state):
    """从完整 AppState 字典构建饮食页面；persist 接收更新后的整个状态。"""
    return DietPage(parent, app_state, persist)


def open_demo(db_path=DEMO_DB):
    """打开独立演示库，首次运行时使用小组样例；返回窗口和饮食页。"""
    state = storage.load_state(db_path)
    if state is None:
        state = sample_state()
    root = tk.Tk()
    from src.ui.theme import configure
    configure(root)
    root.title("FitWeek - 饮食示例")
    root.geometry("1060x720")
    root.minsize(900, 600)
    profile = state["profile"] or {}
    items = (state["plan"] or {}).get("items", [])
    checks = state["checkins"]
    sample = f"演示档案  {profile.get('name', '未填写')}    训练表  {len(items)} 项"
    if items and items[0]["status"] == "done":
        sample += f"（{items[0]['name']}已完成）"
    if checks:
        sample += f"    打卡  {checks[0]['date']} · {checks[0]['duration_min']} 分钟"
    ttk.Label(root, text=sample, padding=(12, 8)).pack(anchor="w")
    page = build(root, state, persist=lambda updated: storage.save_state(updated, db_path))
    page.pack(fill="both", expand=True)
    return root, page


if __name__ == "__main__":
    try:
        window, _page = open_demo()
    except (sqlite3.Error, OSError, ValueError) as exc:
        messagebox.showerror("打开饮食演示失败", str(exc))
    else:
        window.mainloop()
