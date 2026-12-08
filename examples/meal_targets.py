"""一键配餐的目标设置，只在确认后把设置交给本餐。"""
import tkinter as tk
from tkinter import ttk

class TargetDialog(tk.Toplevel):
    def __init__(self, page, settings):
        super().__init__(page)
        self.page = page
        self.title("配餐目标")
        self.transient(page.winfo_toplevel())
        wrap = ttk.Frame(self, padding=16)
        wrap.pack(fill="both", expand=True)
        ttk.Label(wrap, text=f"{page.meal_type.get()}  ·  {page.preference.get()}",
                  font=("Microsoft YaHei UI", 12, "bold")).pack(anchor="w")
        self.mode = tk.StringVar(self, settings["mode"])
        modes = ttk.Frame(wrap)
        modes.pack(fill="x", pady=8)
        for value, name in (("auto", "按档案估算"), ("manual", "自定本餐目标")):
            ttk.Radiobutton(modes, text=name, value=value, variable=self.mode,
                            command=self.refresh).pack(side="left", padx=(0, 12))
        self.details = ttk.Frame(wrap)
        self.details.pack(fill="x")
        self.fields = {}
        for row, (key, name, values) in enumerate((
                ("height_cm", "身高（厘米）", None), ("weight_kg", "体重（千克）", None),
                ("age", "年龄（周岁）", None), ("sex", "公式所用性别", ("男", "女")),
                ("activity", "日常活动水平", ("不活跃", "低活动", "活跃", "高活动")))):
            var = tk.StringVar(self, settings["person"].get(key, ""))
            self.fields[key] = var
            ttk.Label(self.details, text=name).grid(row=row, column=0, sticky="w", pady=2)
            control = (ttk.Combobox(self.details, values=values, state="readonly", width=14, textvariable=var)
                       if values else ttk.Entry(self.details, width=16, textvariable=var))
            control.grid(row=row, column=1, sticky="w", padx=8)
        ttk.Label(self.details, text="适用范围：19 岁及以上、非孕期和非哺乳期成人的维持能量估算。",
                  wraplength=430).grid(row=5, column=0, columnspan=2, pady=5, sticky="w")
        self.inputs = ttk.Frame(wrap)
        self.inputs.pack(fill="x", pady=(6, 2))
        self.help = tk.StringVar(self)
        ttk.Label(self.inputs, textvariable=self.help).grid(row=0, column=0, columnspan=4, sticky="w", pady=4)
        for i, (key, label) in enumerate((("carb", "碳水（克）"), ("protein", "蛋白质（克）"))):
            self.fields[key] = tk.StringVar(self, settings.get(key, ""))
            ttk.Label(self.inputs, text=label).grid(row=1, column=i*2, sticky="w")
            ttk.Entry(self.inputs, width=8, textvariable=self.fields[key]).grid(row=1, column=i*2+1, padx=(2, 12))
        self.info = tk.StringVar(self)
        ttk.Label(wrap, textvariable=self.info, wraplength=440, justify="left").pack(anchor="w", pady=10)
        actions = ttk.Frame(wrap)
        actions.pack(fill="x")
        ttk.Button(actions, text="生成本餐", command=self.submit).pack(side="right")
        ttk.Button(actions, text="取消", command=self.destroy).pack(side="right", padx=6)
        for var in self.fields.values():
            var.trace_add("write", self.refresh)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.submit())
        self.refresh()
        self.grab_set()

    def settings(self):
        return {"mode": self.mode.get(), "carb": self.fields["carb"].get().strip(),
                "protein": self.fields["protein"].get().strip(),
                "person": {key: v.get().strip() for key, v in self.fields.items() if key not in ("carb", "protein")}}

    def refresh(self, *_):
        if self.mode.get() == "auto":
            self.details.pack(fill="x", before=self.inputs)
            self.help.set("本餐如有自己的目标可填在下方，留空项由程序估算。")
        else:
            self.details.pack_forget()
            self.help.set("填写本餐想达到的克数，碳水和蛋白质至少填一项。")
        try:
            t = self.page.resolve_targets(self.settings())
            text = []
            if "daily_kcal" in t:
                text.append(f"估算全天维持能量 {t['daily_kcal']} 千卡，本餐参考 {t['meal_kcal']} 千卡。")
            for key, label in (("carb", "碳水"), ("protein", "蛋白质")):
                if key in t["grams"]:
                    text.append(f"{label}目标 {t['grams'][key]:g} 克")
            self.info.set("  ".join(text))
        except ValueError as exc:
            self.info.set(str(exc))

    def submit(self):
        try:
            self.page.generate_plan(self.settings(), variant=0)
        except ValueError as exc:
            self.info.set(str(exc))
        else:
            self.destroy()
