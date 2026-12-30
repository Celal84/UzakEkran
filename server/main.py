"""UzakEkran — Windows tarafı. iPhone'dan internet üzerinden ekranı görüp kontrol etmeyi sağlar."""
import ctypes
import json
import logging
import logging.handlers
import os
import secrets
import socket
import string
import subprocess
import sys
import threading
import time
import urllib.request

VERSION = "__VERSION__"
REPO = "Celal84/UzakEkran"
WEB_URL = "https://celal84.github.io/UzakEkran/"
APP = "UzakEkran"
IS_WIN = sys.platform == "win32"

# Ekran ölçekleme (%125, %150) olsa da koordinatlar doğru olsun
if IS_WIN:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

import tkinter as tk  # noqa: E402
from tkinter import messagebox  # noqa: E402

import qrcode  # noqa: E402
from PIL import Image, ImageDraw, ImageTk  # noqa: E402

import tunnel  # noqa: E402
import webserver  # noqa: E402

DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP)
CONFIG = os.path.join(DATA_DIR, "config.json")
LOG_FILE = os.path.join(DATA_DIR, "gunluk.txt")


def setup_logging():
    os.makedirs(DATA_DIR, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=500_000, backupCount=1, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[h])
    if sys.stdout is None:  # --windowed exe'de konsol yok
        sys.stdout = sys.stderr = open(os.devnull, "w")
    logging.getLogger("main").info("Uzak Ekran v%s başladı", VERSION)


def vtuple(v):
    try:
        return tuple(int(x) for x in v.split("_v")[-1].lstrip("v").split("."))
    except ValueError:
        return (0,)


def free_port(preferred=47800):
    for p in [preferred] + list(range(47801, 47900)):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    return preferred


def new_pairing(cfg):
    alphabet = string.ascii_lowercase + string.digits
    cfg["topic"] = "ue" + "".join(secrets.choice(alphabet) for _ in range(24))
    cfg["token"] = secrets.token_urlsafe(24)


def load_config():
    os.makedirs(DATA_DIR, exist_ok=True)
    cfg = {}
    try:
        with open(CONFIG, encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        pass
    if not cfg.get("topic") or not cfg.get("token"):
        new_pairing(cfg)
    cfg.setdefault("autostart", False)
    save_config(cfg)
    return cfg


def save_config(cfg):
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


# ---------- Windows ile başlat ----------
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_autostart(on):
    if not IS_WIN:
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, f'"{sys.executable}" --gizli')
        else:
            try:
                winreg.DeleteValue(k, APP)
            except FileNotFoundError:
                pass


# ---------- Güncelleme ----------
def check_update():
    """(yeni_sürüm, indirme_adresi, dosya_adı) ya da None."""
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                     headers={"User-Agent": APP})
        rel = json.load(urllib.request.urlopen(req, timeout=15))
        tag = rel.get("tag_name", "")
        if vtuple(tag) <= vtuple(VERSION):
            return None
        for a in rel.get("assets", []):
            if a["name"].lower().endswith(".exe"):
                return tag.split("_v")[-1], a["browser_download_url"], a["name"]
    except Exception:
        pass
    return None


def apply_update(info, on_status):
    """Yeni exe'yi indirir, eskisini silip yenisini başlatır."""
    if not getattr(sys, "frozen", False):
        on_status("Geliştirme modunda güncelleme yapılmaz")
        return
    _, url, name = info
    folder = os.path.dirname(sys.executable)
    new_path = os.path.join(folder, name)
    on_status("Yeni sürüm indiriliyor…")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": APP})
        with urllib.request.urlopen(req, timeout=120) as r, open(new_path + ".part", "wb") as f:
            while True:
                chunk = r.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
        os.replace(new_path + ".part", new_path)
    except Exception as e:
        on_status(f"Güncelleme indirilemedi: {e}")
        return
    old = sys.executable
    args = [new_path, "--guncellendi"]
    if os.path.normcase(old) != os.path.normcase(new_path):
        args += ["--sil", old]
    subprocess.Popen(args, close_fds=True)
    os._exit(0)


