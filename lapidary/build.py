import json
import os
from concurrent.futures import ThreadPoolExecutor
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import gamedata, gcmdesign

NO_GUID = "0" * 32

METAL_RGB = {
    "Gold": (212, 175, 55), "Silver": (200, 200, 205), "Copper": (184, 115, 51),
    "Platinum": (229, 228, 226), "Iron": (120, 120, 125), "Bronze": (176, 141, 87),
}
GEM_RGB = {"Sapphire": (40, 80, 200), "Ruby": (200, 20, 50), "Emerald": (20, 160, 80), "Diamond": (230, 240, 255)}
US_SIZES = {f"US {s:g}": round(11.63 + 0.8128 * s, 2) for s in [x / 4 for x in range(12, 61)]}
METRIC_SIZES = {f"EU {c}": round(c / np.pi, 2) for c in range(40, 77)}
RING_SIZES_MM = {**US_SIZES, **METRIC_SIZES}
DEFAULT_RING_UNITS = 22.075


@dataclass
class Mesh:
    vertices: np.ndarray
    faces: np.ndarray

    @classmethod
    def merged(cls, vertices, faces):
        v, inv = np.unique(np.round(np.asarray(vertices, np.float64), 6), axis=0, return_inverse=True)
        f = inv.reshape(-1)[np.asarray(faces, np.int64)]
        f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
        return cls(v, f)


def load_obj(path) -> Mesh:
    v, f = [], []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("v "):
                v.append(line.split()[1:4])
            elif line.startswith("f "):
                f.append([int(x.split("/")[0]) - 1 for x in line.split()[1:4]])
    return Mesh.merged(np.array(v, np.float64), np.array(f, np.int64).reshape(-1, 3))


@dataclass
class Part:
    name: str
    material: str
    rgb: tuple
    mesh: Mesh


def short(path: str) -> str:
    return path.rsplit(".", 1)[-1] if path else ""


def _split(t):
    sc = t.get("Scale3D") or (1, 1, 1)
    if isinstance(sc, dict):
        sc = [sc.get(k, 1) for k in "XYZ"]
    rt = _ue_xform({**t, "Scale3D": (1, 1, 1)})
    return rt, np.diag([*sc, 1.0])


def friendly(comp: str, mesh: str) -> str:
    if "RingBase" in comp:
        return "Band"
    if comp.startswith("BasicShape_"):
        return comp.removeprefix("BasicShape_") + " shape"
    if "Setting" in mesh:
        return mesh.removeprefix("SM_").replace("_", " ")
    return comp.removeprefix("JewelryComp_").replace("_New_", " ").replace("_", " ")


def _ue_xform(t) -> np.ndarray:
    def vec(v, n, default):
        if v is None:
            return default
        if isinstance(v, dict):
            return [v.get(k, d) for k, d in zip("XYZW"[:n], default)]
        return list(v)
    x, y, z, w = vec(t.get("Rotation"), 4, [0, 0, 0, 1])
    tr = vec(t.get("Translation"), 3, [0, 0, 0])
    sc = vec(t.get("Scale3D"), 3, [1, 1, 1])
    n = (x * x + y * y + z * z + w * w) ** 0.5 or 1
    x, y, z, w = x / n, y / n, z / n, w / n
    rot = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ])
    m = np.eye(4)
    m[:3, :3] = rot @ np.diag(sc)
    m[:3, 3] = tr
    return m


class Library:
    def __init__(self, cache=None):
        self.cache = Path(cache) if cache else gamedata.data_dir()
        self.assets = json.loads((self.cache / "parts.json").read_text(encoding="utf-8"))
        self._meshes = {}

    def props(self, name):
        return (self.assets.get(name) or {}).get("Properties") or {}

    def keep(self, names):
        self._meshes = {n: m for n, m in self._meshes.items() if n in names}

    def mesh(self, name) -> Mesh:
        if name not in self._meshes:
            self._meshes[name] = load_obj(self.cache / "meshes" / f"{name}.obj")
        return self._meshes[name]

    def resolve(self, comp: str, variant: str):
        p = self.props(comp)
        vprops = self.props(variant) if variant else {}
        if not vprops and not p.get("MeshOverride") and p.get("Variants"):
            vprops = self.props(p["Variants"][0]["ObjectName"].split("'")[1])
        src = vprops if vprops.get("MeshOverride") else p
        ref = src.get("MeshOverride")
        if not ref:
            return None, None
        name = ref["ObjectName"].split("'")[1]
        xf = src.get("MeshOverrideTransform") or p.get("MeshOverrideTransform") or {}
        return name, _ue_xform(xf)


def _place(mesh: Mesh, m: np.ndarray) -> Mesh:
    v = mesh.vertices @ m[:3, :3].T + m[:3, 3]
    # UE is left-handed, so flipping Y also fixes the face winding
    v[:, 1] *= -1
    f = mesh.faces[:, ::-1] if np.linalg.det(m[:3, :3]) < 0 else mesh.faces
    return Mesh(v, f.copy())


def gem_fit(gem: Mesh, gem_m, setting: Mesh, setting_m) -> float:
    v = setting.vertices
    top = v[v[:, 2] > v[:, 2].max() - 0.1 * np.ptp(v[:, 2])]
    g = gem.vertices @ (np.linalg.inv(setting_m) @ gem_m)[:3, :3].T
    gx, gy = np.abs(g[:, 0]).max(), np.abs(g[:, 1]).max()
    near_x, near_y = top[np.abs(top[:, 1]) < 0.1 * gy], top[np.abs(top[:, 0]) < 0.1 * gx]
    if not len(near_x) or not len(near_y):
        return 1.0
    k = min(np.abs(near_x[:, 0]).min() / gx, np.abs(near_y[:, 1]).min() / gy)
    return float(k) if 1.0 < k < 2.0 else 1.0


