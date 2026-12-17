"""Cloudflare hızlı tüneli (hesap gerekmez) + adresi ntfy.sh üzerinden telefona duyurma."""
import json
import logging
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
log = logging.getLogger("tunnel")
HEARTBEAT = 600  # sn: telefon "son görülme"yi buradan anlar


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
                    [self.exe, "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", f"http://127.0.0.1:{self.port}"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                    encoding="utf-8", errors="ignore", creationflags=NO_WINDOW)
                for line in self.proc.stdout:
                    m = URL_RE.search(line)
                    if m and not self.url:
                        self.url = m.group(0)
                        log.info("tünel adresi: %s", self.url)
                        threading.Thread(target=self._wait_and_publish, args=(self.url,), daemon=True).start()
                self.proc.wait()
            except Exception as e:
                log.exception("tünel hatası")
                self.on_status(f"Tünel hatası: {e}")
            if not self._stop:
                self.url = None
                self.on_status("Tünel koptu, yeniden açılıyor…")
                time.sleep(5)

    def reachable(self, url):
        try:
            return urllib.request.urlopen(url + "/api/ping", timeout=10).read() == b"ok"
        except Exception as e:
            log.info("erişim denemesi başarısız: %s", e)
            return False

    def _wait_and_publish(self, url):
        """Adres internetten gerçekten erişilebilir olunca telefona duyur."""
        self.on_status("Tünel doğrulanıyor…")
        time.sleep(15)  # yeni adresin DNS kaydı yayılsın (erken sorgu olumsuz önbelleğe girer)
        for _ in range(18):  # ~3 dk
            if self.url != url or self._stop:
                return
            if self.reachable(url):
                self.on_status("Bağlanmaya hazır", url)
                self.publish()
                return
            time.sleep(10)
        log.warning("tünel bu PC'den doğrulanamadı; yine de duyuruluyor")
        self.on_status("Bağlanmaya hazır (doğrulanamadı)", url)
        self.publish()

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
            except Exception as e:
                log.warning("adres duyurulamadı: %s", e)
                time.sleep(10)

    def _watch(self):
        """Tünel çalışıyor mu kontrol et; adresi düzenli olarak tekrar duyur."""
        fails = 0
        while not self._stop:
            time.sleep(60)
            if not self.url:
                continue
            if self.reachable(self.url):
                fails = 0
            else:
                fails += 1
                if fails >= 3:
                    fails = 0
                    self.restart()
                    continue
            if fails == 0 and time.time() - self._published_at > HEARTBEAT:
                self.publish()
