"""Builds the portable exe: python build_exe.py  ->  dist/AbyssalLapidaryModelExporter.exe"""
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
subprocess.run(["dotnet", "publish", "-c", "Release", "-o", str(root / "dist-extractor"), "-nologo", "-v", "q"],
               cwd=root / "extractor", check=True)
args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
        "--name", "AbyssalLapidaryModelExporter",
        "--add-binary", f"{root / 'dist-extractor' / 'lapidary-extractor.exe'};.",
        "--collect-submodules", "PySide6.Qt3DCore", "--collect-submodules", "PySide6.Qt3DRender",
        "--collect-submodules", "PySide6.Qt3DExtras",
        "--exclude-module", "matplotlib", "--exclude-module", "tkinter", "--exclude-module", "pytest"]
# trimesh pulls these in as optional extras; the app doesn't use them
for mod in ["cupy", "cupyx", "nvidia", "scipy", "sklearn", "skimage", "PIL", "jedi", "IPython", "pandas", "sympy",
            "networkx", "shapely", "rtree", "pyglet", "lxml", "numba", "torch", "cv2", "embreex", "manifold3d",
            "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQuick", "PySide6.QtQml",
            "PySide6.QtPdf", "PySide6.QtMultimedia", "PySide6.QtCharts", "PySide6.QtGraphs"]:
    args += ["--exclude-module", mod]
icon = root / "assets" / "icon.ico"
if icon.exists():
    args += ["--icon", str(icon), "--add-data", f"{icon};."]
args.append(str(root / "run.py"))
subprocess.run(args, cwd=root, check=True)
print("built", root / "dist" / "AbyssalLapidaryModelExporter.exe")