POOL = ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 4))


def build(design_path, lib: Library):
    pkg = gcmdesign.load(design_path)["Package"]
    actor = pkg["JewelryActorInfo"]
    gems = {gid: payload for gid, payload in actor.get("GemPayloads", [])}
    missing, jobs, holders, by_guid = [], [], {}, {}
    mirror = np.diag([1.0, -1.0, 1.0, 1.0])
    for i, c in enumerate(actor["CompInfos"]):
        comp = short(c["DA_Comp"])
        rel, scale = _split(c["RelTransform"])
        if c.get("Mirrored"):
            rel = rel @ mirror
        metal = short(c.get("CompMaterial") or "").replace("JewelryMaterial_", "") or "Metal"
        if c.get("FacetStoneGuid", NO_GUID) != NO_GUID:
            payload = gems.get(c["FacetStoneGuid"])
            if not payload:
                missing.append(f"{comp} (gem data missing)")
                continue
            md = payload["MeshData"]
            gem = Mesh.merged(np.array(md["Vertices"]), np.array(md["Triangles"]).reshape(-1, 3))
            mineral = md.get("MineralRowName") or "Gem"
            jobs.append((f"{i + 1:02d} Gem ({mineral})", mineral, GEM_RGB.get(mineral, (120, 180, 230)), gem, rel @ scale))
            holders[len(jobs) - 1] = (c.get("Support") or {}).get("SupporterGuid")
            continue
        mesh_name, extra = lib.resolve(comp, short(c.get("CompVariant") or ""))
        if not mesh_name or not (lib.cache / "meshes" / f"{mesh_name}.obj").exists():
            missing.append(comp)
            continue
        label = friendly(comp, mesh_name) + (" (mirrored)" if c.get("Mirrored") else "")
        jobs.append((f"{i + 1:02d} {label}", metal, METAL_RGB.get(metal, (180, 180, 180)), mesh_name, rel @ extra @ scale))
        by_guid[c.get("CompGuid")] = jobs[-1]

    names = {j[3] for j in jobs if isinstance(j[3], str)}
    list(POOL.map(lib.mesh, names))
    lib.keep(names)
    # the saved gem mesh is smaller than it shows in game, where it fills its setting
    for n, guid in holders.items():
        if guid in by_guid and "Setting" in by_guid[guid][0]:
            j, sj = jobs[n], by_guid[guid]
            k = gem_fit(j[3], j[4], lib.mesh(sj[3]), sj[4])
            jobs[n] = j[:4] + (j[4] @ np.diag([k, k, k, 1.0]),)
    parts = list(POOL.map(lambda j: Part(j[0], j[1], j[2], _place(lib.mesh(j[3]) if isinstance(j[3], str) else j[3], j[4])), jobs))
    info = {"type": str(actor.get("JewelryType", "")).split("::")[-1], "missing": missing,
            "name": (pkg.get("Metadata") or {}).get("DisplayName") or Path(design_path).stem}
    return parts, info


def preview_obj(mesh: Mesh) -> str:
    v, f = mesh.vertices, mesh.faces
    fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    vn = np.zeros_like(v)
    for k in range(3):
        np.add.at(vn, f[:, k], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    idx = f + 1
    return "".join([
        "".join(f"v {x:.5f} {y:.5f} {z:.5f}\n" for x, y, z in v),
        "".join(f"vn {x:.4f} {y:.4f} {z:.4f}\n" for x, y, z in vn),
        "".join(f"f {a}//{a} {b}//{b} {c}//{c}\n" for a, b, c in idx),
    ])


def ring_inner_diameter(parts) -> float | None:
    bands = [p for p in parts if p.name.endswith(" Band")]
    if not bands:
        return None
    v = bands[0].mesh.vertices
    c = v.mean(axis=0)
    axis = np.argmin(np.ptp(v, axis=0))
    other = [a for a in range(3) if a != axis]
    r = np.hypot(v[:, other[0]] - c[other[0]], v[:, other[1]] - c[other[1]])
    return 2 * float(r.min())


def write_3mf(parts, path, scale_mm: float):
    mats = []
    for p in parts:
        if p.material not in [m[0] for m in mats]:
            mats.append((p.material, p.rgb))
    mat_idx = {m[0]: i for i, m in enumerate(mats)}
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
           "<resources>", '<basematerials id="1">']
    for name, (r, g, b) in mats:
        out.append(f'<base name="{name}" displaycolor="#{r:02X}{g:02X}{b:02X}" />')
    out.append("</basematerials>")
    for n, p in enumerate(parts, start=2):
        v = p.mesh.vertices * scale_mm
        out.append(f'<object id="{n}" type="model" name="{p.name}" pid="1" pindex="{mat_idx[p.material]}"><mesh><vertices>')
        out.extend(f'<vertex x="{x:.5f}" y="{y:.5f}" z="{z:.5f}" />' for x, y, z in v)
        out.append("</vertices><triangles>")
        out.extend(f'<triangle v1="{a}" v2="{b}" v3="{c}" />' for a, b, c in p.mesh.faces)
        out.append("</triangles></mesh></object>")
    out.append("</resources><build>")
    out.extend(f'<item objectid="{n}" />' for n in range(2, len(parts) + 2))
    out.append("</build></model>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" />'
                   '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml" /></Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel" /></Relationships>')
        z.writestr("3D/3dmodel.model", "\n".join(out))
