"""用周报模块提供的统计展示本周完成情况和带日期的体重记录。"""

from datetime import date, timedelta
import tkinter as tk
from tkinter import ttk

from .. import report
from .theme import COLORS


class ReportPage(ttk.Frame):
    """只负责展示统计结果；指标计算由 src.report 统一完成。"""

    def __init__(self, parent):
        super().__init__(parent, padding=22, style="Surface.TFrame")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        self.period = tk.StringVar(self)
        self.completion = tk.StringVar(self, "0%")
        self.minutes = tk.StringVar(self, "0 分钟")
        self.target = tk.StringVar(self)
        self.summary = {"completion_rate": 0, "total_minutes": 0, "weight_series": [], "target_line": None}

        ttk.Label(self, text="本周周报", style="PageTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(self, textvariable=self.period, style="Muted.TLabel").grid(
            row=1, column=0, sticky="w", pady=(5, 20)
        )
        metrics = ttk.Frame(self)
        metrics.grid(row=2, column=0, sticky="ew", pady=(0, 24))
        for column, (label, variable) in enumerate((
            ("训练完成率", self.completion), ("实际训练时长", self.minutes)
        )):
            block = ttk.Frame(metrics)
            block.grid(row=0, column=column, sticky="w", padx=(0, 70))
            ttk.Label(block, text=label, style="Muted.TLabel").pack(anchor="w")
            ttk.Label(block, textvariable=variable, style="Metric.TLabel").pack(anchor="w", pady=(4, 0))

        content = ttk.Frame(self)
        content.grid(row=3, column=0, sticky="nsew")
        content.columnconfigure(0, weight=3)
        content.columnconfigure(1, weight=2)
        content.rowconfigure(1, weight=1)
        ttk.Label(content, text="体重变化（kg）", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(content, text="日期与记录", style="Section.TLabel").grid(row=0, column=1, sticky="w", padx=(24, 0))
        self.chart = tk.Canvas(content, height=250, width=420, background=COLORS["surface"],
                               highlightthickness=0)
        self.chart.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        self.chart.bind("<Configure>", lambda _event: self._draw_chart())

        records = ttk.Frame(content)
        records.grid(row=1, column=1, sticky="nsew", padx=(24, 0), pady=(12, 0))
        records.rowconfigure(0, weight=1)
        records.columnconfigure(0, weight=1)
        self.table = ttk.Treeview(records, columns=("date", "weight"), show="headings", height=6)
        self.table.heading("date", text="记录日期", anchor="w")
        self.table.heading("weight", text="体重（kg）", anchor="e")
        self.table.column("date", width=125, minwidth=110)
        self.table.column("weight", width=110, minwidth=90, anchor="e")
        self.table.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(records, command=self.table.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scrollbar.set)

        ttk.Label(self, textvariable=self.target, style="Muted.TLabel").grid(
            row=4, column=0, sticky="w", pady=(14, 0)
        )
        ttk.Label(self, text="体重来自训练打卡时的实际填写，未填写的日期不会补造数据。",
                  style="Muted.TLabel", wraplength=850).grid(row=5, column=0, sticky="w", pady=(6, 0))

    def render(self, state):
        """保存或重新载入状态后刷新本周统计，不写入任何数据。"""
        plan = (state or {}).get("plan")
        profile = (state or {}).get("profile") or {}
        if plan:
            self.summary = report.weekly_summary(
                plan, state.get("checkins", []), [], target_weight_kg=profile.get("target_weight_kg")
            )
            start = date.fromisoformat(plan["start_date"])
            self.period.set(f"{start:%Y年%m月%d日} 至 {start + timedelta(days=6):%m月%d日}，统计已保存的记录。")
        else:
            self.summary = {"completion_rate": 0, "total_minutes": 0, "weight_series": [],
                            "target_line": profile.get("target_weight_kg")}
            self.period.set("生成七天训练计划后，这里会展示该周的完成情况。")
        self.completion.set(f"{self.summary['completion_rate']:.0%}")
        self.minutes.set(f"{self.summary['total_minutes']:g} 分钟")
        target = self.summary.get("target_line")
        self.target.set(f"个人目标体重：{target:g} kg（虚线）" if target is not None
                        else "尚未填写目标体重，可在个人档案中选填。")
        self.table.delete(*self.table.get_children())
        for index, entry in enumerate(self.summary["weight_series"]):
            self.table.insert("", "end", iid=str(index), values=(entry["date"], f"{entry['weight_kg']:g}"))
        self._draw_chart()

    def _draw_chart(self):
        """按真实日期绘制记录点及可选目标线，空记录显示操作提示。"""
        self.chart.delete("all")
        width = max(self.chart.winfo_width(), 300)
        height = max(self.chart.winfo_height(), 210)
        points = self.summary.get("weight_series", [])
        if not points:
            self.chart.create_text(width / 2, height / 2, text="本周还没有体重记录\n训练打卡时可以选填体重。",
                                   fill=COLORS["muted"], justify="center", font="TkDefaultFont")
            return
        left, right, top, bottom = 54, width - 20, 24, height - 38
        values = [float(entry["weight_kg"]) for entry in points]
        target = self.summary.get("target_line")
        extent = values + ([float(target)] if target is not None else [])
        padding = max(0.5, (max(extent) - min(extent)) * 0.2)
        low, high = min(extent) - padding, max(extent) + padding
        def y(value):
            return bottom - (float(value) - low) / (high - low) * (bottom - top)
        days = [date.fromisoformat(entry["date"]) for entry in points]
        span = max((days[-1] - days[0]).days, 1)
        def x(day):
            return left + ((day - days[0]).days / span) * (right - left) if len(points) > 1 else (left + right) / 2
        for fraction in (0, 0.5, 1):
            value = low + fraction * (high - low)
            position = y(value)
            self.chart.create_line(left, position, right, position, fill="#E8EDF4")
            self.chart.create_text(left - 8, position, text=f"{value:.1f}", anchor="e", fill=COLORS["muted"], font="TkDefaultFont")
        if target is not None:
            self.chart.create_line(left, y(target), right, y(target), fill="#A36B25", dash=(5, 4), width=1.5)
        coordinates = [(x(day), y(value)) for day, value in zip(days, values)]
        if len(coordinates) > 1:
            self.chart.create_line(*[coordinate for point in coordinates for coordinate in point],
                                   fill=COLORS["accent"], width=2)
        for index, ((px, py), day) in enumerate(zip(coordinates, days)):
            self.chart.create_oval(px - 4, py - 4, px + 4, py + 4,
                                   fill=COLORS["accent"], outline=COLORS["surface"], width=1.5)
            if len(days) <= 7 or index in (0, len(days) - 1):
                self.chart.create_text(px, bottom + 18, text=f"{day:%m/%d}", fill=COLORS["muted"], font="TkDefaultFont")


def build(parent, app_state):
    """构建可嵌入主窗口的周报页面。"""
    page = ReportPage(parent)
    page.render(app_state)
    return page
