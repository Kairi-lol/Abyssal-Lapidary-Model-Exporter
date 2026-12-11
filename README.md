# lapidary-export

Turns Abyssal Lapidary jewelry designs (`.gcmdesign`, your own or Steam Workshop ones) into 3MF files for printing or editing in Fusion. Every part comes out as its own named, colored object.

## Use

    python -m lapidary                          # app: open a design, preview, pick parts, export
    python -m lapidary design.gcmdesign out.3mf --ring-size "US 7.0"

Your designs: `%LOCALAPPDATA%\GCMC\Saved\JewelryDesigns`
Workshop designs: `C:\Program Files (x86)\Steam\steamapps\workshop\content\3797790`

Rings are scaled so the band's inner diameter matches the ring size. Other pieces use the same scale as a US 7 ring unless you set the scale by hand.

Needs Python with trimesh, numpy and PySide6.

## Part cache

The app reads part meshes from `cache/` (not in git, it's game content). To build it, or rebuild after a game update:

    cd extractor
    dotnet run -- dump ../cache

That needs `cache/Mappings.usmap`. If the dump starts failing after an update, make a new one: put UE4SS (experimental build) in `GCMC/Binaries/Win64`, start the game once, press Ctrl+Numpad 6 at the main menu, copy the `.usmap` from `ue4ss/` to `cache/Mappings.usmap`, then remove UE4SS again.

## Known gaps

- A part whose variant isn't set in the design uses the first variant listed in its data asset. That matched for the designs checked so far.
- Ornament meshes from the game aren't always closed solids, so expect to repair or merge in Fusion before printing.
