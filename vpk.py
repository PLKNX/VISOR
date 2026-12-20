# VISOR container: шифрованный и скомпилированный код приложения (.vpk). Разработчик PLKNX, 2026
import hashlib, hmac, json, marshal, struct, sys, zlib

MAGIC = b"VPK1"
_A = b'y\xd5ia~\x82\xeft\xac6\x90&\x80\x1bk\xfe]\x14\x02/\xa3\xc6EE\xb6\x97\x10\xdb\x16\xd9\x8d\xb4'
_B = b'\xa6\xc8\x00\x88b\xa5m\xfeb\x9f\xc2\x9f\x9c\x84f\xa2\xebJ,+Vo\x0b\xc7\x94\xc9\xb5e\x9c\tA\x14'


def _key():
    s = bytes(a ^ b for a, b in zip(_A, _B))
    return hashlib.sha256(b"VISOR|PLKNX|2026|" + s).digest()


def _stream(key, nonce, n):
    out, i = [], 0
    while sum(len(x) for x in out) < n:
        out.append(hashlib.sha256(key + nonce + i.to_bytes(8, "big")).digest())
        i += 1
    return b"".join(out)[:n]


def _xor(data, ks):
    return (int.from_bytes(data, "big") ^ int.from_bytes(ks, "big")).to_bytes(len(data), "big")


def pack(source, update, version, date, filename="visor_app"):
    import os
    code = compile(source, filename, "exec", optimize=2, dont_inherit=True)
    payload = zlib.compress(marshal.dumps(code), 9)
    header = json.dumps({"update": int(update), "version": version, "date": date, "py": [sys.version_info[0], sys.version_info[1]]}, separators=(",", ":")).encode()
    key, nonce = _key(), os.urandom(16)
    cipher = _xor(payload, _stream(key, nonce, len(payload)))
    body = MAGIC + struct.pack(">I", len(header)) + header + nonce
    tag = hmac.new(key, body + cipher, hashlib.sha256).digest()
    return body + tag + cipher


def _parse(blob):
    if blob[:4] != MAGIC:
        raise ValueError("Неверный формат файла приложения")
    hl = struct.unpack(">I", blob[4:8])[0]
    header = json.loads(blob[8:8 + hl].decode())
    o = 8 + hl
    return header, blob[o:o + 16], blob[o + 16:o + 48], blob[o + 48:], blob[:o + 16]


def verify(blob):
    header, nonce, tag, cipher, body = _parse(blob)
    if not hmac.compare_digest(tag, hmac.new(_key(), body + cipher, hashlib.sha256).digest()):
        raise ValueError("Подпись не совпала: файл повреждён или подделан")
    return header


def verify_file(path):
    with open(path, "rb") as f:
        return verify(f.read())


def read_header(path):
    with open(path, "rb") as f:
        head = f.read(8)
        hl = struct.unpack(">I", head[4:8])[0]
        return json.loads(f.read(hl).decode())


def load(path):
    with open(path, "rb") as f:
        return load_bytes(f.read())


def load_bytes(blob):
    header = verify(blob)
    if header.get("py") != [sys.version_info[0], sys.version_info[1]]:
        raise RuntimeError("Версия Python в файле (%s) не совпадает с %d.%d" % (header.get("py"), sys.version_info[0], sys.version_info[1]))
    _, nonce, tag, cipher, body = _parse(blob)
    payload = _xor(cipher, _stream(_key(), nonce, len(cipher)))
    return header, marshal.loads(zlib.decompress(payload))
