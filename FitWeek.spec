# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


root = Path(SPECPATH)
analysis = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    datas=[
        (str(root / "src" / "data" / "*.json"), "src/data"),
        (str(root / "docs" / "演示样例" / "*.json"), "docs/演示样例"),
    ],
)
modules = PYZ(analysis.pure)
executable = EXE(
    modules,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="FitWeek",
    console=False,
    upx=False,
)
