"""Derleme sırasında simgeleri üretir (web PNG'leri + Windows .ico)."""
import os
import sys
from PIL import Image, ImageDraw

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def icon(size, bg=True):
    img = Image.new("RGBA", (size, size), (11, 18, 32, 255) if bg else (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size
    d.rounded_rectangle([s*.12, s*.2, s*.88, s*.68], radius=s*.06, fill=(37, 99, 235))
    d.rectangle([s*.18, s*.26, s*.82, s*.62], fill=(219, 234, 254))
    d.rectangle([s*.44, s*.68, s*.56, s*.76], fill=(37, 99, 235))
    d.rounded_rectangle([s*.3, s*.76, s*.7, s*.82], radius=s*.02, fill=(37, 99, 235))
    d.polygon([(s*.46, s*.34), (s*.46, s*.56), (s*.51, s*.51), (s*.56, s*.6), (s*.59, s*.58), (s*.54, s*.49), (s*.61, s*.48)], fill=(15, 23, 42))
    return img


web = os.path.join(root, "web")
icon(192).save(os.path.join(web, "icon-192.png"))
icon(512).save(os.path.join(web, "icon-512.png"))
icon(180).convert("RGB").save(os.path.join(web, "apple-touch-icon.png"))
icon(256, bg=False).save(os.path.join(root, "server", "icon.ico"), sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
print("simgeler hazır")
