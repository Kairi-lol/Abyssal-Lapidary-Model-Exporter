import struct
import sys
import zipfile
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lapidary import build, gcmdesign  # noqa: E402


def test_xform_rotation_and_scale():
    s = 2 ** -0.5
    m = build._ue_xform({"Rotation": (0, 0, s, s), "Translation": (0, 0, 5), "Scale3D": (2, 1, 1)})
    assert np.allclose(m @ [1, 0, 0, 1], [0, 2, 5, 1])


def volume(m):
    v = m.vertices[m.faces]
    return np.einsum("ij,ij->i", v[:, 0], np.cross(v[:, 1], v[:, 2])).sum() / 6


def test_place_keeps_faces_outward_when_mirrored():
    t = trimesh.creation.box()
    box = build.Mesh(t.vertices, t.faces[:, ::-1])
    for mirror in (np.eye(4), np.diag([1.0, -1, 1, 1])):
        assert volume(build._place(box, mirror)) > 0


def test_unwrap_roundtrip():
    payload = b"GVAS" + b"\0" * 20
    head = build.gcmdesign.MAGIC + struct.pack("<IBqq", 1, 1, len(payload), 0) + b"\0" * 4
    assert len(head) == 0x21
    assert gcmdesign.unwrap(head + zlib.compress(payload)) == payload


def test_3mf_is_valid_xml(tmp_path):
    t = trimesh.creation.box()
    p = build.Part("a", "Gold", (1, 2, 3), build.Mesh(t.vertices, t.faces))
    out = tmp_path / "t.3mf"
    build.write_3mf([p, p], out, 2.0)
    with zipfile.ZipFile(out) as z:
        root = ET.fromstring(z.read("3D/3dmodel.model"))
    ns = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
    assert len(root.findall(f"{ns}resources/{ns}object")) == 2


_ws = build.gamedata.workshop_dir()
SAPPHIRE = next((_ws / "3852855689").glob("*.gcmdesign"), Path("missing")) if _ws and (_ws / "3852855689").exists() else Path("missing")


def test_ring_scale_matches_ring_size(tmp_path):
    import pytest
    if not SAPPHIRE.exists() or not (build.gamedata.data_dir() / "parts.json").exists():
        pytest.skip("needs the workshop design and the part cache")
    parts, info = build.build(SAPPHIRE, build.Library())
    assert not info["missing"]
    scale = build.RING_SIZES_MM["US 7"] / build.ring_inner_diameter(parts)
    out = tmp_path / "s.3mf"
    build.write_3mf(parts, out, scale)
    ns = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
    root = ET.fromstring(zipfile.ZipFile(out).read("3D/3dmodel.model"))
    band = next(o for o in root.iter(f"{ns}object") if o.get("name").endswith(" Band"))
    v = np.array([[float(x.get(a)) for a in "xyz"] for x in band.iter(f"{ns}vertex")])
    r = np.hypot(v[:, 1] - v[:, 1].mean(), v[:, 2] - v[:, 2].mean())
    assert abs(2 * r.min() - 17.32) < 0.05
    metrics = dict(gcmdesign.load(SAPPHIRE)["Package"]["JewelryActorInfo"]["Metrics"])
    assert abs(metrics["E_JewelryMetric::NewEnumerator1"] - 2.8) < 1e-9


def test_ring_sizes():
    assert build.RING_SIZES_MM["US 7"] == 17.32
    assert abs(build.RING_SIZES_MM["EU 54"] - 17.19) < 0.01


def test_design_name():
    if SAPPHIRE.exists():
        assert gcmdesign.name_of(SAPPHIRE) == "蓝宝石"


def test_preview_obj_normals_point_out():
    t = trimesh.creation.box()
    text = build.preview_obj(build.Mesh(t.vertices, t.faces))
    vn = np.array([[float(x) for x in l.split()[1:]] for l in text.splitlines() if l.startswith("vn ")])
    v = np.array([[float(x) for x in l.split()[1:]] for l in text.splitlines() if l.startswith("v ")])
    assert (np.einsum("ij,ij->i", vn, v) > 0).all()


def test_obj_merge(tmp_path):
    f = tmp_path / "q.obj"
    f.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nv 1 0 0\nv 1 1 0\nf 1 2 3\nf 4 5 3\n")
    m = build.load_obj(f)
    assert len(m.vertices) == 4 and len(m.faces) == 2


def test_gem_grows_to_fill_setting():
    t = trimesh.creation.annulus(r_min=2.0, r_max=2.5, height=1.0)
    setting = build.Mesh(t.vertices, t.faces)
    g = trimesh.creation.icosphere(subdivisions=3, radius=1.5)
    gem = build.Mesh(g.vertices, g.faces)
    assert abs(build.gem_fit(gem, np.eye(4), setting, np.eye(4)) - 2.0 / 1.5) < 0.02
