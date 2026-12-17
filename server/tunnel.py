"""Cloudflare hızlı tüneli (hesap gerekmez) + adresi ntfy.sh üzerinden telefona duyurma."""
import json
import os
import re
import subprocess
import threading
import time
import urllib.request

CF_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
NTFY = "https://ntfy.sh/"
URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
NO_WINDOW = 0x08000000


class Tunnel:
    def __init__(self, data_dir, port, topic, version, on_status):
        self.exe = os.path.join(data_dir, "cloudflared.exe")
        self.port, self.topic, self.version = port, topic, version
        self.on_status = on_status
        self.url = None
        self.proc = None
        self._stop = False
        self._published_at = 0

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        threading.Thread(target=self._watch, daemon=True).start()

    def stop(self):
        self._stop = True
        if self.proc:
            try:
                self.proc.kill()
            except Exception:
                pass

    def restart(self):
        if self.proc:
            try:
                self.proc.kill()
            except Exception:
                pass

    # cloudflared yoksa indir
    def _ensure_exe(self):
        if os.path.exists(self.exe) and os.path.getsize(self.exe) > 1_000_000:
            return True
        self.on_status("Tünel aracı indiriliyor…")
        tmp = self.exe + ".part"
        try:
            urllib.request.urlretrieve(CF_URL, tmp)
            os.replace(tmp, self.exe)
            return True
        except Exception as e:
            self.on_status(f"Tünel aracı indirilemedi: {e}")
            return False

    def _run(self):
        while not self._stop:
            if not self._ensure_exe():
                time.sleep(30)
                continue
            self.url = None
            self.on_status("Tünel açılıyor…")
            try:
                self.proc = subprocess.Popen(
                    [self.exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{self.port}"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                    encoding="utf-8", errors="ignore", creationflags=NO_WINDOW)
                for line in self.proc.stdout:
                    m = URL_RE.search(line)
                    if m and not self.url:
                        self.url = m.group(0)
                        self.on_status("Bağlanmaya hazır", self.url)
                        self.publish()
                self.proc.wait()
            except Exception as e:
                self.on_status(f"Tünel hatası: {e}")
            if not self._stop:
                self.url = None
                self.on_status("Tünel koptu, yeniden açılıyor…")
                time.sleep(5)

    def publish(self):
        if not self.url:
            return
        body = json.dumps({"url": self.url, "v": self.version, "ts": int(time.time())}).encode()
        for _ in range(5):
            try:
                req = urllib.request.Request(NTFY + self.topic, data=body, method="POST",
                                             headers={"Title": "UzakEkran", "Priority": "1"})
                urllib.request.urlopen(req, timeout=15).read()
                self._published_at = time.time()
                return
            except Exception:
                time.sleep(10)

    def _watch(self):
        """Tünel çalışıyor mu kontrol et; adresi düzenli olarak tekrar duyur."""
        fails = 0
        while not self._stop:
            time.sleep(60)
            if not self.url:
                continue
            try:
                urllib.request.urlopen(self.url + "/api/ping", timeout=15).read()
                fails = 0
            except Exception:
                fails += 1
                if fails >= 3:
                    fails = 0
                    self.restart()
                    continue
            if time.time() - self._published_at > 3 * 3600:
                self.publish()
