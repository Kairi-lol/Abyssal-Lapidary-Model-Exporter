import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from . import __version__, gamedata

REPO = "Kairi-lol/Abyssal-Lapidary-Model-Exporter"
PORTABLE = "AbyssalLapidaryModelExporter-portable.exe"
SETUP = "AbyssalLapidaryModelExporter-setup.exe"


def _ver(tag):
    try:
        return tuple(int(x) for x in tag.lstrip("v").split(".")[:3])
    except ValueError:
        return (0,)


def installed() -> bool:
    return (gamedata.app_dir() / "installed.txt").exists()


def check():
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                 headers={"User-Agent": "AbyssalLapidaryModelExporter"})
    rel = json.load(urllib.request.urlopen(req, timeout=8))
    if _ver(rel.get("tag_name", "")) <= _ver(__version__):
        return None
    want = SETUP if installed() else PORTABLE
    asset = next((a for a in rel.get("assets", []) if a["name"] == want), None)
    return (rel["tag_name"].lstrip("v"), asset["browser_download_url"] if asset else rel["html_url"])


def apply(url, log=print):
    if not url.endswith(".exe"):
        os.startfile(url)
        return False
    log("Downloading update...")
    data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "AbyssalLapidaryModelExporter"}),
                                  timeout=300).read()
    flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    if installed():
        setup = Path(tempfile.gettempdir()) / SETUP
        setup.write_bytes(data)
        subprocess.Popen([str(setup), "/SILENT"], creationflags=subprocess.DETACHED_PROCESS)
        return True
    me = Path(sys.executable)
    new = me.with_name(me.stem + ".new.exe")
    new.write_bytes(data)
    script = Path(tempfile.gettempdir()) / "alme_update.cmd"
    script.write_text(
        f'@echo off\r\n:wait\r\ntimeout /t 1 /nobreak >nul\r\n'
        f'move /y "{new}" "{me}" >nul 2>&1 || goto wait\r\nstart "" "{me}"\r\ndel "%~f0"\r\n')
    subprocess.Popen(["cmd", "/c", str(script)], creationflags=flags)
    return True
