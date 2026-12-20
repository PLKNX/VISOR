# VISOR Setup — установщик/деинсталлятор с собственным интерфейсом (WebView2). Разработчик PLKNX, 2026
import os, sys, re, json, time, shutil, threading, subprocess, ctypes

IS_WIN = os.name == "nt"
APP_NAME, DEV, YEAR = "VISOR", "PLKNX", 2026
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\VISOR"


def base_dir():
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def payload_path():
    return os.environ.get("VISOR_PAYLOAD") or os.path.join(base_dir(), "VISOR.exe")


def app_version():
    try:
        import struct
        with open(os.path.join(base_dir(), "visor_app.vpk"), "rb") as f:
            head = f.read(8)
            hdr = json.loads(f.read(struct.unpack(">I", head[4:8])[0]).decode())
        return hdr.get("version", "1.0.0"), int(hdr.get("update", 1))
    except Exception:
        return "1.0.0", 1


def local_appdata():
    return os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")


DEFAULT_DIR = os.path.join(local_appdata(), "Programs", "VISOR")
DATA_ROOT = os.path.join(local_appdata(), "VISOR")
NOWIN = 0x08000000


def run_hidden(args, **kw):
    try:
        return subprocess.run(args, capture_output=True, text=True, creationflags=NOWIN if IS_WIN else 0, timeout=60, **kw)
    except Exception:
        return None


def start_menu_dir():
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "VISOR")


def make_shortcut(lnk, target, workdir):
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');$s.TargetPath='%s';$s.WorkingDirectory='%s';$s.IconLocation='%s,0';$s.Description='VISOR Valorant Tracker';$s.Save()"
          % (lnk.replace("'", "''"), target.replace("'", "''"), workdir.replace("'", "''"), target.replace("'", "''")))
    run_hidden(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps])


