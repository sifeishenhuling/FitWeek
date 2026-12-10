"""FitWeek 的共享字体、颜色和控件样式，不包含业务状态。"""

from tkinter import font, ttk


COLORS = {
    "background": "#F2F5F9",
    "surface": "#FFFFFF",
    "text": "#1D2D44",
    "muted": "#64748B",
    "border": "#DCE3ED",
    "accent": "#285EC8",
    "accent_active": "#204DA5",
    "accent_light": "#EAF0FF",
    "success": "#247451",
}


def configure(window):
    """按当前电脑已有中文字体设置一致的可读字号与明确的选中状态。"""
    families = set(font.families(window))
    family = next(
        (name for name in ("Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC", "WenQuanYi Zen Hei")
         if name in families),
        font.nametofont("TkDefaultFont", root=window).actual("family"),
    )
    for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
        font.nametofont(name, root=window).configure(family=family, size=10)
    window.configure(background=COLORS["background"])
    style = ttk.Style(window)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    style.configure(".", font=(family, 10), foreground=COLORS["text"])
    style.configure("TFrame", background=COLORS["surface"])
    style.configure("Surface.TFrame", background=COLORS["surface"])
    style.configure("Shell.TFrame", background=COLORS["background"])
    style.configure("TLabel", background=COLORS["surface"], foreground=COLORS["text"])
    style.configure("Title.TLabel", background=COLORS["background"], font=(family, 22, "bold"))
    style.configure("HeaderMuted.TLabel", background=COLORS["background"], foreground=COLORS["muted"])
    style.configure("Section.TLabel", font=(family, 12, "bold"))
    style.configure("PageTitle.TLabel", font=(family, 16, "bold"))
    style.configure("Muted.TLabel", foreground=COLORS["muted"])
    style.configure("Field.TLabel", foreground=COLORS["text"])
    style.configure("Notice.TLabel", background=COLORS["background"], foreground=COLORS["accent"])
    style.configure("Metric.TLabel", font=(family, 23, "bold"), foreground=COLORS["accent"])
    style.configure("TEntry", padding=(8, 6), fieldbackground=COLORS["surface"],
                    bordercolor=COLORS["border"], lightcolor=COLORS["border"])
    style.configure("TCombobox", padding=(7, 6), fieldbackground=COLORS["surface"],
                    bordercolor=COLORS["border"], arrowsize=14)
    style.map("TCombobox", fieldbackground=[("readonly", COLORS["surface"])],
              foreground=[("readonly", COLORS["text"])])
    style.configure("TButton", padding=(12, 8), background="#F3F6FA",
                    foreground=COLORS["text"], bordercolor=COLORS["border"], borderwidth=1)
    style.map("TButton", background=[("active", "#E8EDF5")],
              foreground=[("disabled", "#9AA7B8")])
    style.configure("Accent.TButton", background=COLORS["accent"], foreground="white",
                    bordercolor=COLORS["accent"], font=(family, 10, "bold"))
    style.map("Accent.TButton", background=[("disabled", "#A9BADB"), ("active", COLORS["accent_active"])],
              foreground=[("disabled", "white"), ("active", "white")])
    style.configure("TMenubutton", padding=(12, 8), background="#F3F6FA",
                    bordercolor=COLORS["border"])
    style.configure("TCheckbutton", background=COLORS["surface"], padding=(0, 3))
    style.map("TCheckbutton", background=[("active", COLORS["surface"])])
    style.configure("TLabelframe", background=COLORS["surface"], bordercolor=COLORS["border"])
    style.configure("TLabelframe.Label", background=COLORS["surface"], font=(family, 11, "bold"))
    style.configure("TNotebook", background=COLORS["background"], borderwidth=0, tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", padding=(22, 11), background=COLORS["background"],
                    foreground=COLORS["muted"], font=(family, 10, "bold"))
    style.map("TNotebook.Tab", background=[("selected", COLORS["surface"]), ("active", "#E8EDF5")],
              foreground=[("selected", COLORS["accent"])])
    style.configure("Sub.TNotebook", background=COLORS["surface"])
    style.configure("Sub.TNotebook.Tab", padding=(16, 7), background=COLORS["surface"],
                    foreground=COLORS["muted"])
    style.map("Sub.TNotebook.Tab", background=[("selected", COLORS["accent_light"]), ("active", "#F3F6FA")],
              foreground=[("selected", COLORS["accent"])])
    style.configure("Treeview", background=COLORS["surface"], fieldbackground=COLORS["surface"],
                    foreground=COLORS["text"], bordercolor=COLORS["border"], borderwidth=1,
                    rowheight=max(34, font.nametofont("TkDefaultFont", root=window).metrics("linespace") + 11))
    style.configure("Treeview.Heading", background="#F0F4F9", foreground=COLORS["muted"],
                    font=(family, 10, "bold"), padding=(10, 9), relief="flat")
    style.map("Treeview", background=[("selected", COLORS["accent_light"])],
              foreground=[("selected", COLORS["accent"])])
    # 使用按钮布局呈现日期，保留 Radiobutton 的键盘和单选行为。
    style.layout("Day.TRadiobutton", style.layout("TButton"))
    style.configure("Day.TRadiobutton", padding=(6, 11), anchor="center", justify="center",
                    background="#F4F6FA", foreground=COLORS["muted"], borderwidth=1,
                    bordercolor="#F4F6FA", font=(family, 10))
    style.map("Day.TRadiobutton", background=[("selected", COLORS["accent_light"]), ("active", "#E8EDF5")],
              foreground=[("selected", COLORS["accent"])],
              bordercolor=[("selected", COLORS["accent"])])
    return family
