import argparse
import sys

from . import build


def cli():
    ap = argparse.ArgumentParser(prog="python -m lapidary", description="Abyssal Lapidary design to 3MF")
    ap.add_argument("design", nargs="?", help=".gcmdesign file (no args opens the app)")
    ap.add_argument("out", nargs="?", help="3MF to write; without it the app opens with the design loaded")
    ap.add_argument("--ring-size", default="US 7", choices=list(build.RING_SIZES_MM))
    ap.add_argument("--scale", type=float, help="mm per game unit, overrides --ring-size")
    a = ap.parse_args()
    if not a.out:
        from .app import main
        main()
        return
    parts, info = build.build(a.design, build.Library())
    scale = a.scale or build.RING_SIZES_MM[a.ring_size] / (build.ring_inner_diameter(parts) or build.DEFAULT_RING_UNITS)
    build.write_3mf(parts, a.out, scale)
    print(f"{len(parts)} parts, {scale:.4f} mm/unit -> {a.out}")
    if info["missing"]:
        print("missing meshes:", ", ".join(sorted(set(info["missing"]))), file=sys.stderr)


cli()
