"""FitWeek 主窗口，连接档案、训练周历、饮食配餐和本地存储。"""

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import messagebox, ttk
except ImportError:
    tk = None

from .. import scheduler, storage
from ..models import AppState
from ..profile import parse_free_slots, validate_profile


ROOT_DIR = Path(__file__).resolve().parents[2]
SAMPLE_PROFILE = ROOT_DIR / "docs" / "演示样例" / "样例档案.json"
EXERCISES = ROOT_DIR / "src" / "data" / "exercises.json"
DEMO_DB = Path(storage.DB_PATH).with_name("ui_demo.db")


def fresh_state(demo: bool = False) -> dict:
    """构造全新初始状态：示例模式填好样例档案，普通模式为空档案。"""
    state = AppState().to_dict()
    if demo:
        data = json.loads(SAMPLE_PROFILE.read_text(encoding="utf-8"))
        state["profile"] = validate_profile(data)
    return state


def _configure_style(window):
    from .theme import configure

    return configure(window)


def _slots_for_day(profile, day):
    weekday = date.fromisoformat(day).weekday()
    return [slot for slot in parse_free_slots(profile) if slot["day"] == weekday]


def _slot_minutes(slot):
    start = time.fromisoformat(slot["start"])
    end = time.fromisoformat(slot["end"])
    return (end.hour - start.hour) * 60 + end.minute - start.minute


def _day_slots(profile, day, adjustment):
    if adjustment is None:
        return _slots_for_day(profile, day)
    if not adjustment["start"]:
        return []
    return [{
        "day": date.fromisoformat(day).weekday(),
        "start": adjustment["start"], "end": adjustment["end"],
    }]


def _keep_completed(previous, updated, checkins):
    """保留新周范围内的已完成动作和已打卡日期，避免生成或重排覆盖历史。"""
    start = date.fromisoformat(updated["start_date"])
    days = {(start + timedelta(days=offset)).isoformat() for offset in range(7)}
    checked_dates = {record["date"] for record in checkins}
    old_items = (previous or {}).get("items", [])
    preserved = [
        item for item in old_items
        if item["date"] in days and (item["status"] == "done" or item["date"] in checked_dates)
    ]
    preserved_ids = {item["id"] for item in preserved}
    items = preserved + [
        item for item in updated["items"]
        if item["id"] not in preserved_ids and item["date"] not in checked_dates
    ]
    return {**updated, "items": sorted(items, key=lambda item: item["date"])}