def desktop_dir():
    r = run_hidden(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"]) if IS_WIN else None
    d = (r.stdout or "").strip() if r else ""
    return d or os.path.join(os.path.expanduser("~"), "Desktop")


def run_cleanup(me, d):
    bat = os.path.join(os.environ.get("TEMP") or os.path.dirname(d), "visor_cleanup.bat")
    lines = ["@echo off", "for /l %%i in (1,1,30) do (", "  ping 127.0.0.1 -n 2 >nul",
             '  del /f /q "%s" >nul 2>&1' % me, '  rmdir /s /q "%s" >nul 2>&1' % d,
             '  if not exist "%s" goto done' % d, ")", ":done", '(goto) 2>nul & del /f /q "%~f0"']
    with open(bat, "w", encoding="cp866", errors="replace") as f:
        f.write("\r\n".join(lines) + "\r\n")
    subprocess.Popen(["cmd", "/c", bat], creationflags=NOWIN | 0x00000200, close_fds=True)


def detect_mode():
    args = [a.lower() for a in sys.argv[1:]]
    if any(a in ("--uninstall", "/uninstall", "-uninstall") for a in args):
        return "uninstall"
    if os.path.basename(sys.executable).lower() == "uninstall.exe":
        return "uninstall"
    return "install"


class Setup:
    def __init__(self, mode):
        self.mode = mode
        self.pct, self.step, self.error, self.done, self.running = 0, "", "", False, False
        self.steps = []
        self.install_dir = DEFAULT_DIR
        self.launch_after = True
        self.window = None
        self.cleanup = None

    # ---------- для интерфейса ----------
    def info(self):
        v, u = app_version()
        reg_dir = None
        if IS_WIN:
            try:
                import winreg
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
                    reg_dir = winreg.QueryValueEx(k, "InstallLocation")[0]
            except Exception:
                reg_dir = None
        return {"mode": self.mode, "version": v, "update": u, "dir": reg_dir or self.install_dir, "dev": DEV, "year": YEAR,
                "update_existing": bool(reg_dir) and self.mode == "install", "payload": os.path.exists(payload_path())}

    def choose_dir(self):
        try:
            import webview
            try:
                kind = webview.FileDialog.FOLDER
            except AttributeError:
                kind = webview.FOLDER_DIALOG
            r = self.window.create_file_dialog(kind)
            if r:
                p = r[0] if isinstance(r, (list, tuple)) else r
                return os.path.join(p, "VISOR") if os.path.basename(p).lower() != "visor" else p
        except Exception:
            pass
        return None

    def start(self, opts):
        if self.running:
            return False
        self.running, self.done, self.error, self.pct = True, False, "", 0
        threading.Thread(target=self._run, args=(opts or {},), daemon=True).start()
        return True

    def progress(self):
        return {"pct": round(self.pct, 1), "step": self.step, "steps": self.steps, "done": self.done, "error": self.error}

    def launch(self):
        exe = os.path.join(self.install_dir, "VISOR.exe")
        try:
            if IS_WIN and os.path.exists(exe):
                subprocess.Popen([exe], cwd=self.install_dir, creationflags=0x00000008 | 0x00000200, close_fds=True)
        except Exception:
            pass
        return True

    def minimize(self):
        try:
            self.window.minimize()
        except Exception:
            pass

    def exit(self):
        try:
            self.window.destroy()
        except Exception:
            os._exit(0)

    # ---------- выполнение ----------
    def _set(self, idx, pct=None):
        for i, s in enumerate(self.steps):
            s["state"] = "done" if i < idx else ("active" if i == idx else "wait")
        self.step = self.steps[idx]["name"] if idx < len(self.steps) else ""
        if pct is not None:
            self.pct = pct

    def _run(self, o):
        try:
            if self.mode == "uninstall":
                self._uninstall(o)
            else:
                self._install(o)
            for s in self.steps:
                s["state"] = "done"
            self.pct, self.step, self.done = 100, "Готово", True
        except Exception as e:
            self.error = str(e) or e.__class__.__name__
        self.running = False

    def _install(self, o):
        d = os.path.abspath(o.get("dir") or DEFAULT_DIR)
        self.install_dir = d
        self.steps = [{"name": n, "state": "wait"} for n in ("Подготовка", "Копирование файлов", "Деинсталлятор", "Ярлыки", "Регистрация в Windows")]
        src = payload_path()
        if not os.path.exists(src):
            raise RuntimeError("В установщике нет файла VISOR.exe. Соберите установщик заново.")
        self._set(0, 3)
        if IS_WIN:
            run_hidden(["taskkill", "/IM", "VISOR.exe", "/F"])
        time.sleep(0.5)
        os.makedirs(d, exist_ok=True)
        self._set(1, 8)
        dst = os.path.join(d, "VISOR.exe")
        tmp = dst + ".new"
        total = max(os.path.getsize(src), 1)
        done = 0
        with open(src, "rb") as fi, open(tmp, "wb") as fo:
            while True:
                b = fi.read(1024 * 1024)
                if not b:
                    break
                fo.write(b)
                done += len(b)
                self.pct = 8 + 62.0 * done / total
                time.sleep(0.02)
        os.replace(tmp, dst)
        self._set(2, 72)
        time.sleep(0.4)
        me = sys.executable if getattr(sys, "frozen", False) else None
        if me and os.path.exists(me):
            shutil.copy2(me, os.path.join(d, "Uninstall.exe"))
        self._set(3, 80)
        if IS_WIN:
            if o.get("start_menu", True):
                os.makedirs(start_menu_dir(), exist_ok=True)
                make_shortcut(os.path.join(start_menu_dir(), "VISOR.lnk"), dst, d)
            if o.get("desktop", True):
                make_shortcut(os.path.join(desktop_dir(), "VISOR.lnk"), dst, d)
        time.sleep(0.4)
        self._set(4, 92)
        if IS_WIN:
            import winreg
            v, u = app_version()
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
                for name, val in (("DisplayName", "VISOR · Valorant Tracker"), ("DisplayVersion", v), ("Publisher", DEV), ("InstallLocation", d),
                                  ("DisplayIcon", dst), ("UninstallString", '"%s" --uninstall' % os.path.join(d, "Uninstall.exe"))):
                    winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
                winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
                winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
                winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, int(total / 1024))
        time.sleep(0.4)
        self.launch_after = bool(o.get("launch", True))

    def _uninstall(self, o):
        self.steps = [{"name": n, "state": "wait"} for n in ("Остановка приложения", "Удаление ярлыков", "Очистка реестра", "Удаление файлов")]
        d = self.info()["dir"]
        self.install_dir = d
        self._set(0, 5)
        if IS_WIN:
            run_hidden(["taskkill", "/IM", "VISOR.exe", "/F"])
        time.sleep(0.6)
        self._set(1, 30)
        shutil.rmtree(start_menu_dir(), ignore_errors=True)
        for p in (os.path.join(desktop_dir(), "VISOR.lnk"),):
            try:
                os.remove(p)
            except OSError:
                pass
        time.sleep(0.4)
        self._set(2, 55)
        if IS_WIN:
            import winreg
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
            except OSError:
                pass
        time.sleep(0.4)
        self._set(3, 75)
        for _ in range(20):
            if IS_WIN:
                run_hidden(["taskkill", "/IM", "VISOR.exe", "/F", "/T"])
            try:
                os.remove(os.path.join(d, "VISOR.exe"))
            except FileNotFoundError:
                break
            except OSError:
                time.sleep(0.5)
                continue
            break
        if o.get("purge"):
            shutil.rmtree(DATA_ROOT, ignore_errors=True)
        else:
            shutil.rmtree(os.path.join(DATA_ROOT, "patches"), ignore_errors=True)
        me = sys.executable if getattr(sys, "frozen", False) else ""
        for n in (os.listdir(d) if os.path.isdir(d) else []):
            p = os.path.join(d, n)
            if me and os.path.abspath(p).lower() == os.path.abspath(me).lower():
                continue
            try:
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
            except OSError:
                pass
        self.cleanup = (me, os.path.abspath(d)) if IS_WIN and me else None
        if not self.cleanup:
            shutil.rmtree(d, ignore_errors=True)
        time.sleep(0.4)


