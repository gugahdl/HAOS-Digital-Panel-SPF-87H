#!/usr/bin/env python3
"""Add-on HAOS: tela própria (800x480) no Painel do quarto Samsung SPF-87H.

  * Dashboard: lê estados pela API do HA (token automático do Supervisor),
    desenha a tela com Pillow (render.py) a cada `interval` s, alinhado ao
    relógio para a hora virar no segundo certo.
  * Frame: espera o Painel do quarto no USB, manda imagem NA HORA (ele sai do
    modo monitor ~9,5 s depois de enumerar se nada chegar) e reenvia a
    última imagem a cada `keepalive` s ou assim que houver uma nova.
  * Web: painel "Painel do quarto" no menu do HA (Ingress) para editar o
    conteúdo dos blocos, com prévia. Salva em /data/layout.json.
"""
import copy
import ctypes.util
import json
import math
import random
import os
import re
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO

import usb.backend.libusb1 as libusb1
import usb.core
import usb.util
import websocket

import radar
import render

OPTIONS_FILE = "/data/options.json"
LAYOUT_FILE = "/data/layout.json"
TODO_CACHE_FILE = "/data/todo_cache.json"   # últimos itens de cada lista (se ela cair, continuam na tela)
AGENDA_MODES = ("calendar", "todo", "both")
EDITOR_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "editor.html")
API = "http://supervisor/core/api"
WS_URL = "ws://supervisor/core/websocket"
INGRESS_PORT = 8099
INGRESS_PEERS = ("172.30.32.2", "127.0.0.1")   # Supervisor (Ingress) e testes locais
CORE_PEER = "172.30.32.1"    # o HA (rede do host) chegando em http://local-spf-frame:8099 — só /api/notify
VENDOR = 0x04E8
PID_STORAGE = 0x2033
PID_MONITOR = 0x2034
ENDPOINT_OUT = 0x02

DEFAULTS = {
    "weather_entity": "weather.forecast_home",
    "forecast_entity": "",          # vazio = o mesmo do weather_entity
    "power_entity": "",
    "energy_today_entity": "",
    "tariff_entity": "",
    "room_energy_entity": "",      # consumo de hoje só do quarto (rodapé "Quarto x · Casa y")
    "devices": [],                 # [{"name": "", "power": "sensor.x", "energy": "sensor.y"}]
    "rooms": [],                   # [{"name": "", "temperature": "sensor.x", "humidity": ""}]
    "people": [],
    "people_only_home": False,     # Pessoas: mostra só quem está em casa
    "calendars": [],
    "agenda_days": 7,
    "agenda_hide": [],
    "interval": 5,       # mínimo entre redesenhos quando um sensor muda
    "brightness_entity": "input_number.painel_quarto_brilho",
    "screen_entity": "input_boolean.painel_quarto_tela",
    "orientation": "landscape",
    "agenda_mode": "calendar",     # "calendar" | "todo" | "both" (os dois revezando no bloco)
    "agenda_alt": 15,              # modo "both": segundos de cada um (tarefas ↔ agenda)
    "todo_lists": [],              # vazio = todas as todo.* com itens
    "layout": [],                  # linhas de blocos; vazio = padrão da orientação
    "clock_style": "big",          # "big" | "compact" | "strip" (faixa fina)
    "sensors": [],                 # bloco Sensores: [{"name": "", "entity": "sensor.x"}]
    "radar": {},                   # bloco Chuva (preenchido com DEFAULT_RADAR abaixo)
    "daily_entity": "",            # bloco Previsão: previsão por dia (vazio = weather_entity)
    "forecast_rooms": True,        # bloco Previsão mostra os cômodos (quarto/umidade/externa)
    "forecast_alt": 15,            # bloco Previsão: s de cada vista (dias ↔ próximas 24 h); 0 = só dias
    "forecast_hum_alt": 5,         # bloco Previsão: s de cada (temperatura ↔ umidade); 0 = só temp.
}
MAX_SENSORS = 8
MAX_PEOPLE = 12                    # pessoas: {name, entity} — person.* ou device_tracker.*
MAX_DEVICES = 40                  # energia: os que não cabem no cartão revezam em páginas
# mapa de chuva: lat/lon vazios = local da casa (zone.home); zoom 8 como o weather-radar-card
DEFAULT_RADAR = {"lat": "", "lon": "", "zoom": 8, "animate": True, "frame_ms": 500,
                 "past_minutes": 120, "labels": True,
                 # quando mostrar o bloco: "always" | "auto" (chuva agora ou prevista) | "entity"
                 "show": "auto", "show_entity": "",
                 "rain_entity": "",   # mm/h agora (> 0 = chovendo), ex.: sensor.openweathermap_rain
                 "radius_km": 25,     # radar: chuva a até X km da casa
                 "min_mm": 0.5,       # previsão (weather de previsão, por hora): soma >= X mm
                 "hours": 3,          # ... nas próximas X horas
                 "hold_min": 30}      # continua aparecendo X min depois que a condição acaba
RADAR_SHOW = ("always", "auto", "entity")
# faixa de queda de rede (vale para todas as páginas): aparece só quando `entity` indica problema
DEFAULT_NET_ALERT = {"entity": "", "text": "SEM INTERNET"}
DEFAULTS["net_alert"] = dict(DEFAULT_NET_ALERT)
# bloco Internet: `entity` = online/offline (vazio = a mesma da queda de rede);
# `ping` = sensor em ms (ou o binary_sensor do Ping, que tem o atributo round_trip_time_avg)
# `hops` = trechos de casa no caminho (até 3, na ordem: ex. switch, roteador), cada um um sensor
# de ping; `download`/`upload` = sensores do último teste de velocidade (ex.: Speedtest)
DEFAULT_INTERNET = {"entity": "", "ping": "", "hops": [], "download": "", "upload": ""}
MAX_HOPS = 3
# versículo do dia revezando com um bloco (padrão: Energia). Vem de uma entidade do HA (atributos
# text/reference, ex.: integração Bible API); se ela não tiver texto, usa a lista offline versiculos.json
DEFAULT_VERSE = {"enabled": False, "with": "energy", "show_s": 20, "other_s": 10,
                 "entity": "sensor.verse_of_the_day"}
DEFAULTS["verse"] = dict(DEFAULT_VERSE)
# lista própria em /data/versiculos.json (sobrevive a atualizações) tem preferência sobre a embutida
VERSES_FILE_USER = "/data/versiculos.json"
VERSES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "versiculos.json")
_VERSES = {}


def verse_of_day(day=None):
    """{"ref", "text", "translation"} do dia (o mesmo o dia todo; ordem embaralhada fixa)."""
    if "list" not in _VERSES:
        try:
            path = VERSES_FILE_USER if os.path.isfile(VERSES_FILE_USER) else VERSES_FILE
            d = json.load(open(path, encoding="utf-8"))
            _VERSES["list"], _VERSES["tr"] = d.get("verses") or [], d.get("translation") or ""
        except (OSError, ValueError) as e:
            log(f"Versículos indisponíveis: {e!r}")
            _VERSES["list"], _VERSES["tr"] = [], ""
        order = list(range(len(_VERSES["list"])))
        random.Random(1607).shuffle(order)
        _VERSES["order"] = order
    lst = _VERSES["list"]
    if not lst:
        return None
    day = day or datetime.now().date()
    v = lst[_VERSES["order"][day.toordinal() % len(lst)]]
    return {"ref": v.get("ref", ""), "text": v.get("text", ""), "translation": _VERSES["tr"]}
DEFAULTS["internet"] = dict(DEFAULT_INTERNET)
# bloco Tarefas/Agenda: "always" | "entity" (só enquanto a entidade indica presença + hold_min)
DEFAULT_AGENDA_SHOW = {"mode": "always", "entity": "", "hold_min": 10}
DEFAULTS["agenda_show"] = dict(DEFAULT_AGENDA_SHOW)
PRESENT = {"on", "home", "true", "detected", "occupied", "open", "playing"}
NET_BAD = {"off", "offline", "disconnected", "down", "false", "not_home", "error"}


def net_problem(st):
    """A entidade de rede indica queda? `unknown`/`unavailable` (ex.: HA reiniciando) não contam."""
    if not st:
        return False
    s = str(st.get("state", "")).lower()
    if s in ("unknown", "unavailable", ""):
        return False
    if (st.get("attributes") or {}).get("device_class") == "problem":
        return s == "on"
    return s in NET_BAD


def internet_entities(o):
    """(entidade online/offline, entidade do ping) do bloco Internet."""
    net = o.get("internet") or {}
    ping = net.get("ping") or ""
    online = net.get("entity") or (o.get("net_alert") or {}).get("entity") or ""
    if not online and ping.startswith("binary_sensor."):
        online = ping                     # o binary_sensor do Ping já diz se responde
    return online, ping


def ping_ms(st):
    """Ping em ms: estado de um sensor (ms ou s) ou atributo do binary_sensor do Ping."""
    if not st:
        return None
    a = st.get("attributes") or {}
    try:
        if str(st.get("entity_id", "")).startswith("binary_sensor."):
            v = a.get("round_trip_time_avg")
            return None if v is None else float(v)
        v = float(st["state"])
    except (TypeError, ValueError, KeyError):
        return None
    return v * 1000 if a.get("unit_of_measurement") == "s" else v


def _changed_at(st):
    try:
        return datetime.fromisoformat(st["last_changed"]).astimezone().replace(tzinfo=None)
    except (KeyError, TypeError, ValueError):
        return None


# ---- faixa "Avisos": informações gerais paradas + notificações temporárias por cima
MAX_INFO = 6
DEFAULTS["info_items"] = []          # [{name, entity}] mostrados quando não há aviso
NOTICE_EVENT = "painel_quarto_aviso"
NOTICE_COLORS = {
    "amarelo": (255, 196, 0), "laranja": (255, 140, 40), "vermelho": (240, 72, 64),
    "verde": (64, 200, 112), "azul": (64, 150, 255), "ciano": (40, 200, 220),
    "roxo": (170, 110, 255), "rosa": (255, 100, 170), "branco": (230, 232, 236),
}
MDI_CSS = "/app/mdi.css"
# ícone de um item parado da faixa sem `icon` próprio: por device_class, senão por domínio
INFO_ICONS = {
    "temperature": "thermometer", "humidity": "water-percent", "power": "flash",
    "energy": "lightning-bolt", "illuminance": "brightness-5", "timestamp": "clock-outline",
    "battery": "battery", "connectivity": "lan-connect", "door": "door", "window": "window-open",
    "motion": "motion-sensor", "occupancy": "home-account", "monetary": "cash",
    "precipitation": "weather-rainy", "wind_speed": "weather-windy", "pressure": "gauge",
    "sun": "white-balance-sunny", "person": "account", "device_tracker": "cellphone",
    "light": "lightbulb", "switch": "power-plug", "input_boolean": "toggle-switch",
    "climate": "thermostat", "media_player": "play-circle", "weather": "weather-partly-cloudy",
    "todo": "clipboard-list", "calendar": "calendar", "binary_sensor": "checkbox-blank-circle",
    "sensor": "information-outline",
    "sensor.sun_next_rising": "weather-sunset-up", "sensor.sun_next_setting": "weather-sunset-down",
    "sensor.sun_next_dawn": "weather-sunset-up", "sensor.sun_next_dusk": "weather-sunset-down",
}
MDI_FALLBACK = {"coffee": 0xF0176, "bell-ring": 0xF009E, "bell": 0xF009A, "alert": 0xF0026,
                "information": 0xF02FC, "check-circle": 0xF05E0, "food": 0xF025A,
                "washing-machine": 0xF072A, "wifi-off": 0xF05AA, "timer-outline": 0xF051B}
_MDI = None


def mdi_code(name):
    """'mdi:coffee' / 'coffee' → código do ícone na fonte MDI (None se não existir)."""
    global _MDI
    if _MDI is None:
        _MDI = dict(MDI_FALLBACK)
        try:
            with open(MDI_CSS, encoding="utf-8") as f:
                for m in re.finditer(r'\.mdi-([a-z0-9-]+)::before\s*\{\s*content:\s*"\\([0-9A-Fa-f]+)"',
                                     f.read()):
                    _MDI[m.group(1)] = int(m.group(2), 16)
        except OSError:
            pass
    name = str(name or "").strip().lower()
    return _MDI.get(name[4:] if name.startswith("mdi:") else name)


def notice_color(v):
    if isinstance(v, (list, tuple)) and len(v) == 3:
        try:
            return tuple(max(0, min(255, int(c))) for c in v)
        except (TypeError, ValueError):
            pass
    s = str(v or "").strip().lower()
    if re.fullmatch(r"#?[0-9a-f]{6}", s):
        s = s.lstrip("#")
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    return NOTICE_COLORS.get(s, NOTICE_COLORS["azul"])   # amarelo/vermelho: emergências


