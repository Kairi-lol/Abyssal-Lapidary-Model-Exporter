import sys

if "--selftest" in sys.argv:
    from lapidary import build
    design, out = sys.argv[2], sys.argv[3]
    parts, info = build.build(design, build.Library())
    for p in parts:
        build.preview_obj(p.mesh)
    build.write_3mf(parts, out, build.RING_SIZES_MM["US 7"] / (build.ring_inner_diameter(parts) or build.DEFAULT_RING_UNITS))
    sys.exit(0 if parts and not info["missing"] else 1)

from lapidary.app import main

main()