HTML = '<!doctype html><html lang="ru"><head><meta charset="utf-8"><style>\n:root{--bg:#070c13;--red:#ff4655;--red2:#ff7a86;--cream:#ece8e1;--mut:#7f92a3;--green:#3ddc97;--line:rgba(255,255,255,.08)}\n*{box-sizing:border-box;margin:0;padding:0;user-select:none;-webkit-user-select:none}\nhtml,body{width:100%;height:100%;overflow:hidden;background:var(--bg);color:var(--cream);font-family:"Bahnschrift","Segoe UI","Noto Sans","DejaVu Sans",sans-serif}\n.win{position:relative;width:100%;height:100%;display:grid;grid-template-columns:340px 1fr;border:1px solid rgba(255,70,85,.45);background:\n radial-gradient(700px 400px at 100% 0,rgba(255,70,85,.18),transparent 60%),linear-gradient(180deg,#0d1621,#070c13);overflow:hidden}\n.tb{position:absolute;top:0;left:340px;right:0;height:44px;display:flex;justify-content:flex-end;align-items:center;gap:2px;padding-right:8px;z-index:5}\n.tb i{width:40px;height:32px;display:grid;place-items:center;font-style:normal;color:var(--mut);cursor:pointer;font-size:14px;transition:.15s}.tb i:hover{background:rgba(255,255,255,.08);color:#fff}.tb i.x:hover{background:var(--red)}\n.left{position:relative;overflow:hidden;background:linear-gradient(160deg,#1a2736 0%,#0f1822 55%,#2a0f18 130%);clip-path:polygon(0 0,100% 0,calc(100% - 46px) 100%,0 100%)}\n.left::before{content:"";position:absolute;inset:0;background:repeating-linear-gradient(115deg,rgba(255,255,255,.035) 0 1px,transparent 1px 46px)}\n.shard{position:absolute;background:linear-gradient(180deg,rgba(255,70,85,.22),rgba(255,70,85,0));transform:skewX(-18deg)}\n.s1{width:90px;height:420px;left:40px;top:-40px;animation:drift 9s ease-in-out infinite}.s2{width:46px;height:360px;left:210px;top:120px;animation:drift 12s ease-in-out infinite reverse}.s3{width:130px;height:300px;left:-30px;top:280px;opacity:.6;animation:drift 14s ease-in-out infinite}\n@keyframes drift{50%{transform:skewX(-18deg) translateY(26px)}}\n.hexg{position:absolute;inset:0;opacity:.7}\n.lc{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;padding-bottom:40px}\n.lg{animation:fl 4.5s ease-in-out infinite;filter:drop-shadow(0 0 26px rgba(255,70,85,.65))}@keyframes fl{50%{transform:translateY(-10px) rotate(-2deg)}}\n.lc h1{margin-top:22px;font-size:46px;font-weight:900;letter-spacing:.3em;margin-right:-.3em;background:linear-gradient(180deg,#fff,#c3bcb0);-webkit-background-clip:text;background-clip:text;color:transparent}\n.lc small{margin-top:8px;font-size:10px;letter-spacing:.5em;color:var(--red);font-weight:800;margin-right:-.5em}\n.ver{margin-top:22px;font-size:11px;font-weight:800;letter-spacing:.14em;color:var(--cream);padding:7px 14px;background:rgba(255,255,255,.07);clip-path:polygon(0 0,calc(100% - 8px) 0,100% 8px,100% 100%,8px 100%,0 calc(100% - 8px))}\n.dev{position:absolute;left:0;right:0;bottom:26px;text-align:center;font-size:10px;letter-spacing:.34em;color:var(--mut);font-weight:800}.dev b{display:block;font-size:20px;letter-spacing:.3em;color:var(--cream);margin-top:6px}\n.right{position:relative;padding:62px 56px 36px 40px}\n.pg{position:absolute;inset:62px 56px 36px 40px;display:none;flex-direction:column}.pg.on{display:flex;animation:in .5s cubic-bezier(.2,.8,.2,1)}\n@keyframes in{from{opacity:0;transform:translateX(30px)}to{opacity:1;transform:none}}\nh2{font-size:34px;font-weight:900;letter-spacing:.03em}h2::after{content:"";display:block;width:56px;height:4px;background:var(--red);transform:skewX(-20deg);margin:10px 0 14px}\n.lead{color:var(--mut);font-weight:600;line-height:1.6;max-width:480px}\n.feat{display:grid;gap:10px;margin:22px 0}.feat div{display:flex;align-items:center;gap:14px;font-weight:700;color:var(--cream);font-size:14px}.feat svg{flex:none;color:var(--red2)}\n.lbl{font-size:10px;letter-spacing:.2em;color:var(--mut);font-weight:800;margin-bottom:8px}\n.path{display:flex;gap:10px}.path .in{flex:1;height:42px;display:flex;align-items:center;padding:0 14px;background:rgba(255,255,255,.05);border:1px solid var(--line);font-weight:700;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;clip-path:polygon(0 0,calc(100% - 10px) 0,100% 10px,100% 100%,10px 100%,0 calc(100% - 10px))}\n.btn{height:42px;padding:0 22px;display:inline-flex;align-items:center;justify-content:center;font-weight:900;letter-spacing:.14em;font-size:12px;cursor:pointer;background:var(--red);color:#fff;clip-path:polygon(0 0,calc(100% - 12px) 0,100% 12px,100% 100%,12px 100%,0 calc(100% - 12px));transition:filter .15s,transform .1s;box-shadow:0 0 30px rgba(255,70,85,.5)}.btn:hover{filter:brightness(1.18)}.btn:active{transform:scale(.97)}.btn.alt{background:rgba(255,255,255,.1);box-shadow:none}.btn.big{height:52px;padding:0 44px;font-size:14px}\n.chk{display:flex;align-items:center;gap:12px;margin-top:12px;cursor:pointer;font-weight:700;font-size:13px}.chk .b{width:20px;height:20px;border:2px solid #4a5b6b;display:grid;place-items:center;transform:skewX(-10deg);transition:.15s}.chk.on .b{background:var(--red);border-color:var(--red);box-shadow:0 0 12px rgba(255,70,85,.7)}.chk .b::after{content:"";width:9px;height:5px;border:solid #fff;border-width:0 0 2.5px 2.5px;transform:rotate(-45deg) scale(0);transition:.15s;margin-top:-2px}.chk.on .b::after{transform:rotate(-45deg) scale(1)}\n.foot{margin-top:auto;display:flex;align-items:center;gap:14px}.foot .sp{flex:1}\n.ringw{display:flex;align-items:center;gap:36px;margin-top:8px}\n.bignum{font-size:64px;font-weight:900;line-height:1}.bignum small{font-size:24px;color:var(--mut)}\n.cur{font-size:18px;font-weight:800;margin-top:6px;color:var(--cream)}\n.steps{margin-top:26px;display:grid;gap:12px}.st{display:flex;align-items:center;gap:14px;font-weight:700;color:#4f6071;transition:color .3s}.st i{width:22px;height:22px;display:grid;place-items:center;border:2px solid #34455a;font-style:normal;font-size:11px;transform:skewX(-10deg);transition:.3s}\n.st.active{color:var(--cream)}.st.active i{border-color:var(--red);box-shadow:0 0 12px rgba(255,70,85,.7);animation:pl 1s infinite}.st.done{color:var(--mut)}.st.done i{background:var(--green);border-color:var(--green);color:#06130c}\n@keyframes pl{50%{opacity:.45}}\n.bar{height:8px;background:rgba(255,255,255,.1);transform:skewX(-20deg);margin-top:auto;overflow:hidden;position:relative}.bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#b3182b,var(--red),var(--red2));box-shadow:0 0 16px var(--red);transition:width .25s;position:relative}.bar i::after{content:"";position:absolute;inset:0;background:linear-gradient(100deg,transparent 30%,rgba(255,255,255,.55) 50%,transparent 70%);animation:sh 1.2s linear infinite}@keyframes sh{from{transform:translateX(-100%)}to{transform:translateX(100%)}}\n.ok{width:110px;height:110px;margin:6px 0 10px}.ok circle{stroke:var(--green);stroke-width:4;fill:rgba(61,220,151,.08);stroke-dasharray:300;stroke-dashoffset:300;animation:dr .8s .1s forwards}.ok path{stroke:var(--green);stroke-width:6;fill:none;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:70;stroke-dashoffset:70;animation:dr .5s .8s forwards}@keyframes dr{to{stroke-dashoffset:0}}\n.errt{color:#ff8a94;font-weight:700;margin-top:10px;max-width:480px;line-height:1.5;user-select:text}\n</style></head><body><div class="win"><div class="tb"><i id="min">—</i><i class="x" id="cls">✕</i></div>\n<div class="left"><div class="shard s1"></div><div class="shard s2"></div><div class="shard s3"></div><svg class="hexg" viewBox="0 0 340 580" preserveAspectRatio="xMidYMid slice" id="hx"></svg>\n<div class="lc"><div class="lg"><svg width="150" height="150" viewBox="0 0 64 64"><defs><linearGradient id="lgA" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff8a94"/><stop offset=".5" stop-color="#ff4655"/><stop offset="1" stop-color="#a8142a"/></linearGradient><linearGradient id="lgB" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#cdc6ba"/></linearGradient></defs><polygon points="32,2 59,17 59,47 32,62 5,47 5,17" fill="#0b121b" stroke="url(#lgA)" stroke-width="3.4" stroke-linejoin="round"/><polygon points="32,8.6 53.6,20.8 53.6,43.2 32,55.4 10.4,43.2 10.4,20.8" fill="none" stroke="rgba(255,255,255,.18)" stroke-width="1.2"/><polygon points="14.5,18.5 24,18.5 32,36.5 40,18.5 49.5,18.5 36,47 28,47" fill="url(#lgB)"/><polygon points="9.5,29.2 54.5,25.6 54.5,29.4 9.5,33" fill="#ff4655"/><circle cx="32" cy="10.6" r="1.9" fill="#ff4655"/></svg></div><h1>VISOR</h1><small>VALORANT TRACKER</small><div class="ver" id="ver"></div></div><div class="dev">РАЗРАБОТЧИК<b>PLKNX</b></div></div>\n<div class="right">\n<div class="pg on" id="p-w"><h2 id="w-t">Установка VISOR</h2><div class="lead" id="w-l">Статистика Valorant в стиле игры: ранги, матчи, агенты, друзья и оверлей поверх игры.</div>\n<div class="feat" id="feat"><div><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M5 20V11M11 20V4M17 20v-6M2 20.5h20"/></svg>Подробная статистика уровня tracker.gg</div><div><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="6"/><path d="M12 2v5M12 17v5M2 12h5M17 12h5"/></svg>Оверлей с рангами во время матча</div><div><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3v12M7 10l5 5 5-5M4 20h16"/></svg>Обновления одним файлом-патчем</div></div>\n<div id="inst-opts"><div class="lbl">ПАПКА УСТАНОВКИ</div><div class="path"><div class="in" id="dir"></div><div class="btn alt" id="browse">ИЗМЕНИТЬ</div></div>\n<div class="chk on" id="c-desk"><div class="b"></div>Ярлык на рабочем столе</div><div class="chk on" id="c-menu"><div class="b"></div>Ярлык в меню «Пуск»</div></div>\n<div id="un-opts" style="display:none"><div class="chk" id="c-purge"><div class="b"></div>Удалить также мои данные, историю и настройки</div></div>\n<div class="foot"><div class="btn alt" id="cancel">ОТМЕНА</div><div class="sp"></div><div class="btn big" id="go">УСТАНОВИТЬ</div></div></div>\n<div class="pg" id="p-p"><h2 id="p-t">Установка…</h2><div class="ringw"><div><div class="bignum"><span id="pct">0</span><small>%</small></div><div class="cur" id="cur">Подготовка</div></div></div><div class="steps" id="steps"></div><div class="bar"><i id="bar"></i></div></div>\n<div class="pg" id="p-d"><svg class="ok" viewBox="0 0 110 110"><circle cx="55" cy="55" r="48"/><path d="M33 57 L49 72 L78 40"/></svg><h2 id="d-t">VISOR установлен</h2><div class="lead" id="d-l">Всё готово. Запустите приложение — ярлык уже на рабочем столе и в меню «Пуск».</div><div class="foot"><div class="sp"></div><div class="btn alt" id="close">ЗАКРЫТЬ</div><div class="btn big" id="launch">ЗАПУСТИТЬ VISOR</div></div></div>\n<div class="pg" id="p-e"><h2>Что-то пошло не так</h2><div class="errt" id="err"></div><div class="foot"><div class="sp"></div><div class="btn alt" id="close2">ЗАКРЫТЬ</div><div class="btn big" id="retry">ПОВТОРИТЬ</div></div></div>\n</div></div>\n<script>\nconst $=s=>document.querySelector(s),API=()=>window.pywebview.api;let I={},opts={desktop:true,start_menu:true,purge:false},tm;\n(function(){let s=\'\';for(let r=0;r<7;r++)for(let q=0;q<8;q++){const cx=20+r*58,cy=20+q*70+(r%2?35:0);s+=`<polygon points="${[...Array(6)].map((_,i)=>[cx+38*Math.cos(i*Math.PI/3),cy+38*Math.sin(i*Math.PI/3)].map(Math.round).join(\',\')).join(\' \')}" fill="none" stroke="rgba(255,70,85,${.05+.01*((r+q)%5)})" stroke-width="1.4"/>`}$(\'#hx\').innerHTML=s})();\nfunction page(id){document.querySelectorAll(\'.pg\').forEach(e=>e.classList.toggle(\'on\',e.id===id))}\nlet ctx=null;function chime(f=[784,988,1175]){try{ctx=ctx||new AudioContext();f.forEach((x,i)=>{const o=ctx.createOscillator(),g=ctx.createGain(),t=ctx.currentTime+i*.11;o.frequency.value=x;o.type=\'sine\';g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(.16,t+.01);g.gain.exponentialRampToValueAtTime(.001,t+.9);o.connect(g);g.connect(ctx.destination);o.start(t);o.stop(t+1)})}catch(e){}}\nfunction toggle(id,key){$(id).onclick=()=>{opts[key]=!opts[key];$(id).classList.toggle(\'on\',opts[key])}}\nasync function init(){I=await API().info();$(\'#ver\').textContent=\'v\'+I.version+\' · ОБНОВЛЕНИЕ №\'+I.update;opts.dir=I.dir;$(\'#dir\').textContent=I.dir;\n if(I.mode===\'uninstall\'){$(\'#w-t\').textContent=\'Удаление VISOR\';$(\'#w-l\').textContent=\'Приложение будет удалено с этого компьютера. Историю матчей и настройки можно сохранить.\';$(\'#feat\').style.display=\'none\';$(\'#inst-opts\').style.display=\'none\';$(\'#un-opts\').style.display=\'block\';$(\'#go\').textContent=\'УДАЛИТЬ\';$(\'#p-t\').textContent=\'Удаление…\';$(\'#d-t\').textContent=\'VISOR удалён\';$(\'#d-l\').textContent=\'Спасибо, что пользовались VISOR.\';$(\'#launch\').style.display=\'none\'}\n else if(I.update_existing){$(\'#w-t\').textContent=\'Обновление VISOR\';$(\'#go\').textContent=\'ОБНОВИТЬ\'}\n toggle(\'#c-desk\',\'desktop\');toggle(\'#c-menu\',\'start_menu\');if(I.mode===\'uninstall\')toggle(\'#c-purge\',\'purge\');\n $(\'#browse\').onclick=async()=>{const d=await API().choose_dir();if(d){opts.dir=d;$(\'#dir\').textContent=d}};\n $(\'#min\').onclick=()=>API().minimize();$(\'#cls\').onclick=$(\'#cancel\').onclick=$(\'#close\').onclick=$(\'#close2\').onclick=()=>API().exit();\n $(\'#launch\').onclick=async()=>{await API().launch();API().exit()};$(\'#go\').onclick=$(\'#retry\').onclick=begin}\nasync function begin(){page(\'p-p\');await API().start(opts);let shown=0;tm=setInterval(async()=>{const p=await API().progress();\n $(\'#steps\').innerHTML=p.steps.map((s,i)=>`<div class="st ${s.state}"><i>${s.state===\'done\'?\'✓\':i+1}</i>${s.name}</div>`).join(\'\');\n shown+=(p.pct-shown)*.35;$(\'#pct\').textContent=Math.round(shown);$(\'#bar\').style.width=shown+\'%\';$(\'#cur\').textContent=p.step;\n if(p.error){clearInterval(tm);$(\'#err\').textContent=p.error;page(\'p-e\')}\n else if(p.done&&shown>99){clearInterval(tm);chime();setTimeout(()=>page(\'p-d\'),350)}},90)}\nwindow.addEventListener(\'pywebviewready\',init);\n\nconst EN_I={"VISOR удалён": "VISOR uninstalled", "VISOR установлен": "VISOR installed", "· ОБНОВЛЕНИЕ №": "· UPDATE #", "В установщике нет файла VISOR.exe. Соберите установщик заново.": "VISOR.exe is missing from the installer. Rebuild the installer.", "Всё готово. Запустите приложение — ярлык уже на рабочем столе и в меню «Пуск».": "All done. Launch the app — the shortcut is already on your desktop and in the Start menu.", "Готово": "Done", "Деинсталлятор": "Uninstaller", "ЗАКРЫТЬ": "CLOSE", "ЗАПУСТИТЬ VISOR": "LAUNCH VISOR", "ИЗМЕНИТЬ": "CHANGE", "Копирование файлов": "Copying files", "Нужен Microsoft Edge WebView2 Runtime.": "Microsoft Edge WebView2 Runtime is required.", "ОБНОВИТЬ": "UPDATE", "ОТМЕНА": "CANCEL", "Обновление VISOR": "Updating VISOR", "Обновления одним файлом-патчем": "Updates as a single patch file", "Оверлей с рангами во время матча": "In-match overlay with ranks", "Остановка приложения": "Stopping the app", "Очистка реестра": "Cleaning the registry", "ПАПКА УСТАНОВКИ": "INSTALL FOLDER", "ПОВТОРИТЬ": "RETRY", "Подготовка": "Preparing", "Подробная статистика уровня tracker.gg": "Detailed tracker.gg-level stats", "Приложение будет удалено с этого компьютера. Историю матчей и настройки можно сохранить.": "The app will be removed from this computer. You can keep your match history and settings.", "РАЗРАБОТЧИК": "DEVELOPER", "Регистрация в Windows": "Registering in Windows", "Спасибо, что пользовались VISOR.": "Thanks for using VISOR.", "Статистика Valorant в стиле игры: ранги, матчи, агенты, друзья и оверлей поверх игры.": "Valorant stats in the style of the game: ranks, matches, agents, friends and an in-game overlay.", "УДАЛИТЬ": "UNINSTALL", "УСТАНОВИТЬ": "INSTALL", "Удаление VISOR": "Uninstalling VISOR", "Удаление файлов": "Removing files", "Удаление ярлыков": "Removing shortcuts", "Удаление…": "Uninstalling…", "Удалить также мои данные, историю и настройки": "Also delete my data, history and settings", "Установка VISOR": "Installing VISOR", "Установка…": "Installing…", "Что-то пошло не так": "Something went wrong", "Ярлык в меню «Пуск»": "Start menu shortcut", "Ярлык на рабочем столе": "Desktop shortcut", "Ярлыки": "Shortcuts"},CYR=/[А-Яа-яЁё]/,isEN=!/^(ru|uk|be|kk)/i.test(navigator.language||\'ru\');\nfunction trI(s){if(!isEN||!CYR.test(s))return s;const t=s.trim();if(EN_I[t])return s.replace(t,EN_I[t]);let r=s;Object.keys(EN_I).sort((a,b)=>b.length-a.length).forEach(k=>{if(r.includes(k))r=r.split(k).join(EN_I[k])});return r}\nfunction trN(root){if(!isEN)return;const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);const ns=[];while(w.nextNode())ns.push(w.currentNode);ns.forEach(n=>{const p=n.parentNode;if(p&&p.tagName===\'SCRIPT\'||p&&p.tagName===\'STYLE\')return;if(CYR.test(n.nodeValue)){const r=trI(n.nodeValue);if(r!==n.nodeValue)n.nodeValue=r}})}\nif(isEN){document.documentElement.lang=\'en\';trN(document.body);new MutationObserver(ms=>{ms.forEach(m=>{if(m.type===\'characterData\'){const v=m.target.nodeValue;if(CYR.test(v)){const r=trI(v);if(r!==v)m.target.nodeValue=r}}else m.addedNodes.forEach(n=>{if(n.nodeType===1)trN(n);else if(n.nodeType===3&&CYR.test(n.nodeValue)){const r=trI(n.nodeValue);if(r!==n.nodeValue)n.nodeValue=r}})})}).observe(document.body,{childList:true,subtree:true,characterData:true})}\n</script></body></html>'


def main():
    mode = detect_mode()
    os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--autoplay-policy=no-user-gesture-required")
    import webview
    s = Setup(mode)
    w = webview.create_window("VISOR Setup" if mode == "install" else "VISOR Uninstall", html=HTML, js_api=s, width=940, height=580,
                              frameless=True, easy_drag=True, resizable=False, background_color="#070c13")
    s.window = w
    try:
        webview.start(gui="edgechromium")
        if s.cleanup:
            run_cleanup(*s.cleanup)
    except Exception as e:
        try:
            ctypes.windll.user32.MessageBoxW(0, "Нужен Microsoft Edge WebView2 Runtime.\n" + str(e)[:200], "VISOR Setup", 0x10)
            import webbrowser
            webbrowser.open("https://developer.microsoft.com/microsoft-edge/webview2/")
        except Exception:
            pass


if __name__ == "__main__":
    main()
