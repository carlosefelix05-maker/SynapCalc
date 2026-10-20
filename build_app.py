#!/usr/bin/env python3
"""Genera la app instalable (PWA) de SynapCalc en ./app a partir de synapcalc.html.

Uso:  python3 build_app.py
Vuelve a ejecutarlo cada vez que cambie synapcalc.html; la versión del caché
se calcula del contenido, así los teléfonos reciben la actualización sola.
"""
import hashlib
import json
import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "synapcalc.html"
OUT = ROOT / "app"

ACCENT = (13, 107, 136)      # --accent claro
WHITE = (255, 255, 255)
BG_LIGHT = "#F2F5F7"
BG_DARK = "#0D151B"


# ---------- Íconos (PNG sin dependencias) ----------
def png_bytes(w, h, rgba_rows):
    raw = b"".join(b"\x00" + bytes(row) for row in rgba_rows)
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def shape(x, y, glyph_scale, rounded):
    """Devuelve el color del punto (x, y) en [0,1]² o None si es transparente."""
    if rounded:  # esquina redondeada del fondo
        r = 0.22
        cx, cy = min(max(x, r), 1 - r), min(max(y, r), 1 - r)
        if math.hypot(x - cx, y - cy) > r:
            return None
    # coordenadas del glifo, centradas y escaladas
    gx = 0.5 + (x - 0.5) / glyph_scale
    gy = 0.5 + (y - 0.5) / glyph_scale
    # gota: círculo + triángulo tangente
    ccx, ccy, cr = 0.5, 0.60, 0.25
    apex = 0.12
    inside = math.hypot(gx - ccx, gy - ccy) <= cr
    if not inside and apex <= gy <= ccy:
        d = ccy - apex
        half = cr * math.sqrt(1 - (cr / d) ** 2)        # semiancho en el punto de tangencia
        ty = ccy - cr * cr / d                          # altura de la tangencia
        if gy <= ty:
            w = half * (gy - apex) / (ty - apex)
            inside = abs(gx - 0.5) <= w
    if not inside:
        return ACCENT
    # trazo de pulso (ECG) dentro de la gota
    pts = [(0.30, 0.62), (0.42, 0.62), (0.47, 0.50), (0.53, 0.74), (0.58, 0.62), (0.70, 0.62)]
    if any(seg_dist(gx, gy, *pts[i], *pts[i + 1]) <= 0.028 for i in range(len(pts) - 1)):
        return ACCENT
    return WHITE


def make_icon(size, glyph_scale=1.0, rounded=False, ss=4):
    rows = []
    for j in range(size):
        row = []
        for i in range(size):
            acc = [0, 0, 0, 0]
            for sj in range(ss):
                for si in range(ss):
                    c = shape((i + (si + 0.5) / ss) / size, (j + (sj + 0.5) / ss) / size, glyph_scale, rounded)
                    if c:
                        acc[0] += c[0]; acc[1] += c[1]; acc[2] += c[2]; acc[3] += 255
            n = ss * ss
            a = acc[3] / n
            if a:
                row += [round(acc[0] * 255 / acc[3]), round(acc[1] * 255 / acc[3]), round(acc[2] * 255 / acc[3]), round(a)]
            else:
                row += [0, 0, 0, 0]
        rows.append(row)
    return png_bytes(size, size, rows)


# ---------- Página ----------
HEAD = """<!doctype html>
<html lang="es-MX">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="{bg_light}" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="{bg_dark}" media="(prefers-color-scheme: dark)">
<meta name="description" content="Calculadora de UCI: infusiones, diuresis, peso predicho y riesgo quirúrgico.">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" href="icon-192.png" type="image/png">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="SynapCalc">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<style>:root{{color-scheme:light;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}}body{{margin:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif}}img{{max-width:100%}}[hidden]{{display:none!important}}</style>
</head>
<body>
"""

SW_REGISTER = """
<script>
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
}
</script>
</body>
</html>
"""

SW = """// Service worker de SynapCalc: funciona sin internet.
const CACHE = "synapcalc-{version}";
const CORE = ["./", "index.html", "manifest.webmanifest", "icon-192.png", "icon-512.png", "icon-maskable-512.png", "apple-touch-icon.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(CORE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith("synapcalc-") && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

// Responde desde el caché al instante y lo actualiza en segundo plano.
self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  const isFont = url.hostname === "fonts.googleapis.com" || url.hostname === "fonts.gstatic.com";
  if (url.origin !== self.location.origin && !isFont) return;
  e.respondWith(caches.open(CACHE).then(async cache => {
    const key = req.mode === "navigate" ? "index.html" : req;
    const hit = await cache.match(key);
    const net = fetch(req).then(res => {
      if (res && (res.ok || res.type === "opaque")) cache.put(key, res.clone());
      return res;
    }).catch(() => hit);
    return hit || net;
  }));
});
"""


def main():
    OUT.mkdir(exist_ok=True)
    body = SRC.read_text(encoding="utf-8")
    page = HEAD.format(bg_light=BG_LIGHT, bg_dark=BG_DARK) + body + SW_REGISTER
    (OUT / "index.html").write_text(page, encoding="utf-8")

    icons = {
        "icon-192.png": make_icon(192, rounded=True),
        "icon-512.png": make_icon(512, rounded=True, ss=3),
        "icon-maskable-512.png": make_icon(512, glyph_scale=0.78, ss=3),
        "apple-touch-icon.png": make_icon(180, glyph_scale=0.88),
    }
    for name, data in icons.items():
        (OUT / name).write_bytes(data)

    manifest = {
        "name": "SynapCalc",
        "short_name": "SynapCalc",
        "description": "Calculadora de UCI: infusiones, diuresis, peso predicho y riesgo quirúrgico.",
        "lang": "es-MX",
        "start_url": "./",
        "scope": "./",
        "id": "./",
        "display": "standalone",
        "orientation": "any",
        "background_color": BG_LIGHT,
        "theme_color": "#0D6B88",
        "categories": ["medical", "utilities"],
        "icons": [
            {"src": "icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    (OUT / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    h = hashlib.sha256(page.encode() + json.dumps(manifest).encode()).hexdigest()[:10]
    (OUT / "sw.js").write_text(SW.replace("{version}", h), encoding="utf-8")
    print(f"App generada en {OUT} (versión {h})")


if __name__ == "__main__":
    main()
