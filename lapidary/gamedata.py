"""Find the game, add/remove the map-dump mod, and pull the part meshes out of the game files."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

APP_ID = "3797790"
UE4SS_RELEASE = "https://api.github.com/repos/UE4SS-RE/RE-UE4SS/releases/tags/experimental-latest"
MOD_NAME = "LapidaryMapDump"
MARKER = ".added-by-lapidary-export"

MOD_LUA = """local done = false
LoopAsync(2000, function()
    if done then return true end
    local pc = FindFirstOf("PlayerController")
    if pc and pc:IsValid() then
        done = true
        ExecuteWithDelay(5000, function()
            ExecuteInGameThread(function() DumpUSMAP() end)
        end)
        return true
    end
    return false
end)
"""


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    d = app_dir() / "data" if getattr(sys, "frozen", False) else app_dir() / "cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def resource(name: str) -> Path:
    """File shipped inside the exe (or from the repo when running from source)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS")) / name
    return app_dir() / ("dist-extractor" if name.endswith(".exe") else "assets") / name


def extractor_exe() -> Path:
    return resource("lapidary-extractor.exe")


def steam_dir() -> Path | None:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            return Path(winreg.QueryValueEx(k, "SteamPath")[0])
    except OSError:
        p = Path(r"C:\Program Files (x86)\Steam")
        return p if p.exists() else None


def find_game() -> Path | None:
    """Game install folder (the one holding GCMC.exe)."""
    steam = steam_dir()
    if not steam:
        return None
    libs = [steam]
    vdf = steam / "steamapps" / "libraryfolders.vdf"
    if vdf.exists():
        libs += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text(errors="ignore"))]
    for lib in libs:
        acf = lib / "steamapps" / f"appmanifest_{APP_ID}.acf"
        if acf.exists():
            m = re.search(r'"installdir"\s+"([^"]+)"', acf.read_text(errors="ignore"))
            if m and (lib / "steamapps" / "common" / m.group(1)).exists():
                return lib / "steamapps" / "common" / m.group(1)
    return None


def workshop_dir() -> Path | None:
    game = find_game()
    return game.parent.parent / "workshop" / "content" / APP_ID if game else None


def designs_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", "")) / "GCMC" / "Saved" / "JewelryDesigns"


def bin_dir(game: Path) -> Path:
    return game / "GCMC" / "Binaries" / "Win64"


def mod_installed(game: Path) -> bool:
    return (bin_dir(game) / "ue4ss" / "Mods" / MOD_NAME).exists()


def have_parts() -> bool:
    return (data_dir() / "parts.json").exists() and any((data_dir() / "meshes").glob("*.obj"))


def install_mod(game: Path, log=print):
    """Puts UE4SS (downloaded from its GitHub releases) and a tiny map-dump script into the game."""
    b = bin_dir(game)
    ue = b / "ue4ss"
    if not (b / "dwmapi.dll").exists():
        log("Downloading UE4SS...")
        req = urllib.request.Request(UE4SS_RELEASE, headers={"User-Agent": "lapidary-export"})
        rel = json.load(urllib.request.urlopen(req, timeout=30))
        asset = next(a for a in rel["assets"] if re.fullmatch(r"UE4SS_v[\d.]+.*\.zip", a["name"]))
        blob = urllib.request.urlopen(asset["browser_download_url"], timeout=120).read()
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            z.extractall(b)
        (ue / MARKER).write_text("UE4SS was added by Lapidary Export; removing the mod deletes it again.\n")
        ini = ue / "UE4SS-settings.ini"
        s = ini.read_text(encoding="utf-8", errors="ignore")
        s = re.sub(r"(?m)^MajorVersion =.*$", "MajorVersion = 5", s)
        s = re.sub(r"(?m)^MinorVersion =.*$", "MinorVersion = 7", s)
        ini.write_text(s, encoding="utf-8")
        (ue / "Mods" / "mods.txt").write_text(f"{MOD_NAME} : 1\nKeybinds : 1\n")
    else:
        log("UE4SS is already installed, only adding the script.")
        mods = ue / "Mods" / "mods.txt"
        if mods.exists() and MOD_NAME not in mods.read_text():
            mods.write_text(f"{MOD_NAME} : 1\n" + mods.read_text())
    scripts = ue / "Mods" / MOD_NAME / "Scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "main.lua").write_text(MOD_LUA)
    (ue / "Mods" / MOD_NAME / "enabled.txt").write_text("")
    log("Mod added to the game.")


def remove_mod(game: Path, log=print):
    b = bin_dir(game)
    ue = b / "ue4ss"
    if (ue / MARKER).exists():
        shutil.rmtree(ue)
        (b / "dwmapi.dll").unlink(missing_ok=True)
        log("Mod and UE4SS removed. The game folder is back to normal.")
        return
    if ue.exists():
        shutil.rmtree(ue / "Mods" / MOD_NAME, ignore_errors=True)
        mods = ue / "Mods" / "mods.txt"
        if mods.exists():
            mods.write_text("".join(l for l in mods.read_text().splitlines(True) if MOD_NAME not in l))
        log("Removed the script. Your own UE4SS install was left alone.")
        return
    log("Nothing to remove.")


def game_running() -> bool:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq GCMC-Win64-Shipping.exe"], capture_output=True, text=True,
                         creationflags=subprocess.CREATE_NO_WINDOW).stdout
    return "GCMC-Win64-Shipping" in out


def close_game():
    subprocess.run(["taskkill", "/IM", "GCMC-Win64-Shipping.exe", "/F"], capture_output=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)


def make_map(game: Path, log=print, timeout=600) -> Path:
    """Starts the game through Steam, waits for the map file, copies it and closes the game."""
    ue = bin_dir(game) / "ue4ss"
    for old in ue.glob("*.usmap"):
        old.unlink()
    log("Starting the game. Leave it alone, it closes by itself once the main menu loads.")
    os.startfile(f"steam://rungameid/{APP_ID}")
    end = time.time() + timeout
    while time.time() < end:
        found = list(ue.glob("*.usmap"))
        if found:
            time.sleep(3)  # let the write finish
            dest = data_dir() / "Mappings.usmap"
            shutil.copyfile(found[0], dest)
            close_game()
            log("Got the map file, game closed.")
            return dest
        time.sleep(2)
    raise TimeoutError("No map file after 10 minutes. Did the game reach the main menu?")


def extract(game: Path, log=print):
    usmap = data_dir() / "Mappings.usmap"
    if not usmap.exists():
        raise FileNotFoundError("Map file missing, run the game step first.")
    log("Reading part meshes from the game files (about a minute)...")
    proc = subprocess.Popen([str(extractor_exe()), "dump", str(game / "GCMC" / "Content" / "Paks"), str(usmap),
                             str(data_dir())], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    for line in proc.stdout:
        line = line.strip()
        if line.startswith(("meshes", "reading")) or "exported" in line:
            log(line)
    if proc.wait() != 0 or not have_parts():
        raise RuntimeError("Extraction failed. Try making the map file again (the game may have updated).")
