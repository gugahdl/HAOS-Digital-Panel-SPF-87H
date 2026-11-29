"""Mapa de chuva (RainViewer) sobre um mapa escuro (Esri World Dark Gray), em quadros.

  * RainViewer (API pública): ~13 quadros dos últimos 120 min, de 10 em 10 min. O plano grátis só
    vai até o zoom 7; zoom maior usa o quadro do zoom 7 ampliado (como o weather-radar-card).
  * Mapa de fundo e nomes das cidades: Esri World Dark Gray (base + reference), guardados em
    /data/tiles para nunca baixar de novo.

`RadarSource.frames(w, h, cfg)` devolve [(epoch, Image RGB w x h), ...] do mais antigo ao mais
novo. Baixa o que faltar na hora (com cache), então a primeira chamada pode levar alguns segundos;
as seguintes são instantâneas até sair um quadro novo do radar.
"""
import json
import math
import os
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

from PIL import Image, ImageChops, ImageDraw

API = "https://api.rainviewer.com/public/weather-maps.json"
BASE_URL = ("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/"
            "World_Dark_Gray_{layer}/MapServer/tile/{z}/{y}/{x}")
UA = {"User-Agent": "HomeAssistant-addon-spf_frame (porta-retrato pessoal)"}
TILE_DIR = "/data/tiles"
RADAR_MAX_ZOOM = 7
COLOR = 2            # paleta "Universal Blue" do RainViewer
OPACITY = 0.8
LIST_EVERY = 300     # relê a lista de quadros a cada 5 min
RETRY_AFTER = 120    # depois de uma falha de rede, espera 2 min antes de tentar de novo


def log(msg):
    print(f"[radar] {msg}", flush=True)


def lonlat_to_px(lon, lat, z):
    n = 256 * 2 ** z
    lat = max(-85.0, min(85.0, lat))
    x = (lon + 180.0) / 360.0 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def _get(url, timeout=12):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


