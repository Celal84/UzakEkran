"""Cloudflare hızlı tüneli (hesap gerekmez) + adresi ntfy.sh üzerinden telefona duyurma."""
import json
import logging
import os
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

CF_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
NTFY = "https://ntfy.sh/"
# api.trycloudflare.com hata satırlarında geçer, tünel adresi değildir
URL_RE = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")
# IP ile sorulur: bilgisayarın DNS'ine bağlı değil
DOH = ("https://1.1.1.1/dns-query?type=A&name=", "https://8.8.8.8/resolve?type=A&name=")
NO_WINDOW = 0x08000000
log = logging.getLogger("tunnel")
HEARTBEAT = 600  # sn: telefon "son görülme"yi buradan anlar
# sn: Cloudflare adresi DNS'e 2-14 dk gecikmeyle yazabiliyor; erken yenilemek süreci baştan başlatır
UNVERIFIED_LIMIT = 1200


class Tunnel:
    def __init__(self, data_dir, port, topic, version, on_status, is_busy=lambda: False):
        self.exe = os.path.join(data_dir, "cloudflared.exe")
        self.port, self.topic, self.version = port, topic, version
        self.on_status = on_status
        self.url = None
        self.proc = None
        self._stop = False
        self._published_at = 0
        self.url_since, self.url_count = 0, 0  # bu açılışta kaç adres alındı
        self.is_busy = is_busy  # telefon bağlıyken True: tünel yenilenmez
        self._pub_lock = threading.Lock()

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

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
                registered = threading.Event()
                for line in self.proc.stdout:
                    line = line.strip()
                    if "Registered tunnel connection" in line:
                        registered.set()
                    if " ERR " in line or " WRN " in line or "Registered tunnel" in line:
                        log.info("cloudflared: %s", line[:300])
                    m = URL_RE.search(line)
                    if m and not self.url:
                        self._published_at = 0
                        self.url = m.group(0)
                        self.url_since, self.url_count = time.time(), self.url_count + 1
                        log.info("tünel adresi: %s", self.url)
                        threading.Thread(target=self._monitor, args=(self.url, registered), daemon=True).start()
                self.proc.wait()
            except Exception as e:
                log.exception("tünel hatası")
                self.on_status(f"Tünel hatası: {e}")
            if not self._stop:
                self.url = None
                self.on_status("Tünel koptu, yeniden açılıyor…")
                time.sleep(5)

    def dns_exists(self, host):
        """Adres genel DNS'te var mı? True / False / None (sorulamadı)."""
        for server in DOH:
            try:
                req = urllib.request.Request(server + host, headers={"Accept": "application/dns-json"})
                data = json.loads(urllib.request.urlopen(req, timeout=10).read())
                if data.get("Status") == 0 and data.get("Answer"):
                    return True
                if data.get("Status") in (0, 3):
                    return False
            except Exception as e:
                log.info("genel DNS sorulamadı: %s", e)
        return None

    def check(self, url):
        """True: erişiliyor, False: tünel bozuk, None: karar verilemiyor (yenileme)."""
        try:
            return urllib.request.urlopen(url + "/api/ping", timeout=10).read() == b"ok"
        except urllib.error.HTTPError as e:
            log.info("erişim denemesi başarısız: %s", e)
            return False
        except Exception as e:
            log.info("erişim denemesi başarısız: %s", e)
            exists = self.dns_exists(urllib.parse.urlsplit(url).hostname)
            if isinstance(getattr(e, "reason", None), socket.gaierror):
                # Yalnız bu PC'nin DNS'i çözemiyor olabilir; genel DNS'te varsa telefon bağlanabilir
                return exists
            return None if exists is None else False

    def _monitor(self, url, registered):
        """Adresi hemen duyur, sonra izle. Yalnız bu adres geçerli olduğu sürece çalışır."""
        registered.wait(30)
        if self.url != url or self._stop:
            return
        self.on_status("Adres yayılıyor, birkaç dakika sürebilir", url)
        self.publish()
        started, verified, fails = time.time(), False, 0
        while True:
            time.sleep(60 if verified else 20)
            if self.url != url or self._stop:
                return
            ok = self.check(url)
            if self.url != url or self._stop:
                return
            if self.is_busy():
                ok = True  # telefon bağlı: tünel çalışıyor demektir
            if ok:
                fails = 0
                if not verified:
                    verified = True
                    self.on_status("Bağlanmaya hazır", url)
                    self.publish()
            elif ok is False:
                fails += 1
            expired = fails >= 3 if verified else ok is False and time.time() - started > UNVERIFIED_LIMIT
            if expired:
                log.warning("tünel yanıt vermiyor, yenileniyor")
                self.restart()
                return
            if time.time() - self._published_at > HEARTBEAT:
                self.publish()

    def usage(self):
        """Ücretsiz hizmetlerin bu bilgisayar için kalan hakkı."""
        def get(u):
            req = urllib.request.Request(u, headers={"User-Agent": "UzakEkran"})
            return json.loads(urllib.request.urlopen(req, timeout=8).read())

        out = {"tunnel": {"since": int(self.url_since), "count": self.url_count}, "ntfy": None, "github": None}
        try:  # bu sorgu mesaj hakkından düşmez
            d = get(NTFY + "v1/account")
            out["ntfy"] = {"left": d["stats"]["messages_remaining"], "limit": d["limits"]["messages"],
                           "reset": d["stats"].get("reset_at")}
        except Exception as e:
            log.info("ntfy kullanımı alınamadı: %s", e)
        try:  # rate_limit sorgusu da haktan düşmez
            c = get("https://api.github.com/rate_limit")["resources"]["core"]
            out["github"] = {"left": c["remaining"], "limit": c["limit"], "reset": c["reset"]}
        except Exception as e:
            log.info("GitHub kullanımı alınamadı: %s", e)
        return out

    def publish(self):
        url = self.url
        if not url:
            return
        with self._pub_lock:
            for _ in range(5):
                if self.url != url or self._stop:
                    return  # eski adres yenisinin üstüne yazılmasın
                body = json.dumps({"url": url, "v": self.version, "ts": int(time.time())}).encode()
                try:
                    req = urllib.request.Request(NTFY + self.topic, data=body, method="POST",
                                                 headers={"Title": "UzakEkran", "Priority": "1"})
                    urllib.request.urlopen(req, timeout=15).read()
                    self._published_at = time.time()
                    return
                except Exception as e:
                    log.warning("adres duyurulamadı: %s", e)
                    if getattr(e, "code", None) == 429:  # kota dolu: bir sonraki turu bekle
                        return
                    time.sleep(10)
