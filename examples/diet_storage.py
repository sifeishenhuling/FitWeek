"""饮食与存储组的离线验收窗口。仓库根目录运行 py -m examples.diet_storage。"""

import json
import sqlite3
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(ROOT))

from src import diet, storage
from src.models import AppState, CheckIn, PlanItem, Profile, WeekPlan

MEALS = {"早餐": "breakfast", "午餐": "lunch", "晚餐": "dinner", "加餐": "snack"}
MEAL_NAMES = {code: name for name, code in MEALS.items()}
PREFERENCES = {"杂食": "omnivore", "蛋奶素": "vegetarian", "减少主食份量": "low_carb"}
DEMO_DB = ROOT / "src" / "data" / "diet_demo.db"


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
    frame.pack(fill="both", expand=True, pady=4)
    tree = ttk.Treeview(frame, columns=[key for key, _, _ in columns], show="headings",
                        height=height, selectmode="browse")
    for key, label, width in columns:
        tree.heading(key, text=label)
        tree.column(key, width=width, minwidth=45, stretch=True)
    bar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    tree.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    return tree


class WeekMenu(tk.Toplevel):
    """显示按日期和餐次组织的食堂搭配，选中的建议可载入实际用餐编辑区。"""

    def __init__(self, parent, meals, selected_date, training_dates):
        super().__init__(parent)
        self.title("本周食堂搭配")
        self.transient(parent.winfo_toplevel())
        self.meals = meals
        self.page = parent
        self.training_dates = training_dates
        panel = ttk.Frame(self, padding=10)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text=f"{meals[0]['date']} 至 {meals[-1]['date']}　　{parent.preference.get()}").pack(anchor="w")
        self.table = _table(panel, [("day", "日期", 92), ("training", "训练安排", 70),
                                    ("meal", "餐次", 50), ("foods", "食材与示例份量", 430),
                                    ("kcal", "千卡", 55), ("protein", "蛋白质（克）", 86)], 13)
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
        self.description = tk.StringVar(self)
        ttk.Label(panel, textvariable=self.description, wraplength=730).pack(anchor="w", pady=(5, 0))
        self.guidance = tk.StringVar(self)
        ttk.Label(panel, textvariable=self.guidance, wraplength=730).pack(anchor="w", pady=5)
        ttk.Button(panel, text="载入选中餐次", command=self.on_use).pack(anchor="e")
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
            self.page.date.set(meal["date"])
            self.page.meal_type.set(MEAL_NAMES[meal["meal_type"]])
            self.page._use_suggestion(meal)
            self.destroy()