# ---------- Uygulama durumu ----------
class State:
    def __init__(self, cfg):
        self.config = cfg
        self.version = VERSION
        self.clients = 0
        self.update_available = None
        self.status = "Başlatılıyor…"
        self.url = None
        self.listeners = []
        self._update_req = False

    def changed(self):
        for fn in self.listeners:
            fn()

    def client_delta(self, d):
        self.clients = max(0, self.clients + d)
        self.changed()

    def set_status(self, text, url=None):
        self.status = text
        self.url = url
        self.changed()

    def request_update(self):
        def work():
            info = check_update()
            if info:
                apply_update(info, self.set_status)
        threading.Thread(target=work, daemon=True).start()


# ---------- Pencere ----------
def make_icon(size=64):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size
    d.rounded_rectangle([s * .06, s * .14, s * .94, s * .74], radius=s * .08, fill=(37, 99, 235))
    d.rectangle([s * .14, s * .22, s * .86, s * .66], fill=(219, 234, 254))
    d.rectangle([s * .42, s * .74, s * .58, s * .84], fill=(37, 99, 235))
    d.rounded_rectangle([s * .26, s * .84, s * .74, s * .92], radius=s * .03, fill=(37, 99, 235))
    return img


class Window:
    def __init__(self, state, hidden):
        self.state = state
        self.root = tk.Tk()
        self.root.title(f"Uzak Ekran v{VERSION}")
        self.root.resizable(False, False)
        self.root.configure(bg="white")
        self._icon = ImageTk.PhotoImage(make_icon(64))
        self.root.iconphoto(True, self._icon)
        self.root.protocol("WM_DELETE_WINDOW", self.hide)
        cfg = state.config

        f = ("Segoe UI", 10)
        tk.Label(self.root, text=f"Uzak Ekran v{VERSION}", font=("Segoe UI", 15, "bold"),
                 bg="white", fg="#1e3a8a").pack(pady=(14, 2))
        tk.Label(self.root, text="iPhone kamerasıyla kodu okut → aç → Paylaş → Ana Ekrana Ekle",
                 font=f, bg="white", fg="#475569").pack(padx=16)
        self.qr = tk.Label(self.root, bg="white")
        self.qr.pack(pady=8)
        self.status = tk.Label(self.root, text="", font=("Segoe UI", 10, "bold"), bg="white")
        self.status.pack()
        self.clients = tk.Label(self.root, text="", font=f, bg="white", fg="#475569")
        self.clients.pack(pady=(0, 6))

        row = tk.Frame(self.root, bg="white")
        row.pack(pady=4)
        tk.Button(row, text="Eşleşme bağlantısını kopyala", font=f, command=self.copy_link).pack(side="left", padx=4)
        tk.Button(row, text="Eşleşmeyi sıfırla", font=f, command=self.reset_pairing).pack(side="left", padx=4)
        tk.Button(row, text="Günlük", font=f, command=lambda: os.startfile(LOG_FILE) if IS_WIN else None).pack(side="left", padx=4)

        self.auto = tk.BooleanVar(value=cfg.get("autostart", False))
        tk.Checkbutton(self.root, text="Windows açılınca otomatik başlat", variable=self.auto,
                       font=f, bg="white", command=self.toggle_auto).pack(pady=4)

        self.upd = tk.Button(self.root, text="Güncelle", font=f, command=self.update_click)
        self.upd.pack(pady=(2, 14))

        self.render_qr()
        state.listeners.append(lambda: self.root.after(0, self.refresh))
        self.refresh()
        self.tray = None
        self.start_tray()
        if hidden:
            self.root.withdraw()
        threading.Thread(target=self.bg_update_check, daemon=True).start()

    def link(self):
        c = self.state.config
        return f"{WEB_URL}#p={c['topic']}.{c['token']}"

    def render_qr(self):
        img = qrcode.make(self.link(), box_size=6, border=2).convert("RGB")
        self._qr = ImageTk.PhotoImage(img)
        self.qr.configure(image=self._qr)

    def refresh(self):
        s = self.state
        ok = bool(s.url)
        self.status.configure(text=("● " if ok else "○ ") + s.status, fg="#16a34a" if ok else "#b45309")
        self.clients.configure(text=f"Bağlı cihaz: {s.clients}")
        if s.update_available:
            self.upd.configure(text=f"Güncelle (v{s.update_available[0]} hazır)", bg="#fde68a")
        else:
            self.upd.configure(text="Güncelle", bg="SystemButtonFace" if IS_WIN else "#e5e7eb")

    def copy_link(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.link())
        messagebox.showinfo(APP, "Bağlantı kopyalandı. Telefonuna gönderip Safari'de açabilirsin.")

    def reset_pairing(self):
        if not messagebox.askyesno(APP, "Eşleşmiş tüm telefonların bağlantısı kesilecek ve yeni kod okutman "
                                        "gerekecek. Devam edilsin mi?"):
            return
        new_pairing(self.state.config)
        save_config(self.state.config)
        self.render_qr()
        messagebox.showinfo(APP, "Yeni kod oluşturuldu. Uygulama yeniden başlatılıyor.")
        subprocess.Popen([sys.executable] + ([] if getattr(sys, "frozen", False) else [os.path.abspath(__file__)])
                         + ["--guncellendi"])
        os._exit(0)

    def toggle_auto(self):
        self.state.config["autostart"] = self.auto.get()
        save_config(self.state.config)
        try:
            set_autostart(self.auto.get())
        except Exception as e:
            messagebox.showerror(APP, f"Ayarlanamadı: {e}")

    def bg_update_check(self):
        while True:
            info = check_update()
            self.state.update_available = info
            self.state.changed()
            time.sleep(6 * 3600)

    def update_click(self):
        self.upd.configure(text="Kontrol ediliyor…")
        def work():
            info = check_update()
            self.state.update_available = info
            if not info:
                self.root.after(0, lambda: (messagebox.showinfo(APP, f"En güncel sürümü kullanıyorsun (v{VERSION})."),
                                            self.refresh()))
                return
            apply_update(info, self.state.set_status)
        threading.Thread(target=work, daemon=True).start()

    # --- Tepsi simgesi ---
    def start_tray(self):
        try:
            import pystray
        except Exception:
            return
        menu = pystray.Menu(
            pystray.MenuItem("Göster", lambda: self.root.after(0, self.show), default=True),
            pystray.MenuItem("Çıkış", lambda: self.root.after(0, self.quit)))
        self.tray = pystray.Icon(APP, make_icon(64), f"Uzak Ekran v{VERSION}", menu)
        threading.Thread(target=self.tray.run, daemon=True).start()

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide(self):
        if self.tray:
            self.root.withdraw()
        else:
            self.root.iconify()

    def quit(self):
        if messagebox.askyesno(APP, "Uzak Ekran kapatılsın mı? Telefondan bağlanamazsın."):
            if self.tray:
                self.tray.stop()
            os._exit(0)