class RadarSource:
    def __init__(self, tile_dir=TILE_DIR):
        self.tile_dir = tile_dir
        self._lock = threading.Lock()
        self._list = None            # (host, [(time, path), ...])
        self._list_at = 0.0
        self._fail_at = 0.0
        self._radar_tiles = {}       # (path, z, x, y) -> RGBA
        self._base = {}              # chave do mapa -> (base RGBA, rótulos RGBA)
        self._frames = {}            # (chave do mapa, path) -> RGB composto
        self._near = {}              # resultado de rain_near do quadro atual
        self.error = None

    # ------------------------------------------------------------ rede/cache
    def _offline(self):
        return time.monotonic() - self._fail_at < RETRY_AFTER

    def _frame_list(self):
        t = time.monotonic()
        if self._list and t - self._list_at < LIST_EVERY:
            return self._list
        if self._offline() and self._list:
            return self._list
        try:
            d = json.loads(_get(API))
            past = [(f["time"], f["path"]) for f in (d.get("radar") or {}).get("past") or []]
            self._list, self._list_at, self.error = (d["host"], past), t, None
            keep = {p for _, p in past}            # descarta quadros que saíram da lista
            self._radar_tiles = {k: v for k, v in self._radar_tiles.items() if k[0] in keep}
            self._frames = {k: v for k, v in self._frames.items() if k[1] in keep}
        except Exception as e:  # noqa: BLE001
            self._fail_at, self.error = t, "radar indisponível"
            log(f"lista de quadros: {e!r}")
        return self._list

    def _base_tile(self, layer, z, x, y):
        path = os.path.join(self.tile_dir, layer, str(z), str(x), f"{y}.png")
        try:
            return Image.open(path).convert("RGBA")
        except OSError:
            pass
        if self._offline():
            return None
        try:
            raw = _get(BASE_URL.format(layer=layer, z=z, x=x, y=y))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(raw)
            return Image.open(BytesIO(raw)).convert("RGBA")
        except Exception as e:  # noqa: BLE001
            self._fail_at = time.monotonic()
            log(f"mapa {layer} {z}/{x}/{y}: {e!r}")
            return None

    def _radar_tile(self, host, path, z, x, y):
        key = (path, z, x, y)
        if key not in self._radar_tiles:
            if self._offline():
                return None
            try:
                raw = _get(f"{host}{path}/256/{z}/{x}/{y}/{COLOR}/1_1.png")
                self._radar_tiles[key] = Image.open(BytesIO(raw)).convert("RGBA")
            except Exception as e:  # noqa: BLE001
                self._fail_at = time.monotonic()
                log(f"radar {z}/{x}/{y}: {e!r}")
                return None
        return self._radar_tiles[key]

    @staticmethod
    def _mosaic(get_tile, z, x0, y0, w, h):
        """Imagem w x h com o retângulo de pixels [x0, x0+w) x [y0, y0+h) do zoom z."""
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        n = 2 ** z
        for ty in range(int(y0 // 256), int((y0 + h - 1) // 256) + 1):
            if ty < 0 or ty >= n:
                continue
            for tx in range(int(x0 // 256), int((x0 + w - 1) // 256) + 1):
                tile = get_tile(z, tx % n, ty)
                if tile is not None:
                    out.alpha_composite(tile, (int(tx * 256 - x0), int(ty * 256 - y0)))
        return out

    # ------------------------------------------------------------ composição
    def _base_layers(self, w, h, lat, lon, z, labels):
        key = (w, h, round(lat, 4), round(lon, 4), z, labels)
        if key not in self._base:
            cx, cy = lonlat_to_px(lon, lat, z)
            x0, y0 = int(cx - w / 2), int(cy - h / 2)
            base = self._mosaic(lambda zz, x, y: self._base_tile("Base", zz, x, y), z, x0, y0, w, h)
            lab = (self._mosaic(lambda zz, x, y: self._base_tile("Reference", zz, x, y), z, x0, y0, w, h)
                   if labels else None)
            if not self._offline():          # só guarda se baixou tudo (até 3 tamanhos)
                if len(self._base) >= 3:
                    self._base.pop(next(iter(self._base)))
                self._base[key] = (base, lab)
            return key, base, lab
        return (key,) + self._base[key]

    @staticmethod
    def _radar_geom(w, h, lat, lon, z):
        rz = min(z, RADAR_MAX_ZOOM)
        s = 2 ** (z - rz)
        cx, cy = lonlat_to_px(lon, lat, rz)
        fx0, fy0 = cx - w / (2 * s), cy - h / (2 * s)
        ix0, iy0 = math.floor(fx0), math.floor(fy0)
        return rz, s, fx0, fy0, ix0, iy0, math.ceil(w / s) + 2, math.ceil(h / s) + 2

    def _prefetch(self, host, paths, w, h, lat, lon, z):
        """Baixa em paralelo os tiles de radar que faltam para esses quadros."""
        rz, _, _, _, ix0, iy0, mw, mh = self._radar_geom(w, h, lat, lon, z)
        n = 2 ** rz
        tiles = [(tx % n, ty) for ty in range(iy0 // 256, (iy0 + mh - 1) // 256 + 1) if 0 <= ty < n
                 for tx in range(ix0 // 256, (ix0 + mw - 1) // 256 + 1)]
        jobs = [(p, x, y) for p in paths for x, y in tiles if (p, rz, x, y) not in self._radar_tiles]
        if jobs and not self._offline():
            with ThreadPoolExecutor(max_workers=6) as ex:
                list(ex.map(lambda j: self._radar_tile(host, j[0], rz, j[1], j[2]), jobs))

    def _radar_layer(self, host, path, w, h, lat, lon, z):
        rz, s, fx0, fy0, ix0, iy0, mw, mh = self._radar_geom(w, h, lat, lon, z)
        m = self._mosaic(lambda zz, x, y: self._radar_tile(host, path, zz, x, y), rz, ix0, iy0, mw, mh)
        bx, by = fx0 - ix0, fy0 - iy0
        layer = m.resize((w, h), Image.BILINEAR, box=(bx, by, bx + w / s, by + h / s))
        if OPACITY < 1:
            a = layer.getchannel("A").point(lambda v: int(v * OPACITY))
            layer.putalpha(a)
        return layer

    def rain_near(self, lat, lon, radius_km, min_px=5):
        """Chuva no quadro mais recente do radar num raio de `radius_km` da casa.
        Devolve (tem_chuva, pixels com chuva, epoch do quadro) ou None se o radar não respondeu.
        Usa o zoom 7 (~1,1 km por pixel aqui), o máximo do plano grátis."""
        z = RADAR_MAX_ZOOM
        with self._lock:
            lst = self._frame_list()
            if not lst or not lst[1]:
                return None
            host, past = lst
            t, path = past[-1]
            key = ("near", path, round(lat, 3), round(lon, 3), radius_km)
            if key in self._near:
                return self._near[key]
            m_per_px = 156543.03392 * math.cos(math.radians(lat)) / 2 ** z
            r = max(2, int(radius_km * 1000 / m_per_px))
            cx, cy = lonlat_to_px(lon, lat, z)
            x0, y0 = int(cx) - r, int(cy) - r
            self._prefetch_rect(host, path, z, x0, y0, 2 * r + 1, 2 * r + 1)
            m = self._mosaic(lambda zz, x, y: self._radar_tile(host, path, zz, x, y),
                             z, x0, y0, 2 * r + 1, 2 * r + 1)
            if self._offline():
                return None
            wet = m.getchannel("A").point(lambda v: 255 if v > 100 else 0)
            circle = Image.new("L", wet.size, 0)
            ImageDraw.Draw(circle).ellipse([0, 0, 2 * r, 2 * r], fill=255)
            n = ImageChops.multiply(wet, circle).histogram()[255]
            res = (n >= min_px, n, t)
            self._near = {key: res}                 # só o resultado do quadro atual
            return res

    def _prefetch_rect(self, host, path, z, x0, y0, w, h):
        n = 2 ** z
        jobs = [(tx % n, ty) for ty in range(y0 // 256, (y0 + h - 1) // 256 + 1) if 0 <= ty < n
                for tx in range(x0 // 256, (x0 + w - 1) // 256 + 1)
                if (path, z, tx % n, ty) not in self._radar_tiles]
        if jobs and not self._offline():
            with ThreadPoolExecutor(max_workers=6) as ex:
                list(ex.map(lambda j: self._radar_tile(host, path, z, j[0], j[1]), jobs))

    def frames(self, w, h, cfg):
        """[(epoch, RGB w x h)] do mais antigo ao mais novo; [] se não houver nada."""
        lat, lon = float(cfg["lat"]), float(cfg["lon"])
        z = int(cfg.get("zoom", 8))
        n_frames = max(1, int(cfg.get("past_minutes", 120)) // 10 + 1)
        with self._lock:
            lst = self._frame_list()
            key, base, lab = self._base_layers(w, h, lat, lon, z, bool(cfg.get("labels", True)))
            if not lst:
                img = base.copy()
                if lab is not None:
                    img.alpha_composite(lab)
                return [(None, img.convert("RGB"))]
            host, past = lst
            if len(self._frames) > 60:           # outro tamanho/página: limpa os antigos
                self._frames = {k: v for k, v in self._frames.items() if k[0] == key}
            want = past[-n_frames:]
            self._prefetch(host, [p for _, p in want if (key, p) not in self._frames],
                           w, h, lat, lon, z)
            out = []
            for t, path in want:
                fk = (key, path)
                if fk not in self._frames:
                    img = base.copy()
                    img.alpha_composite(self._radar_layer(host, path, w, h, lat, lon, z))
                    if lab is not None:
                        img.alpha_composite(lab)
                    img = img.convert("RGB")
                    if self._offline():          # faltou tile: mostra, mas tenta de novo depois
                        out.append((t, img))
                        continue
                    self._frames[fk] = img
                out.append((t, self._frames[fk]))
            return out
