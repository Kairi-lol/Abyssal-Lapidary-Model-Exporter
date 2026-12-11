<img src="assets/icon.png" width="128" align="right">

# Abyssal Lapidary Model Exporter

Turns jewelry you design in Abyssal Lapidary into a 3MF file you can 3D print or edit in Fusion, Blender or a slicer. Works with your own designs and with ones you subscribed to on the Workshop.

Every part comes out as its own object (band, setting, gem, each ornament), sized to a real ring size, or to a length you pick for necklaces, earrings and the rest.

This repo has no game files in it. The tool reads the parts from your own copy of the game.

## Download

From [Releases](https://github.com/Kairi-lol/Abyssal-Lapidary-Model-Exporter/releases), pick one:

- `AbyssalLapidaryModelExporter-setup.exe` installs it for your user (no admin needed) with a Start menu shortcut. Uninstall from Windows Settings like any app.
- `AbyssalLapidaryModelExporter-portable.exe` is a single file. Put it in its own folder; it keeps its data in a `data` folder next to itself.

The app checks this page when it starts. If there's a newer version an **Update** button shows up; nothing changes until you click it.

## First time setup

The game's files can only be read with a small map file that the game makes while running. The tool does this for you:

1. Open the exporter.
2. Click **Get parts from game**.
3. The game starts by itself. Don't touch it. When the main menu loads, the tool closes the game, removes the mod and reads the parts. Takes a few minutes.

You only do this once. Do it again if a game update breaks something.

## Where your designs come from

The tool doesn't need the game running to see your designs. It reads the files the game already saves:

- Your designs: `%LOCALAPPDATA%\GCMC\Saved\JewelryDesigns`. Save a design in the game's jewelry workbench and it shows up here.
- Workshop designs: Steam downloads these when you subscribe, into `steamapps\workshop\content\3797790`.

The list updates when you switch back to the tool, so save in the game, alt-tab over, and the new design is there. **Refresh** does the same by hand. **Open file** lets you pick a `.gcmdesign` from anywhere else.

You don't need to run **Get parts from game** again for new designs. Only do that after a game update adds new pieces; the tool tells you when a design uses a piece it doesn't have.

## Exporting a design

1. Pick a design from the list. Your saved designs and Workshop subscriptions show up there.
2. Pick a size. Rings use US or EU ring sizes. Anything else uses the length of its longest side in mm. **Scale** grows or shrinks the whole piece on top of that.
3. Untick any parts you don't want. Click a part to see which one it is.
4. Click **Export 3MF**.

Turn: left drag. Move: right drag. Zoom: scroll wheel.

## Adding and removing the mod yourself

**Get parts from game** adds and removes the mod on its own. If you want to do it by hand, use the **Add mod** and **Remove mod** buttons.

The mod is UE4SS plus a tiny script that saves the map file. It goes in:

    <game folder>\GCMC\Binaries\Win64\

as `dwmapi.dll` and a `ue4ss` folder. Removing it deletes both. If you already had UE4SS for other mods, Remove mod only takes out our script and leaves the rest alone.

If anything goes wrong, Steam > right click Abyssal Lapidary > Properties > Installed Files > **Verify integrity of game files** puts the game back to stock.

## Printing

These are made for resin printers. A ring is too small and detailed for most FDM printers.

- Resin holds detail down to about 0.3 mm. Thinner bits break off or don't print, so use **Untick thinner than 0.3 mm** first.
- Print it solid. Rings this size don't need hollowing.
- Tilt it 30 to 45 degrees and put supports on the inside of the band so the outside stays clean.
- For a metal ring, print in castable resin and have it cast (lost wax).

## Things to know

- Some ornament meshes aren't fully closed, so you may need to repair them before merging everything into one body.
- Please don't sell prints of other people's Workshop designs.

## Building from source

Needs Python 3.12+, .NET 10 SDK, [Inno Setup 6](https://jrsoftware.org/isinfo.php), and `pip install numpy PySide6 pyinstaller` (plus `trimesh pytest` for the tests).

    python build_exe.py

Both files end up in `build`.

Run without building: `python -m lapidary`

## Credits

- [UE4SS](https://github.com/UE4SS-RE/RE-UE4SS) for the map file
- [CUE4Parse](https://github.com/FabianFG/CUE4Parse) for reading the game files
- [trimesh](https://github.com/mikedh/trimesh) and Qt for the rest

Not made by or affiliated with Light Worm or XD. Abyssal Lapidary belongs to them.

## License

GPLv3. If you share a changed version, share its source too.