class DietPage(ttk.Frame):
    """按建议或实际进食编辑一餐，把完整状态交给 persist 保存。"""

    def __init__(self, parent, app_state, persist):
        super().__init__(parent, padding=12)
        self.state = app_state
        self.persist = persist
        self.foods = diet.load_foods()
        self.record_foods = diet.load_record_foods()
        self.by_id = {f["id"]: f for f in self.record_foods}
        self.by_name = {f["name"]: f["id"] for f in self.foods}
        self.offered_ids = set(self.by_name.values())
        self.draft = []
        self.editing = None
        profile = app_state.get("profile") or {}
        self.date = tk.StringVar(self, profile.get("start_date") or datetime.now().date().isoformat())
        self.meal_type = tk.StringVar(self, "午餐")
        preference = profile.get("diet_preference", "omnivore")
        self.preference = tk.StringVar(self, next((k for k, v in PREFERENCES.items() if v == preference), "杂食"))
        self.note = tk.StringVar(self)
        self.grams = tk.StringVar(self, "100")
        self.total = tk.StringVar(self)
        self.status = tk.StringVar(self)
        self._layout()
        self._refresh_draft()
        self._refresh_history()

    def _layout(self):
        top = ttk.Frame(self)
        top.pack(fill="x")
        for title, control in (
            ("日期", ttk.Entry(top, textvariable=self.date, width=12)),
            ("餐次", ttk.Combobox(top, textvariable=self.meal_type, values=list(MEALS), state="readonly", width=6)),
            ("选餐偏好", ttk.Combobox(top, textvariable=self.preference, values=list(PREFERENCES), state="readonly", width=14)),
        ):
            ttk.Label(top, text=title).pack(side="left")
            control.pack(side="left", padx=(3, 12))
        ttk.Button(top, text="载入食堂搭配", command=self.on_recommend).pack(side="left")
        ttk.Button(top, text="本周搭配", command=self.on_week).pack(side="left", padx=3)
        ttk.Button(top, text="新建空白记录", command=self.on_new).pack(side="left", padx=6)
        edit = ttk.LabelFrame(self, text="这一餐实际吃了什么", padding=8)
        edit.pack(fill="both", expand=True, pady=(10, 4))
        self.items = _table(edit, [("food", "食物与做法", 300), ("grams", "可食部（克）", 90)], 5)
        self.items.bind("<<TreeviewSelect>>", self.on_select)
        self.preference.trace_add("write", lambda *_: self.on_select())
        row = ttk.Frame(edit)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="克数").pack(side="left")
        ttk.Entry(row, textvariable=self.grams, width=7).pack(side="left", padx=4)
        ttk.Button(row, text="更新选中项份量", command=self.on_portion).pack(side="left")
        ttk.Button(row, text="移除选中项", command=self.on_remove).pack(side="left", padx=4)
        self.replacement = ttk.Combobox(row, state="readonly", width=25)
        self.replacement.pack(side="left", padx=(12, 4))
        ttk.Button(row, text="按偏好替换", command=self.on_replace).pack(side="left")
        add = ttk.Frame(edit)
        add.pack(fill="x", pady=3)
        self.extra = ttk.Combobox(add, values=list(self.by_name), state="readonly", width=30)
        self.extra.pack(side="left")
        ttk.Button(add, text="按上方克数添加食物", command=self.on_add).pack(side="left", padx=4)
        ttk.Label(edit, textvariable=self.total).pack(anchor="w", pady=6)
        memo = ttk.Frame(edit)
        memo.pack(fill="x")
        ttk.Label(memo, text="用餐备注").pack(side="left")
        ttk.Entry(memo, textvariable=self.note).pack(side="left", fill="x", expand=True, padx=5)
        ttk.Button(memo, text="保存这条记录", command=self.on_save).pack(side="right")
        history = ttk.LabelFrame(self, text="已保存的记录（双击编辑）", padding=8)
        history.pack(fill="both", expand=True)
        self.history = _table(history, [("date", "日期", 100), ("meal", "餐次", 60),
                                      ("kcal", "估算能量（千卡）", 120), ("note", "备注", 240)], 4)
        self.history.bind("<Double-1>", self.on_edit)
        self.history.bind("<Return>", self.on_edit)
        ttk.Label(self, textvariable=self.status, wraplength=780).pack(anchor="w", pady=(4, 0))

    def _refresh_draft(self, select=None):
        self.items.delete(*self.items.get_children())
        for item in self.draft:
            fid = item["food_id"]
            self.items.insert("", "end", iid=fid, values=(self.by_id[fid]["name"], item["grams"]))
        if select is not None:
            self.items.selection_set(select)
        self.on_select()
        values = diet.estimate_nutrition(self.draft, self.record_foods)
        self.total.set("估算合计   {calories:.1f} 千卡     蛋白质 {protein:.1f} 克     "
                       "碳水 {carb:.1f} 克     脂肪 {fat:.1f} 克".format(**values))

    def _refresh_history(self):
        self.history.delete(*self.history.get_children())
        for i, record in enumerate(self.state["diet_records"]):
            kcal = diet.estimate_nutrition(record["foods"], self.record_foods)["calories"]
            self.history.insert("", "end", iid=str(i), values=(record["date"], MEAL_NAMES[record["meal_type"]],
                                                             f"{kcal:.1f}", record.get("note", "")))

    def on_new(self):
        """清空编辑区，开始一条实际饮食记录。"""
        self.editing = None
        self.draft = []
        self.note.set("")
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

    def _use_suggestion(self, chosen):
        self.editing = None
        self.draft = chosen["foods"]
        self.note.set(chosen["note"])
        self.status.set("已载入建议。请按实际用餐修改食物和可食部克数，然后保存。")
        self._refresh_draft()

    def on_week(self):
        """预览所选日期所在周的食堂搭配及已知训练日。"""
        try:
            meals = diet.recommend_week({"diet_preference": PREFERENCES[self.preference.get()]},
                                        self.foods, self.date.get())
        except ValueError as error:
            self.status.set(str(error))
            return
        plan = self.state.get("plan") or {}
        dates = {item["date"] for item in plan.get("items", [])
                 if item.get("status") in ("planned", "done", "rescheduled") and item.get("duration_min", 0) > 0}
        dates.update(c["date"] for c in self.state.get("checkins", []) if c.get("duration_min", 0) > 0)
        return WeekMenu(self, meals, self.date.get(), dates)

    def on_select(self, event=None):
        """按当前偏好列出选中食材的同类替换项。"""
        selection = self.items.selection()
        names = []
        if selection:
            fid = selection[0]
            self.grams.set(str(next(item["grams"] for item in self.draft if item["food_id"] == fid)))
            options = diet.list_substitutes({"diet_preference": PREFERENCES[self.preference.get()]},
                                             {"foods": self.draft}, fid, self.record_foods)
            names = [f["name"] for f in options if f["id"] in self.offered_ids]
        self.replacement.configure(values=names)
        self.replacement.set(names[0] if names else "")

    def on_replace(self):
        """按原份量替换选中食材，再次估算营养。"""
        selected = self.items.selection()
        new_id = self.by_name.get(self.replacement.get())
        if not selected or not new_id:
            self.status.set("请在表格中选择有同类替换项的食材。")
            return
        updated = diet.substitute_food({"foods": self.draft}, selected[0], new_id, self.record_foods)
        self.draft = updated["foods"]
        self._refresh_draft(new_id)
        self.status.set("已按原克数替换食材，并更新了营养合计。")

    def _set_grams(self, fid, add):
        try:
            grams = int(self.grams.get())
            if grams <= 0:
                raise ValueError
        except ValueError:
            self.status.set("食物克数必须是正整数。")
            return
        updated = [item.copy() for item in self.draft]
        for item in updated:
            if item["food_id"] == fid:
                item["grams"] = item["grams"] + grams if add else grams
                break
        else:
            updated.append({"food_id": fid, "grams": grams})
        try:
            diet.estimate_nutrition(updated, self.record_foods)
        except ValueError as error:
            self.status.set(str(error))
            return
        self.draft = updated
        self._refresh_draft(fid)

    def on_portion(self):
        """按输入的克数更正表中选中食物的份量。"""
        selected = self.items.selection()
        if selected:
            self._set_grams(selected[0], False)
        else:
            self.status.set("请先在表格中选择要更新的食物。")

    def on_add(self):
        """按实际摄入添加所选食物。"""
        fid = self.by_name.get(self.extra.get())
        if fid:
            self._set_grams(fid, True)
        else:
            self.status.set("请先在添加栏中选择食物。")

    def on_remove(self):
        """从当前草稿中移除选中食物。"""
        selected = self.items.selection()
        if selected:
            self.draft = [item for item in self.draft if item["food_id"] != selected[0]]
            self._refresh_draft()

    def on_edit(self, event=None):
        """把选中的已保存记录复制到编辑区。"""
        selected = self.history.selection()
        if not selected:
            return
        self.editing = int(selected[0])
        record = self.state["diet_records"][self.editing]
        self.date.set(record["date"])
        self.meal_type.set(next(name for name, code in MEALS.items() if code == record["meal_type"]))
        # 旧记录可能把同一种食物分多次记入，编辑时按同一食物汇总克数。
        portions = {}
        for item in record["foods"]:
            fid = item["food_id"]
            portions[fid] = portions.get(fid, 0) + item["grams"]
        self.draft = [{"food_id": fid, "grams": grams} for fid, grams in portions.items()]
        self.note.set(record.get("note", ""))
        self.status.set("正在编辑所选记录，保存后会更新原记录。")
        self._refresh_draft()

    def on_save(self):
        """校验一条实际记录，整份状态写盘成功后再更新界面。"""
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
        self._refresh_history()
        self.history.selection_set(str(idx))
        self.status.set("已保存，可关闭窗口再打开，双击下方记录查看食材和克数。")


def build(parent, app_state, *, persist=storage.save_state):
    """从完整 AppState 字典构建饮食页面；persist 接收更新后的整个状态。"""
    return DietPage(parent, app_state, persist)


def open_demo(db_path=DEMO_DB):
    """打开独立演示库，首次运行时使用小组样例；返回窗口和饮食页。"""
    state = storage.load_state(db_path)
    if state is None:
        state = sample_state()
    root = tk.Tk()
    root.title("FitWeek · 饮食与存储验收")
    root.geometry("830x650")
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