class Notices:
    """Avisos temporários (evento `painel_quarto_aviso` do HA ou botão Testar do painel)."""
    MAX = 5

    def __init__(self):
        self._lock = threading.Lock()
        self._items = []
        self.wake = None                 # Event do Dashboard (ligado no main)

    def add(self, d, origin="evento do HA"):
        d = d if isinstance(d, dict) else {}
        g = lambda *ks: next((d[k] for k in ks if d.get(k) not in (None, "")), None)  # noqa: E731
        text = str(g("texto", "text", "titulo", "title") or "Aviso").strip()[:60]
        try:
            secs = float(g("segundos", "seconds", "duracao") or 60)
        except (TypeError, ValueError):
            secs = 60
        secs = max(5.0, min(secs, 3600.0))
        blink = g("piscar", "blink")
        blink = str(blink).lower() not in ("false", "0", "nao", "não", "off", "no") \
            if blink is not None else True
        now = datetime.now()
        sub = g("subtitulo", "subtitle", "detalhe")
        msg = g("mensagem", "message")
        item = {"text": text, "sub": str(sub).strip()[:60] if sub else f"às {now:%H:%M}",
                "msg": str(msg).strip()[:120] if msg else None,
                "icon": mdi_code(g("icone", "icon") or "bell-ring") or MDI_FALLBACK["bell-ring"],
                "color": notice_color(g("cor", "color")), "blink": blink,
                "since": now, "start": time.time(), "until": time.time() + secs}
        with self._lock:
            self._items = [i for i in self._items if i["text"] != text] + [item]
            self._items = self._items[-self.MAX:]
        log(f"Aviso na tela: {text} ({secs:.0f} s, {origin})")
        if self.wake is not None:
            self.wake.set()
        return item

    def active(self):
        """Avisos valendo agora, o mais novo primeiro, com `left` (fração de tempo que falta)."""
        t = time.time()
        with self._lock:
            self._items = [i for i in self._items if i["until"] > t]
            items = [dict(i) for i in self._items]
        for i in items:
            i["left"] = max(0.0, min(1.0, (i["until"] - t) / max(1.0, i["until"] - i["start"])))
        return items[::-1]


NOTICES = Notices()

# emoji no começo do título (comum nos pushes do iPhone) → ícone; a fonte da tela não tem emoji
EMOJI_ICONS = {"☕": "coffee", "🍟": "food", "🍳": "food", "🍞": "bread-slice", "🥪": "food",
               "🧺": "washing-machine", "👕": "tshirt-crew", "🔔": "bell-ring", "⚠": "alert",
               "🔥": "fire", "💧": "water", "🚪": "door-open", "📦": "package-variant",
               "🫖": "kettle", "🔌": "power-plug", "💡": "lightbulb", "🌧": "weather-rainy",
               "📶": "wifi", "🔋": "battery-alert", "🚗": "car", "🐶": "dog", "📅": "calendar"}


def _strip_symbols(t):
    """Tira emoji/símbolos que a fonte não desenha; devolve (texto, ícone do 1º emoji)."""
    icon, out = None, []
    for ch in str(t or ""):
        if ord(ch) >= 0x2190 or ch == "‍":      # emoji, símbolos, variação e junção
            icon = icon or EMOJI_ICONS.get(ch)
            continue
        out.append(ch)
    return " ".join("".join(out).split()), icon


def notify_to_notice(body):
    """{message, title, data} (notify do HA) → aviso da faixa. Com título: título em cima e a
    mensagem embaixo; só mensagem: ela vira o título."""
    body = body if isinstance(body, dict) else {}
    data = body.get("data")
    if isinstance(data, str):              # o rest do HA manda o `data` da chamada como texto JSON
        try:
            data = json.loads(data)
        except ValueError:
            data = {}
    data = data if isinstance(data, dict) else {}
    title, ic1 = _strip_symbols(body.get("title"))
    if title == "Home Assistant":          # título padrão do notify quando ninguém passa um
        title = ""
    msg, ic2 = _strip_symbols(body.get("message"))
    n = {k: v for k, v in data.items() if k in ("icone", "icon", "cor", "color", "segundos",
                                                "seconds", "subtitulo", "piscar", "blink")}
    n["texto"] = title or msg or "Aviso"
    if title and msg:
        n["mensagem"] = msg
    if not (n.get("icone") or n.get("icon")) and (ic1 or ic2):
        n["icone"] = ic1 or ic2
    return n


# ---- notificações do próprio HA (o sininho da barra lateral) e atualizações disponíveis (update.*)
# aparecem na faixa Avisos sem piscar, revezando com as informações paradas
# notificação: aparece `notif_per_min` vezes por minuto (por `rotate_s` s) durante `notif_minutes`
# min desde que chegou e depois para (0 min = fica revezando até ser dispensada no HA)
DEFAULT_HA_NOTICES = {"notifications": True, "updates": True, "ignore": [], "rotate_s": 8,
                      "notif_per_min": 2, "notif_minutes": 5}
DEFAULTS["ha_notices"] = dict(DEFAULT_HA_NOTICES)
# COR.Rio (Centro de Operações do Rio): estágio da cidade e nível de calor revezando na faixa
DEFAULT_COR_RIO = {"enabled": False, "stage": "sensor.cor_rio_estagio",
                   "heat": "sensor.cor_rio_nivel_de_calor"}
DEFAULTS["cor_rio"] = dict(DEFAULT_COR_RIO)
# ar do ambiente (ex.: ENS160): eCO2 em ppm e índice de 1 a 5, revezando na faixa
DEFAULTS["air"] = {"eco2": "", "aqi": ""}
ECO2_LIMITS = (600, 800, 1000, 1500)     # ppm até onde vai cada nível: 1, 2, 3 e 4 (acima: 5)
MAX_HA_NOTIFS = 5
UPDATES_EVERY = 300                  # procura entidades update.* novas a cada 5 min


def _plain(md, limit):
    """Markdown de uma notificação do HA → uma linha de texto que a fonte da tela desenha."""
    t = str(md or "")
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)                 # imagens
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)                # [texto](link) → texto
    t = re.sub(r"<[^>]+>", " ", t)                                 # html
    t = re.sub(r"(\*\*|__|`)", "", t)
    t = re.sub(r"(?m)^\s*(#+|>|[-*] )\s*", "", t)                  # títulos, citações, listas
    t, _ = _strip_symbols(t)
    return t[:limit].strip()


def _ignored(ignore, *texts):
    low = " ".join(str(x or "") for x in texts).lower()
    return any(w and w.lower() in low for w in ignore or [])


