"""在一个窗口中选食材、比较换算结果，再确认实际吃下的份量。"""

import tkinter as tk
from tkinter import ttk

from src import diet


class IngredientEditor(tk.Toplevel):
    """编辑单项食材或添加食材；仅在确认后修改主表单草稿。"""

    def __init__(self, page, old_id=None):
        super().__init__(page)
        self.page = page
        self.old_id = old_id
        self.old_grams = next((f["grams"] for f in page.draft if f["food_id"] == old_id), 0)
        self.title("编辑食材" if old_id else "添加食材")
        self.transient(page.winfo_toplevel())
        panel = ttk.Frame(self, padding=16)
        panel.pack(fill="both", expand=True)
        if old_id:
            old = page.by_id[old_id]
            fmt = f"原食材　{old['name']}　{self.old_grams} 克"
            choices = diet.list_energy_substitutes({"diet_preference": page.preference_code()},
                                                   {"foods": page.draft}, old_id, page.record_foods)
            foods = [old] + [f for f in choices if f["id"] in page.offered_ids]
            hint = (f"有 {len(foods) - 1} 个同类替换选项，建议克数按原份能量换算。"
                    if len(foods) > 1 else "当前偏好下没有其他同类食材。")
        else:
            foods = page.foods
            fmt = "选择实际吃下的食材"
            hint = "按名称或类别查找食材，选中后填写实际吃下的克数。"
        ttk.Label(panel, text=fmt, font=("Microsoft YaHei UI", 12, "bold")).pack(anchor="w")
        ttk.Label(panel, text=hint).pack(anchor="w", pady=(3, 8))
        if not old_id:
            search_box = ttk.Frame(panel)
            search_box.pack(fill="x", pady=(0, 6))
            ttk.Label(search_box, text="查找食材").pack(side="left")
            self.query = tk.StringVar(self)
            search = ttk.Entry(search_box, textvariable=self.query)
            search.pack(side="left", fill="x", expand=True, padx=6)
        table_box = ttk.Frame(panel)
        table_box.pack(fill="both", expand=True)
        self.options = ttk.Treeview(table_box, columns=("name", "category", "density", "weight"),
                                    show="headings", height=min(11, len(foods)), selectmode="browse")
        for key, label, width in (("name", "食材与称重状态", 255), ("category", "类别", 55),
                                  ("density", "千卡 / 100 克", 100), ("weight", "建议克数", 85)):
            self.options.heading(key, text=label)
            self.options.column(key, width=width, anchor="w" if key == "name" else "center")
        if not old_id:
            self.options["displaycolumns"] = ("name", "category", "density")
        scroll = ttk.Scrollbar(table_box, command=self.options.yview)
        self.options.configure(yscrollcommand=scroll.set)
        self.options.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.weights = {}
        for f in foods:
            fid = f["id"]
            weight = self.old_grams if fid == old_id else 100
            if old_id and old_id != fid:
                weight = diet.exchange_grams(self.old_grams, page.by_id[old_id], f)
            self.weights[fid] = weight
            self.options.insert("", "end", iid=fid, values=(f["name"], f["category"],
                                f"{f['calories_per_100g']:g}", weight))
        controls = ttk.Frame(panel)
        controls.pack(fill="x", pady=9)
        ttk.Label(controls, text="实际可食份量").pack(side="left")
        self.grams = tk.StringVar(self)
        entry = ttk.Entry(controls, textvariable=self.grams, width=8)
        entry.pack(side="left", padx=6)
        ttk.Label(controls, text="克").pack(side="left")
        self.preview = tk.StringVar(self)
        ttk.Label(panel, textvariable=self.preview, justify="left", wraplength=530).pack(anchor="w")
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x", pady=(12, 0))
        if old_id:
            ttk.Button(buttons, text="从本餐移除", command=self.on_remove).pack(side="left")
        ttk.Button(buttons, text="确认", command=self.on_apply).pack(side="right")
        ttk.Button(buttons, text="取消", command=self.destroy).pack(side="right", padx=5)
        self.bind("<Escape>", lambda e: self.destroy())
        entry.bind("<Return>", lambda e: self.on_apply())
        self.options.bind("<<TreeviewSelect>>", self.on_select)
        self.grams.trace_add("write", self._preview)
        self.selected_id = None
        self.options.selection_set(foods[0]["id"])
        self.options.focus(foods[0]["id"])
        self.on_select()
        if not old_id:
            self.query.trace_add("write", self._filter)
            search.focus_set()
        else:
            self.options.focus_set()
        self.grab_set()

    def _filter(self, *_):
        query = self.query.get().strip()
        selected = self.options.selection()
        matches = [f["id"] for f in self.page.foods if query in f["name"] or query in f["category"]]
        self.options.set_children("", *matches)
        if matches:
            fid = selected[0] if selected and selected[0] in matches else matches[0]
            self.options.selection_set(fid)
            self.options.focus(fid)
            self.options.see(fid)
        else:
            self.options.selection_remove(*selected)
        self.on_select()

    def on_select(self, event=None):
        """选择候选时恢复这项食材的建议克数。"""
        selected = self.options.selection()
        fid = selected[0] if selected else None
        if fid != self.selected_id:
            self.selected_id = fid
            self.grams.set(str(self.weights[fid]) if fid else "")

    def _portion(self):
        selected = self.options.selection()
        if not selected:
            raise ValueError("请先选一种食材。")
        try:
            grams = int(self.grams.get())
            if grams <= 0:
                raise ValueError
        except ValueError:
            raise ValueError("请填写大于零的整数克数。") from None
        return {"food_id": selected[0], "grams": grams}

    def _preview(self, *_):
        try:
            portion = self._portion()
            after = diet.estimate_nutrition([portion], self.page.record_foods)
            fmt = "{calories:.1f} 千卡　蛋白质 {protein:.1f} 克　碳水 {carb:.1f} 克　脂肪 {fat:.1f} 克"
            lines = []
            if self.old_id:
                before = diet.estimate_nutrition([{"food_id": self.old_id, "grams": self.old_grams}],
                                                 self.page.record_foods)
                lines.append("原份　" + fmt.format(**before))
            lines.append("现份　" + fmt.format(**after))
            self.preview.set("\n".join(lines))
        except ValueError as error:
            self.preview.set(str(error))

    def on_apply(self):
        """校验克数并把确认的实际份量交回本餐。"""
        try:
            self.page.apply_ingredient(self.old_id, self._portion())
        except ValueError as error:
            self.preview.set(str(error))
            return
        self.destroy()

    def on_remove(self):
        """将当前食材从草稿中移除。"""
        self.page.apply_ingredient(self.old_id, None)
        self.destroy()
