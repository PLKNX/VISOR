# VISOR launcher: запускает встроенное защищённое приложение (.vpk) или установленный патч
import sys, os, re, json, time, traceback
# стандартные модули, которые могут понадобиться патчам (попадают в сборку PyInstaller)
import wave, base64, hashlib, hmac, marshal, zipfile, shutil, subprocess, threading, queue, socket, ssl, struct, ctypes, webbrowser, datetime, collections, statistics
import urllib.request, urllib.parse, urllib.error, http.client, concurrent.futures, itertools, math, random, tempfile, uuid, csv, io, glob, string
import email, html, html.parser, logging, typing, functools, operator, copy, decimal, fractions, binascii, zlib, bz2, lzma, platform, signal, secrets
import http.server, locale, logging.handlers
try:
    import winreg
except ImportError:
    pass
import webview
import vpk

ROOT = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "VISOR")
PATCHES = os.path.join(ROOT, "patches")


def _j(p, d=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def _w(p, o):
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(o, f, ensure_ascii=False)
    except Exception:
        pass


def bundled_path():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "visor_app.vpk")


def update_of(path):
    try:
        return int(vpk.read_header(path).get("update", 0))
    except Exception:
        return 0


def choose():
    bp = bundled_path()
    cur = _j(os.path.join(PATCHES, "current.json"))
    if not cur:
        return bp
    pp = os.path.join(PATCHES, str(cur.get("update")), "visor_app.vpk")
    if not os.path.exists(pp) or update_of(pp) <= update_of(bp):
        return bp
    try:
        vpk.verify_file(pp)
    except Exception:
        return bp
    boot_p = os.path.join(PATCHES, "boot.json")
    boot = _j(boot_p, {}) or {}
    if boot.get("update") == cur.get("update") and not boot.get("ok") and boot.get("tries", 0) >= 2:
        try:
            os.remove(os.path.join(PATCHES, "current.json"))
        except OSError:
            pass
        return bp
    if boot.get("update") != cur.get("update"):
        boot = {"update": cur.get("update"), "ok": False, "tries": 0}
    boot["tries"] = boot.get("tries", 0) + (0 if boot.get("ok") else 1)
    _w(boot_p, boot)
    return pp


def run(path):
    header, code = vpk.load(path)
    g = {"__name__": "visor_app", "__file__": path, "_VPK_VERIFY": vpk.verify_file}
    exec(code, g)
    g["main"]()


if __name__ == "__main__":
    path = choose()
    try:
        run(path)
    except SystemExit:
        raise
    except Exception:
        _w(os.path.join(ROOT, "last_error.json"), {"path": path, "error": traceback.format_exc(), "ts": time.time()})
        if path != bundled_path():
            try:
                os.remove(os.path.join(PATCHES, "current.json"))
            except OSError:
                pass
            run(bundled_path())
        else:
            raise
