"""Ekran görüntüsü yakalama ve JPEG'e çevirme."""
import hashlib
import io
import struct
import threading

from PIL import Image

try:
    import mss
except Exception:  # Windows dışında test için
    mss = None

_local = threading.local()


def _sct():
    if not hasattr(_local, "sct"):
        _local.sct = mss.mss()
    return _local.sct


def monitors():
    """[(left, top, width, height), ...]; 0. eleman tüm ekranlar."""
    if mss is None:
        return [(0, 0, 1280, 720), (0, 0, 1280, 720)]
    return [(m["left"], m["top"], m["width"], m["height"]) for m in _sct().monitors]


def grab(index, max_w, quality, cursor, last_hash=None):
    """Bayt dizisi döner: 12 bayt başlık (imleç x,y oranı; genişlik; yükseklik) + JPEG.
    Görüntü öncekiyle aynıysa (None, hash) döner."""
    mons = monitors()
    index = index if 0 <= index < len(mons) else 1 if len(mons) > 1 else 0
    left, top, w, h = mons[index]
    if mss is None:
        img = Image.new("RGB", (w, h), (30, 60, 90))
    else:
        raw = _sct().grab({"left": left, "top": top, "width": w, "height": h})
        img = Image.frombuffer("RGB", raw.size, raw.bgra, "raw", "BGRX", 0, 1)
    if w > max_w:
        img = img.resize((max_w, max(1, int(h * max_w / w))), Image.BILINEAR)
    cx, cy = cursor
    digest = hashlib.md5(img.tobytes() + struct.pack("<ii", cx, cy)).digest()
    if digest == last_hash:
        return None, digest
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=int(quality), optimize=False)
    header = struct.pack("<ffHH", (cx - left) / w, (cy - top) / h, img.width, img.height)
    return header + buf.getvalue(), digest


def bounds(index):
    mons = monitors()
    index = index if 0 <= index < len(mons) else 1 if len(mons) > 1 else 0
    return mons[index]