def single_instance():
    if not IS_WIN:
        return True
    ctypes.windll.kernel32.CreateMutexW(None, False, "UzakEkran_tek_kopya")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def main():
    setup_logging()
    if "--guncellendi" in sys.argv:
        time.sleep(2)  # eski kopya kapansın
    if "--sil" in sys.argv:
        old = sys.argv[sys.argv.index("--sil") + 1]
        def remove_old():
            for _ in range(15):
                try:
                    os.remove(old)
                    return
                except FileNotFoundError:
                    return
                except OSError:
                    time.sleep(2)
        threading.Thread(target=remove_old, daemon=True).start()
    if not single_instance():
        r = tk.Tk(); r.withdraw()
        messagebox.showinfo(APP, "Uzak Ekran zaten çalışıyor (saat yanındaki simgeye bak).")
        return
    cfg = load_config()
    if cfg.get("autostart"):
        try:
            set_autostart(True)  # exe yolu değiştiyse güncelle
        except Exception:
            pass
    port = free_port(cfg.get("port", 47800))
    cfg["port"] = port
    save_config(cfg)
    state = State(cfg)
    webserver.run_in_thread(state, port)
    tun = tunnel.Tunnel(DATA_DIR, port, cfg["topic"], VERSION, state.set_status,
                        is_busy=lambda: state.clients > 0)
    state.usage = tun.usage
    tun.start()
    win = Window(state, hidden="--gizli" in sys.argv)
    win.root.mainloop()


if __name__ == "__main__":
    main()