class FitWeekApp:
    """各页面共享同一个 AppState 和 SQLite 文件。"""

    def __init__(self, window, state, db_path, demo):
        from examples import diet_storage
        from . import calendar_page, profile_page, report_page

        self.window = window
        self.state = state
        self.db_path = db_path
        self.demo = demo
        self.demo_window = None
        self.exercises = scheduler.load_exercises(str(EXERCISES))
        self.status = tk.StringVar(window, "先完善个人档案，再生成七天训练计划。")

        window.title("FitWeek - " + ("示例模式" if demo else "健身与饮食周计划"))
        width = min(1140, max(1000, window.winfo_screenwidth() - 100))
        height = min(800, max(680, window.winfo_screenheight() - 120))
        window.geometry(f"{width}x{height}")
        window.minsize(980, 660)
        _configure_style(window)
        shell = ttk.Frame(window, style="Shell.TFrame", padding=(22, 18, 22, 12))
        shell.pack(fill="both", expand=True)
        header = ttk.Frame(shell, style="Shell.TFrame")
        header.pack(fill="x", pady=(0, 18))
        ttk.Label(header, text="FitWeek", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text="训练、饮食与本周进展", style="HeaderMuted.TLabel").grid(
            row=1, column=0, sticky="w", pady=(2, 0)
        )
        header.columnconfigure(0, weight=1)
        header_actions = ttk.Frame(header, style="Shell.TFrame")
        header_actions.grid(row=0, column=1, rowspan=2, sticky="e")
        ttk.Button(header_actions, text="重置", command=self.on_reset).pack(side="right", padx=(8, 0))
        if demo:
            ttk.Label(header_actions, text="示例模式，独立保存", style="Notice.TLabel").pack(side="right")
        else:
            ttk.Button(header_actions, text="体验示例", command=self.on_open_demo).pack(side="right")

        self.tabs = ttk.Notebook(shell)
        self.tabs.pack(fill="both", expand=True)
        self.profile_tab = ttk.Frame(self.tabs)
        self.tabs.add(self.profile_tab, text="个人档案")
        buttons = ttk.Frame(self.profile_tab, padding=(22, 12, 22, 18))
        buttons.pack(fill="x", side="bottom")
        ttk.Label(buttons, text="保存资料后，可随时重新生成计划。", style="Muted.TLabel").pack(side="left")
        ttk.Button(buttons, text="生成七天计划", style="Accent.TButton", command=self.on_generate).pack(side="right")
        ttk.Button(buttons, text="保存档案", command=self.on_save_profile).pack(side="right", padx=(0, 6))
        self.profile_page = profile_page.build(self.profile_tab, state)
        self.profile_page.pack(fill="both", expand=True)

        self.calendar = calendar_page.build(self.tabs, state)
        self.calendar.set_actions(self.on_adjust, self.on_replace, self.on_checkin, self.on_view_meal)
        self.tabs.add(self.calendar, text="训练周历")
        self.diet_page = diet_storage.build(self.tabs, state, persist=self._persist_diet)
        self.diet_page.set_calendar_action(self.on_view_training)
        self.tabs.add(self.diet_page, text="饮食配餐")
        self.report_page = report_page.build(self.tabs, state)
        self.tabs.add(self.report_page, text="本周周报")
        for index in range(4):
            window.bind(f"<Control-Key-{index + 1}>", lambda _event, tab=index: self.tabs.select(tab))
        ttk.Label(shell, textvariable=self.status, style="HeaderMuted.TLabel", wraplength=1040).pack(
            fill="x", pady=(10, 0)
        )
        if state["plan"]:
            self.tabs.select(self.calendar)
            self.status.set("已载入本地保存的训练与用餐记录。")

    def _save(self, notice, **changes):
        updated = {
            **self.state, **changes,
            "last_saved": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        storage.save_state(updated, self.db_path)
        self.state.update(updated)
        self.calendar.render(self.state)
        self.diet_page.refresh_context()
        self.report_page.render(self.state)
        self.status.set(notice)

    def _persist_diet(self, updated):
        storage.save_state(updated, self.db_path)
        # 饮食页在回调成功后提交共享状态，再刷新周历中的餐数。
        self.window.after_idle(self.calendar.render, self.state)
        self.window.after_idle(self.report_page.render, self.state)

    def _error(self, error):
        messagebox.showerror("FitWeek", str(error), parent=self.window)

    def on_view_meal(self, day):
        """带上所选日期打开配餐页，尊重正在编辑的用餐草稿。"""
        if not self.diet_page.refresh_context(day=day):
            return False
        self.tabs.select(self.diet_page)
        self.status.set(f"{day} 的用餐搭配与记录。")
        return True

    def on_view_training(self, day):
        """从配餐页回到同一天的训练详情。"""
        if self.state["plan"] is None:
            self.tabs.select(self.profile_tab)
            self.status.set("请先在个人档案中生成七天训练计划。")
            return False
        if not self.calendar.select_date(day):
            self.status.set(f"{day} 不在当前七天计划内。")
            return False
        self.tabs.select(self.calendar)
        self.status.set(f"{day} 的训练与打卡记录。")
        return True

    def on_open_demo(self):
        """打开独立验收档案以及上次保存在演示库中的周历。"""
        if self.demo_window is not None and self.demo_window.winfo_exists():
            self.demo_window.lift()
            self.demo_window.focus_set()
            return
        demo_window = tk.Toplevel(self.window)
        try:
            build(demo_window, db_path=DEMO_DB, demo=True)
        except (ValueError, OSError) as error:
            demo_window.destroy()
            self._error(error)
        else:
            self.demo_window = demo_window

    def _has_history(self):
        """是否已有计划、打卡或饮食记录等后续数据。"""
        return bool(self.state["plan"] or self.state["checkins"] or self.state["diet_records"])

    def on_save_profile(self):
        """保存档案；已有后续数据时询问是否按新档案重建计划和清空记录。"""
        try:
            profile = self.profile_page.read_profile()
        except ValueError as error:
            self._error(error)
            return

        if not self._has_history():
            self._save("个人档案已保存。", profile=profile)
            self.profile_page.set_profile(profile)
            return

        answer = messagebox.askyesnocancel(
            "保存档案",
            "检测到已有训练计划、打卡或饮食记录。\n\n"
            "是否根据新的档案重新生成七天计划，并清空旧的打卡与饮食记录？\n\n"
            "「是」一并更新（推荐：改档案后重新开始体验）\n"
            "「否」只改档案，保留现有计划和记录\n"
            "「取消」放弃本次修改",
            parent=self.window,
        )
        if answer is None:
            self.status.set("已取消，档案未改动。")
            return
        if answer:
            # 联动重建：生成全新计划，不保留旧打卡项；清空后续记录。
            generated = scheduler.generate_plan(profile, self.exercises, profile["start_date"])
            self._save("档案已更新，七天计划已按新档案重建，旧的打卡与饮食记录已清空。",
                       profile=profile, plan=generated, checkins=[], diet_records=[])
            self.profile_page.set_profile(profile)
            self.diet_page.reset_view()
            self.tabs.select(self.calendar)
            return
        self._save("个人档案已保存，现有计划和记录保持不变。", profile=profile)
        self.profile_page.set_profile(profile)

    def on_generate(self):
        """用档案生成周计划，并保留该周已完成的训练。"""
        try:
            profile = self.profile_page.read_profile()
            previous = self.state["plan"]
            generated = scheduler.generate_plan(profile, self.exercises, profile["start_date"])
            plan = _keep_completed(previous, generated, self.state["checkins"])
            if previous and previous["start_date"] == plan["start_date"]:
                plan["version"] = max(plan["version"], previous["version"] + 1)
            self._save("七天计划已保存。选择日期可查看动作和打卡。", profile=profile, plan=plan)
            self.profile_page.set_profile(profile)
            self.tabs.select(self.calendar)
        except ValueError as error:
            self._error(error)

    def on_reset(self):
        """确认后清除全部进度，恢复到可反复体验的初始状态。

        示例模式恢复为样例档案的初始状态，普通模式清空为空档案。
        数据库、周历、饮食页和周报页同步刷新，解除打卡锁定以便重新演示。
        """
        confirmed = messagebox.askyesno(
            "重置 FitWeek",
            "确定要清除当前的训练计划、打卡和饮食记录，恢复到初始状态吗？\n\n"
            + ("示例模式将恢复为样例档案的初始状态。\n\n" if self.demo else "个人档案也会被清空，需要重新填写。\n\n")
            + "此操作不可撤销。",
            parent=self.window,
        )
        if not confirmed:
            self.status.set("已取消重置，当前进度保持不变。")
            return
        fresh = fresh_state(self.demo)
        self._save("已重置到初始状态，可以重新填写档案并生成计划。",
                   profile=fresh["profile"], plan=None, checkins=[], diet_records=[])
        self.profile_page.set_profile(fresh["profile"] or {})
        self.diet_page.reset_view()
        self.tabs.select(self.profile_tab)

    def _day_items(self, day):
        return [item for item in self.state["plan"]["items"] if item["date"] == day]

    def _day_locked(self, day):
        return any(record["date"] == day for record in self.state["checkins"])

    def on_adjust(self, day):
        """提交所选日期的时段、地点和器械变化，并保存返回的新周历。"""
        from . import dialogs

        if self._day_locked(day):
            return
        profile = self.state["profile"]
        if profile is None:
            self._error("请先保存个人档案。")
            return
        items = self._day_items(day)
        if not any(item["status"] != "done" for item in items):
            return
        saved = dialogs.read_adjustment(items)
        slots = _day_slots(profile, day, saved)
        equipment = saved["equipment"] if saved else profile["equipment"]
        location = saved["location"] if saved else None
        change = dialogs.adjust_day(self.window, day, slots, equipment, location)
        if change is None:
            return

        try:
            previous = self.state["plan"]
            # 接口重排 planned 项，选中日期的既有待安排项和重排项可以再次提交。
            candidate = {
                **previous, "items": [
                    {**item, "status": "planned", "note": dialogs.scheduler_note(item.get("note") or "")}
                    if item["date"] == day and item["status"] != "done"
                    else item.copy()
                    for item in previous["items"]
                ],
            }
            constraint = {key: change[key] for key in ("date", "available_minutes", "equipment", "location")}
            updated, notices = scheduler.reschedule_remaining(candidate, profile, constraint, self.exercises)
            condition_note = dialogs.adjustment_note(change)
            updated = {
                **updated,
                "items": [
                    {**item, "note": "\n".join(filter(None, (item.get("note"), condition_note)))}
                    if item["date"] == day and item["status"] != "done" else item
                    for item in updated["items"]
                ],
                "version": max(previous["version"] + 1, updated["version"]),
            }
            plan = _keep_completed(previous, updated, self.state["checkins"])
            self._save(" ".join(notices) or "所选日期的训练时段已更新。", plan=plan)
        except ValueError as error:
            self._error(error)

    def on_replace(self, day, item_id):
        """筛选当天可用的替换动作，选定后保存。"""
        from . import dialogs

        if self._day_locked(day):
            return
        profile = self.state["profile"]
        if profile is None:
            self._error("请先保存个人档案。")
            return
        items = self._day_items(day)
        item = next((entry for entry in items if entry["id"] == item_id), None)
        if item is None or item["status"] not in {"planned", "rescheduled"}:
            return

        saved = dialogs.read_adjustment(items)
        slots = _day_slots(profile, day, saved)
        used_minutes = sum(entry["duration_min"] for entry in items
                           if entry["id"] != item_id and entry["status"] != "pending")
        capacity = max((_slot_minutes(slot) for slot in slots), default=0 if saved else item["duration_min"])
        candidate_profile = profile
        if saved is not None:
            weekday = date.fromisoformat(day).weekday()
            candidate_profile = {
                **profile, "equipment": saved["equipment"],
                "free_slots": [slot for slot in profile["free_slots"] if slot["day"] != weekday] + slots,
            }
        try:
            eligible = scheduler.filter_exercises(self.exercises, candidate_profile,
                                                  max(0, capacity - used_minutes), day)
            if saved and saved["location"] == "dorm":
                eligible = [exercise for exercise in eligible if exercise["equipment"] != "gym"]
            used = {entry["exercise_id"] for entry in items if entry["status"] != "pending"}
            choices = [entry for entry in eligible if entry["id"] not in used]
            if not choices:
                raise ValueError("按当天的时长、器械和训练经验，暂时没有可替换的动作。")
            current = next((entry for entry in self.exercises if entry["id"] == item["exercise_id"]), {})
            gym_available = "gym" in candidate_profile["equipment"]
            choices.sort(key=lambda entry: (
                gym_available and entry["equipment"] != "gym",
                entry["body_part"] != current.get("body_part"),
            ))
            exercise = dialogs.choose_exercise(self.window, day, choices)
            if exercise is None:
                return
            plan = self.state["plan"]
            replacement = {**item, "exercise_id": exercise["id"], "name": exercise["name"],
                           "duration_min": exercise["duration_min"]}
            new_items = [replacement if entry["id"] == item_id else entry for entry in plan["items"]]
            self._save(f"已将「{item['name']}」换成「{exercise['name']}」。",
                       plan={**plan, "items": new_items, "version": plan["version"] + 1})
        except ValueError as error:
            self._error(error)

    def on_checkin(self, day):
        """保存当天的实际时长、可选体重和备注，并标记可执行动作已完成。"""
        from . import dialogs

        if self._day_locked(day):
            return
        items = [item for item in self._day_items(day) if item["status"] in {"planned", "rescheduled"}]
        if not items:
            return
        minutes = sum(item["duration_min"] for item in items)
        weight = (self.state["profile"] or {}).get("weight_kg")
        record = dialogs.record_checkin(self.window, day, minutes, weight)
        if record is None:
            return
        plan = self.state["plan"]
        completed = {item["id"] for item in items}
        updated_items = [
            {**item, "status": "done"} if item["id"] in completed else item
            for item in plan["items"]
        ]
        try:
            self._save("训练打卡已保存。", checkins=[*self.state["checkins"], record],
                       plan={**plan, "items": updated_items, "version": plan["version"] + 1})
        except ValueError as error:
            self._error(error)


def build(parent=None, app_state=None, *, db_path=storage.DB_PATH, demo=False):
    """构建窗口并返回 Tk 对象，可注入 AppState 字典或独立数据库路径。"""
    if tk is None:
        raise RuntimeError("当前 Python 缺少 tkinter，请安装带 tkinter 的 Python 3.10+")
    if app_state is None:
        app_state = storage.load_state(db_path)
    if app_state is None:
        app_state = AppState().to_dict()
        if demo:
            data = json.loads(SAMPLE_PROFILE.read_text(encoding="utf-8"))
            app_state["profile"] = validate_profile(data)
    window = parent if parent is not None else tk.Tk()
    window.fitweek = FitWeekApp(window, AppState().to_dict() | app_state, db_path, demo)
    return window


def main():
    """运行桌面应用，数据库或静态资源读取失败时向用户显示错误。"""
    if tk is None:
        raise RuntimeError("当前 Python 缺少 tkinter，请安装带 tkinter 的 Python 3.10+")
    root = tk.Tk()
    try:
        build(root)
    except (OSError, ValueError) as error:
        messagebox.showerror("无法打开 FitWeek", str(error), parent=root)
        root.destroy()
    else:
        root.mainloop()


if __name__ == "__main__":
    main()
