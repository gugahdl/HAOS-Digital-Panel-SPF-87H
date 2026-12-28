"""Página do painel para tablets da rede local (feita para o iPad 2, Safari do iOS 9).

  * Porta própria (8098), desligada por padrão em config.yaml (`ports: 8098/tcp: null`).
  * Só leitura: não há nenhum POST nem acesso ao editor ou às entidades.
  * O painel mostra agenda e pessoas, então só abre com a chave (opção `chave_tablet`). Sem chave
    definida ele não abre; a página de teste, sem dados da casa, abre sempre.
  * Desenha os mesmos dados do porta-retrato, no tamanho da tela de quem pede.
  * Segue o mesmo liga/desliga do painel: "desligada" faz a página parar de segurar a tela, e o
    bloqueio automático do iPad apaga sozinho.
"""
import hmac
import json
import os
import re
import threading
import time
import urllib.parse
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import render

PORT = 8098
HERE = os.path.dirname(os.path.abspath(__file__))
MIN_SIDE, MAX_SIDE = 320, 1400
MAX_SIZES = 4               # tamanhos de tela guardados ao mesmo tempo
FILES = {"/teste": ("teste.html", "text/html; charset=utf-8"),
         "/acordado.mp4": ("acordado.mp4", "video/mp4")}     # sem dados da casa: abrem sem chave


class Screens:
    """Telas prontas por tamanho; só redesenha quando o painel mudou e alguém pediu."""

    def __init__(self, dash, to_jpeg):
        self.dash, self.to_jpeg = dash, to_jpeg
        self._lock = threading.Lock()
        self._cache = {}        # (w, h) -> {"seq", "jpeg", "v", "data", "box"}

    def get(self, w, h):
        with self._lock:
            snap = self.dash.snapshot          # (nº do desenho, dados, tela ligada?)
            if not snap:
                return None, True
            seq, data, on = snap
            c = self._cache.get((w, h))
            if c is None or c["seq"] != seq:
                d = {k: v for k, v in dict(data).items() if not k.startswith("_")}
                if d.get("radar"):
                    d["radar"] = dict(d["radar"], idx=None)      # fundo sempre com o quadro mais novo
                jpeg = self.to_jpeg(render.render(d, portrait=h > w, size=(w, h)))
                c = {"seq": seq, "jpeg": jpeg, "v": f"{zlib.crc32(jpeg):08x}", "data": d,
                     "box": d.get("_radar_box")}
                self._cache.pop((w, h), None)
                while len(self._cache) >= MAX_SIZES:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[(w, h)] = c
            return c, on

    @staticmethod
    def radar(c):
        """Posição e quadros da animação, ou None se não há o que animar."""
        rd = c["data"].get("radar") or {}
        cfg = rd.get("cfg") or {}
        if not (c["box"] and cfg.get("animate") and rd.get("get")):
            return None
        x0, y0, x1, y1 = c["box"]
        frames = rd["get"](x1 - x0 + 1, y1 - y0 + 1)
        if len(frames) < 2:
            return None
        # muda quando chega quadro novo e a cada 5 min (os rótulos dizem "há N min")
        return {"x": x0, "y": y0, "w": x1 - x0 + 1, "h": y1 - y0 + 1, "n": len(frames),
                "ms": cfg.get("frame_ms", 500),
                "k": f"{int(frames[-1][0] or 0)}-{int(time.time() // 300)}"}

    def radar_jpeg(self, c, i):
        return self.to_jpeg(render.radar_tile(c["data"], c["box"], i))


def make_handler(screens, key, log):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 30

        def log_message(self, *args):
            pass

        def _send(self, code, body, ctype, cache="no-store", extra=()):
            if isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _file(self, name, ctype):
            """Arquivo com suporte a Range: o Safari só toca vídeo de quem responde 206."""
            with open(os.path.join(HERE, name), "rb") as f:
                body = f.read()
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
            if not m or not (m[1] or m[2]):
                return self._send(200, body, ctype, extra=[("Accept-Ranges", "bytes")])
            n = len(body)
            a = int(m[1]) if m[1] else max(0, n - int(m[2]))
            b = min(n - 1, int(m[2])) if m[1] and m[2] else n - 1
            if a > b:
                return self._send(416, b"", ctype, extra=[("Content-Range", f"bytes */{n}")])
            return self._send(206, body[a:b + 1], ctype, extra=[
                ("Accept-Ranges", "bytes"), ("Content-Range", f"bytes {a}-{b}/{n}")])

        def do_GET(self):  # noqa: N802
            u = urllib.parse.urlparse(self.path)
            q = dict(urllib.parse.parse_qsl(u.query))
            path = u.path.rstrip("/") or "/"
            try:
                if path in FILES:
                    return self._file(*FILES[path])
                if not key:
                    return self._send(403, "Defina a \"Chave da página para tablet\" na aba Configuração do "
                                      "add-on e reinicie o add-on", "text/plain; charset=utf-8")
                if not hmac.compare_digest(q.get("chave", "").encode(), key.encode()):
                    return self._send(403, "Falta a chave: abra o endereço com ?chave=SUA_CHAVE no fim",
                                      "text/plain; charset=utf-8")
                if path == "/":
                    return self._file("tablet.html", "text/html; charset=utf-8")
                if path not in ("/estado", "/tela.jpg", "/radar.jpg"):
                    return self._send(404, "não encontrado", "text/plain; charset=utf-8")
                try:
                    w, h, i = (int(q.get(k, d)) for k, d in (("w", 1024), ("h", 748), ("i", 0)))
                except ValueError:
                    return self._send(400, "número inválido", "text/plain; charset=utf-8")
                w, h = (max(MIN_SIDE, min(MAX_SIDE, x)) for x in (w, h))
                c, on = screens.get(w, h)
                if path == "/estado":
                    return self._send(200, json.dumps({
                        "ligada": on, "v": c and c["v"],
                        "radar": screens.radar(c) if c and on else None}), "application/json")
                if c is None or (path == "/radar.jpg" and not c["box"]):
                    return self._send(404, "ainda não há tela", "text/plain; charset=utf-8")
                body = c["jpeg"] if path == "/tela.jpg" else screens.radar_jpeg(c, i)
                return self._send(200, body, "image/jpeg")
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                self.close_connection = True
            except Exception as e:  # noqa: BLE001
                log(f"Tablet GET {path}: {e!r}")
                self._send(500, "erro", "text/plain; charset=utf-8")

    return Handler


class TabletWeb(threading.Thread):
    def __init__(self, dash, to_jpeg, key, log, port=PORT):
        super().__init__(daemon=True, name="tablet")
        self.log, self.key = log, key
        self.server = ThreadingHTTPServer(("0.0.0.0", port),
                                          make_handler(Screens(dash, to_jpeg), key, log))
        self.server.daemon_threads = True

    def run(self):
        self.log(f"Página para tablet na porta {PORT} do add-on "
                 f"({'chave definida' if self.key else 'sem chave: só a página /teste abre'})")
        self.server.serve_forever()