class HANotifications:
    """Notificações persistentes do HA, mantidas pela assinatura `persistent_notification/subscribe`
    do websocket (o Watcher recebe e chama `apply`)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._d = {}
        self._seen = {}                  # id → quando o painel viu a notificação pela 1ª vez
        self.wake = None

    def apply(self, ev):
        kind = ev.get("type")
        items = ev.get("notifications") or {}
        with self._lock:
            before = set(self._d)
            if kind == "current":
                self._d = {}
            for nid, n in items.items():
                if kind == "removed":
                    self._d.pop(nid, None)
                elif isinstance(n, dict):
                    if kind != "current" and n != self._d.get(nid):
                        self._seen[nid] = time.time()      # nova ou recriada: conta de novo
                    self._seen.setdefault(nid, time.time())
                    self._d[nid] = n
            self._seen = {k: v for k, v in self._seen.items() if k in self._d}
            changed = set(self._d) != before or kind in ("added", "updated")
        if changed:
            log(f"Notificações do HA: {len(self._d)}")
            if self.wake is not None:
                self.wake.set()

    def items(self):
        with self._lock:
            return [dict(n, notification_id=k, _seen=self._seen.get(k)) for k, n in self._d.items()]


HA_NOTIFS = HANotifications()


def _when(iso):
    """'2026-12-03T14:30:00+00:00' → 'às 14:30' (hoje) ou '02/12'."""
    try:
        t = datetime.fromisoformat(str(iso)).astimezone().replace(tzinfo=None)
    except (TypeError, ValueError):
        return ""
    return f"às {t:%H:%M}" if t.date() == datetime.now().date() else f"{t:%d/%m}"


def ha_notification_banners(items, ignore=()):
    """Notificações persistentes → avisos calmos da faixa (a mais nova primeiro)."""
    out = []
    for n in sorted(items, key=lambda n: str(n.get("created_at") or ""), reverse=True):
        title, msg = _plain(n.get("title"), 60), _plain(n.get("message"), 160)
        if not (title or msg) or _ignored(ignore, n.get("notification_id"), title, msg):
            continue
        out.append({"text": title or msg, "msg": msg if title else None,
                    "sub": _when(n.get("created_at")), "icon": mdi_code("bell-badge") or 0xF116B,
                    "color": NOTICE_COLORS["azul"], "blink": False, "kind": "notification",
                    "t0": _notif_t0(n)})
    return out[:MAX_HA_NOTIFS]


def _notif_t0(n):
    """Quando a notificação chegou (epoch): created_at do HA; sem ele, quando o painel a viu."""
    try:
        t = datetime.fromisoformat(str(n.get("created_at"))).timestamp()
    except (TypeError, ValueError):
        t = None
    seen = n.get("_seen")
    if t is None or t > time.time() + 60:          # sem data ou relógio estranho
        return seen or time.time()
    return t


def notif_schedule(banners, per_min, minutes, show_s, t=None):
    """Separa as notificações em (na tela agora, revezando sempre, s até a próxima mudança).
    Cada uma aparece `per_min` vezes por minuto, por `show_s` s, contando de quando chegou, até
    `minutes` min; depois some do painel (continua no HA). minutes 0 = revezando até dispensar."""
    t = time.time() if t is None else t
    if not minutes:
        return [], list(banners), None
    period = 60.0 / max(1, per_min)
    show = min(float(show_s), period - 1)
    now_on, nxt = [], None
    for b in banners:
        age = max(0.0, t - (b.get("t0") or t))
        if age >= minutes * 60:
            continue                                  # já passou o tempo: não aparece mais
        ph = age % period
        if ph < show:
            now_on.append(b)
            edge = show - ph
        else:
            edge = period - ph
        edge = min(edge, minutes * 60 - age)
        nxt = edge if nxt is None else min(nxt, edge)
    return now_on, [], nxt


def _update_name(st):
    a = st.get("attributes") or {}
    name = str(a.get("title") or "").strip()
    if not name:
        name = str(a.get("friendly_name") or st.get("entity_id", "")).strip()
        name = re.sub(r"(?i)^atualiza[çc][ãa]o( d[eoa])?\s+|\s+update$", "", name)
    return name


def _short_update_name(name):
    name = re.sub(r"^Home Assistant\s+", "", name)
    return {"Operating System": "OS"}.get(name, name)


def cor_levels(stage, heat):
    """Estados do COR.Rio → [(nome, nível)]; o que não for um número de 1 a 5 fica de fora."""
    out = []
    for name, st in (("Estágio", stage), ("Calor", heat)):
        try:
            v = float((st or {}).get("state"))
        except (TypeError, ValueError):
            continue
        if v in (1, 2, 3, 4, 5):
            out.append((name, int(v)))
    return out


def air_view(eco2, aqi):
    """Estados do sensor de ar → {"eco2": (ppm, nível 1-5), "aqi": 1-5}. Leitura inválida fica de
    fora, inclusive 0 (o ENS160 às vezes manda 0; o eCO2 real começa em 400)."""
    def val(st):
        try:
            v = float((st or {}).get("state"))
        except (TypeError, ValueError):
            return None
        return v if math.isfinite(v) and v > 0 else None
    out, ppm, idx = {}, val(eco2), val(aqi)
    if ppm is not None:
        out["eco2"] = (ppm, 1 + sum(ppm > lim for lim in ECO2_LIMITS))
    if idx in (1, 2, 3, 4, 5):
        out["aqi"] = int(idx)
    return out


def ha_update_banner(states, ignore=()):
    """Entidades update.* ligadas (atualização disponível) → um aviso só, com a lista."""
    ups = []
    for st in states:
        if not st or st.get("state") != "on":
            continue
        a = st.get("attributes") or {}
        name = _update_name(st)
        if _ignored(ignore, st.get("entity_id"), name, a.get("friendly_name")):
            continue
        ups.append((name, str(a.get("installed_version") or ""), str(a.get("latest_version") or ""),
                    bool(a.get("in_progress"))))
    if not ups:
        return None
    ups.sort(key=lambda u: (not u[0].startswith("Home Assistant"), u[0].lower()))
    b = {"icon": mdi_code("package-up") or 0xF03D5, "color": NOTICE_COLORS["verde"],
         "blink": False, "kind": "updates", "count": len(ups)}
    if len(ups) == 1:
        name, cur, new, busy = ups[0]
        b["text"] = "Atualização disponível"
        b["msg"] = f"{name} {cur} → {new}" if cur and new else f"{name} {new}".strip()
        b["sub"] = "instalando…" if busy else ""
    else:
        b["text"] = f"{len(ups)} atualizações disponíveis"
        b["msg"] = " · ".join(f"{_short_update_name(n)} {v}".strip() for n, _, v, _ in ups)
        b["sub"] = "instalando…" if any(u[3] for u in ups) else ""
    return b


RAINY = {"rainy", "pouring", "lightning-rainy", "snowy-rainy", "hail"}
DEFAULTS["radar"] = dict(DEFAULT_RADAR)
RADAR = radar.RadarSource()
# como girar a imagem desenhada em pé para o painel físico (sempre 800x480)
ORIENTATIONS = {
    "landscape": None,
    "landscape_flip": "ROTATE_180",
    "portrait": "ROTATE_270",        # retrato: layout 480x800 girado 90° no sentido horário
    "portrait_flip": "ROTATE_90",    # retrato invertido: girado 90° no anti-horário
}
DEFAULT_BRIGHTNESS = 70
# Helpers que o add-on cria sozinho se não existirem (só para os ids padrão)
HELPERS = {
    "input_number.painel_quarto_brilho": (
        "input_number/create",
        {"name": "Painel do quarto brilho", "min": 0, "max": 100, "step": 1,
         "mode": "slider", "icon": "mdi:brightness-6", "unit_of_measurement": "%"},
        ("input_number", "set_value", {"value": DEFAULT_BRIGHTNESS})),
    "input_boolean.painel_quarto_tela": (
        "input_boolean/create",
        {"name": "Painel do quarto tela", "icon": "mdi:monitor"},
        ("input_boolean", "turn_on", {})),
}
EDITABLE = tuple(DEFAULTS)
# o que cada página pode ter de diferente (o resto — orientação, intervalo, brilho/tela — é global)
PAGE_KEYS = ("weather_entity", "forecast_entity", "power_entity", "energy_today_entity",
             "tariff_entity", "room_energy_entity", "devices", "rooms", "people", "calendars",
             "agenda_days",
             "agenda_hide", "agenda_mode", "agenda_alt", "todo_lists", "layout", "clock_style",
             "sensors",
             "radar", "daily_entity", "forecast_rooms", "forecast_alt", "forecast_hum_alt",
             "people_only_home", "agenda_show")
MAX_PAGES = 3
DEFAULTS["extra_pages"] = []      # páginas 2 e 3 (a página 1 são as chaves do topo)


def page_configs(o):
    """Lista de configurações completas, uma por página."""
    pages = [o]
    for p in (o.get("extra_pages") or [])[:MAX_PAGES - 1]:
        merged = copy.deepcopy(o)
        merged.update({k: copy.deepcopy(v) for k, v in p.items() if k in PAGE_KEYS})
        pages.append(merged)
    return pages


def page_blocks(o):
    """Blocos que aparecem nesta página (na orientação atual)."""
    return render.blocks_in(o.get("layout"), str(o.get("orientation", "")).startswith("portrait"))


def log(msg):
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def _read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        log(f"Não consegui ler {path}: {e}")
        return None


def normalize(raw, base):
    """Valida o que veio do editor (ou de arquivo) em cima de `base`."""
    o = copy.deepcopy(base)
    if not isinstance(raw, dict):
        return o

    def s(v):
        return v.strip() if isinstance(v, str) else ""

    for k in ("weather_entity", "forecast_entity", "power_entity",
              "energy_today_entity", "tariff_entity", "room_energy_entity",
              "brightness_entity", "screen_entity"):
        if k in raw:
            o[k] = s(raw[k])
    if isinstance(raw.get("devices"), list):
        o["devices"] = [{"name": s(d.get("name")), "power": s(d.get("power")),
                         "energy": s(d.get("energy"))}
                        for d in raw["devices"] if isinstance(d, dict)
                        and s(d.get("name")) and s(d.get("power"))][:MAX_DEVICES]
    if isinstance(raw.get("rooms"), list):
        o["rooms"] = [{"name": s(r.get("name")), "temperature": s(r.get("temperature")),
                       "humidity": s(r.get("humidity"))}
                      for r in raw["rooms"] if isinstance(r, dict)
                      and s(r.get("name")) and s(r.get("temperature"))][:3]
    if isinstance(raw.get("people"), list):
        # antes era lista de ids; agora {name, entity} (nome vazio = nome da entidade)
        ppl, seen = [], set()
        for x in raw["people"]:
            if isinstance(x, str):
                x = {"entity": x}
            if not isinstance(x, dict):
                continue
            ent = s(x.get("entity"))
            if "." in ent and ent not in seen:
                seen.add(ent)
                ppl.append({"name": s(x.get("name")), "entity": ent})
        o["people"] = ppl[:MAX_PEOPLE]
    for k in ("calendars", "agenda_hide", "todo_lists"):
        if isinstance(raw.get(k), list):
            o[k] = [s(x) for x in raw[k] if s(x)]
    if raw.get("orientation") in ORIENTATIONS:
        o["orientation"] = raw["orientation"]
    if raw.get("agenda_mode") in AGENDA_MODES:
        o["agenda_mode"] = raw["agenda_mode"]
    if "daily_entity" in raw:
        o["daily_entity"] = s(raw["daily_entity"])
    if "forecast_rooms" in raw:
        o["forecast_rooms"] = bool(raw["forecast_rooms"])
    if "people_only_home" in raw:
        o["people_only_home"] = bool(raw["people_only_home"])
    if isinstance(raw.get("net_alert"), dict):
        na = dict(DEFAULT_NET_ALERT)
        na.update({k: s(raw["net_alert"].get(k)) for k in ("entity", "text") if k in raw["net_alert"]})
        na["text"] = na["text"] or DEFAULT_NET_ALERT["text"]
        o["net_alert"] = na
    if isinstance(raw.get("verse"), dict):
        rv = raw["verse"]
        vs = dict(o.get("verse") or DEFAULT_VERSE)
        if "enabled" in rv:
            vs["enabled"] = bool(rv["enabled"])
        if rv.get("with") in render.BLOCK_TYPES:
            vs["with"] = rv["with"]
        if "entity" in rv:
            vs["entity"] = s(rv.get("entity"))
        for k in ("show_s", "other_s"):
            try:
                vs[k] = max(3, min(600, int(rv.get(k, vs[k]))))
            except (TypeError, ValueError):
                pass
        o["verse"] = vs
    if isinstance(raw.get("internet"), dict):
        ri = raw["internet"]
        o["internet"] = {k: s(ri.get(k)) for k in ("entity", "ping", "download", "upload")}
        o["internet"]["hops"] = [{"name": s(x.get("name")), "entity": s(x.get("entity"))}
                                 for x in (ri.get("hops") or []) if isinstance(x, dict)
                                 and "." in s(x.get("entity"))][:MAX_HOPS]
    if isinstance(raw.get("ha_notices"), dict):
        rh = raw["ha_notices"]
        hn = dict(o.get("ha_notices") or DEFAULT_HA_NOTICES)
        for k in ("notifications", "updates"):
            if k in rh:
                hn[k] = bool(rh[k])
        if "ignore" in rh:
            ig = rh["ignore"]
            ig = ig.split(",") if isinstance(ig, str) else ig if isinstance(ig, list) else []
            hn["ignore"] = [s(x) for x in ig if s(x)][:20]
        for k, lo, hi in (("rotate_s", 3, 120), ("notif_per_min", 1, 6), ("notif_minutes", 0, 240)):
            try:
                hn[k] = max(lo, min(hi, int(rh.get(k, hn.get(k, DEFAULT_HA_NOTICES[k])))))
            except (TypeError, ValueError):
                hn[k] = hn.get(k, DEFAULT_HA_NOTICES[k])
        o["ha_notices"] = hn
    if isinstance(raw.get("cor_rio"), dict):
        rc = raw["cor_rio"]
        cr = dict(o.get("cor_rio") or DEFAULT_COR_RIO)
        if "enabled" in rc:
            cr["enabled"] = bool(rc["enabled"])
        cr.update({k: s(rc[k]) for k in ("stage", "heat") if k in rc})
        o["cor_rio"] = cr
    if isinstance(raw.get("air"), dict):
        air = dict(o.get("air") or DEFAULTS["air"])
        air.update({k: s(raw["air"][k]) for k in ("eco2", "aqi") if k in raw["air"]})
        o["air"] = air
    if isinstance(raw.get("info_items"), list):
        o["info_items"] = [{"name": s(x.get("name")), "entity": s(x.get("entity"))}
                           for x in raw["info_items"]
                           if isinstance(x, dict) and "." in s(x.get("entity"))][:MAX_INFO]
    if isinstance(raw.get("agenda_show"), dict):
        r = raw["agenda_show"]
        ag = dict(DEFAULT_AGENDA_SHOW)
        if r.get("mode") in ("always", "entity"):
            ag["mode"] = r["mode"]
        ag["entity"] = s(r.get("entity"))
        try:
            ag["hold_min"] = max(0, min(240, int(r.get("hold_min", ag["hold_min"]))))
        except (TypeError, ValueError):
            pass
        o["agenda_show"] = ag
    if raw.get("clock_style") in render.CLOCK_STYLES:
        o["clock_style"] = raw["clock_style"]
    if isinstance(raw.get("layout"), list):
        rows = []
        for r in raw["layout"]:
            if isinstance(r, list):
                r = [b for b in r if b in render.BLOCK_TYPES][:3]
                if r:
                    rows.append(r)
        o["layout"] = rows[:render.MAX_ROWS]
    if isinstance(raw.get("sensors"), list):
        o["sensors"] = [{"name": s(x.get("name")), "entity": s(x.get("entity"))}
                        for x in raw["sensors"] if isinstance(x, dict)
                        and "." in s(x.get("entity"))][:MAX_SENSORS]
    if isinstance(raw.get("radar"), dict):
        o["radar"] = _norm_radar(raw["radar"], o.get("radar") or DEFAULT_RADAR)
    for k, lo, hi in (("agenda_days", 1, 31), ("interval", 2, 600), ("agenda_alt", 5, 600),
                      ("forecast_alt", 0, 600), ("forecast_hum_alt", 0, 600)):
        if k in raw:
            try:
                o[k] = max(lo, min(hi, int(raw[k])))
            except (TypeError, ValueError):
                pass
    if isinstance(raw.get("extra_pages"), list):
        base_page = {k: o[k] for k in PAGE_KEYS}
        pages = []
        for p in raw["extra_pages"][:MAX_PAGES - 1]:
            if isinstance(p, dict):
                np_ = normalize({k: v for k, v in p.items() if k in PAGE_KEYS}, base_page)
                pages.append({k: np_[k] for k in PAGE_KEYS})
        o["extra_pages"] = pages
    return o


def _norm_radar(x, base):
    r = dict(DEFAULT_RADAR)
    r.update(base or {})
    for k, lo, hi in (("lat", -85, 85), ("lon", -180, 180)):
        if k in x:
            v = x[k]
            if v in ("", None):
                r[k] = ""                       # vazio = local da casa no HA
                continue
            try:
                f = float(str(v).replace(",", "."))
                if lo <= f <= hi:
                    r[k] = f
            except ValueError:
                pass
    for k, lo, hi in (("zoom", 4, 10), ("frame_ms", 150, 3000), ("past_minutes", 10, 120)):
        if k in x:
            try:
                r[k] = max(lo, min(hi, int(x[k])))
            except (TypeError, ValueError):
                pass
    for k in ("animate", "labels"):
        if k in x:
            r[k] = bool(x[k])
    for k, lo, hi in (("radius_km", 5, 150), ("hours", 1, 24), ("hold_min", 0, 240)):
        if k in x:
            try:
                r[k] = max(lo, min(hi, int(x[k])))
            except (TypeError, ValueError):
                pass
    if "min_mm" in x:
        try:
            r["min_mm"] = max(0.1, min(50.0, float(str(x["min_mm"]).replace(",", "."))))
        except ValueError:
            pass
    if x.get("show") in RADAR_SHOW:
        r["show"] = x["show"]
    for k in ("show_entity", "rain_entity"):
        if k in x:
            r[k] = x[k].strip() if isinstance(x[k], str) else ""
    return r


class Settings:
    """Conteúdo dos blocos: padrões ← layout.json (salvo pelo editor)."""

    def __init__(self):
        self._lock = threading.Lock()
        self.changed = threading.Event()   # configuração nova (força recarregar agenda etc.)
        self.wake = threading.Event()      # acorda o Dashboard (config nova ou sensor mudou)
        self._o = normalize(_read_json(LAYOUT_FILE) or {}, DEFAULTS)
        addon = _read_json(OPTIONS_FILE) or {}
        self.keepalive = int(addon.get("keepalive", 5))

    def get(self):
        with self._lock:
            return copy.deepcopy(self._o)

    def update(self, raw):
        with self._lock:
            self._o = normalize(raw, self._o)
            tmp = LAYOUT_FILE + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self._o, f, ensure_ascii=False, indent=2)
            os.replace(tmp, LAYOUT_FILE)
            saved = copy.deepcopy(self._o)
        self.changed.set()
        self.wake.set()
        return saved


def to_jpeg(img, quality=88):
    buf = BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=quality)  # baseline 4:2:0
    return buf.getvalue()


class Store:
    """Última imagem + brilho desejado (0–100), compartilhados com a thread USB."""

    def __init__(self, jpeg, brightness=DEFAULT_BRIGHTNESS):
        self._lock = threading.Lock()
        self._jpeg, self._version, self._brightness = jpeg, 0, brightness
        self._preview = jpeg

    def set(self, jpeg, brightness=None, preview=None):
        with self._lock:
            self._jpeg = jpeg
            self._preview = preview or jpeg
            if brightness is not None:
                self._brightness = brightness
            self._version += 1

    def set_frame(self, jpeg):
        """Quadro da animação: troca só a imagem do painel (prévia e brilho ficam)."""
        with self._lock:
            self._jpeg = jpeg
            self._version += 1

    def get(self):
        with self._lock:
            return self._version, self._jpeg, self._brightness

    def preview(self):
        """Imagem em pé (sem a rotação do painel), para o editor."""
        with self._lock:
            return self._preview


def panel_jpeg(upright, orientation):
    """Gira a imagem em pé para o painel físico (800x480) e codifica."""
    from PIL import Image
    rot = ORIENTATIONS.get(orientation)
    return to_jpeg(upright.transpose(getattr(Image.Transpose, rot)) if rot else upright)


def draw_screen(data, orientation, keep=None):
    """Desenha em pé e devolve (jpeg para o painel 800x480, jpeg em pé para a prévia).
    Se `keep` for um dict, guarda nele a imagem em pé (PIL) para a animação do radar."""
    upright = render.render(data, portrait=orientation.startswith("portrait"))
    if keep is not None:
        keep["upright"] = upright
    up_jpeg = to_jpeg(upright)
    return (panel_jpeg(upright, orientation) if ORIENTATIONS.get(orientation) else up_jpeg), up_jpeg


def black_jpeg():
    from PIL import Image
    return to_jpeg(Image.new("RGB", (render.W, render.H), (0, 0, 0)), 60)


# --------------------------------------------------------------------------
# API do Home Assistant
# --------------------------------------------------------------------------
class HA:
    def __init__(self):
        self.token = os.environ.get("SUPERVISOR_TOKEN", "")
        if not self.token:
            log("AVISO: SUPERVISOR_TOKEN ausente (homeassistant_api: true no config.yaml?)")

    def _req(self, path, body=None, timeout=15):
        req = urllib.request.Request(
            API + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self.token}",
                     "Content-Type": "application/json"},
            method="GET" if body is None else "POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)

    def state(self, entity_id):
        if not entity_id:
            return None
        try:
            return self._req(f"/states/{entity_id}")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise

    def states(self):
        return self._req("/states")

    def call_service(self, domain, service, data):
        return self._req(f"/services/{domain}/{service}", data)

    def calendar_events(self, entity_id, start, end):
        q = urllib.parse.urlencode({"start": start.isoformat(), "end": end.isoformat()})
        return self._req(f"/calendars/{entity_id}?{q}")

    def todo_items(self, entity_id):
        res = self._req("/services/todo/get_items?return_response",
                        {"entity_id": entity_id, "status": "needs_action"})
        resp = res.get("service_response", res)
        return (resp.get(entity_id) or {}).get("items") or []

    def daily_forecast(self, entity_id, kind="daily"):
        res = self._req("/services/weather/get_forecasts?return_response",
                        {"entity_id": entity_id, "type": kind})
        resp = res.get("service_response", res)
        return (resp.get(entity_id) or {}).get("forecast") or []

    def hourly_forecast(self, entity_id):
        return self.daily_forecast(entity_id, "hourly")

    def history(self, entity_id, start):
        """[(datetime UTC, estado)] de `start` até agora (o 1º é o estado que valia em `start`)."""
        q = urllib.parse.urlencode({"filter_entity_id": entity_id, "minimal_response": "",
                                    "no_attributes": ""})
        res = self._req(f"/history/period/{urllib.parse.quote(start.isoformat())}?{q}")
        out = []
        for st in (res[0] if res else []):
            try:
                out.append((datetime.fromisoformat(st["last_changed"]), st["state"]))
            except (KeyError, TypeError, ValueError):
                continue
        return out


class StateCache:
    """Estados empurrados pelo websocket; o que faltar (ou estiver velho) vai pela API REST.
    Expõe a mesma interface do HA para o Collector."""
    MAX_AGE = 600

    def __init__(self, ha):
        self.ha = ha
        self._lock = threading.Lock()
        self._d = {}

    def put(self, state):
        with self._lock:
            self._d[state["entity_id"]] = (time.monotonic(), state)

    def clear(self):
        with self._lock:
            self._d.clear()

    def state(self, entity_id):
        if not entity_id:
            return None
        with self._lock:
            hit = self._d.get(entity_id)
        if hit and time.monotonic() - hit[0] < self.MAX_AGE:
            return hit[1]
        s = self.ha.state(entity_id)
        if s:
            self.put(s)
        return s

    def peek(self, entity_id):
        """Estado que chegou pelo websocket (sem ir à API); None se não tiver ou estiver velho."""
        with self._lock:
            hit = self._d.get(entity_id)
        return hit[1] if hit and time.monotonic() - hit[0] < self.MAX_AGE else None

    def states(self):
        return self.ha.states()

    def calendar_events(self, *a):
        return self.ha.calendar_events(*a)

    def daily_forecast(self, *a):
        return self.ha.daily_forecast(*a)

    def hourly_forecast(self, *a):
        return self.ha.hourly_forecast(*a)

    def history(self, *a):
        return self.ha.history(*a)

    def todo_items(self, *a):
        return self.ha.todo_items(*a)


def watched_entities(o, people_ids, todo_ids=(), update_ids=()):
    """Entidades que, ao mudar, devem redesenhar a tela — só as dos blocos visíveis."""
    blocks = page_blocks(o)
    ids = {o.get("brightness_entity"), o.get("screen_entity"),
           (o.get("net_alert") or {}).get("entity")}
    if (o.get("ha_notices") or {}).get("updates"):
        ids |= set(update_ids)            # atualização disponível: vale com ou sem o bloco
    ag = o.get("agenda_show") or {}
    if "agenda" in blocks and ag.get("mode") == "entity":
        ids.add(ag.get("entity"))
    if "weather" in blocks or "forecast" in blocks:
        ids.add(o.get("weather_entity"))
    if "energy" in blocks:
        ids |= {o.get(k) for k in ("power_entity", "energy_today_entity", "tariff_entity",
                                   "room_energy_entity")}
        for d in o["devices"]:
            ids |= {d.get("power"), d.get("energy")}
    if "rooms" in blocks or ("forecast" in blocks and o.get("forecast_rooms")):
        for r in o["rooms"]:
            ids |= {r.get("temperature"), r.get("humidity")}
    if "people" in blocks:
        ids |= set(people_ids)
    if "agenda" in blocks and o.get("agenda_mode") in ("todo", "both"):
        ids |= set(todo_ids)      # o estado de uma todo.* = nº de itens pendentes
    if "sensors" in blocks:
        ids |= {x.get("entity") for x in o.get("sensors") or []}
    if "notices" in blocks:
        ids |= {x.get("entity") for x in o.get("info_items") or []}
        cr = o.get("cor_rio") or {}
        if cr.get("enabled"):
            ids |= {cr.get("stage"), cr.get("heat")}
        ids |= set((o.get("air") or {}).values())
    vs = o.get("verse") or {}
    if vs.get("enabled") and vs.get("with", "energy") in blocks:
        ids.add(vs.get("entity"))
    if "internet" in blocks:
        net = o.get("internet") or {}
        ids |= set(internet_entities(o)) | {net.get("download"), net.get("upload")}
        ids |= {x.get("entity") for x in net.get("hops") or []}
    if "radar" in blocks:                 # regra de mostrar/esconder o bloco Chuva
        rd = o.get("radar") or {}
        if rd.get("show") == "auto":
            ids |= {o.get("weather_entity"), rd.get("rain_entity")}
        elif rd.get("show") == "entity":
            ids.add(rd.get("show_entity"))
    return sorted(i for i in ids if i)


class Watcher(threading.Thread):
    """Assina (subscribe_trigger) só as entidades da tela e acorda o Dashboard
    quando alguma muda."""

    def __init__(self, settings, cache, dashboard):
        super().__init__(daemon=True, name="watcher")
        self.settings, self.cache, self.dashboard = settings, cache, dashboard
        self.token = os.environ.get("SUPERVISOR_TOKEN", "")

    def _ids(self):
        return self.dashboard.watched_ids()

    def _ensure_helpers(self, ws):
        """Cria input_number/input_boolean do Painel do quarto se ainda não existirem."""
        o = self.settings.get()
        msg_id = 100
        for key in ("brightness_entity", "screen_entity"):
            eid = o.get(key)
            if eid not in HELPERS or self.cache.ha.state(eid) is not None:
                continue
            cmd, fields, (dom, svc, data) = HELPERS[eid]
            msg_id += 1
            ws.send(json.dumps({"id": msg_id, "type": cmd, **fields}))
            while True:
                r = json.loads(ws.recv())
                if r.get("id") == msg_id:
                    break
            if not r.get("success"):
                log(f"Não consegui criar {eid}: {r.get('error')}")
                continue
            log(f"Criei {eid}")
            time.sleep(1)
            try:
                self.cache.ha.call_service(dom, svc, {"entity_id": eid, **data})
            except Exception as e:  # noqa: BLE001
                log(f"Valor inicial de {eid}: {e!r}")

    def run(self):
        time.sleep(5)   # deixa o Collector descobrir as pessoas primeiro
        while True:
            ws = None
            try:
                ids = self._ids()
                if not ids:
                    time.sleep(30)
                    continue
                ws = websocket.create_connection(WS_URL, timeout=20)
                json.loads(ws.recv())                                  # auth_required
                ws.send(json.dumps({"type": "auth", "access_token": self.token}))
                r = json.loads(ws.recv())
                if r.get("type") != "auth_ok":
                    raise RuntimeError(f"auth: {r.get('type')}")
                self._ensure_helpers(ws)
                ids = self._ids()
                # ids de mensagem precisam crescer; os helpers usam 101+
                ws.send(json.dumps({"id": 1000, "type": "subscribe_trigger",
                                    "trigger": {"platform": "state", "entity_id": ids}}))
                r = json.loads(ws.recv())
                while r.get("id") != 1000:
                    r = json.loads(ws.recv())
                if not r.get("success"):
                    raise RuntimeError(f"subscribe_trigger: {r.get('error')}")
                # avisos temporários: qualquer automação dispara o evento `painel_quarto_aviso`
                ws.send(json.dumps({"id": 1001, "type": "subscribe_trigger",
                                    "trigger": {"platform": "event", "event_type": NOTICE_EVENT}}))
                # notificações do HA (sininho): a 1ª mensagem traz todas as atuais
                ws.send(json.dumps({"id": 1002, "type": "persistent_notification/subscribe"}))
                # o que mudou antes da assinatura pode estar velho no cache
                self.cache.clear()
                self.settings.wake.set()
                log(f"Tempo real: acompanhando {len(ids)} entidades + evento {NOTICE_EVENT}")
                ws.settimeout(10)
                checked = time.monotonic()
                while True:
                    # entidades novas na tela (ex.: config salva): reassina. Confere a cada 10 s
                    # mesmo com eventos chegando sem parar (antes só conferia em 30 s de silêncio,
                    # o que nunca acontece com os sensores de energia mudando a cada poucos s)
                    if time.monotonic() - checked > 10:
                        checked = time.monotonic()
                        if self._ids() != ids:
                            log("Entidades da tela mudaram; reassinando")
                            break
                    try:
                        msg = json.loads(ws.recv())
                    except websocket.WebSocketTimeoutException:
                        continue
                    if msg.get("type") == "result" and msg.get("id") in (1001, 1002) \
                            and not msg.get("success"):
                        what = NOTICE_EVENT if msg.get("id") == 1001 else "as notificações do HA"
                        log(f"Não consegui assinar {what}: {msg.get('error')}")
                    if msg.get("type") == "event" and msg.get("id") == 1002:
                        HA_NOTIFS.apply(msg.get("event") or {})
                        continue
                    if msg.get("type") == "event":
                        trig = ((msg.get("event") or {}).get("variables") or {}).get("trigger") or {}
                        if msg.get("id") == 1001:
                            NOTICES.add((trig.get("event") or {}).get("data") or {})
                            continue
                        st = trig.get("to_state")
                        if st:
                            self.cache.put(st)
                            self.settings.wake.set()
            except Exception as e:  # noqa: BLE001
                log(f"Tempo real indisponível ({e!r}); usando leitura periódica, nova tentativa em 15 s")
                self.cache.clear()
                time.sleep(15)
            finally:
                if ws is not None:
                    try:
                        ws.close()
                    except Exception:  # noqa: BLE001
                        pass


def num_br(v, dec=1):
    return f"{v:.{dec}f}".replace(".", ",")


def fnum(state):
    if not state:
        return None
    try:
        return float(state["state"])
    except (TypeError, ValueError, KeyError):
        return None


_TODO_CACHE = None
_TODO_LOCK = threading.Lock()


def todo_cache():
    """Últimos itens de cada todo.* (por lista), guardados em /data: se a lista ficar
    indisponível (iCloud fora do ar, HA reiniciando), a tela continua com eles."""
    global _TODO_CACHE
    with _TODO_LOCK:
        if _TODO_CACHE is None:
            try:
                with open(TODO_CACHE_FILE, encoding="utf-8") as f:
                    _TODO_CACHE = json.load(f)
                if not isinstance(_TODO_CACHE, dict):
                    _TODO_CACHE = {}
            except (OSError, ValueError):
                _TODO_CACHE = {}
        return _TODO_CACHE


def save_todo_cache():
    with _TODO_LOCK:
        try:
            tmp = TODO_CACHE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(_TODO_CACHE or {}, f, ensure_ascii=False)
            os.replace(tmp, TODO_CACHE_FILE)
        except OSError as e:
            log(f"Não consegui guardar as tarefas: {e}")


class Collector:
    """Junta os dados da tela. Agenda/pessoas e previsão ficam em cache."""
    SLOW_EVERY = 300
    FORECAST_EVERY = 1800

    def __init__(self, ha):
        self.ha = ha
        self.events, self.people_ids, self.forecast = [], [], None
        self.todo_ids, self.todos, self.todo_sig = [], [], None
        self._stale = set()            # listas mostrando itens guardados (fora do ar)
        self.slow_at = self.forecast_at = 0.0
        self.update_ids, self.update_states, self.updates_at = [], {}, 0.0

    def _refresh_updates(self, o):
        """Lista as entidades update.* (Core, OS, Supervisor, add-ons, HACS, firmwares...).
        Depois disso, as mudanças chegam em tempo real pelo Watcher."""
        if not (o.get("ha_notices") or {}).get("updates"):
            self.update_ids, self.update_states = [], {}
            return
        try:
            sts = [x for x in self.ha.states() if x.get("entity_id", "").startswith("update.")]
        except Exception as e:  # noqa: BLE001
            log(f"Atualizações do HA indisponíveis: {e!r}")
            return
        self.update_ids = sorted(x["entity_id"] for x in sts)
        self.update_states = {x["entity_id"]: x for x in sts}

    def ha_banners(self, o):
        """(avisos calmos revezando na faixa, notificações na tela agora, s até a próxima troca).
        Calmos: atualizações disponíveis (e notificações, se elas ficam até serem dispensadas)."""
        hn = {**DEFAULT_HA_NOTICES, **(o.get("ha_notices") or {})}
        ignore = hn.get("ignore") or []
        notifs = ha_notification_banners(HA_NOTIFS.items(), ignore) if hn.get("notifications") else []
        timed, out, nxt = notif_schedule(notifs, hn["notif_per_min"], hn["notif_minutes"],
                                         hn["rotate_s"])
        if hn.get("updates") and self.update_ids:
            peek = getattr(self.ha, "peek", None)
            sts = [(peek(e) if peek else None) or self.update_states.get(e) for e in self.update_ids]
            b = ha_update_banner(sts, ignore)
            if b:
                out.append(b)
        return out, timed, nxt

    def refresh(self, o, force=False):
        t = time.monotonic()
        if force or not self.updates_at or t - self.updates_at > UPDATES_EVERY:
            self._refresh_updates(o)
            self.updates_at = t
        if force or not self.slow_at or t - self.slow_at > self.SLOW_EVERY:
            self._refresh_slow(o)
            self.slow_at = t
        if "forecast" in page_blocks(o) and (force or not getattr(self, "daily_at", 0)
                                              or t - self.daily_at > self.FORECAST_EVERY):
            try:
                self._refresh_daily(o)
            except Exception as e:  # noqa: BLE001
                log(f"Previsão por dia indisponível: {e!r}")
                self.daily = []
            try:
                self._refresh_hourly(o)
            except Exception as e:  # noqa: BLE001
                log(f"Previsão por hora indisponível: {e!r}")
                self.hourly = []
            self.daily_at = t
        if "weather" not in page_blocks(o):
            self.forecast = None
        elif force or not self.forecast_at or t - self.forecast_at > self.FORECAST_EVERY:
            try:
                self._refresh_forecast(o)
            except Exception as e:  # noqa: BLE001
                log(f"Previsão indisponível: {e}")
                self.forecast = None
            self.forecast_at = t

    def _refresh_slow(self, o):
        now = datetime.now().astimezone()
        blocks = page_blocks(o)
        todo_mode = o.get("agenda_mode") in ("todo", "both")
        cal_mode = o.get("agenda_mode") != "todo"
        agenda = "agenda" in blocks
        need_states = ((not o["people"] and "people" in blocks)
                       or (agenda and cal_mode and not o["calendars"])
                       or (agenda and todo_mode and not o.get("todo_lists")))
        states = self.ha.states() if need_states else []
        if "people" not in blocks:
            self.people_ids = []
        elif o["people"]:
            self.people_ids = [p["entity"] for p in o["people"]]
        else:
            self.people_ids = sorted(s["entity_id"] for s in states
                                     if s["entity_id"].startswith("person.")
                                     and s["state"] not in ("unknown", "unavailable"))
        if not agenda:
            self.todo_ids, self.todos, self.todo_sig, self.events = [], [], None, []
            return
        mode = o.get("agenda_mode")
        if mode in ("todo", "both"):
            # automático: listas com itens; uma lista que caiu (ex.: iCloud fora do ar) continua
            # se tinha itens da última vez — senão a tela trocava de lista sozinha
            cache = todo_cache()
            self.todo_ids = list(o.get("todo_lists") or sorted(
                s["entity_id"] for s in states if s["entity_id"].startswith("todo.")
                and (s["state"] not in ("0", "unavailable", "unknown")
                     or (s["state"] in ("unavailable", "unknown")
                         and (cache.get(s["entity_id"]) or {}).get("items")))))
            self._refresh_todos(o)
        else:
            self.todo_ids, self.todos, self.todo_sig = [], [], None
        if mode == "todo":
            self.events = []
            return
        cals = o["calendars"] or sorted(s["entity_id"] for s in states
                                        if s["entity_id"].startswith("calendar."))
        hide = [h.lower() for h in o.get("agenda_hide", [])]
        end = now + timedelta(days=o["agenda_days"])
        events, seen = [], set()
        naive_now = now.replace(tzinfo=None)
        for cal in cals:
            try:
                raw = self.ha.calendar_events(cal, now, end)
            except Exception as e:  # noqa: BLE001
                log(f"Agenda {cal}: {e}")
                continue
            for ev in raw:
                p = self._parse_event(ev)
                if not p or (p.get("end") and p["end"] <= naive_now):
                    continue
                if any(h in p["summary"].lower() for h in hide):
                    continue
                key = (p["summary"].strip().lower(), p["start"])
                if key not in seen:
                    seen.add(key)
                    events.append(p)
        events.sort(key=lambda e: (e["start"], not e.get("all_day")))
        self.events = events

    def _refresh_todos(self, o):
        hide = [h.lower() for h in o.get("agenda_hide", [])]
        cache = todo_cache()
        items = []
        sig = []
        dirty = False
        for tid in self.todo_ids:
            st = self.ha.state(tid)
            state = st.get("state") if st else None
            sig.append((tid, state))
            name = (st or {}).get("attributes", {}).get("friendly_name") or                 (cache.get(tid) or {}).get("name") or tid
            raw = None
            if state not in (None, "unavailable", "unknown"):
                try:
                    raw = self.ha.todo_items(tid)
                except Exception as e:  # noqa: BLE001
                    log(f"Tarefas {tid}: {e}")
            if raw is None:            # lista fora do ar: usa os últimos itens conhecidos
                raw = (cache.get(tid) or {}).get("items") or []
                if raw and tid not in self._stale:
                    log(f"Tarefas {tid} indisponível ({state}): mostrando os últimos {len(raw)} itens")
                self._stale.add(tid)
            else:
                self._stale.discard(tid)
                keep = [{"summary": it.get("summary"), "due": it.get("due")} for it in raw]
                if (cache.get(tid) or {}).get("items") != keep or cache[tid].get("name") != name:
                    cache[tid] = {"name": name, "items": keep}
                    dirty = True
            for it in raw:
                summary = (it.get("summary") or "").strip()
                if not summary or any(h in summary.lower() for h in hide):
                    continue
                due = it.get("due")
                due_dt, has_time = None, False
                if due:
                    try:
                        if "T" in due:
                            due_dt = datetime.fromisoformat(due).astimezone().replace(tzinfo=None)
                            has_time = True
                        else:
                            due_dt = datetime.fromisoformat(due)
                    except ValueError:
                        pass
                items.append({"summary": summary, "due": due_dt, "has_time": has_time,
                              "list": name})
        if dirty:
            save_todo_cache()
        # com prazo primeiro (mais próximo antes), depois sem prazo na ordem da lista
        items.sort(key=lambda x: (x["due"] is None, x["due"] or datetime.max))
        self.todos = items
        self.todo_sig = tuple(sig)

    def _todos_changed(self):
        sig = []
        for tid in self.todo_ids:
            st = self.ha.state(tid)
            sig.append((tid, st.get("state") if st else None))
        return tuple(sig) != self.todo_sig

    @staticmethod
    def _parse_event(ev):
        def conv(v):
            if not v:
                return None, False
            if "dateTime" in v:
                return datetime.fromisoformat(v["dateTime"]).astimezone().replace(tzinfo=None), False
            return datetime.fromisoformat(v["date"]), True
        start, all_day = conv(ev.get("start"))
        end, _ = conv(ev.get("end"))
        if not start:
            return None
        return {"summary": ev.get("summary") or "(sem título)", "start": start,
                "end": end, "all_day": all_day}

    def _refresh_daily(self, o):
        """Previsão por dia do bloco Previsão (data do texto, como em _refresh_forecast)."""
        ent = o.get("daily_entity") or o.get("forecast_entity") or o["weather_entity"]
        today = datetime.now().date()
        days = []
        for d in self.ha.daily_forecast(ent):
            try:
                date = datetime.fromisoformat(d["datetime"]).date()
            except (KeyError, ValueError):
                continue
            if date >= today:
                days.append({"date": date, "condition": d.get("condition"),
                             "high": d.get("temperature"), "low": d.get("templow"),
                             "mm": d.get("precipitation"), "prob": d.get("precipitation_probability")})
        self.daily = days

    def _refresh_hourly(self, o):
        """Próximas 24 h do bloco Previsão: a fonte da previsão por dia; se ela não tiver por
        hora (nem toda integração tem), a `forecast_entity`."""
        self.hourly = []
        if not o.get("forecast_alt"):
            return
        now = datetime.now().astimezone()
        ents = [o.get("daily_entity") or o.get("forecast_entity") or o["weather_entity"],
                o.get("forecast_entity") or o["weather_entity"]]
        for ent in dict.fromkeys(ents):
            try:
                rows = self.ha.hourly_forecast(ent)
            except Exception as e:  # noqa: BLE001
                log(f"Previsão por hora de {ent} indisponível: {e!r}")
                continue
            out = []
            for h in rows:
                try:
                    dt = datetime.fromisoformat(h["datetime"]).astimezone()
                except (KeyError, ValueError):
                    continue
                if dt > now - timedelta(minutes=30) and h.get("temperature") is not None:
                    out.append({"dt": dt.replace(tzinfo=None), "condition": h.get("condition"),
                                "temp": h.get("temperature"),
                                "prob": h.get("precipitation_probability"),
                                "mm": h.get("precipitation")})
            if len(out) >= 6:
                self.hourly = out[:24]
                if getattr(self, "_hourly_src", None) != ent:
                    log(f"Previsão por hora: {ent} ({len(out)} horas)")
                    self._hourly_src = ent
                return

    def _refresh_forecast(self, o):
        ent = o.get("forecast_entity") or o["weather_entity"]
        today = datetime.now().date()
        for day in self.ha.daily_forecast(ent):
            # "2026-11-28T00:00:00+00:00": a data é a do texto (converter p/ o fuso
            # local jogaria para o dia anterior)
            if datetime.fromisoformat(day["datetime"]).date() >= today:
                self.forecast = (day.get("temperature"), day.get("templow"))
                return
        self.forecast = None

    def collect(self, o):
        ha = self.ha
        blocks = page_blocks(o)
        data = {"now": datetime.now(), "layout": o.get("layout") or [],
                "clock_style": o.get("clock_style", "big"),
                "energy": {"devices": []}, "rooms": [], "people": [], "sensors": []}

        w = ha.state(o["weather_entity"]) if ("weather" in blocks or "forecast" in blocks) else None
        if w:
            a = w.get("attributes", {})
            data["weather"] = {"condition": w["state"], "temperature": a.get("temperature"),
                               "apparent": a.get("apparent_temperature"),
                               "humidity": a.get("humidity")}
            if self.forecast:
                data["weather"]["high"], data["weather"]["low"] = self.forecast

        if "energy" in blocks:
            self._collect_energy(o, data)
        if "rooms" in blocks or ("forecast" in blocks and o.get("forecast_rooms")):
            data["rooms"] = [{"name": r["name"], "temperature": fnum(ha.state(r["temperature"])),
                              "humidity": fnum(ha.state(r["humidity"])) if r.get("humidity") else None}
                             for r in o["rooms"]]
        if "forecast" in blocks:
            data["forecast"] = {"current": data.get("weather"), "days": getattr(self, "daily", []),
                                "hours": getattr(self, "hourly", []),
                                "rooms": data["rooms"] if o.get("forecast_rooms") else [],
                                "alt": o.get("forecast_alt", 15),
                                "hum_alt": o.get("forecast_hum_alt", 5)}
        people = []
        nick = {p["entity"]: p.get("name", "") for p in o["people"]}
        for pid in self.people_ids:
            s = ha.state(pid)
            if s and s["state"] not in ("unknown", "unavailable"):
                full = s["attributes"].get("friendly_name") or pid
                # apelido do editor; senão o 1º nome da pessoa (rastreador: nome inteiro, ex. "iPhone Vó")
                name = nick.get(pid) or (full.split()[0] if pid.startswith("person.") else full)
                people.append({"name": name, "state": s["state"]})
        data["people"] = people
        data["people_only_home"] = bool(o.get("people_only_home"))
        data["interval"] = o.get("interval", 5)        # ritmo do revezamento de nomes
        def entity_items(lst):
            out = []
            for x in lst or []:
                try:
                    st = ha.state(x["entity"])
                except urllib.error.HTTPError:          # id malformado etc.: mostra "–"
                    st = None
                a = (st or {}).get("attributes", {})
                out.append({
                    "name": x.get("name") or a.get("friendly_name") or x["entity"],
                    "state": st.get("state") if st else None,
                    "unit": a.get("unit_of_measurement") or "",
                    "domain": x["entity"].split(".", 1)[0],
                    "device_class": a.get("device_class"), "icon": a.get("icon"),
                    "entity": x["entity"]})
            return out
        if "sensors" in blocks:
            data["sensors"] = entity_items(o.get("sensors"))
        if "notices" in blocks:
            data["info"] = entity_items(o.get("info_items"))
            for it in data["info"]:
                it["icon_code"] = mdi_code(INFO_ICONS.get(it["entity"])) or mdi_code(
                    it.get("icon")) or mdi_code(INFO_ICONS.get(it.get("device_class"))
                                                or INFO_ICONS.get(it["domain"]))
                if it.get("device_class") in render.PRESSURE_CLASSES:
                    it["trend"] = self._trend(it)
            def opt_state(eid):
                try:
                    return ha.state(eid) if eid else None
                except urllib.error.HTTPError:          # id malformado
                    return None
            cr = o.get("cor_rio") or {}
            if cr.get("enabled"):
                data["cor_rio"] = cor_levels(opt_state(cr.get("stage")), opt_state(cr.get("heat")))
            air = o.get("air") or {}
            data["air"] = air_view(opt_state(air.get("eco2")), opt_state(air.get("aqi")))
        if "radar" in blocks:
            cfg = self._radar_cfg(o)
            data["radar"] = {"cfg": cfg, "idx": None, "error": RADAR.error or (
                None if cfg else "sem local: preencha latitude/longitude"),
                "get": (lambda w, h, c=cfg: RADAR.frames(w, h, c)) if cfg else None}
            show, why = self._radar_visible(o, cfg or {})
            data["radar_state"] = ("visível: " if show else "escondido: ") + why
            if show != getattr(self, "_radar_shown", None):
                if getattr(self, "_radar_shown", None) is not None or not show:
                    log(f"Bloco Chuva {data['radar_state']}")
                self._radar_shown = show
            if not show:                      # some da tela; as outras linhas crescem
                data["layout"] = render.without_block(
                    o.get("layout"), str(o.get("orientation", "")).startswith("portrait"), "radar")
                data.pop("radar")
        self._net_alert(o, data)
        data["ha_notices"], data["ha_timed"], data["ha_next"] = self.ha_banners(o)
        data["ha_rotate"] = (o.get("ha_notices") or {}).get("rotate_s") or 8
        vs = o.get("verse") or {}
        if vs.get("enabled") and vs.get("with", "energy") in blocks:
            v = self._verse_entity(vs.get("entity")) or verse_of_day()
            if v:
                data["verse"] = dict(v, **{k: vs.get(k) for k in ("with", "show_s", "other_s")})
        if "internet" in blocks:
            self._internet(o, data)
        if "agenda" in blocks:
            show, why = self._agenda_visible(o)
            data["agenda_state"] = ("visível: " if show else "escondido: ") + why
            if show != getattr(self, "_agenda_shown", None):
                if getattr(self, "_agenda_shown", None) is not None or not show:
                    log(f"Bloco Tarefas/Agenda {data['agenda_state']}")
                self._agenda_shown = show
            if not show:                      # some da tela; a Previsão cresce
                data["layout"] = render.without_block(
                    data["layout"], str(o.get("orientation", "")).startswith("portrait"), "agenda")
        data["events"] = self.events
        data["agenda_mode"] = o.get("agenda_mode", "calendar")
        data["agenda_alt"] = o.get("agenda_alt", 15)
        if data["agenda_mode"] in ("todo", "both") and "agenda" in blocks:
            if self._todos_changed():          # alguém marcou/adicionou item
                self._refresh_todos(o)
            data["todos"] = self.todos
        return data

    TREND_EVERY = 300              # histórico da última hora (setas de tendência): a cada 5 min
    # variação mínima em 1 h para a seta subir/descer (abaixo disso: estável)
    TREND_MIN = {"hpa": 0.3, "mbar": 0.3, "kpa": 0.03, "pa": 30, "inhg": 0.01, "mmhg": 0.2,
                 "psi": 0.005}

    def _trend(self, it):
        """"up" / "down" / "flat" comparando o valor de agora com o de 1 h atrás (histórico do
        HA, relido a cada 5 min); None sem dados suficientes."""
        try:
            cur = float(it.get("state"))
        except (TypeError, ValueError):
            return None
        ent, t = it["entity"], time.monotonic()
        cache = self.__dict__.setdefault("_hist", {})
        at, series = cache.get(ent, (0, None))
        if not at or t - at > self.TREND_EVERY:
            try:
                start = datetime.now().astimezone() - timedelta(minutes=70)
                series = [(ts, float(s)) for ts, s in self.ha.history(ent, start)
                          if s not in ("unknown", "unavailable", "")]
            except Exception as e:  # noqa: BLE001
                if series is None:
                    log(f"Histórico de {ent} indisponível: {e!r}")
            cache[ent] = (t, series)
        if not series:
            return None
        ago = datetime.now().astimezone() - timedelta(hours=1)
        old = [v for ts, v in series if ts <= ago]
        if not old:                    # histórico começa depois de 1 h atrás (sensor novo)
            if series[0][0] > ago + timedelta(minutes=20):
                return None
            old = [series[0][1]]
        delta = cur - old[-1]
        lim = self.TREND_MIN.get(str(it.get("unit") or "").lower(), 0.3)
        return "up" if delta >= lim else "down" if delta <= -lim else "flat"

    FC_HOURLY_EVERY = 900          # previsão por hora: relê a cada 15 min

    def _forecast_mm(self, o, hours):
        """Chuva prevista (mm) da hora atual até `hours` horas à frente; None se não houver."""
        t = time.monotonic()
        if not getattr(self, "_fc_hourly_at", 0) or t - self._fc_hourly_at > self.FC_HOURLY_EVERY:
            self._fc_hourly_at = t
            try:
                self._fc_hourly = self.ha.hourly_forecast(o.get("forecast_entity")
                                                          or o["weather_entity"])
            except Exception as e:  # noqa: BLE001
                log(f"Previsão por hora indisponível: {e!r}")
                self._fc_hourly = None
        fc = getattr(self, "_fc_hourly", None)
        if not fc:
            return None
        now = datetime.now().astimezone()
        total, seen = 0.0, False
        for f in fc:
            try:
                dt = datetime.fromisoformat(f["datetime"])
            except (KeyError, ValueError):
                continue
            if now - timedelta(hours=1) < dt < now + timedelta(hours=hours):
                if f.get("precipitation") is not None:
                    total += float(f["precipitation"])
                    seen = True
        return total if seen else None

    def _verse_entity(self, ent):
        """{"ref", "text"} dos atributos da entidade (text/reference), ou None."""
        if not ent or "." not in ent:
            return None
        a = (self.ha.state(ent) or {}).get("attributes") or {}
        text = re.sub(r"<[^>]+>", " ", str(a.get("text") or a.get("verse") or ""))
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            return None
        return {"ref": str(a.get("reference") or a.get("ref") or "").strip(), "text": text}

    def _internet(self, o, data):
        """Bloco Internet: online/offline (desde quando) e ping."""
        online_id, ping_id = internet_entities(o)
        st = self.ha.state(online_id) if online_id else None
        s = str((st or {}).get("state", "")).lower()
        online = None if s in ("", "unknown", "unavailable") else not net_problem(st)
        pst = st if ping_id == online_id else (self.ha.state(ping_id) if ping_id else None)
        if pst is not None and "entity_id" not in pst:
            pst = dict(pst, entity_id=ping_id)
        net = o.get("internet") or {}
        hops = []
        for x in net.get("hops") or []:
            hs = self.ha.state(x["entity"])
            hv = str((hs or {}).get("state", "")).lower()
            if hs is not None and "entity_id" not in hs:
                hs = dict(hs, entity_id=x["entity"])
            ms = ping_ms(hs)
            ok = hv not in ("", "unknown", "unavailable", "off") and (
                ms is not None or x["entity"].startswith("binary_sensor."))
            name = (x.get("name") or ((hs or {}).get("attributes") or {}).get("friendly_name")
                    or x["entity"])
            hops.append({"name": name, "ms": ms, "ok": ok})
        speed = None
        if net.get("download") or net.get("upload"):
            ds = self.ha.state(net["download"]) if net.get("download") else None
            us = self.ha.state(net["upload"]) if net.get("upload") else None
            ref = ds or us or {}
            at = None
            try:
                at = datetime.fromisoformat(ref.get("last_updated") or ref["last_changed"])
                at = at.astimezone().replace(tzinfo=None)
            except (KeyError, TypeError, ValueError):
                pass
            speed = {"down": fnum(ds), "up": fnum(us), "up_missing": not net.get("upload"),
                     "unit": (ref.get("attributes") or {}).get("unit_of_measurement") or "Mbit/s",
                     "at": at}
        data["internet"] = {"online": online, "since": _changed_at(st) if online is not None else None,
                            "ping": ping_ms(pst) if online is not False else None,
                            "configured": bool(online_id or ping_id), "hops": hops, "speed": speed}

    def _net_alert(self, o, data):
        """Faixa piscando quando a entidade de rede indica queda (nada configurado = nunca)."""
        na = o.get("net_alert") or {}
        st = self.ha.state(na.get("entity")) if na.get("entity") else None
        bad = net_problem(st)
        if bad:
            data["net_alert"] = {"text": na.get("text") or "SEM INTERNET", "since": _changed_at(st)}
        if bad != getattr(self, "_net_bad", False):
            log(f"Aviso de rede {'LIGADO' if bad else 'desligado'} ({na.get('entity')} = "
                f"{(st or {}).get('state')})")
            self._net_bad = bad

    def _agenda_visible(self, o):
        """(mostrar?, motivo) para o bloco Tarefas/Agenda."""
        ag = o.get("agenda_show") or {}
        if ag.get("mode") != "entity" or not ag.get("entity"):
            return True, "sempre"
        ent = ag["entity"]
        st = self.ha.state(ent)
        if not st or str(st.get("state", "")).lower() in ("unknown", "unavailable"):
            return True, f"{ent} sem leitura (mostrando)"
        if str(st.get("state", "")).lower() in PRESENT:
            return True, f"{ent} = {st['state']}"
        hold = int(ag.get("hold_min") or 0)
        at = _changed_at(st)
        if at and hold and (datetime.now() - at).total_seconds() < hold * 60:
            left = hold - int((datetime.now() - at).total_seconds() // 60)
            return True, f"{ent} = {st['state']}, segurando mais ~{left} min"
        return False, f"{ent} = {st['state']}"

    def _radar_visible(self, o, cfg):
        """(mostrar?, motivo) para o bloco Chuva segundo a regra escolhida."""
        mode = cfg.get("show", "auto")
        if mode == "always":
            return True, "sempre"
        if mode == "entity":
            ent = cfg.get("show_entity")
            st = self.ha.state(ent) if ent else None
            on = bool(st) and st.get("state") in ("on", "true", "home", "open")
            return on, f"{ent or 'entidade não escolhida'} {'ligada' if on else 'desligada'}"
        why = []
        w = self.ha.state(o.get("weather_entity"))
        if w and w.get("state") in RAINY:
            why.append("chovendo agora (clima)")
        v = fnum(self.ha.state(cfg.get("rain_entity"))) if cfg.get("rain_entity") else None
        if v and v > 0:
            why.append(f"chuva agora {num_br(v)} mm/h")
        if cfg.get("lat") not in ("", None):
            near = RADAR.rain_near(float(cfg["lat"]), float(cfg["lon"]), cfg.get("radius_km", 25))
            if near and near[0]:
                why.append(f"radar: chuva a até {cfg.get('radius_km', 25)} km")
        mm = self._forecast_mm(o, cfg.get("hours", 3))
        if mm is not None and mm >= cfg.get("min_mm", 0.5):
            why.append(f"previstos {num_br(mm)} mm em {cfg.get('hours', 3)} h")
        t = time.monotonic()
        if why:
            self._rain_seen = t
            return True, ", ".join(why)
        hold = cfg.get("hold_min", 30) * 60
        seen = getattr(self, "_rain_seen", None)
        if seen is not None and t - seen < hold:
            return True, f"sem chuva agora; some em {int((hold - (t - seen)) // 60) + 1} min"
        return False, "sem chuva agora, perto nem prevista"

    def _radar_cfg(self, o):
        """Config do radar com lat/lon resolvidos (vazio = local da casa, zone.home)."""
        cfg = dict(DEFAULT_RADAR)
        cfg.update(o.get("radar") or {})
        if cfg.get("lat") in ("", None) or cfg.get("lon") in ("", None):
            if not getattr(self, "_home", None):
                z = self.ha.state("zone.home") or {}
                a = z.get("attributes", {})
                if a.get("latitude") is not None:
                    self._home = (a["latitude"], a["longitude"])
            if not getattr(self, "_home", None):
                return None
            cfg["lat"], cfg["lon"] = self._home
        return cfg

    def _collect_energy(self, o, data):
        ha = self.ha
        e = ha.state(o["energy_today_entity"])
        kwh = fnum(e)
        if kwh is not None and e.get("attributes", {}).get("unit_of_measurement") == "Wh":
            kwh /= 1000
        tariff = fnum(ha.state(o["tariff_entity"])) if o.get("tariff_entity") else None
        devices = [{"name": d["name"], "power": fnum(ha.state(d["power"])),
                    "kwh": fnum(ha.state(d["energy"])) if d.get("energy") else None}
                   for d in o["devices"]]
        room = fnum(ha.state(o["room_energy_entity"])) if o.get("room_energy_entity") else None
        data["energy"] = {"power": fnum(ha.state(o["power_entity"])), "kwh": kwh, "room_kwh": room,
                          "devices": devices,
                          "cost": kwh * tariff if kwh is not None and tariff else None}


class Dashboard(threading.Thread):
    def __init__(self, store, settings, ha):
        super().__init__(daemon=True, name="dashboard")
        self.store, self.settings, self.ha = store, settings, ha
        self.collectors = {}          # um Collector (com seus caches) por página
        self.page = 0
        self.anim = None              # {"upright", "data", "box", "n", "orientation", "frame_ms"}
        self.anim_idx = None          # quadro do radar que está na tela agora

    def coll(self, i):
        if i not in self.collectors:
            self.collectors[i] = Collector(self.ha)
        return self.collectors[i]

    @property
    def collector(self):
        return self.coll(0)

    def watched_ids(self):
        """Entidades de TODAS as páginas (para o tempo real valer em qualquer página)."""
        ids = set()
        for i, p in enumerate(page_configs(self.settings.get())):
            c = self.collectors.get(i)
            ids |= set(watched_entities(p, c.people_ids if c else [], c.todo_ids if c else [],
                                        c.update_ids if c else []))
        return sorted(ids)

    _black = None

    def _prepare_anim(self, p, data, upright, orientation):
        """Liga a animação se a página tem radar com vários quadros e animação ligada."""
        rd = data.get("radar") or {}
        cfg = rd.get("cfg") or {}
        box = data.get("_radar_box")
        n = 0
        if box and cfg.get("animate") and rd.get("get"):
            x0, y0, x1, y1 = box
            try:
                n = len(rd["get"](x1 - x0 + 1, y1 - y0 + 1))   # do cache: instantâneo
            except Exception:  # noqa: BLE001
                n = 0
        if n > 1 and upright is not None:
            self.anim = {"upright": upright, "data": data, "box": box, "n": n,
                         "orientation": orientation, "frame_ms": cfg.get("frame_ms", 500)}
        else:
            self.anim, self.anim_idx = None, None

    def _display_state(self, o):
        """(brilho 0–100, tela ligada?) a partir dos helpers do HA.
        Se o HA não responder ou os helpers estiverem indisponíveis, mantém o último estado
        conhecido. Brilho None = ainda não sabemos, então o aparelho fica com o brilho dele.
        Com o firmware Patch B, o brilho 0 desliga a tela de verdade, e cair num padrão
        religaria uma tela desligada só porque o HA reiniciou."""
        if self._black is None:
            Dashboard._black = black_jpeg()
        bri, on = getattr(self, "_last_display", None) or (None, True)
        try:
            v = fnum(self.collector.ha.state(o.get("brightness_entity")))
            if v is not None:
                bri = max(0, min(100, int(round(v))))
            s = self.collector.ha.state(o.get("screen_entity"))
            if s and s.get("state") in ("on", "off"):
                on = s.get("state") == "on"
        except Exception as e:  # noqa: BLE001
            log(f"Lendo brilho/tela: {e!r}")
        return bri, on

    @staticmethod
    def _next_boundary(interval, n_pages, alt=0):
        """Segundos até a próxima virada de minuto, de página ou do revezamento
        Tarefas ↔ Agenda (o que vier antes)."""
        t = time.time()
        nxt = 60 - (t % 60) + 0.2
        if n_pages > 1:
            nxt = min(nxt, interval - (t % interval) + 0.05)
        if alt:
            nxt = min(nxt, alt - (t % alt) + 0.05)
        return nxt

    def _wait(self, min_gap, started, n_pages):
        """Dorme até virar o minuto/página ou até algo mudar — mas, quando é um
        sensor que mudou, nunca redesenha antes de `min_gap` s. Com o aviso de rede na tela,
        redesenha a cada virada de segundo (é o que faz a faixa piscar)."""
        def boundary():
            nxt = self._next_boundary(min_gap, n_pages, getattr(self, "_agenda_alt", 0))
            vc = getattr(self, "_verse_cycle", None)
            if vc:                                     # próxima troca bloco ↔ versículo
                a, b = vc
                ph = time.time() % (a + b)
                nxt_ph = next(x for x in (a, a + b / 2, a + b) if x > ph)   # meio = troca de página
                nxt = min(nxt, nxt_ph - ph + 0.05)
            for a in getattr(self, "_fc_alts", ()):     # Previsão: dias ↔ 24 h, temp ↔ umidade
                nxt = min(nxt, a - (time.time() % a) + 0.05)
            a = getattr(self, "_notice_alt", 0)          # faixa: notificações/atualizações revezando
            if a:
                nxt = min(nxt, a - (time.time() % a) + 0.05)
            at = getattr(self, "_notif_at", None)         # notificação do HA entrando/saindo
            if at:
                nxt = max(0.05, min(nxt, at - time.time() + 0.05))
            if getattr(self, "_blink", False):
                nxt = min(nxt, 1 - (time.time() % 1) + 0.02)
            return nxt
        if self.settings.wake.wait(boundary()) and not self.settings.changed.is_set():
            gap = min_gap - (time.monotonic() - started)
            if gap > 0:
                time.sleep(min(gap, boundary()))

    def run(self):
        last_ok, count = None, 0
        while True:
            o = self.settings.get()
            force = self.settings.changed.is_set()
            self.settings.changed.clear()
            self.settings.wake.clear()
            if force:
                self.collectors = {}      # configuração nova: recarrega tudo de todas as páginas
            pages = page_configs(o)
            n = len(pages)
            # troca de página no ritmo do intervalo, alinhada ao relógio
            idx = int(time.time() // o["interval"]) % n if n > 1 else 0
            self.page = idx
            p = pages[idx]
            started = time.monotonic()
            try:
                c = self.coll(idx)
                c.refresh(p, force)
                data = c.collect(p)
                data["page"] = (idx, n)
                data["notices"] = NOTICES.active()
                if data.get("radar"):
                    data["radar"]["idx"] = self.anim_idx
                last_ok = data
                count += 1
                if count == 1 or force:
                    log(f"Tela gerada{' (configuração nova)' if force else ''}: "
                        f"{n} página(s); página {idx + 1}: "
                        f"{len(data['people'])} pessoas, {len(data['rooms'])} cômodos, "
                        f"{len(data['energy']['devices'])} aparelhos, "
                        f"{len(data['events'])} eventos, {len(data['sensors'])} sensores")
            except Exception as e:  # noqa: BLE001
                log(f"Erro lendo o HA: {e!r}")
                data = dict(last_ok or {})
                data["now"] = datetime.now()
                data["layout"], data["clock_style"] = p.get("layout"), p.get("clock_style")
                data["warning"] = "sem conexão com o HA"
            bri, screen_on = self._display_state(o)
            try:
                if screen_on:
                    keep = {}
                    panel, upright = draw_screen(data, o.get("orientation", "landscape"), keep)
                    self.store.set(panel, bri, upright)
                    self._prepare_anim(p, data, keep.get("upright"), o.get("orientation", "landscape"))
                else:
                    self.anim = None
                    self.store.set(self._black, 0)
            except Exception as e:  # noqa: BLE001
                log(f"Erro desenhando a tela: {e!r}")
            if (bri, screen_on) != getattr(self, "_last_display", None):
                shown = (bri if bri is not None else "o do aparelho") if screen_on else 0
                log(f"Tela {'ligada' if screen_on else 'DESLIGADA'}, brilho {shown}")
                self._last_display = (bri, screen_on)
            self.renders = getattr(self, "renders", 0) + 1
            if self.renders % 50 == 0:
                log(f"{self.renders} redesenhos até agora "
                    f"(último levou {(time.monotonic() - started) * 1000:.0f} ms)")
            # nomes de Pessoas se revezando: redesenha a cada `interval` mesmo sem mudança
            cycling = max(data.get("_people_pages") or 1, data.get("_info_pages") or 1,
                          data.get("_energy_pages") or 1) > 1
            # faixa de aviso piscando (rede/aviso temporário): redesenha a cada segundo
            self._blink = bool(data.get("net_alert") or data.get("notices")) and screen_on
            # Tarefas ↔ Agenda revezando no mesmo bloco: redesenha na troca
            self._agenda_alt = (max(2, int(data.get("agenda_alt") or 15))
                                if screen_on and "agenda" in render.blocks_in(
                                    data.get("layout"), str(o.get("orientation", "")).startswith("portrait"))
                                and render.agenda_view(data)[1] else 0)
            # versículo revezando com um bloco: redesenha nas trocas (ciclo bloco + versículo)
            vv = data.get("verse") if screen_on else None
            self._verse_cycle = ((max(2, int(vv.get("other_s") or 10)), max(2, int(vv.get("show_s") or 20)))
                                 if vv else None)
            fc = data.get("forecast") if screen_on else None
            self._fc_alts = [a for a in (render.forecast_alts(fc) if fc and "forecast" in
                                         render.blocks_in(data.get("layout"), str(o.get(
                                             "orientation", "")).startswith("portrait")) else ())]
            self._notif_at = (time.time() + data["ha_next"]) if data.get("ha_next") else None
            self._notice_alt = (max(3, int(data.get("ha_rotate") or 8))
                                if screen_on and (data.get("_ha_slots") or 1) > 1 else 0)
            self._wait(o["interval"], started, max(n, 2) if cycling else n)


class RadarAnimator(threading.Thread):
    """Passa os quadros do radar no Painel do quarto: cola só o cartão do radar sobre a última
    tela desenhada pelo Dashboard e manda. Pausa um pouco no quadro mais recente."""
    HOLD_LAST = 4          # o último quadro fica 4x mais tempo

    def __init__(self, store, dash):
        super().__init__(daemon=True, name="radar-anim")
        self.store, self.dash = store, dash

    def run(self):
        frames = 0
        while True:
            a = self.dash.anim
            if not a:
                time.sleep(0.3)
                continue
            started = time.monotonic()
            i = self.dash.anim_idx
            i = 0 if i is None or i + 1 >= a["n"] else i + 1
            try:
                tile = render.radar_tile(a["data"], a["box"], i)
                img = a["upright"].copy()
                img.paste(tile, a["box"][:2])
                jpeg = panel_jpeg(img, a["orientation"])
                if self.dash.anim is a:          # a tela não mudou enquanto desenhava
                    self.dash.anim_idx = i
                    self.store.set_frame(jpeg)
                    frames += 1
                    if frames % 500 == 0:
                        log(f"Radar: {frames} quadros animados "
                            f"(último levou {(time.monotonic() - started) * 1000:.0f} ms)")
            except Exception as e:  # noqa: BLE001
                log(f"Animação do radar: {e!r}")
                time.sleep(5)
            delay = a["frame_ms"] / 1000 * (self.HOLD_LAST if i == a["n"] - 1 else 1)
            time.sleep(max(0.05, delay - (time.monotonic() - started)))


# --------------------------------------------------------------------------
# Painel de edição (Ingress)
# --------------------------------------------------------------------------
ENTITY_DOMAINS = ("sensor", "weather", "person", "calendar", "input_number", "input_boolean",
                  "todo", "binary_sensor", "switch", "light", "climate", "fan", "cover", "lock",
                  "input_select", "input_text", "media_player", "device_tracker", "sun")


def make_handler(store, settings, ha):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, body, ctype):
            if isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

        def _allowed(self):
            if self.client_address[0] in INGRESS_PEERS:
                return True
            self._send(403, "acesso só pelo painel do Home Assistant", "text/plain; charset=utf-8")
            return False

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}") if n else {}

        def do_GET(self):  # noqa: N802
            if not self._allowed():
                return
            path = urllib.parse.urlparse(self.path).path.rstrip("/") or "/"
            try:
                if path in ("/", "/index.html"):
                    with open(EDITOR_FILE, "rb") as f:
                        self._send(200, f.read(), "text/html; charset=utf-8")
                elif path == "/preview.jpg":
                    self._send(200, store.preview(), "image/jpeg")
                elif path == "/api/config":
                    self._json(settings.get())
                elif path == "/api/entities":
                    out = []
                    for s in ha.states():
                        dom = s["entity_id"].split(".", 1)[0]
                        if dom in ENTITY_DOMAINS:
                            a = s.get("attributes", {})
                            e = {"id": s["entity_id"], "name": a.get("friendly_name", ""),
                                 "state": s["state"], "unit": a.get("unit_of_measurement", "")}
                            # o editor de Pessoas oferece só celulares (gps) que não são de ninguém
                            if dom == "device_tracker":
                                e["src"] = a.get("source_type") or ""
                            elif dom == "person":
                                e["trackers"] = a.get("device_trackers") or []
                            out.append(e)
                    out.sort(key=lambda x: x["id"])
                    self._json(out)
                else:
                    self._send(404, "não encontrado", "text/plain; charset=utf-8")
            except Exception as e:  # noqa: BLE001
                log(f"Painel GET {path}: {e!r}")
                self._json({"error": str(e)}, 500)

        def do_POST(self):  # noqa: N802
            path = urllib.parse.urlparse(self.path).path.rstrip("/")
            if path == "/api/notify" and self.client_address[0] in INGRESS_PEERS + (CORE_PEER,):
                try:                                     # notify.painel_quarto (plataforma rest)
                    it = NOTICES.add(notify_to_notice(self._body()), "notify.painel_quarto")
                    self._json({"ok": True, "text": it["text"]})
                except Exception as e:  # noqa: BLE001
                    log(f"notify: {e!r}")
                    self._json({"error": str(e)}, 500)
                return
            if not self._allowed():
                return
            try:
                if path == "/api/config":
                    saved = settings.update(self._body())
                    log("Configuração salva pelo painel")
                    self._json(saved)
                elif path == "/api/aviso":                # botão "Testar" da faixa Avisos
                    it = NOTICES.add(self._body(), "teste do painel")
                    self._json({"ok": True, "text": it["text"],
                                "seconds": round(it["until"] - it["start"])})
                elif path == "/api/preview":
                    body = self._body()
                    o = normalize(body, settings.get())
                    pages = page_configs(o)
                    try:
                        idx = max(0, min(len(pages) - 1, int(body.get("preview_page", 0))))
                    except (TypeError, ValueError):
                        idx = 0
                    p = pages[idx]
                    c = Collector(ha)
                    c.refresh(p, force=True)
                    data = c.collect(p)
                    data["page"] = (idx, len(pages))
                    data["notices"] = NOTICES.active()
                    _, upright = draw_screen(data, o.get("orientation", "landscape"))
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(upright)))
                    self.send_header("Cache-Control", "no-store")
                    if data.get("radar_state"):          # o editor mostra o porquê
                        self.send_header("X-Radar-State", urllib.parse.quote(data["radar_state"]))
                    self.end_headers()
                    self.wfile.write(upright)
                else:
                    self._send(404, "não encontrado", "text/plain; charset=utf-8")
            except Exception as e:  # noqa: BLE001
                log(f"Painel POST {path}: {e!r}")
                self._json({"error": str(e)}, 500)

    return Handler


class Web(threading.Thread):
    def __init__(self, store, settings, ha):
        super().__init__(daemon=True, name="web")
        self.server = ThreadingHTTPServer(("0.0.0.0", INGRESS_PORT),
                                          make_handler(store, settings, ha))

    def run(self):
        log(f"Painel de edição ouvindo na porta {INGRESS_PORT} (Ingress)")
        self.server.serve_forever()


# --------------------------------------------------------------------------
# USB / Painel do quarto
# --------------------------------------------------------------------------
def _usb_backend():
    def find_lib(name):
        found = ctypes.util.find_library(name)
        if found:
            return found
        for p in ("/usr/lib/libusb-1.0.so.0", "/lib/libusb-1.0.so.0"):
            if os.path.exists(p):
                return p
        return None
    return libusb1.get_backend(find_library=find_lib)


class Frame(threading.Thread):
    def __init__(self, store, keepalive):
        super().__init__(daemon=True, name="frame")
        self.store, self.keepalive = store, keepalive
        self.backend = _usb_backend()
        if self.backend is None:
            raise SystemExit("libusb não encontrada")

    def _find(self, pid):
        return usb.core.find(idVendor=VENDOR, idProduct=pid, backend=self.backend)

    def _send(self, dev, jpeg, brightness, apply_brightness):
        """Cabeçalho: A5 5A <variante> <tipo> <len32> <brilho> 00 00 00.
        Tipo 0x05 = aplica o brilho do byte 8 (como o Frame Manager faz depois de
        mudar o brilho); tipo normal (0x04) ignora esse byte.
        NUNCA usar 0x06: é atualização de firmware."""
        kind = 0x05 if apply_brightness else self.kind
        data = (b"\xa5\x5a" + bytes([self.variant, kind]) + struct.pack("<I", len(jpeg))
                + bytes([brightness & 0xFF, 0, 0, 0]) + jpeg)
        dev.write(ENDPOINT_OUT, data + b"\x00" * ((-len(data)) % 16384), timeout=3000)

    def _prepare(self, dev):
        try:
            if dev.is_kernel_driver_active(0):
                dev.detach_kernel_driver(0)
        except (usb.core.USBError, NotImplementedError):
            pass
        dev.set_configuration()
        try:
            dev.ctrl_transfer(0xC0, 0x04, 0x00, 0x00, 1)
        except usb.core.USBError:
            pass
        # variante do protocolo informada pelo aparelho (SPF-87H: 09 04)
        self.variant, self.kind = 0x18, 0x04
        try:
            r = bytes(dev.ctrl_transfer(0xC0, 0x01, 0, 0, 2, timeout=500))
            if len(r) == 2 and r[1] == 0x04:
                self.variant = r[0]
        except usb.core.USBError:
            pass
        try:
            cur = bytes(dev.ctrl_transfer(0xC0, 0x02, 0, 0, 1, timeout=500))[0]
        except (usb.core.USBError, IndexError):
            cur = None
        log(f"Protocolo {self.variant:#04x}/{self.kind:#04x}; brilho atual no aparelho: {cur}")
        return cur

    def run(self):
        waiting_logged, dev = False, None
        while True:
            try:
                dev = self._find(PID_MONITOR)
                if dev is None:
                    st = self._find(PID_STORAGE)
                    if st is not None:
                        log("Painel do quarto em modo armazenamento; trocando para monitor")
                        try:
                            st.ctrl_transfer(0x80, 0x06, 0xFE, 0xFE, 254)
                        except usb.core.USBError:
                            pass
                        time.sleep(2)
                    elif not waiting_logged:
                        log("Esperando o Painel do quarto no USB (escolha Mini Monitor nele)")
                        waiting_logged = True
                    time.sleep(0.2)
                    continue
                waiting_logged = False
                log("Painel do quarto conectado em modo monitor")
                self._prepare(dev)
                # O brilho vai SEMPRE no primeiro frame de cada conexão (tipo 05), mesmo que o
                # aparelho já tenha esse valor salvo. Com o firmware Patch B, o boot acende a tela,
                # e só um tipo 05 com brilho 0 volta a desligá-la.
                applied = None
                sent_version, sent_at, first = None, 0.0, True
                while True:
                    version, jpeg, bri = self.store.get()
                    now = time.monotonic()
                    change_bri = bri is not None and bri != applied   # None = HA ainda não leu
                    if change_bri or version != sent_version or now - sent_at >= self.keepalive:
                        self._send(dev, jpeg, bri if bri is not None else 0, change_bri)
                        sent_version, sent_at = version, now
                        if change_bri:
                            log(f"Brilho aplicado: {bri}")
                            applied = bri
                        if first:
                            log("Primeira imagem enviada ao Painel do quarto")
                            first = False
                    time.sleep(0.05)          # rápido o bastante para a animação do radar
            except usb.core.USBError as e:
                log(f"USB caiu ({e}); esperando voltar")
                try:
                    usb.util.dispose_resources(dev)
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(0.5)
            except Exception as e:  # noqa: BLE001
                log(f"Erro inesperado no USB: {e!r}")
                time.sleep(2)


def main():
    settings = Settings()
    ha = HA()
    log(f"Iniciando: {json.dumps(settings.get(), ensure_ascii=False)}")
    o = settings.get()
    panel, upright = draw_screen({"now": datetime.now(), "warning": "carregando...",
                                  "layout": o.get("layout"), "clock_style": o.get("clock_style")},
                                 o.get("orientation", "landscape"))
    store = Store(panel, brightness=None)     # brilho só depois de ler o HA
    store.set(panel, None, upright)
    cache = StateCache(ha)
    Frame(store, settings.keepalive).start()
    dash = Dashboard(store, settings, cache)
    NOTICES.wake = settings.wake
    HA_NOTIFS.wake = settings.wake
    dash.start()
    Watcher(settings, cache, dash).start()
    RadarAnimator(store, dash).start()
    Web(store, settings, ha).start()
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
