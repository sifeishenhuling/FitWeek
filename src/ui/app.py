"""FitWeek 主窗口骨架。负责人：界面与周历组。"""
try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:  # 本机 Python 未带 tkinter 时给出明确提示，避免直接崩溃
    tk = None
    ttk = None


def build(parent=None, app_state=None):
    """构建主界面并返回窗口对象。界面与周历组在此接入档案表单、周历、饮食与周报页。"""
    if tk is None:
        raise RuntimeError("当前 Python 缺少 tkinter，请安装带 tkinter 的 Python 3.10+")

    root = parent if parent is not None else tk.Tk()
    root.title("FitWeek 健身与饮食周计划")
    root.geometry("900x620")

    title = ttk.Label(root, text="FitWeek 健身与饮食周计划", font=("Microsoft YaHei", 16, "bold"))
    title.pack(pady=18)

    note = ttk.Label(
        root,
        text="项目骨架已就绪。档案表单 / 七天周历 / 饮食记录 / 打卡周报 由界面与周历组按接口规范实现。",
        wraplength=700,
        justify="center",
    )
    note.pack(pady=8)

    hint = ttk.Label(
        root,
        text="先读 README.md 与 接口规范.md，再在 feature/ui 分支开发；公共数据结构见 src/models.py。",
        wraplength=700,
        justify="center",
        foreground="#666666",
    )
    hint.pack(pady=8)

    return root


def main():
    """程序入口：创建主窗口并进入事件循环。"""
    root = build()
    root.mainloop()


if __name__ == "__main__":
    main()
