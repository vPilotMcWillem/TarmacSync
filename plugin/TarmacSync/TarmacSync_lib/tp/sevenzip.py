"""Read a DSF that is packed in a 7z archive (payware and many scenery packs ship them so; X-Plane reads both).
Only what DSFs use: one file, LZMA or LZMA2 (optionally an encoded header).  Pure Python + lzma, no X-Plane calls.
Anything else: None (the caller skips the file and logs it)."""
import lzma
import struct

SIGNATURE = b"7z\xbc\xaf\x27\x1c"


class _Reader:
    def __init__(self, data):
        self.d, self.p = data, 0

    def byte(self):
        b = self.d[self.p]
        self.p += 1
        return b

    def number(self):
        """7z's variable-length UINT64."""
        first = self.byte()
        mask, value = 0x80, 0
        for i in range(8):
            if not first & mask:
                return value | ((first & (mask - 1)) << (8 * i))
            value |= self.byte() << (8 * i)
            mask >>= 1
        return value

    def take(self, n):
        out = self.d[self.p:self.p + n]
        self.p += n
        return out


def _skip_digests(r, n):
    """CRCs: 'all defined' byte, else a bit field; then 4 bytes per defined CRC."""
    if r.byte():
        defined = n
    else:
        bits = r.take((n + 7) // 8)
        defined = sum(bin(b).count("1") for b in bits)
    r.take(4 * defined)


def _pack_info(r):
    pos, count = r.number(), r.number()
    sizes = []
    while True:
        t = r.byte()
        if t == 0x00:
            return pos, sizes
        if t == 0x09:
            sizes = [r.number() for _ in range(count)]
        elif t == 0x0A:
            _skip_digests(r, count)
        else:
            raise ValueError("7z pack info %d" % t)


def _folders(r):
    if r.byte() != 0x0B:
        raise ValueError("7z folder")
    n = r.number()
    if r.byte() != 0:
        raise ValueError("7z external")
    folders = []
    for _ in range(n):
        coders, outs = [], 0
        for _ in range(r.number()):
            flag = r.byte()
            cid = r.take(flag & 0x0F)
            n_in, n_out = (r.number(), r.number()) if flag & 0x10 else (1, 1)
            props = r.take(r.number()) if flag & 0x20 else b""
            coders.append((cid, props))
            outs += n_out
        for _ in range(outs - 1):                   # bind pairs
            r.number(), r.number()
        folders.append({"coders": coders, "outs": outs})
    t = r.byte()
    if t != 0x0C:
        raise ValueError("7z unpack sizes")
    for f in folders:
        f["sizes"] = [r.number() for _ in range(f["outs"])]
    while True:
        t = r.byte()
        if t == 0x00:
            return folders
        if t == 0x0A:
            _skip_digests(r, n)
        else:
            raise ValueError("7z folder info %d" % t)


def _streams(r):
    pack, folders = None, None
    while True:
        t = r.byte()
        if t == 0x00:
            return pack, folders
        if t == 0x06:
            pack = _pack_info(r)
        elif t == 0x07:
            folders = _folders(r)
        elif t == 0x08:                             # sub-streams: not needed for one file, and nothing after it is
            return pack, folders
        else:
            raise ValueError("7z streams %d" % t)


def _decode(data, base, pack, folder):
    if len(folder["coders"]) != 1:
        raise ValueError("7z: more than one coder")
    cid, props = folder["coders"][0]
    if cid == b"\x03\x01\x01" and len(props) == 5:
        d = props[0]
        filt = {"id": lzma.FILTER_LZMA1, "lc": d % 9, "lp": (d // 9) % 5, "pb": d // 45,
                "dict_size": struct.unpack("<I", props[1:5])[0]}
    elif cid == b"\x21" and len(props) == 1:
        p = props[0]
        filt = {"id": lzma.FILTER_LZMA2, "dict_size": (2 | (p & 1)) << (p // 2 + 11) if p < 40 else 0xFFFFFFFF}
    else:
        raise ValueError("7z: coder %r" % cid)
    start = base + pack[0]
    raw = data[start:start + pack[1][0]]
    size = folder["sizes"][-1]
    out = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[filt]).decompress(raw, size)
    return out[:size]


def unpack(data):
    """The one file inside a 7z archive (bytes), or None."""
    try:
        if data[:6] != SIGNATURE:
            return None
        offset, size = struct.unpack("<QQ", data[12:28])
        r = _Reader(data[32 + offset:32 + offset + size])
        kind = r.byte()
        if kind == 0x17:                            # encoded header: decode it first
            pack, folders = _streams(r)
            r = _Reader(_decode(data, 32, pack, folders[0]))
            kind = r.byte()
        if kind != 0x01:
            return None
        pack = folders = None
        while True:
            t = r.byte()
            if t == 0x00:
                break
            if t == 0x02:                           # archive properties: not used by DSFs
                raise ValueError("7z archive properties")
            if t == 0x03:                           # additional streams
                raise ValueError("7z additional streams")
            if t == 0x04:
                pack, folders = _streams(r)
                break                               # the rest (sub-streams, file names) is not needed for one file
            if t == 0x05:
                break
        if not pack or not folders:
            return None
        return _decode(data, 32, pack, folders[0])
    except Exception:                               # noqa
        return None


def read_dsf_bytes(path):
    """The DSF's bytes, plain or unpacked from 7z; None when it is neither."""
    with open(path, "rb") as f:
        d = f.read()
    if d[:8] == b"XPLNEDSF":
        return d
    if d[:6] == SIGNATURE:
        out = unpack(d)
        if out is not None and out[:8] == b"XPLNEDSF":
            return out
    return None
