"""Reader for Abyssal Lapidary .gcmdesign files (zlib-wrapped UE 5.7 GVAS save)."""
import re
import struct
import zlib

MAGIC = b"GCMJDSN\0"

# native structs serialized as raw bytes (UE5 large world coordinates: doubles)
NATIVE = {
    "Vector": ("<3d", 24), "Rotator": ("<3d", 24), "Quat": ("<4d", 32),
    "Vector2D": ("<2d", 16), "LinearColor": ("<4f", 16), "IntPoint": ("<2i", 8),
    "Color": ("<4B", 4), "Box": None, "DateTime": ("<q", 8), "Timespan": ("<q", 8),
}

FLAG_ARRAY_INDEX, FLAG_GUID, FLAG_EXT, FLAG_BOOL_TRUE = 0x01, 0x02, 0x04, 0x10


class Reader:
    def __init__(self, b, pos=0):
        self.b, self.p = b, pos

    def take(self, n):
        v = self.b[self.p:self.p + n]
        if len(v) != n:
            raise EOFError(f"read past end at {self.p}")
        self.p += n
        return v

    def u(self, fmt):
        s = struct.calcsize(fmt)
        v = struct.unpack_from(fmt, self.b, self.p)
        self.p += s
        return v if len(v) > 1 else v[0]

    def fstr(self):
        n = self.u("<i")
        if n == 0:
            return ""
        if n < 0:
            return self.take(-n * 2)[:-2].decode("utf-16-le")
        return self.take(n)[:-1].decode("utf-8", "replace")

    def type_name(self):
        name = self.fstr()
        return [name] + [self.type_name() for _ in range(self.u("<i"))]


def unwrap(data: bytes) -> bytes:
    if data[:8] != MAGIC:
        raise ValueError("not a .gcmdesign file")
    raw_size = struct.unpack_from("<q", data, 13)[0]
    out = zlib.decompress(data[0x21:])
    if len(out) != raw_size:
        raise ValueError(f"size mismatch {len(out)} != {raw_size}")
    return out


def read_props(r: Reader) -> dict:
    out = {}
    while True:
        name = r.fstr()
        if name in ("None", ""):
            return out
        ty = r.type_name()
        size = r.u("<i")
        flags = r.u("<B")
        if flags & FLAG_ARRAY_INDEX:
            r.u("<i")
        if flags & FLAG_GUID:
            r.take(16)
        if flags & FLAG_EXT:
            if r.u("<B") & 0x02:
                r.u("<B")
        start = r.p
        if ty[0] == "BoolProperty":
            val = bool(flags & FLAG_BOOL_TRUE)
        else:
            try:
                val = read_value(r, ty, size)
            except Exception:
                val = None
            r.p = start + size  # trust the tag size
        out[re.sub(r"_\d+_[0-9A-F]{32}$", "", name)] = val


def read_value(r, ty, size=None, in_container=False):
    t = ty[0]
    if t == "StructProperty":
        sname = ty[1][0]
        nat = NATIVE.get(sname)
        if nat:
            return r.u(nat[0])
        if sname == "Guid":
            return r.take(16).hex()
        return read_props(r)
    if t == "IntProperty":
        return r.u("<i")
    if t == "UInt32Property":
        return r.u("<I")
    if t == "Int64Property":
        return r.u("<q")
    if t == "FloatProperty":
        return r.u("<f")
    if t == "DoubleProperty":
        return r.u("<d")
    if t == "BoolProperty":
        return bool(r.u("<B"))
    if t == "TextProperty":
        return read_text(r)
    if t in ("StrProperty", "NameProperty", "ObjectProperty", "SoftObjectProperty", "EnumProperty"):
        if t == "SoftObjectProperty":
            v = r.fstr()
            r.fstr()
            return v
        return r.fstr()
    if t == "ByteProperty":
        if len(ty) > 1 and ty[1][0] != "None":  # enum-typed bytes are stored by name
            return r.fstr()
        return r.u("<B")
    if t == "ArrayProperty":
        n = r.u("<i")
        inner = ty[1]
        if inner[0] == "ByteProperty":
            return r.take(n)
        return [read_value(r, inner, in_container=True) for _ in range(n)]
    if t == "MapProperty":
        removed = r.u("<i")
        for _ in range(removed):
            read_value(r, ty[1], in_container=True)
        n = r.u("<i")
        return [(read_value(r, ty[1], in_container=True), read_value(r, ty[2], in_container=True)) for _ in range(n)]
    if t == "SetProperty":
        removed = r.u("<i")
        for _ in range(removed):
            read_value(r, ty[1], in_container=True)
        n = r.u("<i")
        return [read_value(r, ty[1], in_container=True) for _ in range(n)]
    if size is not None:
        return {"_raw": t, "bytes": r.take(size)}
    raise ValueError(f"can't read {t} inside a container")


def read_text(r: Reader):
    """FText: only the plain kinds designs use; anything else comes back as None."""
    r.u("<I")  # flags
    kind = r.u("<b")
    if kind == -1:
        return r.fstr() if r.u("<I") else ""
    if kind == 0:
        r.fstr()
        r.fstr()
        return r.fstr()
    return None


def name_of(path) -> str:
    try:
        meta = load(path)["Package"].get("Metadata") or {}
        return meta.get("DisplayName") or ""
    except Exception:
        return ""


def load(path) -> dict:
    gvas = unwrap(open(path, "rb").read())
    r = Reader(gvas)
    if r.take(4) != b"GVAS":
        raise ValueError("inner data is not a GVAS save")
    save_ver, pkg_ue4, pkg_ue5 = r.u("<iii")
    r.u("<HHHI")  # engine version major/minor/patch, changelist
    r.fstr()  # branch
    r.u("<i")  # custom version format
    for _ in range(r.u("<i")):
        r.take(20)
    r.fstr()  # save class path
    if save_ver >= 3:
        r.u("<B")
    return read_props(r)
