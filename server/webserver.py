"""Telefonun bağlandığı HTTP + WebSocket sunucusu."""
import asyncio
import hmac
import json
import logging
import os
import string
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from aiohttp import WSMsgType, web

import capture
import winput

log = logging.getLogger("server")
INPUT_POOL = ThreadPoolExecutor(max_workers=1)
WEB_DIR = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "web")
if not os.path.isdir(WEB_DIR):
    WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

HOME = os.path.expanduser("~")
UPLOAD_DIR = os.path.join(HOME, "Downloads", "UzakEkran")


class Server:
    def __init__(self, state):
        self.state = state  # config, version, clients, on_change, request_update
        self.fails = {}
        self.app = web.Application(middlewares=[self.cors], client_max_size=4 * 1024 ** 3)
        r = self.app.router
        r.add_get("/api/ping", lambda req: web.Response(text="ok"))
        r.add_get("/api/info", self.info)
        r.add_get("/api/usage", self.usage)
        r.add_get("/ws", self.ws)
        r.add_get("/api/files", self.files)
        r.add_get("/api/download", self.download)
        r.add_post("/api/upload", self.upload)
        if os.path.isdir(WEB_DIR):
            r.add_get("/", lambda req: web.FileResponse(os.path.join(WEB_DIR, "index.html")))
            r.add_static("/", WEB_DIR)

    # ---------- Güvenlik ----------
    @web.middleware
    async def cors(self, request, handler):
        if request.method == "OPTIONS":
            resp = web.Response()
        else:
            try:
                resp = await handler(request)
            except web.HTTPException as e:
                resp = web.Response(status=e.status, text=e.text or e.reason)
        if resp.prepared:
            return resp
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Access-Control-Allow-Headers"] = "X-Token, Content-Type"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        return resp

    def _ip(self, req):
        return req.headers.get("CF-Connecting-IP") or req.remote or "?"

    def check(self, req):
        ip = self._ip(req)
        now = time.time()
        recent = [t for t in self.fails.get(ip, []) if now - t < 600]
        self.fails[ip] = recent
        if len(recent) >= 10:
            raise web.HTTPTooManyRequests(text="Çok fazla hatalı deneme, 10 dk bekleyin")
        tok = req.headers.get("X-Token") or req.query.get("t", "")
        if not hmac.compare_digest(tok.encode(), self.state.config["token"].encode()):
            recent.append(now)
            log.warning("geçersiz eşleşme kodu (%s)", ip)
            raise web.HTTPUnauthorized(text="Eşleşme kodu geçersiz")

    # ---------- Bilgi ----------
    async def info(self, req):
        self.check(req)
        return web.json_response({"name": os.environ.get("COMPUTERNAME", "PC"),
                                  "v": self.state.version, "mons": len(capture.monitors()) - 1,
                                  "update": self.state.update_available})

    async def usage(self, req):
        self.check(req)
        data = await asyncio.get_running_loop().run_in_executor(None, self.state.usage)
        return web.json_response(data)

    # ---------- Canlı ekran + kontrol ----------
    async def ws(self, req):
        self.check(req)
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=16 * 1024 * 1024)
        await ws.prepare(req)
        loop = asyncio.get_running_loop()
        cfg = {"mon": 1, "w": 1280, "q": 60, "on": True}
        ack = asyncio.Event()
        ack.set()
        self.state.client_delta(+1)
        log.info("telefon bağlandı (%s)", self._ip(req))
        await ws.send_str(json.dumps({"t": "hello", "v": self.state.version,
                                      "name": os.environ.get("COMPUTERNAME", "PC"),
                                      "mons": len(capture.monitors()) - 1,
                                      "update": self.state.update_available}))

        async def sender():
            last = None
            frame_pool = ThreadPoolExecutor(max_workers=1)
            try:
                while not ws.closed:
                    try:
                        await asyncio.wait_for(ack.wait(), timeout=5)
                    except asyncio.TimeoutError:
                        pass
                    if not cfg["on"]:
                        await asyncio.sleep(0.3)
                        continue
                    pos = winput.cursor_pos()
                    data, digest = await loop.run_in_executor(
                        frame_pool, capture.grab, cfg["mon"], cfg["w"], cfg["q"], pos, last)
                    if data is None:
                        await asyncio.sleep(0.06)
                        continue
                    last = digest
                    ack.clear()
                    await ws.send_bytes(data)
            except (ConnectionResetError, RuntimeError):
                pass
            finally:
                frame_pool.shutdown(wait=False)

        task = asyncio.create_task(sender())
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    m = json.loads(msg.data)
                except ValueError:
                    continue
                t = m.get("t")
                if t == "ack":
                    ack.set()
                elif t == "cfg":
                    cfg["mon"] = int(m.get("mon", cfg["mon"]))
                    cfg["w"] = max(480, min(int(m.get("w", cfg["w"])), 3840))
                    cfg["q"] = max(20, min(int(m.get("q", cfg["q"])), 90))
                    cfg["on"] = bool(m.get("on", True))
                    ack.set()
                elif t == "update":
                    await ws.send_str(json.dumps({"t": "msg", "s": "PC güncelleniyor, 1 dk sonra tekrar bağlanın"}))
                    self.state.request_update()
                else:
                    await loop.run_in_executor(INPUT_POOL, self.handle_input, m, cfg["mon"])
        finally:
            task.cancel()
            self.state.client_delta(-1)
        return ws

    def handle_input(self, m, mon):
        t = m.get("t")
        try:
            if t == "move":
                left, top, w, h = capture.bounds(mon)
                winput.move_to(left + float(m["x"]) * w, top + float(m["y"]) * h)
            elif t == "rel":
                b = capture.bounds(mon)  # dx, dy: ekran genişliğine/yüksekliğine oran
                winput.move_by(round(float(m["dx"]) * b[2]), round(float(m["dy"]) * b[3]), b)
            elif t == "btn":
                winput.button(m.get("b", "left"), bool(m.get("d")))
            elif t == "click":
                winput.click(m.get("b", "left"), m.get("n", 1))
            elif t == "scroll":
                winput.scroll(int(m.get("dy", 0)), int(m.get("dx", 0)))
            elif t == "key":
                winput.key(m["k"], m.get("d"))
            elif t == "hot":
                winput.hotkey(list(m["k"])[:5])
            elif t == "text":
                winput.type_text(m["s"])
            elif t == "sys":
                winput.system_action(m.get("a"))
        except Exception as e:  # tek bir hatalı komut bağlantıyı düşürmesin
            log.warning("komut hatası %s: %s", t, e)

    # ---------- Dosyalar ----------
    async def files(self, req):
        self.check(req)
        path = req.query.get("path", "")
        if not path:
            items = []
            for name in ("Desktop", "Downloads", "Documents", "Pictures"):
                p = os.path.join(HOME, name)
                if os.path.isdir(p):
                    items.append({"name": name, "path": p, "dir": True})
            items.append({"name": "Kullanıcı klasörü", "path": HOME, "dir": True})
            if sys.platform == "win32":
                for d in string.ascii_uppercase:
                    if os.path.exists(f"{d}:\\"):
                        items.append({"name": f"{d}: sürücüsü", "path": f"{d}:\\", "dir": True})
            return web.json_response({"path": "", "parent": None, "items": items})
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            raise web.HTTPNotFound(text="Klasör bulunamadı")
        items = []
        try:
            with os.scandir(path) as it:
                for e in it:
                    if e.name.startswith(("$", ".")):
                        continue
                    try:
                        is_dir = e.is_dir()
                        st = e.stat()
                        items.append({"name": e.name, "path": e.path, "dir": is_dir,
                                      "size": 0 if is_dir else st.st_size, "mtime": int(st.st_mtime)})
                    except OSError:
                        continue
        except PermissionError:
            raise web.HTTPForbidden(text="Bu klasöre erişim yok")
        items.sort(key=lambda x: (not x["dir"], x["name"].lower()))
        parent = os.path.dirname(path)
        return web.json_response({"path": path, "parent": "" if parent == path else parent,
                                  "items": items[:2000]})

    async def download(self, req):
        self.check(req)
        path = os.path.abspath(req.query.get("path", ""))
        if not os.path.isfile(path):
            raise web.HTTPNotFound(text="Dosya bulunamadı")
        name = os.path.basename(path)
        from urllib.parse import quote
        return web.FileResponse(path, headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})

    async def upload(self, req):
        self.check(req)
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        reader = await req.multipart()
        saved = []
        while True:
            part = await reader.next()
            if part is None:
                break
            if not part.filename:
                continue
            name = os.path.basename(part.filename.replace("\\", "/")) or "dosya"
            base, ext = os.path.splitext(name)
            dest, i = os.path.join(UPLOAD_DIR, name), 1
            while os.path.exists(dest):
                dest = os.path.join(UPLOAD_DIR, f"{base} ({i}){ext}")
                i += 1
            with open(dest, "wb") as f:
                while True:
                    chunk = await part.read_chunk(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
            saved.append(os.path.basename(dest))
        return web.json_response({"saved": saved, "dir": UPLOAD_DIR})


def run_in_thread(state, port):
    """Sunucuyu ayrı bir iş parçacığında çalıştırır."""
    import threading

    def _run():
        try:
            _serve()
        except Exception:
            log.exception("sunucu başlatılamadı")
            state.set_status("Sunucu başlatılamadı, günlüğe bakın")

    def _serve():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        srv = Server(state)
        runner = web.AppRunner(srv.app, access_log=None)
        loop.run_until_complete(runner.setup())
        loop.run_until_complete(web.TCPSite(runner, "127.0.0.1", port).start())
        log.info("yerel sunucu 127.0.0.1:%s", port)
        loop.run_forever()

    threading.Thread(target=_run, daemon=True).start()
