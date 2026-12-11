import os
import shutil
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
sys.path.insert(0, str(root))
from lapidary import __version__

exe = root / "dist" / "AbyssalLapidaryModelExporter.exe"
shutil.copyfile(exe, root / "dist" / "AbyssalLapidaryModelExporter-portable.exe")
iscc = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe"
if not iscc.exists():
    iscc = Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe")
subprocess.run([str(iscc), f"/DAppVersion={__version__}", "/Q", str(root / "installer" / "setup.iss")], check=True)
print("built", root / "dist" / "AbyssalLapidaryModelExporter-portable.exe", "and", root / "dist" / "AbyssalLapidaryModelExporter-setup.exe")
