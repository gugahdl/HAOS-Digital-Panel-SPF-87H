#!/usr/bin/env python3
"""Desenha a tela 800x480 do Painel do quarto (porta-retrato SPF-87H) a partir de um dicionário de dados.

Uso isolado (prévia com dados de exemplo, PNG na saída padrão):
    python3 render.py --preview > previa.png
"""
import os
import sys
import time
from datetime import datetime, timedelta

from PIL import Image, ImageDraw, ImageFont

W, H = 800, 480
M = 12            # margem / espaçamento entre cartões
GAP_V_PORTRAIT = 8  # no retrato o espaço de cima a baixo entre cartões é menor (sobra p/ a agenda)
R = 14            # raio dos cantos

BG = (13, 16, 22)
CARD = (27, 32, 42)
TEXT = (236, 239, 244)
MUTED = (140, 150, 165)
DIM = (95, 104, 118)
ACCENT = (64, 170, 255)
GREEN = (80, 200, 120)
AMBER = (255, 180, 60)
RED = (240, 90, 80)

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo"]
DIAS_CURTOS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]

CONDICOES = {
    "clear-night": ("Céu limpo", 0xF0594),
    "cloudy": ("Nublado", 0xF0590),
    "exceptional": ("Alerta", 0xF05D6),
    "fog": ("Neblina", 0xF0591),
    "hail": ("Granizo", 0xF0592),
    "lightning": ("Trovoadas", 0xF0593),
    "lightning-rainy": ("Chuva e trovoadas", 0xF067E),
    "partlycloudy": ("Parcialmente nublado", 0xF0595),
    "pouring": ("Chuva forte", 0xF0596),
    "rainy": ("Chuva", 0xF0597),
    "snowy": ("Neve", 0xF0598),
    "snowy-rainy": ("Neve e chuva", 0xF067F),
    "sunny": ("Ensolarado", 0xF0599),
    "windy": ("Vento", 0xF059D),
    "windy-variant": ("Vento e nuvens", 0xF059E),
}
ICON_FLASH = 0xF0241
ICON_THERMO = 0xF050F
ICON_PEOPLE = 0xF0849
ICON_CAL = 0xF00ED
ICON_WATER = 0xF058E
ICON_TODO = 0xF076E      # format-list-checks
ICON_BOX = 0xF0131       # checkbox-blank-outline
ICON_GAUGE = 0xF029A     # gauge

HERE = os.path.dirname(os.path.abspath(__file__))
_FONT_CACHE = {}


def _font_path(name):
    for d in (HERE, "/usr/share/fonts/dejavu", "/usr/share/fonts/TTF",
              "/usr/share/fonts/truetype/dejavu"):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return name


def font(size, style="regular"):
    key = (size, style)
    if key not in _FONT_CACHE:
        name = {"regular": "DejaVuSans.ttf", "bold": "DejaVuSans-Bold.ttf",
                "cond": "DejaVuSansCondensed.ttf",
                "condbold": "DejaVuSansCondensed-Bold.ttf",
                "icon": "mdi.ttf"}[style]
        try:
            _FONT_CACHE[key] = ImageFont.truetype(_font_path(name), size)
        except OSError:
            _FONT_CACHE[key] = ImageFont.load_default()
    return _FONT_CACHE[key]


# ---------------------------------------------------------------- formatação
def num(value, decimals=0):
    if value is None:
        return "–"
    s = f"{value:,.{decimals}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fit(draw, text, fnt, max_w):
    if draw.textlength(text, font=fnt) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=fnt) > max_w:
        text = text[:-1]
    return text.rstrip() + "…"


def card(draw, x0, y0, x1, y1):
    draw.rounded_rectangle([x0, y0, x1, y1], radius=R, fill=CARD)


def header(draw, x, y, icon, label):
    draw.text((x, y - 2), chr(icon), font=font(20, "icon"), fill=ACCENT)
    draw.text((x + 26, y), label, font=font(15, "bold"), fill=MUTED)


# ------------------------------------------------------------------- blocos
def _fit_size(draw, text, style, size, max_w, min_size=12):
    """Maior tamanho de fonte (até `size`) em que `text` cabe em `max_w`."""
    while size > min_size and draw.textlength(text, font=font(size, style)) > max_w:
        size -= 2
    return size


def _dots(draw, page, x_right, cy):
    """Bolinhas de página (atual em destaque) terminando em x_right. Devolve a largura usada."""
    if not page or page[1] <= 1:
        return 0
    idx, n = page
    for i in range(n):
        cx = x_right - 4 - (n - 1 - i) * 16
        r = 5 if i == idx else 4
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ACCENT if i == idx else DIM)
    return (n - 1) * 16 + 10


def _long_dates(now):
    """Data por extenso, da mais longa para a mais curta (a primeira que couber é usada)."""
    dia, mes = DIAS[now.weekday()], MESES[now.month - 1]
    return [f"{dia}, {now.day} de {mes} de {now.year}",
            f"{dia.replace('-feira', '')}, {now.day} de {mes} de {now.year}",
            f"{DIAS_CURTOS[now.weekday()]}, {now.day} de {mes} de {now.year}",
            f"{DIAS_CURTOS[now.weekday()]}, {now:%d/%m/%Y}"]


def draw_clock(draw, box, now, warn, page=None, style="big"):
    x0, y0, x1, y1 = box
    card(draw, *box)
    w, h = x1 - x0, y1 - y0
    hhmm = now.strftime("%H:%M")
    if style == "strip":
        _draw_clock_strip(draw, box, now, warn, page)
        return
    date = f"{DIAS[now.weekday()]}, {now.day} de {MESES[now.month - 1]}"
    fw = font(15, "bold")
    if style == "compact":
        size = _fit_size(draw, hhmm, "bold", 64 if h >= 96 else max(30, h - 40), w - 40)
        tx, dx, dy, fd = x0 + 20, x0 + 22, y1 - 34, font(22 if w >= 300 else 18)
        dots_w = _dots(draw, page, x1 - 16, y1 - 22)
    else:                                # "big": o relógio original
        size = 120 if h >= 220 else (96 if h >= 150 else 84)
        size = _fit_size(draw, hhmm, "bold", size, w - 40, 40)
        tx, dx, dy, fd = x0 + 22, x0 + 26, y1 - 42, font(24 if w >= 300 else 19)
        dots_w = 0
        _dots(draw, page, x1 - 16, y1 - 26)
    draw.text((tx, y0 + 4), hhmm, font=font(size, "bold"), fill=TEXT)
    warn_t = fit(draw, warn, fw, w - 40) if warn else ""
    ww = draw.textlength(warn_t, font=fw) if warn else 0
    if warn and x1 - 18 - ww >= tx + draw.textlength(hhmm, font=font(size, "bold")) + 8:
        draw.text((x1 - 18 - ww, y0 + 12), warn_t, font=fw, fill=RED)   # ao lado da hora
    elif warn:                                                          # no lugar da data
        draw.text((dx, dy + 4), fit(draw, warn, fw, w - 40 - dots_w), font=fw, fill=RED)
        return
    draw.text((dx, dy), fit(draw, date, fd, w - 40 - dots_w), font=fd, fill=MUTED)


def _draw_clock_strip(draw, box, now, warn, page):
    """Faixa fina: data por extenso à esquerda, hora à direita, numa linha só."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    cy = (y0 + y1) // 2
    hhmm = now.strftime("%H:%M")
    tsize = max(16, min(30, round(h * 0.66)))      # 37 px de faixa → hora 24
    ft = font(tsize, "bold")
    tw = draw.textlength(hhmm, font=ft)
    draw.text((x1 - 18, cy), hhmm, font=ft, fill=TEXT, anchor="rm")
    right = x1 - 18 - tw - 14
    dw = _dots(draw, page, right, cy)
    right -= dw + (12 if dw else 0)
    if warn:
        fw = font(15, "bold")
        wt = fit(draw, warn, fw, max(40, (right - x0) // 2))
        ww = draw.textlength(wt, font=fw)
        draw.text((right, cy), wt, font=fw, fill=RED, anchor="rm")
        right -= ww + 14
    max_w = right - (x0 + 18)
    dsize = max(15, min(22, round(h * 0.49)))      # 37 px de faixa → data 18
    chosen = None
    for txt in _long_dates(now):               # a forma mais longa que caiba com >= 17 px
        for size in range(dsize, 14, -1):
            if draw.textlength(txt, font=font(size)) <= max_w:
                chosen = (txt, size)
                break
        if chosen:
            break
    txt, size = chosen or (fit(draw, _long_dates(now)[-1], font(15), max_w), 15)
    draw.text((x0 + 18, cy), txt, font=font(size), fill=MUTED, anchor="lm")


def draw_weather(draw, box, w):
    x0, y0, x1, y1 = box
    card(draw, *box)
    bw, bh = x1 - x0, y1 - y0
    if not w:
        draw.text((x0 + 22, y0 + bh // 2 - 12), "Clima indisponível", font=font(20), fill=DIM)
        return
    label, icon = CONDICOES.get(w.get("condition"), (w.get("condition") or "–", 0xF05D6))
    temp = f"{num(w.get('temperature'))}°"
    has_hl = w.get("high") is not None and w.get("low") is not None
    parts = []
    if w.get("apparent") is not None:
        parts.append(f"sensação {num(w['apparent'])}°")
    if w.get("humidity") is not None:
        parts.append(f"umidade {num(w['humidity'])}%")

    if bh < 90:                                    # linha fina: tudo numa linha
        cy = (y0 + y1) // 2
        isz = max(20, min(40, bh - 10))
        draw.text((x0 + 12, cy), chr(icon), font=font(isz, "icon"), fill=AMBER, anchor="lm")
        x = x0 + 18 + isz
        ft = font(max(18, min(30, bh - 16)), "bold")
        draw.text((x, cy), temp, font=ft, fill=TEXT, anchor="lm")
        x += draw.textlength(temp, font=ft) + 12
        extra = f"▲{num(w['high'])}° ▼{num(w['low'])}°" if has_hl else ""
        fl = font(17, "cond")
        if extra:
            ew = draw.textlength(extra, font=font(17, "condbold"))
            draw.text((x1 - 14, cy), extra, font=font(17, "condbold"), fill=MUTED, anchor="rm")
        else:
            ew = 0
        line = fit(draw, "  ·  ".join([label] + parts), fl, x1 - 26 - ew - x)
        draw.text((x, cy), line, font=fl, fill=MUTED, anchor="lm")
        return

    tall = bh >= 130
    if bw < 230:
        _draw_weather_narrow(draw, box, icon, temp, label, parts, w if has_hl else None, tall)
        return
    isz = 76 if tall and bw >= 280 else 56
    draw.text((x0 + 14, y0 + (14 if tall else 10)), chr(icon), font=font(isz, "icon"), fill=AMBER)
    tx = x0 + 24 + isz
    fhl = font(18 if bw >= 280 else 16, "condbold")
    hl_w = 0
    if has_hl:
        hl = (("▲", w["high"], AMBER), ("▼", w["low"], ACCENT))
        hl_w = max(draw.textlength(f"{a} {num(v)}°", font=fhl) for a, v, _ in hl)
        for i, (arrow, val, color) in enumerate(hl):
            t = f"{arrow} {num(val)}°"
            draw.text((x1 - 16 - draw.textlength(t, font=fhl), y0 + 22 + i * 28), t,
                      font=fhl, fill=color)
    tsize = _fit_size(draw, temp, "bold", 56 if isz == 76 else 46, x1 - 24 - hl_w - tx, 26)
    draw.text((tx, y0 + 14), temp, font=font(tsize, "bold"), fill=TEXT)
    if tall:
        draw.text((x0 + 22, y1 - 58), fit(draw, label, font(20, "bold"), bw - 40),
                  font=font(20, "bold"), fill=TEXT)
        draw.text((x0 + 22, y1 - 30), fit(draw, "  ·  ".join(parts), font(16, "cond"), bw - 36),
                  font=font(16, "cond"), fill=MUTED)
    else:                                          # mais baixo: condição + detalhes numa linha
        fb, fc = font(18, "bold"), font(15, "cond")
        lab = fit(draw, label, fb, bw - 36)
        draw.text((x0 + 18, y1 - 30), lab, font=fb, fill=TEXT)
        lx = x0 + 18 + draw.textlength(lab, font=fb) + 10
        if parts and x1 - 16 - lx > 60:
            draw.text((lx, y1 - 28), fit(draw, "  ·  ".join(parts), fc, x1 - 16 - lx),
                      font=fc, fill=MUTED)


def _draw_weather_narrow(draw, box, icon, temp, label, parts, hl, tall):
    """Cartão de clima estreito (ex.: dois por linha no retrato)."""
    x0, y0, x1, y1 = box
    bw = x1 - x0
    draw.text((x0 + 12, y0 + 10), chr(icon), font=font(48, "icon"), fill=AMBER)
    tx = x0 + 70
    tsize = _fit_size(draw, temp, "bold", 44, x1 - 14 - tx, 24)
    draw.text((tx, y0 + 12), temp, font=font(tsize, "bold"), fill=TEXT)
    fhl = font(16, "condbold")

    def hilo(x, y):
        for arrow, val, color in (("▲", hl["high"], AMBER), ("▼", hl["low"], ACCENT)):
            t = f"{arrow} {num(val)}°"
            draw.text((x, y), t, font=fhl, fill=color)
            x += draw.textlength(t, font=fhl) + 10
        return x

    fb, fc = font(17, "bold"), font(15, "cond")
    if tall:
        if hl:
            hilo(x0 + 16, y0 + 64)
        draw.text((x0 + 16, y1 - 50), fit(draw, label, fb, bw - 30), font=fb, fill=TEXT)
        draw.text((x0 + 16, y1 - 26), fit(draw, "  ·  ".join(parts), fc, bw - 30),
                  font=fc, fill=MUTED)
    else:
        x = hilo(x0 + 16, y1 - 28) if hl else x0 + 16
        if x1 - 14 - x > 40:
            draw.text((x, y1 - 28), fit(draw, label, fb, x1 - 14 - x), font=fb, fill=TEXT)


def _watts(w):
    if w is None:
        return "–"
    return f"{num(w / 1000, 1)} kW" if w >= 10000 else f"{num(w)} W"


def draw_energy(draw, box, e, data=None):
    x0, y0, x1, y1 = box
    card(draw, *box)
    header(draw, x0 + 16, y0 + 14, ICON_FLASH, "ENERGIA")
    # total da casa, pequeno, no cabeçalho
    power = e.get("power")
    color = ACCENT if power is None or power < 2500 else (AMBER if power < 5000 else RED)
    tot = _watts(power)
    f_tot = font(17, "bold")
    draw.text((x1 - 16 - draw.textlength(tot, font=f_tot), y0 + 13), tot, font=f_tot, fill=color)

    f_name, f_w, f_kwh = font(17, "cond"), font(18, "bold"), font(14, "cond")
    all_devs = e.get("devices", [])
    rows = max(1, (y1 - y0 - 74) // 28)
    # 4 ou mais aparelhos: duas colunas quando o cartão é largo (ex.: Energia sozinha na linha)
    cols = 2 if len(all_devs) > 3 and x1 - x0 >= 440 else 1
    rows = min(rows, 3) if cols == 2 else rows
    per = rows * cols
    # não cabem todos: revezam em páginas a cada `interval` (bolinhas no rodapé)
    n_pages = max(1, -(-len(all_devs) // per))
    k = int(time.time() // max(1, (data or {}).get("interval") or 5)) % n_pages
    if data is not None:
        data["_energy_pages"] = n_pages
    devs = all_devs[k * per:(k + 1) * per]
    gap = 24
    col_w = (x1 - x0 - 32 - gap * (cols - 1)) // cols
    kwh_all = ["–" if d.get("kwh") is None else f"{num(d['kwh'], 2)} kWh" for d in devs]
    widest = max([draw.textlength(k, font=f_kwh) for k in kwh_all] or [0])
    w_widest = max([draw.textlength(_watts(d.get("power")), font=f_w) for d in devs] or [0])
    show_kwh = col_w - widest - 7 - w_widest - 4 >= 90    # apertado: só a potência (no cartão todo)
    for c in range(cols):
        part = devs[c * rows:(c + 1) * rows]
        cx0 = x0 + 16 + c * (col_w + gap)
        cx1 = cx0 + col_w
        kwh_txt = kwh_all[c * rows:(c + 1) * rows]
        kwh_col = max([draw.textlength(k, font=f_kwh) for k in kwh_txt] or [0])
        if not show_kwh:
            kwh_txt, kwh_col = [""] * len(part), -7
        y = y0 + 44
        for dv, k in zip(part, kwh_txt):
            draw.text((cx1 - draw.textlength(k, font=f_kwh), y + 3), k, font=f_kwh, fill=MUTED)
            wt = _watts(dv.get("power"))
            wx = cx1 - kwh_col - 7 - draw.textlength(wt, font=f_w)
            draw.text((wx, y), wt, font=f_w, fill=TEXT)
            draw.text((cx0, y + 2), fit(draw, dv["name"], f_name, wx - 4 - cx0), font=f_name,
                      fill=MUTED)
            y += 28

    # bolinhas de página no cabeçalho, entre o título e a potência total; se encostarem no
    # título (cartão estreito), vão para o canto inferior direito, ao lado do rodapé
    dots_right = x1 - 16 - draw.textlength(tot, font=f_tot) - 12
    title_end = x0 + 16 + 26 + draw.textlength("ENERGIA", font=font(15, "bold"))
    foot_w = x1 - x0 - 32
    if n_pages > 1 and dots_right - ((n_pages - 1) * 16 + 10) < title_end + 8:
        foot_w -= _dots(draw, (k, n_pages), x1 - 16, y1 - 18) + 10
    else:
        _dots(draw, (k, n_pages), dots_right, y0 + 23)
    parts = []
    if e.get("room_kwh") is not None:           # "Quarto 3,1 · Casa 9,8 kWh"
        parts.append(f"Quarto {num(e['room_kwh'], 1)}")
        if e.get("kwh") is not None:
            parts.append(f"Casa {num(e['kwh'], 1)} kWh")
        else:
            parts[-1] += " kWh"
    elif e.get("kwh") is not None:
        parts.append(f"Casa hoje {num(e['kwh'], 1)} kWh")
    if e.get("cost") is not None:
        parts.append(f"R$ {num(e['cost'], 2)}")
        if e.get("room_kwh") is not None and                 draw.textlength("  ·  ".join(parts), font=font(15, "cond")) > foot_w:
            parts.pop()                          # apertado: sem o R$
    if parts:
        line = fit(draw, "  ·  ".join(parts), font(15, "cond"), foot_w)
        draw.text((x0 + 16, y1 - 26), line, font=font(15, "cond"), fill=DIM)


def draw_rooms(draw, box, rooms):
    x0, y0, x1, y1 = box
    card(draw, *box)
    header(draw, x0 + 16, y0 + 14, ICON_THERMO, "EM CASA")
    y = y0 + 48
    narrow = x1 - x0 < 240
    f_name = font(16 if narrow else 18, "cond")
    f_temp = font(19 if narrow else 21, "bold")
    f_hum = font(14 if narrow else 16, "cond")
    hum_col = draw.textlength("100%", font=f_hum)
    step = min(34, max(24, (y1 - y0 - 56) // 3))
    for r in rooms[:3]:
        hx = x1 - 16                       # umidade alinhada à direita
        if r.get("humidity") is not None:
            h = f"{num(r['humidity'])}%"
            draw.text((hx - draw.textlength(h, font=f_hum), y + 5), h, font=f_hum, fill=ACCENT)
        t = "–" if r.get("temperature") is None else f"{num(r['temperature'], 1)}°"
        gap = 6 if narrow else 10
        tx = hx - hum_col - gap - draw.textlength(t, font=f_temp)
        draw.text((tx, y), t, font=f_temp, fill=TEXT)
        name_w = (x1 - 16 - hum_col - gap - draw.textlength("00,0°", font=f_temp) - 6) - (x0 + 16)
        draw.text((x0 + 16, y + 3), fit(draw, r["name"], f_name, name_w), font=f_name, fill=MUTED)
        y += step
    if not rooms:
        draw.text((x0 + 16, y), "sem sensores", font=font(18), fill=DIM)


PEOPLE_LH = (26, 24, 22)              # alturas de linha tentadas (letra = altura − 7: 19, 17, 15)
PEOPLE_PAGE_LH = 24                    # revezando: letra 17


def _people_plan(draw, names, w, h, show_where):
    """Escolhe (colunas, altura da linha) para caber todos os nomes no cartão: letra maior
    primeiro, 1 coluna antes de 2. Em 2 colunas o nome tem que caber inteiro (nada de
    "Gust…"). Sem plano que caiba → None (aí os nomes se revezam)."""
    n = max(1, len(names))
    for lh in PEOPLE_LH:
        for cols in (1, 2):
            if cols == 2 and n < 4:
                continue
            rows = -(-n // cols)
            if rows * lh > h:
                continue
            col_w = (w - 10 * (cols - 1)) / cols
            name_w = col_w - 24 - (60 if show_where and cols == 1 else 0)
            f = font(lh - 7, "cond")
            fits = [draw.textlength(nm, font=f) <= name_w for nm in names]
            # 1 coluna: aceita "…" se ainda sobrar espaço para ~5 letras
            if all(fits) or (cols == 1 and name_w >= (lh - 7) * 2.8):
                return cols, lh
    return None


def draw_people(draw, box, people, data=None):
    data = {} if data is None else data
    x0, y0, x1, y1 = box
    card(draw, *box)
    header(draw, x0 + 16, y0 + 14, ICON_PEOPLE, "PESSOAS")
    only_home = bool(data.get("people_only_home"))
    # quem está em casa primeiro, mantendo a ordem escolhida no editor (sort estável)
    ordered = sorted(people, key=lambda p: p["state"] != "home")
    if only_home:
        ordered = [p for p in ordered if p["state"] == "home"]
        n_home = len(ordered)
        if people:                                     # contador no canto do cabeçalho
            c = str(n_home)
            draw.text((x1 - 16 - draw.textlength(c, font=font(18, "bold")), y0 + 12), c,
                      font=font(18, "bold"), fill=GREEN if n_home else DIM)
    data["_people_pages"] = 1
    y = y0 + (48 if len(people) <= 4 else 44)     # muitos nomes: lista sobe um pouco
    if not people:
        draw.text((x0 + 16, y), "ninguém configurado", font=font(18), fill=DIM)
        return
    if not ordered:
        draw.text((x0 + 16, y), fit(draw, "ninguém em casa", font(18, "cond"), x1 - x0 - 32),
                  font=font(18, "cond"), fill=DIM)
        return
    w, h = x1 - x0 - 32, y1 - y - 6
    show_where = not only_home and x1 - x0 >= 240  # estreito ou "só em casa": a bolinha basta
    names = [p["name"] for p in ordered]
    plan = _people_plan(draw, names, w, h, show_where)
    shown, pager = ordered, None
    if plan is None:                                   # não cabe nem apertado: revezar
        lh, cols = PEOPLE_PAGE_LH, 1
        per = max(1, (h - 12) // lh)                   # reserva 12 px para as bolinhas
        pages = -(-len(ordered) // per)
        per = -(-len(ordered) // pages)                # páginas equilibradas (5+4, não 6+3)
        idx = int(time.time() // max(1, int(data.get("interval") or 5))) % pages
        shown, pager = ordered[idx * per:(idx + 1) * per], (idx, pages)
        data["_people_pages"] = pages
    else:
        cols, lh = plan
    show_where = show_where and cols == 1
    f = font(lh - 7, "cond")
    rows = -(-len(shown) // cols)
    col_w = (w - 10 * (cols - 1)) / cols
    dot = max(8, lh // 2 - 1)
    for i, p in enumerate(shown):
        cx = x0 + 16 + int((i // rows) * (col_w + 10))   # preenche coluna por coluna
        cy = y + (i % rows) * lh
        home = p["state"] == "home"
        top = cy + (lh - dot) // 2
        draw.ellipse([cx + 2, top, cx + 2 + dot, top + dot], fill=GREEN if home else DIM)
        name_w = col_w - 24 - (60 if show_where else 0)
        draw.text((cx + 24, cy), fit(draw, p["name"], f, name_w), font=f,
                  fill=TEXT if home else MUTED)
        if show_where:
            where = "em casa" if home else ("fora" if p["state"] == "not_home" else p["state"])
            fw = font(max(12, lh - 10), "cond")
            t = fit(draw, where, fw, x1 - x0 - 170)
            draw.text((x1 - 16 - draw.textlength(t, font=fw), cy + 3), t, font=fw,
                      fill=GREEN if home else DIM)
    if pager:
        _dots(draw, pager, x1 - 16, y1 - 12)


def _day_label(start, now):
    d = (start.date() - now.date()).days
    if d <= 0:
        return "Hoje"
    if d == 1:
        return "Amanhã"
    return f"{DIAS_CURTOS[start.weekday()]} {start.day}"


def draw_agenda(draw, box, events, now):
    x0, y0, x1, y1 = box
    card(draw, *box)
    header(draw, x0 + 16, y0 + 12, ICON_CAL, "AGENDA")
    if not events:
        draw.text((x0 + 18, y0 + 50), "Nada nos próximos dias", font=font(19), fill=DIM)
        return
    cols = 2 if x1 - x0 > 600 else 1
    rows = max(1, (y1 - y0 - 36) // 26)
    col_w = (x1 - x0 - 32 - 8 * (cols - 1)) // cols
    # coluna do horário: 132 px como antes; em cartão estreito, só o necessário
    when_w = 132 if col_w >= 300 else min(132, 10 + max(
        draw.textlength(f"{_day_label(ev['start'], now)} 00:00", font=font(16, "condbold"))
        for ev in events[:cols * rows]))
    for i, ev in enumerate(events[:cols * rows]):
        col, row = divmod(i, rows)
        x = x0 + 16 + col * (col_w + 8)
        y = y0 + 40 + row * 26
        start = ev["start"]
        day = _day_label(start, now)
        if ev.get("all_day"):
            when = day
        elif ev.get("end") and start <= now < ev["end"]:
            when = "Agora"
        else:
            when = f"{day} {start:%H:%M}"
        color = ACCENT if day == "Hoje" or when == "Agora" else MUTED
        draw.text((x, y + 1), when, font=font(16, "condbold"), fill=color)
        sx = x + when_w
        draw.text((sx, y), fit(draw, ev["summary"], font(17, "cond"), col_w - when_w - 6),
                  font=font(17, "cond"), fill=TEXT)


def draw_todos(draw, box, items, now):
    x0, y0, x1, y1 = box
    card(draw, *box)
    header(draw, x0 + 16, y0 + 12, ICON_TODO, f"TAREFAS ({len(items)})" if items else "TAREFAS")
    if not items:
        draw.text((x0 + 18, y0 + 50), "Nenhuma tarefa pendente", font=font(19), fill=DIM)
        return
    cols = 2 if x1 - x0 > 600 else 1
    rows = max(1, (y1 - y0 - 36) // 26)
    col_w = (x1 - x0 - 32 - 8 * (cols - 1)) // cols
    f_txt, f_due = font(17, "cond"), font(15, "condbold")
    for i, it in enumerate(items[:cols * rows]):
        col, row = divmod(i, rows)
        x = x0 + 16 + col * (col_w + 8)
        y = y0 + 40 + row * 26
        due_txt, due_color = "", MUTED
        if it.get("due"):
            d = it["due"]
            overdue = d < now if it.get("has_time") else d.date() < now.date()
            due_txt = _day_label(d, now)
            if it.get("has_time"):
                due_txt += f" {d:%H:%M}"
            if overdue:
                due_txt, due_color = "atrasada", RED
            elif d.date() == now.date():
                due_color = ACCENT
        draw.text((x, y - 1), chr(ICON_BOX), font=font(18, "icon"), fill=due_color if due_txt else DIM)
        dw = draw.textlength(due_txt, font=f_due) if due_txt else 0
        if due_txt:
            draw.text((x + col_w - dw, y + 1), due_txt, font=f_due, fill=due_color)
        tw = col_w - 26 - (dw + 10 if due_txt else 0)
        draw.text((x + 26, y), fit(draw, it["summary"], f_txt, tw), font=f_txt, fill=TEXT)


STATE_PT = {
    "on": "ligado", "off": "desligado", "home": "em casa", "not_home": "fora",
    "open": "aberto", "closed": "fechado", "opening": "abrindo", "closing": "fechando",
    "locked": "trancado", "unlocked": "destrancado", "unavailable": "–", "unknown": "–",
    "cool": "frio", "heat": "calor", "dry": "seco", "fan_only": "ventilar", "auto": "auto",
    "heat_cool": "auto", "playing": "tocando", "paused": "pausado", "idle": "parado",
    "standby": "em espera", "above_horizon": "dia", "below_horizon": "noite",
}
BINARY_PT = {   # binary_sensor: device_class → (ligado, desligado)
    "door": ("aberta", "fechada"), "window": ("aberta", "fechada"),
    "opening": ("aberto", "fechado"), "garage_door": ("aberto", "fechado"),
    "motion": ("movimento", "parado"), "occupancy": ("ocupado", "livre"),
    "presence": ("presente", "ausente"), "moisture": ("molhado", "seco"),
    "connectivity": ("conectado", "desconectado"), "plug": ("ligado", "desligado"),
    "power": ("ligado", "desligado"), "battery": ("fraca", "ok"),
}


PRESSURE_CLASSES = ("pressure", "atmospheric_pressure")


def sensor_text(it):
    """(valor, unidade) para mostrar um estado qualquer do HA."""
    st = it.get("state")
    if st is None:
        return "–", ""
    if it.get("domain") == "binary_sensor" and st in ("on", "off"):
        pair = BINARY_PT.get(it.get("device_class"), ("ligado", "desligado"))
        return pair[0] if st == "on" else pair[1], ""
    if it.get("device_class") == "timestamp":
        try:
            t = datetime.fromisoformat(st).astimezone().replace(tzinfo=None)
            dt = (t - datetime.now()).total_seconds()          # ex.: próximo pôr do sol (amanhã)
            near = t.date() == datetime.now().date() or 0 <= dt < 24 * 3600
            return (f"{t:%H:%M}" if near else f"{t:%d/%m %H:%M}"), ""
        except ValueError:
            pass
    try:
        v = float(st)
    except (TypeError, ValueError):
        return STATE_PT.get(st, st), ""
    if it.get("device_class") in PRESSURE_CLASSES and abs(v) >= 100:
        return f"{v:.0f}", it.get("unit") or ""         # 1007 hPa (sem o ponto de milhar)
    if v.is_integer() or abs(v) >= 100:
        dec = 0
    else:
        dec = 1 if abs(v) >= 1 else 2
    return num(v, dec), it.get("unit") or ""


def _sensor_base_cols(w, n):
    """Colunas "naturais": 2 quando o cartão é largo e há 4+ itens."""
    max_cols = max(1, min(4, w // 185))
    return min(max_cols, 2) if n >= 4 else 1


def _sensor_grid(w, h, n):
    """(colunas, linhas, fina?) do bloco Sensores para um cartão w x h com n itens."""
    max_cols = max(1, min(4, w // 185))
    thin = h < 76 or (n <= max_cols and h < 90)       # uma linha só, sem cabeçalho
    if thin:
        cols = max(1, min(max_cols, n))
        return cols, max(1, min(-(-n // cols), (h - 8) // 26)), True
    rows_fit = max(1, (h - 52) // 26)
    cols = min(max_cols, max(-(-n // rows_fit), _sensor_base_cols(w, n)))
    return cols, -(-n // cols), False


def draw_sensors(draw, box, items):
    x0, y0, x1, y1 = box
    card(draw, *box)
    w, h = x1 - x0, y1 - y0
    n = len(items)
    cols, rows, thin = _sensor_grid(w, h, max(1, n))
    if not thin:
        header(draw, x0 + 16, y0 + 14, ICON_GAUGE, "SENSORES")
    if not items:
        draw.text((x0 + 18, y0 + (h // 2 - 11 if thin else 48)), "nenhum sensor escolhido",
                  font=font(18), fill=DIM)
        return
    row_h = 26
    top = y0 + (h - rows * row_h) // 2 + 2 if thin else y0 + 44
    col_w = (w - 32 - 20 * (cols - 1)) // cols
    f_name, f_val, f_unit = font(17, "cond"), font(18, "bold"), font(15, "cond")
    for i, it in enumerate(items[:cols * rows]):
        col, row = divmod(i, rows)
        x = x0 + 16 + col * (col_w + 20)
        y = top + row * row_h
        val, unit = sensor_text(it)
        uw = draw.textlength(unit, font=f_unit) if unit else 0
        val = fit(draw, val, f_val, max(30, col_w * 0.6 - uw))
        vw = draw.textlength(val, font=f_val)
        right = x + col_w
        if unit:
            draw.text((right - uw, y + 3), unit, font=f_unit, fill=MUTED)
            right -= uw + 4
        draw.text((right - vw, y), val, font=f_val, fill=TEXT)
        draw.text((x, y + 2), fit(draw, it.get("name") or "", f_name, right - vw - 8 - x),
                  font=f_name, fill=MUTED)


# ------------------------------------------------------------- internet
ICON_WEB = 0xF059F          # web
ICON_WEB_OFF = 0xF0A8E      # web-off
# ping (ms) → (nota, cor); acima do último limite = Ruim
PING_GRADES = ((30, "Ótima", GREEN), (70, "Boa", GREEN), (150, "Regular", AMBER))


def ping_grade(ms):
    """(nota, cor) do ping; None = sem leitura."""
    if ms is None:
        return "sem ping", DIM
    for lim, txt, col in PING_GRADES:
        if ms <= lim:
            return txt, col
    return "Ruim", RED


def _ago(since, now):
    """"3 d", "5 h", "12 min" desde `since`; "" se não souber."""
    if not since:
        return ""
    s = max(0, int((now - since).total_seconds()))
    if s >= 2 * 86400:
        return f"{s // 86400} d"
    if s >= 3600:
        return f"{s // 3600} h"
    return f"{max(1, s // 60)} min"


def internet_view(net, now):
    """O que o bloco Internet mostra: status, cor, detalhe, ping (= tempo total) e nota."""
    net = net or {}
    online, ping = net.get("online"), net.get("ping")
    ago = _ago(net.get("since"), now)
    hops = net.get("hops") or []
    if online is False:
        down = [hp["name"] for hp in hops if not hp.get("ok")]
        if down:                                       # o primeiro trecho que não responde
            why = f"falha em casa: {down[0]}"
        elif hops:
            why = "casa ok, problema na operadora"
        else:
            why = f"fora há {ago}" if ago else ""
        return {"status": "Sem internet", "color": RED, "icon": ICON_WEB_OFF,
                "detail": why, "ping": None, "grade": ("", DIM)}
    grade = ping_grade(ping)
    if online is None and ping is None:
        return {"status": "Sem leitura", "color": DIM, "icon": ICON_WEB,
                "detail": "" if net.get("configured") else "escolha a entidade no editor",
                "ping": None, "grade": ("", DIM)}
    color = grade[1] if ping is not None else GREEN
    return {"status": "Online", "color": color, "icon": ICON_WEB,
            "detail": "", "ping": ping, "grade": grade}   # "estável há" saiu: era só o uptime do HA


def _ping_txt(ms):
    return "–" if ms is None else num(ms, 0 if ms >= 10 else 1)


# trecho de casa (Deco, switch...): vermelho só se não responde; ms alto num aparelho de rede
# costuma ser a CPU de gerenciamento dele respondendo devagar, não atraso no tráfego
HOP_SLOW_MS = 150


def _hop_color(hp):
    if not hp.get("ok"):
        return RED
    return AMBER if (hp.get("ms") or 0) > HOP_SLOW_MS else GREEN


SPEED_INLINE_W = 9999    # >= isso a velocidade vai na linha do status (desligado: preferido em 3 linhas)
NET_TOP, NET_LINE = 36, 24   # faixa Internet: altura da linha do status e de cada linha extra


def _internet_line(draw, x0, x1, cy, v, speed=None):
    """Linha principal: ícone, status, detalhe ... tempo total (ping) e nota à direita.
    Com `speed`, a velocidade (↓ ↑) entra no lugar do detalhe e da palavra "ping"."""
    f_st, f_det = font(18, "bold"), font(15, "cond")
    f_ping, f_ms, f_gr = font(20, "bold"), font(15, "cond"), font(16, "bold")
    draw.text((x0 + 14, cy - 11), chr(v["icon"]), font=font(22, "icon"), fill=v["color"])
    x = x0 + 44
    right = x1 - 14
    if v["ping"] is not None:                          # direita: "ping 14 ms  Ótima"
        gt, gc = v["grade"]
        gw = draw.textlength(gt, font=f_gr)
        draw.text((right - gw, cy - 10), gt, font=f_gr, fill=gc)
        right -= gw + 12
        mw = draw.textlength("ms", font=f_ms)
        draw.text((right - mw, cy - 8), "ms", font=f_ms, fill=MUTED)
        right -= mw + 4
        pt = _ping_txt(v["ping"])
        pw = draw.textlength(pt, font=f_ping)
        draw.text((right - pw, cy - 12), pt, font=f_ping, fill=TEXT)
        right -= pw + 8
        lw = draw.textlength("ping", font=f_ms)
        if not speed and right - lw - 16 > x + 120:
            draw.text((right - lw, cy - 8), "ping", font=f_ms, fill=MUTED)
            right -= lw + 16
    st = fit(draw, v["status"], f_st, right - x)
    draw.text((x, cy - 11), st, font=f_st, fill=RED if v["color"] == RED else TEXT)
    x += draw.textlength(st, font=f_st) + 10
    if speed:
        _speed_inline(draw, x + 6, right - 10, cy, speed)
    elif v["detail"] and right - x > 60:
        draw.text((x, cy - 8), fit(draw, v["detail"], f_det, right - x), font=f_det, fill=MUTED)


def _hops_line(draw, x0, x1, y, hops, v):
    """Caminho da conexão: ● Deco 1,4 ms ── ● Switch 25 ms ── ● Internet."""
    segs = [(hp["name"], "fora" if not hp.get("ok") else f"{_ping_txt(hp.get('ms'))} ms",
             _hop_color(hp)) for hp in hops]
    segs.append(("Internet", "", v["color"]))
    avail = x1 - x0 - 28
    for size, short in ((15, False), (14, False), (14, True), (13, True)):
        f = font(size, "cond")
        texts = [(n if not short else n[:8]) + (f" {t}" if t else "") for n, t, _ in segs]
        tw = sum(16 + draw.textlength(t, font=f) for t in texts)
        gap = (avail - tw) / max(1, len(segs) - 1)
        if gap >= 18:
            break
    x = x0 + 14
    for i, ((_, _, col), t) in enumerate(zip(segs, texts)):
        draw.ellipse([x, y + 3, x + 10, y + 13], fill=col)
        draw.text((x + 16, y), t, font=f, fill=TEXT)
        x += 16 + draw.textlength(t, font=f)
        if i < len(segs) - 1:
            if gap >= 18:
                draw.line([x + 6, y + 8, x + gap - 6, y + 8], fill=DIM, width=2)
            x += max(gap, 8)


def _speed_txt(v):
    if v is None:
        return "–"
    return num(v, 0 if v >= 10 else 1)


def _speed_inline(draw, x, right, cy, sp):
    """↓ 432 ↑ 31 Mbit/s compacto, no meio da linha do status."""
    f_v, f_u, f_a = font(18, "bold"), font(13, "cond"), font(17, "bold")
    unit = sp.get("unit") or "Mbit/s"
    parts = [(a, _speed_txt(val)) for a, val in (("↓", sp.get("down")), ("↑", sp.get("up")))
             if not (val is None and a == "↑" and sp.get("up_missing"))]
    need = sum(draw.textlength(a, font=f_a) + 3 + draw.textlength(t, font=f_v) + 12 for a, t in parts)
    show_unit = need + draw.textlength(unit, font=f_u) <= right - x
    if need > right - x:
        return
    for a, t in parts:
        draw.text((x, cy - 11), a, font=f_a, fill=ACCENT)
        x += draw.textlength(a, font=f_a) + 3
        draw.text((x, cy - 12), t, font=f_v, fill=TEXT)
        x += draw.textlength(t, font=f_v) + 12
    if show_unit:
        draw.text((x - 8, cy - 6), unit, font=f_u, fill=MUTED)


def _speed_line(draw, x0, x1, y, sp, now):
    """Último teste de velocidade: ↓ 312 Mbit/s   ↑ 98 Mbit/s ... há 2 h."""
    f_v, f_u, f_a = font(18, "bold"), font(14, "cond"), font(18, "bold")
    unit = sp.get("unit") or "Mbit/s"
    x = x0 + 16
    for arrow, val in (("↓", sp.get("down")), ("↑", sp.get("up"))):
        if val is None and arrow == "↑" and sp.get("up_missing"):
            continue
        draw.text((x, y - 1), arrow, font=f_a, fill=ACCENT)
        x += draw.textlength(arrow, font=f_a) + 4
        t = _speed_txt(val)
        draw.text((x, y - 1), t, font=f_v, fill=TEXT)
        x += draw.textlength(t, font=f_v) + 4
        draw.text((x, y + 3), unit, font=f_u, fill=MUTED)
        x += draw.textlength(unit, font=f_u) + 18
    ago = _ago(sp.get("at"), now)
    if ago:
        t = f"teste há {ago}"
        tw = draw.textlength(t, font=f_u)
        if x1 - 14 - tw > x:
            draw.text((x1 - 14 - tw, y + 3), t, font=f_u, fill=DIM)


def draw_internet(draw, box, net, now):
    x0, y0, x1, y1 = box
    card(draw, *box)
    w, h = x1 - x0, y1 - y0
    v = internet_view(net, now)
    hops = (net or {}).get("hops") or []
    speed = (net or {}).get("speed")
    if speed and v["status"] == "Sem internet":
        speed = None                                   # velocidade antiga confunde na queda
    f_det, f_ms, f_gr = font(15, "cond"), font(15, "cond"), font(16, "bold")
    inline = speed if w >= SPEED_INLINE_W else None   # faixa larga: velocidade na linha do status
    extra = [k for k, on in (("speed", speed and not inline), ("hops", hops)) if on]
    if h < 100 + 30 * len(extra) or w >= 300:         # faixa: status + linhas extras que couberem
        extra = extra[:max(0, (h - NET_TOP - 6) // NET_LINE)]
        step = (h - NET_TOP - 6) / len(extra) if extra else 0
        _internet_line(draw, x0, x1, y0 + NET_TOP // 2 + 3 if extra else y0 + h // 2, v, inline)
        for i, k in enumerate(extra):
            y = int(y0 + NET_TOP + step * i + (step - 18) / 2)
            if k == "speed":
                _speed_line(draw, x0, x1, y, speed, now)
            else:
                _hops_line(draw, x0, x1, y, hops, v)
        return
    # cartão: cabeçalho, status grande, ping com nota, caminho embaixo
    header(draw, x0 + 16, y0 + 14, ICON_WEB, "INTERNET")
    top = y0 + 46
    r = 7
    draw.ellipse([x0 + 18, top + 8, x0 + 18 + 2 * r, top + 8 + 2 * r], fill=v["color"])
    sz = _fit_size(draw, v["status"], "bold", 24, w - 60, 16)
    draw.text((x0 + 42, top), v["status"], font=font(sz, "bold"),
              fill=RED if v["color"] == RED else TEXT)
    y = top + 34
    if v["detail"]:
        draw.text((x0 + 18, y), fit(draw, v["detail"], f_det, w - 34), font=f_det, fill=MUTED)
        y += 24
    if v["ping"] is not None and y + 30 <= y1 - 6:
        pt = _ping_txt(v["ping"])
        fp = font(26, "bold")
        draw.text((x0 + 18, y + 2), "ping", font=f_ms, fill=MUTED)
        px = x0 + 18 + draw.textlength("ping", font=f_ms) + 8
        draw.text((px, y - 4), pt, font=fp, fill=TEXT)
        px += draw.textlength(pt, font=fp) + 4
        draw.text((px, y + 4), "ms", font=f_ms, fill=MUTED)
        gt, gc = v["grade"]
        gw = draw.textlength(gt, font=f_gr)
        if px + 30 + gw <= x1 - 16:
            draw.text((x1 - 16 - gw, y + 2), gt, font=f_gr, fill=gc)
        y += 34
    if hops and y + 22 <= y1 - 6:
        _hops_line(draw, x0, x1, y1 - 30, hops, v)

RAIN_BAR = (34, 78, 128)


def _day_short(d, today):
    k = (d - today).days
    if k == 0:
        return "Hoje"
    if k == 1:
        return "Amanhã"
    return DIAS_CURTOS[d.weekday()]


def _rooms_footer(draw, x, right, y, rooms):
    """Uma linha: "quarto 30,6° 70%   externa 23,5°" (nomes encurtam se não couber)."""
    f_n, f_t, f_h = font(15, "cond"), font(15, "bold"), font(14, "cond")
    for short in (False, True):
        segs = []
        for r in rooms[:3]:
            nm = r["name"].split()[-1].lower() if short else r["name"]
            t = "–" if r.get("temperature") is None else f"{num(r['temperature'], 1)}°"
            hu = "" if r.get("humidity") is None else f"{num(r['humidity'])}%"
            segs.append((nm, t, hu))
        width = sum(draw.textlength(nm, font=f_n) + 5 + draw.textlength(t, font=f_t)
                    + (5 + draw.textlength(hu, font=f_h) if hu else 0) for nm, t, hu in segs)
        width += 14 * (len(segs) - 1)
        if width <= right - x or short:
            break
    for nm, t, hu in segs:
        if x >= right - 20:
            break
        draw.text((x, y + 1), nm, font=f_n, fill=MUTED)
        x += draw.textlength(nm, font=f_n) + 5
        draw.text((x, y), t, font=f_t, fill=TEXT)
        x += draw.textlength(t, font=f_t)
        if hu:
            draw.text((x + 5, y + 1), hu, font=f_h, fill=ACCENT)
            x += 5 + draw.textlength(hu, font=f_h)
        x += 14


FC_LINE = (44, 50, 62)
FC_LINE_DAY = (70, 78, 94)   # virada do dia no gráfico de 24 h
FC_DOT = (46, 52, 65)        # pontilhado de cada hora
FC_DOT_MARK = (66, 74, 90)   # pontilhado das horas com rótulo
ICON_BED = 0xF02E3            # bed (cômodo)
ICON_HOME_T_OUT = 0xF0F55     # home-thermometer-outline (externa/fora)
ICON_DROP = 0xF058C           # water
OUT_WORDS = ("extern", "fora", "quintal", "varanda", "rua", "jardim", "out")


def forecast_alts(fc):
    """Ritmos (s) das trocas do bloco Previsão, para o redesenho acontecer na hora certa."""
    fc = fc or {}
    out = []
    if fc.get("alt") and len(fc.get("hours") or []) >= 6 and fc.get("days"):
        out.append(max(2, int(fc["alt"])))
    hums = [fc.get("current") or {}] + list(fc.get("rooms") or [])
    if fc.get("hum_alt") and any(r.get("humidity") is not None for r in hums):
        out.append(max(1, int(fc["hum_alt"])))
    return out


def _fc_phase(alt, t=None):
    """0/1 alternando a cada `alt` s, alinhado ao relógio."""
    if not alt:
        return 0
    return int((time.time() if t is None else t) // max(1, int(alt))) % 2


def _room_icon(name):
    n = (name or "").lower()
    return (ICON_HOME_T_OUT, GREEN) if any(w in n for w in OUT_WORDS) else (ICON_BED, ACCENT)


def _short_room(name):
    """"Meu quarto" → "Quarto" (a coluna é estreita)."""
    words = (name or "").split()
    return words[-1][:1].upper() + words[-1][1:] if words else ""


def _fc_days(draw, box, days, now):
    """Vista "próximos dias": dia, ícone, máx/mín (gráfico se houver altura) e chuva."""
    x0, y0, x1, y1 = box
    n = max(1, min(len(days), 7, int(x1 - x0) // 56))
    days = days[:n]
    col = (x1 - x0) / n
    xs = [x0 + col * (k + .5) for k in range(n)]
    today = now.date()
    f_day, f_t = font(15, "condbold"), font(15, "bold")
    for k, d in enumerate(days):
        lab = _day_short(d["date"], today)
        draw.text((xs[k], y0), lab, font=f_day, fill=ACCENT if lab == "Hoje" else MUTED, anchor="mt")
        ic = CONDICOES.get(d.get("condition"), ("", 0xF05D6))[1]
        draw.text((xs[k], y0 + 17), chr(ic), font=font(24, "icon"), fill=AMBER, anchor="mt")
    rain_h = 30
    c_top, c_bot = y0 + 46, y1 - rain_h
    his = [d.get("high") for d in days]
    los = [d.get("low") for d in days]
    vals = [v for v in his + los if v is not None]
    if c_bot - c_top >= 58 and vals:              # gráfico: máx (âmbar) e mín (azul)
        lo_v, hi_v = min(vals), max(vals)
        if hi_v - lo_v < 4:
            lo_v, hi_v = lo_v - 2, hi_v + 2
        span = c_bot - c_top - 45
        y_of = lambda v: c_bot - 27 - (v - lo_v) / (hi_v - lo_v) * span  # noqa: E731
        for series, color, above in ((his, AMBER, True), (los, ACCENT, False)):
            pts = [(xs[k], y_of(v), v) for k, v in enumerate(series) if v is not None]
            if len(pts) > 1:
                draw.line([(x, y) for x, y, _ in pts], fill=color, width=3, joint="curve")
            for x, y, v in pts:
                draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill=color)
                draw.text((x, y - 6 if above else y + 6), f"{num(v)}°", font=f_t,
                          fill=TEXT if above else MUTED, anchor="mb" if above else "mt")
    else:                                          # pouca altura: máx/mín em texto
        for k, d in enumerate(days):
            draw.text((xs[k], y0 + 46), f"{num(d.get('high'))}°", font=font(16, "bold"),
                      fill=TEXT, anchor="rt")
            draw.text((xs[k] + 1, y0 + 48), f"/{num(d.get('low'))}°", font=font(14, "cond"),
                      fill=MUTED, anchor="lt")
    for k, d in enumerate(days):
        mm, pr = d.get("mm"), d.get("prob")
        if mm is not None:
            draw.text((xs[k], y1 - rain_h + 2), (num(mm, 1) if mm < 10 else num(mm)) + " mm",
                      font=font(13, "condbold"), fill=ACCENT if mm >= 1 else DIM, anchor="mt")
        if pr is not None:
            draw.text((xs[k], y1 - rain_h + 17), f"{num(pr)}%", font=font(12, "cond"),
                      fill=MUTED if pr >= 30 else DIM, anchor="mt")


def _fc_hours(draw, box, hours, now):
    """Vista "próximas 24 h": curva da temperatura (todas as horas), hora/ícone/temperatura a
    cada 2–6 h (horas redondas) e barrinhas da chance de chuva embaixo."""
    x0, y0, x1, y1 = box
    hrs = [h for h in hours if h["dt"] >= now - timedelta(minutes=30)][:24]
    if len(hrs) < 2:
        draw.text((x0 + 8, y0 + 20), "sem previsão por hora", font=font(16), fill=DIM)
        return
    w, n = x1 - x0, len(hrs)
    for step in (2, 3, 4, 6, 8):
        if w / -(-n // step) >= 38:
            break
    labeled = [i for i in range(n) if hrs[i]["dt"].hour % step == 0]
    if not labeled or labeled[0] >= step * 0.6:
        labeled.insert(0, 0)
    px = lambda i: x0 + 14 + (w - 28) * i / (n - 1)  # noqa: E731
    temps = [h["temp"] for h in hrs]
    lo_v, hi_v = min(temps), max(temps)
    if hi_v - lo_v < 4:
        lo_v, hi_v = lo_v - 2, hi_v + 2
    tall = (y1 - 30) - (y0 + 56) >= 34
    if tall:                      # temperatura escrita em cima de cada ponto marcado
        c_top, c_bot = y0 + 56, y1 - 30
    else:                         # baixo: temperatura numa linha e só a curva embaixo
        c_top, c_bot = y0 + 62, y1 - 31
        for i in labeled:
            draw.text((px(i), y0 + 40), f"{num(temps[i])}°", font=font(15, "bold"), fill=TEXT,
                      anchor="mt")
    y_of = lambda v: c_bot - (v - lo_v) / (hi_v - lo_v) * max(1, c_bot - c_top)  # noqa: E731
    bar_bot = y1 - 16
    # divisões: linha cheia na virada do dia (0h) e pontilhada em cada hora, um pouco mais
    # clara nas horas com rótulo; por baixo da curva, das barrinhas e das temperaturas
    g_top, marked = y0 + (38 if tall else 58), set(labeled)
    for i in range(n):
        x = round(px(i))
        if hrs[i]["dt"].hour == 0 and i > 0:
            draw.rectangle([x - 1, g_top, x, bar_bot], fill=FC_LINE_DAY)
        else:                                      # pontos de 2x2 px a cada 4 px
            for yy in range(g_top, bar_bot - 1, 4):
                draw.rectangle([x - 1, yy, x, yy + 1],
                               fill=FC_DOT_MARK if i in marked else FC_DOT)
    for i, h in enumerate(hrs):                    # chance de chuva
        if h.get("prob"):
            bh = 12 * min(100, h["prob"]) / 100
            draw.rectangle([px(i) - 3, bar_bot - bh, px(i) + 3, bar_bot],
                           fill=RAIN_BAR if h["prob"] < 50 else (50, 110, 190))
    pts = [(px(i), y_of(t)) for i, t in enumerate(temps)]
    draw.line(pts, fill=AMBER, width=3 if tall else 2, joint="curve")
    r = 3 if tall else 2
    for i in labeled:
        h, x = hrs[i], px(i)
        draw.text((x, y0), f"{h['dt'].hour}h", font=font(13, "condbold"), fill=MUTED, anchor="mt")
        ic = CONDICOES.get(h.get("condition"), (None, None))[1]
        if ic:
            draw.text((x, y0 + 16), chr(ic), font=font(20, "icon"), fill=AMBER, anchor="mt")
        draw.ellipse([x - r, pts[i][1] - r, x + r, pts[i][1] + r], fill=AMBER)
        if tall:
            draw.text((x, pts[i][1] - 6), f"{num(h['temp'])}°", font=font(14, "bold"), fill=TEXT,
                      anchor="mb")
        if h.get("prob") is not None:
            draw.text((x, y1), f"{num(h['prob'])}%", font=font(12, "cond"),
                      fill=MUTED if h["prob"] >= 30 else DIM, anchor="mb")


def draw_forecast(draw, box, fc, now):
    """Previsão: coluna estreita à esquerda com Agora + cômodos (temperatura e umidade se
    revezam a cada `hum_alt` s) e, à direita, "próximos dias" ↔ "próximas 24 h" a cada `alt` s."""
    x0, y0, x1, y1 = box
    card(draw, *box)
    fc = fc or {}
    w, h = x1 - x0, y1 - y0
    cur = fc.get("current") or {}
    days, hours = fc.get("days") or [], fc.get("hours") or []
    label, icon = CONDICOES.get(cur.get("condition"), (cur.get("condition") or "–", 0xF05D6))
    rows = [("Agora", icon, AMBER, cur.get("temperature"), cur.get("humidity"), 0)]
    for r in fc.get("rooms") or []:
        ic, icc = _room_icon(r.get("name"))
        nm = "Fora" if ic == ICON_HOME_T_OUT else _short_room(r.get("name"))
        rows.append((nm, ic, icc, r.get("temperature"), r.get("humidity"), 1))
    rows = rows[:max(1, (h - 12) // 52)]
    hum = _fc_phase(fc.get("hum_alt")) == 1
    # coluna da esquerda
    lw = 100 if w >= 400 else 86
    big = font(24 if w >= 400 else 22, "bold")
    rh = (h - 12) / len(rows)
    oy = (rh - 58) / 2 if rh > 64 else 0          # poucas linhas num cartão alto: centraliza
    for k, (nm, ic, icc, t, hu, dec) in enumerate(rows):
        ry = y0 + 6 + k * rh
        if k:
            draw.line([x0 + 10, ry, x0 + lw - 8, ry], fill=FC_LINE, width=1)
        ry += oy
        draw.text((x0 + 10, ry + 7), chr(ic), font=font(18, "icon"), fill=icc)
        draw.text((x0 + 32, ry + 9), fit(draw, nm, font(14, "cond"), lw - 38), font=font(14, "cond"),
                  fill=MUTED)
        if hum and hu is not None:
            draw.text((x0 + 10, ry + 34), chr(ICON_DROP), font=font(17, "icon"), fill=ACCENT)
            draw.text((x0 + 28, ry + 28), f"{num(hu)}%", font=big, fill=ACCENT)
        else:
            tt = "–" if t is None else f"{num(t, dec)}°"
            draw.text((x0 + 10, ry + 28), fit(draw, tt, big, lw - 16), font=big, fill=TEXT)
    draw.line([x0 + lw, y0 + 12, x0 + lw, y1 - 12], fill=FC_LINE, width=1)
    # direita: dias ↔ 24 h
    rx0 = x0 + lw + 6
    can_cycle = bool(fc.get("alt")) and len(hours) >= 6 and bool(days)
    view = ("days", "hours")[_fc_phase(fc.get("alt"))] if can_cycle else (
        "days" if days or not hours else "hours")
    title = "PRÓXIMOS DIAS" if view == "days" else "PRÓXIMAS 24 H"
    draw.text((rx0 + 6, y0 + 9), title, font=font(13, "condbold"), fill=MUTED)
    if can_cycle:
        _dots(draw, (0 if view == "days" else 1, 2), x1 - 14, y0 + 17)
    top, bot = y0 + 32, y1 - 8
    if bot - top > 200:                            # cartão muito alto: bloco centralizado
        top += (bot - top - 200) // 2
        bot = top + 200
    content = (rx0, top, x1 - 6, bot)
    if view == "days":
        if days:
            _fc_days(draw, content, days, now)
        else:
            draw.text((rx0 + 8, top + 14), "sem previsão por dia", font=font(16), fill=DIM)
    else:
        _fc_hours(draw, content, hours, now)


ICON_RAIN = 0xF0596       # weather-pouring


def _pill(draw, x, y, text, fnt, color=TEXT, icon=None):
    """Etiqueta escura sobre o mapa. Devolve a largura."""
    tw = draw.textlength(text, font=fnt)
    iw = 24 if icon else 0
    draw.rounded_rectangle([x, y, x + tw + iw + 16, y + 26], radius=9, fill=BG)
    if icon:
        draw.text((x + 7, y + 3), chr(icon), font=font(18, "icon"), fill=ACCENT)
    draw.text((x + 8 + iw, y + 4), text, font=fnt, fill=color)
    return tw + iw + 16


def draw_radar(draw, img, box, radar, now, idx=None):
    """Mapa de chuva. radar = {"get": f(w, h) -> [(epoch, RGB)], "idx": quadro, "error": txt}."""
    x0, y0, x1, y1 = box
    card(draw, *box)
    w, h = x1 - x0 + 1, y1 - y0 + 1
    frames = []
    if radar and radar.get("get"):
        try:
            frames = radar["get"](w, h) or []
        except Exception as e:  # noqa: BLE001
            print(f"render: radar: {e!r}", file=sys.stderr, flush=True)
    if not frames:
        header(draw, x0 + 16, y0 + 14, ICON_RAIN, "CHUVA")
        msg = (radar or {}).get("error") or ("carregando…" if radar is None else "radar indisponível")
        draw.text((x0 + 18, y0 + 48), msg,
                  font=font(18), fill=DIM)
        return
    i = radar.get("idx") if idx is None else idx
    i = len(frames) - 1 if i is None else max(0, min(len(frames) - 1, i))
    t, frame = frames[i]
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=R, fill=255)
    img.paste(frame, (x0, y0), mask)
    if w < 340:                                # cartão pequeno (ex.: ao lado do clima)
        _draw_radar_small(draw, box, frames, i)
        return
    _pill(draw, x0 + 10, y0 + 10, "CHUVA", font(14, "bold"), MUTED, ICON_RAIN)
    if t is not None:
        ago = max(0, int((time.time() - t) // 60))
        when = datetime.fromtimestamp(t).strftime("%H:%M")
        rel = "agora" if ago < 10 else f"há {ago} min"
        _pill(draw, x0 + 10, y1 - 36, f"{when} · {rel}", font(15, "condbold"),
              ACCENT if i == len(frames) - 1 else TEXT)
    if len(frames) > 1:                        # linha do tempo: um tracinho por quadro
        n = len(frames)
        seg = min(14, max(4, (w - 60) // n - 3))
        bx = x1 - 12 - n * (seg + 3)
        draw.rounded_rectangle([bx - 6, y1 - 22, x1 - 8, y1 - 10], radius=6, fill=BG)
        for k in range(n):
            sx = bx + k * (seg + 3)
            draw.rectangle([sx, y1 - 18, sx + seg, y1 - 14],
                           fill=ACCENT if k == i else (DIM if k < i else (60, 66, 78)))


def _draw_radar_small(draw, box, frames, i):
    """Rótulos enxutos: ícone no canto, hora do quadro no outro, linha do tempo fina embaixo."""
    x0, y0, x1, y1 = box
    t = frames[i][0]
    draw.rounded_rectangle([x0 + 8, y0 + 8, x0 + 36, y0 + 34], radius=9, fill=BG)
    draw.text((x0 + 12, y0 + 11), chr(ICON_RAIN), font=font(20, "icon"), fill=ACCENT)
    if t is not None:
        ago = max(0, int((time.time() - t) // 60))
        txt = datetime.fromtimestamp(t).strftime("%H:%M") + ("" if ago < 10 else f" · -{ago}'")
        f = font(14, "condbold")
        tw = draw.textlength(txt, font=f)
        draw.rounded_rectangle([x1 - tw - 24, y0 + 8, x1 - 8, y0 + 32], radius=9, fill=BG)
        draw.text((x1 - 16 - tw, y0 + 11), txt, font=f,
                  fill=ACCENT if i == len(frames) - 1 else TEXT)
    n = len(frames)
    if n > 1:
        left, right = x0 + 12, x1 - 12
        draw.rounded_rectangle([left - 4, y1 - 16, right + 4, y1 - 6], radius=5, fill=BG)
        seg = (right - left - 2 * (n - 1)) / n
        for k in range(n):
            sx = left + k * (seg + 2)
            draw.rectangle([int(sx), y1 - 13, int(sx + seg), y1 - 10],
                           fill=ACCENT if k == i else (DIM if k < i else (60, 66, 78)))


def without_block(layout, portrait, block):
    """Linhas sem `block` (linha que ficar vazia some). Se nada sobrar, devolve as linhas como
    estão — nunca uma tela vazia."""
    rows = effective_rows(layout, portrait)
    out = [[b for b in r if b != block] for r in rows]
    return [r for r in out if r] or rows


ICON_WIFI_OFF = 0xF05AA      # wifi-off
ICON_BELL_RING = 0xF009E     # bell-ring (aviso sem ícone)
ICON_CHECK_CIRCLE = 0xF05E0  # check-circle ("sem avisos")
ICON_INFO = 0xF02FC          # information
NET_YELLOW = (255, 196, 0)
ICON_CITY = 0xF0146          # city (COR.Rio)
# cor de cada nível do COR.Rio, de 1 (normal) a 5
LEVEL_COLORS = [GREEN, (242, 201, 76), (255, 140, 40), RED, (180, 110, 240)]
ICON_AIR = 0xF0D43          # air-filter
# qualidade do ar de 1 (ótima) a 5 (péssima): cor da bolinha
AIR_COLORS = [GREEN, (168, 212, 88), (242, 201, 76), (255, 140, 40), RED]
AIR_WORDS = ["ótima", "boa", "regular", "ruim", "péssima"]
NOTICES_H = 40               # altura da faixa Avisos


def _mix(a, b, t):
    """Cor entre a (t=0) e b (t=1)."""
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def banners_of(data):
    """Avisos da faixa, em ordem: queda de rede primeiro, depois os temporários (o mais novo)."""
    out = []
    na = data.get("net_alert")
    if na:
        out.append({"text": na.get("text") or "SEM INTERNET", "icon": ICON_WIFI_OFF,
                    "color": NET_YELLOW, "since": na.get("since"), "blink": True})
    return out + list(data.get("notices") or [])


def with_notices(rows):
    """Sem a faixa Avisos na disposição: ela entra abaixo do relógio só enquanto houver aviso."""
    if any("notices" in r for r in rows):
        return rows
    at = next((i + 1 for i, r in enumerate(rows) if "clock" in r), 0)
    return rows[:at] + [["notices"]] + rows[at:]


def strip_slots(data, info_pages=1):
    """Faixa sem aviso urgente: notificações/atualizações do HA, o COR.Rio e o ar revezando com
    as informações paradas (uma vez por página: `info_pages`), para nenhum item ficar de fora."""
    out = (list(data.get("ha_notices") or []) + (["cor"] if data.get("cor_rio") else [])
           + (["air"] if data.get("air") else []))
    return out + ([("info", i) for i in range(info_pages)] if out and data.get("info") else [])


def draw_notices(draw, box, data, now):
    # notificação do HA na janela dela (ex.: 2x por minuto nos primeiros 5 min) passa na frente
    banners = (data.get("_banners") or []) + list(data.get("ha_timed") or [])
    info = data.get("info") or []
    slots = strip_slots(data, len(_info_layout(draw, box, info)[0]) if info else 0)
    data["_ha_slots"] = 0 if banners else len(slots)
    if banners:
        draw_banner(draw, box, banners[0], now, more=len(banners) - 1)
    elif slots:
        n = len(slots)
        k = int(time.time() // max(3, int(data.get("ha_rotate") or 8))) % n
        if isinstance(slots[k], tuple):               # ("info", página)
            draw_info(draw, box, info, data, slots[k][1])
        elif slots[k] == "cor":
            draw_cor(draw, box, data["cor_rio"], page=(k, n) if n > 1 else None)
        elif slots[k] == "air":
            draw_air(draw, box, data["air"], page=(k, n) if n > 1 else None)
        else:
            draw_banner(draw, box, slots[k], now, page=(k, n) if n > 1 else None)
    else:
        draw_info(draw, box, data.get("info") or [], data)


def draw_cor(draw, box, levels, page=None):
    """COR.Rio: estágio da cidade e nível de calor (1 a 5), cada um com a bolinha na cor do nível."""
    _draw_levels(draw, box, ICON_CITY, "COR.Rio",
                 [(name, str(n), "de 5", LEVEL_COLORS[n - 1]) for name, n in levels], page)


def draw_air(draw, box, air, page=None):
    """Ar: eCO₂ em ppm e índice de qualidade (1 a 5), com a bolinha na cor do nível."""
    items = []
    if air.get("eco2"):
        ppm, lvl = air["eco2"]
        items.append(("eCO₂", num(ppm), "ppm", AIR_COLORS[lvl - 1]))
    if air.get("aqi"):
        lvl = air["aqi"]
        items.append(("Qualidade", str(lvl), AIR_WORDS[lvl - 1], AIR_COLORS[lvl - 1]))
    _draw_levels(draw, box, ICON_AIR, "", items, page)


def _draw_levels(draw, box, icon, title_txt, items, page=None):
    """Faixa com título (opcional) e itens (nome, valor, complemento, cor da bolinha). Apertado, sai
    primeiro o título, depois os complementos ("ppm", "regular"), do último para o primeiro."""
    x0, y0, x1, y1 = box
    card(draw, *box)
    cy = (y0 + y1) // 2
    x, right, gap = x0 + 14, x1 - 14, 22 if title_txt else 16
    if page:
        right -= _dots(draw, page, right, cy) + 10
    fi, fn, fb = font(19, "icon"), font(16, "cond"), font(18, "bold")
    draw.text((x, cy + 1), chr(icon), font=fi, fill=ACCENT, anchor="lm")
    x += draw.textlength(chr(icon), font=fi) + 6

    def width(p):                             # a bolinha ocupa 18 px antes do nome
        return 18 + sum(draw.textlength(t, font=f) + g for t, f, _, g in p)
    # (texto, fonte, cor, espaço depois)
    parts = [[(name, fn, MUTED, 6), (val, fb, color, 5), (extra, fn, MUTED, 0)]
             for name, val, extra, color in items]
    title = draw.textlength(title_txt, font=fn)
    line = bool(title_txt)                    # traço antes do primeiro item
    if title_txt and x + title + sum(width(p) + gap for p in parts) <= right:
        draw.text((x, cy), title_txt, font=fn, fill=TEXT, anchor="lm")
        x += title
    elif not title_txt or x + sum(width(p) + gap for p in parts) > right:
        line = False
        x += 4 - gap
        for k in range(len(parts) - 1, -1, -1):
            if x + sum(width(p) + gap for p in parts) <= right:
                break
            parts[k] = parts[k][:2]
    for i, p in enumerate(parts):
        if i or line:
            sx = x + gap / 2
            draw.line([(sx, cy - 9), (sx, cy + 9)], fill=_mix(CARD, MUTED, 0.35), width=1)
        x += gap
        draw.ellipse([x, cy - 6, x + 12, cy + 6], fill=p[1][2])
        tx = x + 18
        for t, f, c, g in p:
            draw.text((tx, cy), t, font=f, fill=c, anchor="lm")
            tx += draw.textlength(t, font=f) + g
        x += width(p)


def draw_banner(draw, box, b, now, more=0, page=None):
    """Aviso: selo redondo com ícone, título, horário à direita e a barrinha do tempo que
    falta. Pisca a cada segundo: cheio na cor do aviso / escuro com contorno."""
    x0, y0, x1, y1 = box
    h = y1 - y0
    color = tuple(b.get("color") or NET_YELLOW)
    on = int(time.time()) % 2 == 0 if b.get("blink", True) else False
    # cor clara (amarelo, laranja) leva letra escura; escura (azul, roxo) leva letra branca
    ink = BG if 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2] > 150 else (255, 255, 255)
    if on:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=R, fill=color)
        title_c, sub_c, badge, icon_c = ink, _mix(color, ink, 0.72), ink, color
    else:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=R, fill=_mix(CARD, color, 0.16),
                               outline=color, width=2)
        title_c, sub_c, badge, icon_c = TEXT, _mix(MUTED, color, 0.35), color, ink
    cy = (y0 + y1) // 2
    d = min(34, h - 14)
    bx = x0 + 9
    draw.ellipse([bx, cy - d // 2, bx + d, cy - d // 2 + d], fill=badge)
    draw.text((bx + d / 2, cy + 1), chr(b.get("icon") or ICON_BELL_RING),
              font=font(int(d * 0.64), "icon"), fill=icon_c, anchor="mm")
    # direita: "+N" (outros avisos na fila) e o horário/há quanto tempo
    since, sub = b.get("since"), b.get("sub")
    if sub is None:
        sub = ""
        if since:
            mins = max(0, int((now - since).total_seconds() // 60))
            sub = f"desde {since:%H:%M}" + (f" · há {mins} min" if mins >= 1 else "")
    fs = font(16, "cond")
    right = x1 - 14
    two = bool(b.get("msg"))              # 2 linhas: horário e "+N" sobem para a linha do título
    ry = cy - 9 if two else cy
    if page:                              # bolinhas: qual aviso da roda está na tela
        right -= _dots(draw, page, right, ry) + 12
    if sub:
        draw.text((right, ry), sub, font=fs, fill=sub_c, anchor="rm")
        right -= draw.textlength(sub, font=fs) + 12
    if more > 0:
        fp = font(14, "bold")
        lbl = f"+{more}"
        pw = draw.textlength(lbl, font=fp) + 14
        draw.rounded_rectangle([right - pw, ry - 10, right, ry + 10], radius=10,
                               fill=title_c if on else color)
        draw.text((right - pw / 2, ry), lbl, font=fp, fill=color if on else ink, anchor="mm")
        right -= pw + 10
    tx = bx + d + 12
    if b.get("msg"):                      # título + mensagem (ex.: vindo do notify.painel_quarto)
        ft, fm = font(19, "condbold"), font(15, "cond")
        draw.text((tx, cy - 2), fit(draw, b.get("text") or "Aviso", ft, right - tx), font=ft,
                  fill=title_c, anchor="ls")
        # a mensagem pode passar por baixo do horário: usa a largura toda
        draw.text((tx, cy + 1), fit(draw, b["msg"], fm, x1 - 14 - tx), font=fm, fill=sub_c,
                  anchor="lt")
    else:                                 # texto longo: diminui a letra antes de cortar
        text = b.get("text") or "Aviso"
        for sz in (22, 20, 18, 17):
            ft = font(sz, "condbold")
            if draw.textlength(text, font=ft) <= right - tx:
                break
        draw.text((tx, cy), fit(draw, text, ft, right - tx), font=ft, fill=title_c, anchor="lm")
    # tempo que falta (só avisos temporários)
    if b.get("left") is not None:
        bar_x0, bar_x1, by = x0 + R, x1 - R, y1 - 6
        draw.rounded_rectangle([bar_x0, by, bar_x1, by + 2], radius=1,
                               fill=_mix(color, ink, 0.4) if on else _mix(CARD, color, 0.3))
        fill_x = bar_x0 + int((bar_x1 - bar_x0) * b["left"])
        if fill_x > bar_x0 + 2:
            draw.rounded_rectangle([bar_x0, by, fill_x, by + 2], radius=1,
                                   fill=ink if on else color)


# tendência da última hora (ex.: pressão): seta e cor
TREND_ICONS = {"up": (0xF0737, GREEN), "down": (0xF072E, AMBER), "flat": (0xF19B0, DIM)}


def _info_chip(draw, it, compact=False, names=True):
    """(largura, desenhar(x, cy)) de um item parado da faixa: ícone, nome, valor e, se houver,
    a seta de tendência da última hora. names=False: só ícone e valor (para caber tudo)."""
    val, unit = sensor_text(it)
    c = 1 if compact else 0
    fi, fn, fv, fu = font(19 - c, "icon"), font(16 - c, "cond"), font(18 - c, "bold"), font(14, "cond")
    name = (it.get("name") or "") if names else ""
    # (texto, fonte, cor, espaço depois, deslocamento vertical)
    parts = [(chr(it.get("icon_code") or ICON_INFO), fi, ACCENT, 6 - c, 1),
             (name, fn, MUTED, 6 - c, 0), (val, fv, TEXT, 3, 0), (unit, fu, MUTED, 0, 0)]
    parts = [p for p in parts if p[0]]
    tr = TREND_ICONS.get(it.get("trend"))
    if tr and it.get("state") is not None:
        parts.append((chr(tr[0]), font(17 - c, "icon"), tr[1], 0, 1))
        parts[-2] = parts[-2][:3] + (2,) + parts[-2][4:]
    else:
        parts[-1] = parts[-1][:3] + (0,) + parts[-1][4:]
    w = sum(draw.textlength(t, font=f) + gap for t, f, _, gap, _ in parts)

    def paint(x, cy):
        for t, f, c, gap, dy in parts:
            draw.text((x, cy + dy), t, font=f, fill=c, anchor="lm")
            x += draw.textlength(t, font=f) + gap
    return w, paint


def _info_layout(draw, box, items):
    """(páginas de itens parados, espaço entre eles): uma página se couber tudo na largura."""
    left, right = box[0] + 14, box[2] - 14
    # tenta caber tudo numa página: apertando um pouco e, por último, sem os nomes (só ícones)
    for compact, GAP, names in ((False, 22, True), (True, 16, True), (False, 22, False)):
        chips = [_info_chip(draw, it, compact, names) for it in items]
        if sum(c[0] for c in chips) + GAP * (len(chips) - 1) <= right - left:
            break
    if sum(c[0] for c in chips) + GAP * (len(chips) - 1) <= right - left:
        pages = [chips]                                   # tudo cabe: uma página só
    else:                                                 # revezam, com os nomes
        chips, GAP = [_info_chip(draw, it, True) for it in items], 16
        pages, cur, used = [], [], 0
        for c in chips:
            need = c[0] + (GAP if cur else 0)
            if cur and used + need > right - left - 40:  # reserva para as bolinhas
                pages.append(cur)
                cur, used, need = [], 0, c[0]
            cur.append(c)
            used += need
        pages.append(cur)
    return pages, GAP


def draw_info(draw, box, items, data, page=None):
    """Faixa parada: informações gerais, espalhadas na largura; se não couberem, revezam
    a cada atualização da tela (bolinhas à direita). `page`: página escolhida por quem chama."""
    x0, y0, x1, y1 = box
    card(draw, *box)
    cy = (y0 + y1) // 2
    if not items:
        draw.text((x0 + 16, cy + 1), chr(ICON_CHECK_CIRCLE), font=font(20, "icon"), fill=DIM,
                  anchor="lm")
        draw.text((x0 + 44, cy), "Sem avisos", font=font(17, "cond"), fill=MUTED, anchor="lm")
        return
    left, right = x0 + 14, x1 - 14
    pages, GAP = _info_layout(draw, box, items)
    n = len(pages)
    if page is None:
        k = int(time.time() // max(1, data.get("interval") or 5)) % n if n > 1 else 0
        data["_info_pages"] = n
    else:
        k = page % n
    row = pages[k]
    if n > 1:
        right -= _dots(draw, (k, n), right, cy) + 10
    widths = [c[0] for c in row]
    if n == 1 and len(row) > 1:                           # espalha na largura
        gap = min(60, (right - left - sum(widths)) / (len(row) - 1))
    else:
        gap = GAP
    total = sum(widths) + gap * (len(row) - 1)
    x = left + ((right - left) - total) / 2 if n == 1 else left
    for i, ((_, paint), wi) in enumerate(zip(row, widths)):
        paint(x, cy)
        if i < len(row) - 1:
            sx = x + wi + gap / 2
            draw.line([(sx, cy - 9), (sx, cy + 9)], fill=_mix(CARD, MUTED, 0.35), width=1)
        x += wi + gap


def radar_tile(data, box, idx, now=None):
    """Só o cartão do radar no quadro `idx` (para a animação colar sobre a tela pronta)."""
    x0, y0, x1, y1 = box
    tile = Image.new("RGB", (x1 - x0 + 1, y1 - y0 + 1), BG)
    draw_radar(ImageDraw.Draw(tile), tile, (0, 0, x1 - x0, y1 - y0), data.get("radar"),
               now or datetime.now(), idx)
    return tile


# ------------------------------------------------------------------- layout
BLOCK_TYPES = ("clock", "weather", "forecast", "energy", "rooms", "people", "agenda", "sensors",
               "radar", "notices", "internet")
CLOCK_STYLES = ("big", "compact", "strip")
MAX_PER_ROW = {False: 3, True: 2}          # paisagem / retrato
MAX_ROWS = 8
DEFAULT_LAYOUTS = {
    False: [["clock", "weather"], ["energy", "rooms", "people"], ["agenda"]],
    True: [["clock"], ["weather"], ["energy"], ["rooms", "people"], ["agenda"]],
}
WEIGHT = {"clock": 1.6, "forecast": 1.6}                   # relógio mais largo que os outros (470 x 294)
# altura preferida (paisagem, retrato); agenda/radar (ou sensores) crescem com o que sobrar
PREF_H = {"weather": (120, 136), "energy": (158, 160), "rooms": (158, 140),
          "people": (158, 140), "agenda": (70, 70), "radar": (150, 200),
          "forecast": (210, 200), "internet": (46, 46)}
CLOCK_H = {"big": (156, 136), "compact": (104, 104), "strip": (33, 33)}


def effective_rows(layout, portrait):
    """Linhas de blocos válidas; sem layout = o padrão da orientação. No retrato, uma linha
    com 3 blocos vira duas (máx. 2 por linha)."""
    mx = MAX_PER_ROW[bool(portrait)]
    rows = []
    for r in layout or []:
        r = [b for b in (r if isinstance(r, (list, tuple)) else []) if b in BLOCK_TYPES]
        rows += [r[i:i + mx] for i in range(0, len(r), mx)]
    rows = [r for r in rows if r][:MAX_ROWS]
    return rows or [list(r) for r in DEFAULT_LAYOUTS[bool(portrait)]]


def _sensor_pref(w, n):
    if n <= max(1, min(4, w // 185)):
        return 46                                  # cabem numa linha: faixa fina
    return 44 + 26 * -(-n // _sensor_base_cols(w, n)) + 8


def _pref(block, w, portrait, data):
    if block == "notices":
        return NOTICES_H
    if block == "clock":
        return CLOCK_H.get(data.get("clock_style"), CLOCK_H["big"])[portrait]
    if block == "radar" and w < 340:               # pequeno, dividindo a linha: altura do clima
        return PREF_H["weather"][portrait]
    if block == "sensors":
        return _sensor_pref(w, len(data.get("sensors") or []) or 1)
    if block == "internet":
        net = data.get("internet") or {}
        speed = net.get("speed") and net.get("online") is not False
        n = bool(net.get("hops")) + bool(speed and w < SPEED_INLINE_W)
        return NET_TOP + 6 + NET_LINE * n if n else 46
    return PREF_H[block][portrait]


def _widths(row, total_w):
    avail = total_w - M * (len(row) + 1)
    wts = [WEIGHT.get(b, 1.0) for b in row]
    # Energia + Pessoas: Pessoas fica da largura do cartão Chuva (proporção Previsão + Chuva),
    # com ou sem o mapa na tela, e a Energia ganha o resto
    if sorted(row) == ["energy", "people"]:
        wts = [WEIGHT["forecast"] if b == "energy" else 1.0 for b in row]
    ws = [int(avail * wt / sum(wts)) for wt in wts[:-1]]
    return ws + [avail - sum(ws)]


def layout_boxes(rows, size, data):
    """[(bloco, (x0, y0, x1, y1)), ...] para as linhas dadas."""
    sw, sh = size
    portrait = int(sh > sw)
    widths = [_widths(r, sw) for r in rows]
    # Pessoas acompanha as colunas da linha de cima quando ela tem o mesmo nº de blocos
    # (ex.: Previsão + Chuva em cima de Energia + Pessoas → Pessoas fica da largura do mapa)
    for i in range(1, len(rows)):
        if "people" in rows[i] and len(rows[i]) == len(rows[i - 1]) > 1:
            widths[i] = list(widths[i - 1])
    prefs = [max(_pref(b, w, portrait, data) for b, w in zip(r, ws))
             for r, ws in zip(rows, widths)]
    gv = GAP_V_PORTRAIT if portrait else M
    avail = sh - gv * (len(rows) + 1)
    total = sum(prefs)
    if total > avail:                                  # não cabe: encolhe tudo por igual
        heights = [max(30, int(p * avail / total)) for p in prefs]
    else:                                              # sobra: vai para a agenda, senão para os
        heights = list(prefs)                          # sensores, senão estica todas as linhas
        grow = ([i for i, r in enumerate(rows) if "agenda" in r or r == ["radar"]]
                or [i for i, r in enumerate(rows) if "sensors" in r]
                or [i for i, r in enumerate(rows) if "forecast" in r]   # Tarefas escondidas
                or [i for i, r in enumerate(rows) if not {"clock", "notices"} & set(r)]
                or list(range(len(rows))))
        extra = avail - total
        for k, i in enumerate(grow):
            heights[i] += extra // len(grow) + (extra % len(grow) if k == len(grow) - 1 else 0)
    heights[-1] += avail - sum(heights)                # fecha a conta no pixel
    out, y = [], gv
    for r, ws, h in zip(rows, widths, heights):
        x = M
        for b, w in zip(r, ws):
            out.append((b, (x, y, x + w, y + h)))
            x += w + M
        y += h + gv
    return out


def blocks_in(layout, portrait):
    """Conjunto de blocos que aparecem na tela (para coletar/assinar só o necessário)."""
    return {b for r in effective_rows(layout, portrait) for b in r}


def _draw_block(d, block, box, data, now, extras, tile=None):
    vv = data.get("verse") or {}
    if block == (vv.get("with") or "energy") and vv.get("text"):
        which, pager, part = verse_view(data)
        if which == "verse":
            draw_verse(d, box, vv, pager, part)
            return
    if block == "notices":
        draw_notices(d, box, data, now)
    elif block == "radar":
        draw_radar(d, tile, box, data.get("radar"), now)
    elif block == "clock":
        draw_clock(d, box, now, extras.pop("warning", None), extras.pop("page", None),
                   data.get("clock_style") or "big")
    elif block == "weather":
        draw_weather(d, box, data.get("weather"))
    elif block == "forecast":
        draw_forecast(d, box, data.get("forecast"), now)
    elif block == "energy":
        draw_energy(d, box, data.get("energy") or {}, data)
    elif block == "rooms":
        draw_rooms(d, box, data.get("rooms") or [])
    elif block == "people":
        draw_people(d, box, data.get("people") or [], data)
    elif block == "sensors":
        draw_sensors(d, box, data.get("sensors") or [])
    elif block == "internet":
        draw_internet(d, box, data.get("internet"), now)
    else:
        view, pager = agenda_view(data)
        if view == "todo":
            draw_todos(d, box, data.get("todos") or [], now)
        else:
            draw_agenda(d, box, data.get("events") or [], now)
        if pager:
            _dots(d, pager, box[2] - 16, box[1] + 23)


ICON_BOOK = 0xF05DA      # book-open-page-variant


def verse_view(data, t=None):
    """Versículo do dia revezando com outro bloco: ("verse"|"other", bolinhas, metade) ou
    (None, None, 0). Ciclo de other_s + show_s segundos alinhado ao relógio: primeiro o bloco,
    depois o versículo. `metade` (0/1) diz em qual metade do tempo do versículo estamos: o
    versículo grande vira página no meio."""
    v = data.get("verse")
    if not v or not v.get("text"):
        return None, None, 0
    a, b = max(2, int(v.get("other_s") or 10)), max(2, int(v.get("show_s") or 20))
    ph = (time.time() if t is None else t) % (a + b)
    if ph < a:
        return "other", (0, 2), 0
    return "verse", (1, 2), 0 if ph - a < b / 2 else 1


def _wrap(draw, text, fnt, max_w):
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if draw.textlength(t, font=fnt) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_verse(draw, box, v, pager=None, part=0):
    """Cartão "Versículo do dia": texto que encolhe até caber e a referência embaixo. Se nem com
    letra 16 couber, divide em 2 páginas (metade do tempo cada), com "…" ligando as duas."""
    x0, y0, x1, y1 = box
    card(draw, *box)
    w = x1 - x0
    text = (v.get("text") or "").strip()
    text = f"“{text[:1].upper() + text[1:]}”"
    ref = v.get("ref") or ""
    f_ref = font(15, "bold")
    bottom = y1 - 34

    def layout(with_header, size):
        top = y0 + (44 if with_header else 12)
        fnt = font(size, "cond" if size < 18 else "regular")
        lh = int(size * 1.28)
        return top, fnt, lh, _wrap(draw, text, fnt, w - 32), max(1, (bottom - top) // lh)

    pages, page_txt = None, ""
    # 1 página: com cabeçalho enquanto a letra fica >= 16; depois sem cabeçalho
    for with_header, size in [(True, s) for s in (22, 20, 19, 18, 17, 16)] + [(False, s) for s in (18, 17, 16)]:
        top, fnt, lh, lines, cap = layout(with_header, size)
        if len(lines) <= cap:
            pages = [lines]
            break
    if pages is None:                       # 2 páginas, sem cabeçalho, letra o maior possível
        for size in (18, 17, 16, 15, 14):
            with_header = False
            top, fnt, lh, lines, cap = layout(False, size)
            if len(lines) <= 2 * cap:
                break
        half = min(cap, (len(lines) + 1) // 2)
        p1 = lines[:half]
        p2 = _wrap(draw, "… " + " ".join(lines[half:]), fnt, w - 32)   # "…" no começo: re-quebra
        if len(p2) > cap:                   # nem em 2 páginas: corta o fim com reticências
            p2 = p2[:cap]
            p2[-1] = fit(draw, p2[-1] + "…", fnt, w - 32)
        p1[-1] = fit(draw, p1[-1] + " …", fnt, w - 32)
        pages = [p1, p2]
        page_txt = f"{min(part, 1) + 1}/2"
    lines = pages[min(part, len(pages) - 1)]
    if with_header:
        header(draw, x0 + 16, y0 + 14, ICON_BOOK, "VERSÍCULO DO DIA")
    if pager:
        _dots(draw, pager, x1 - 16, y0 + 23) if with_header else _dots(draw, pager, x0 + 72, y1 - 20)
    y = top + (max(0, (bottom - top - len(lines) * lh) // 2) if len(pages) == 1 else 0)
    for ln in lines:
        draw.text((x0 + 16, y), ln, font=fnt, fill=TEXT)
        y += lh
    if not with_header:                     # sem cabeçalho: ícone ao lado da referência
        draw.text((x0 + 16, y1 - 30), chr(ICON_BOOK), font=font(18, "icon"), fill=ACCENT)
    rw = draw.textlength(ref, font=f_ref)
    draw.text((x1 - 16 - rw, y1 - 28), ref, font=f_ref, fill=ACCENT)
    if page_txt:
        f_pg = font(13)
        draw.text((x0 + 80, y1 - 27), page_txt, font=f_pg, fill=MUTED)   # logo depois das bolinhas


def agenda_view(data, t=None):
    """O que o bloco Tarefas/Agenda mostra agora: ("todo"|"calendar", bolinhas ou None).
    No modo "both" os dois se revezam a cada `agenda_alt` s, alinhado ao relógio; se um dos
    lados estiver vazio, fica só o outro (sem revezar)."""
    mode = data.get("agenda_mode") or "calendar"
    if mode != "both":
        return ("todo" if mode == "todo" else "calendar"), None
    has_todo, has_cal = bool(data.get("todos")), bool(data.get("events"))
    if has_todo != has_cal or not has_todo:
        return ("calendar" if has_cal else "todo"), None
    alt = max(2, int(data.get("agenda_alt") or 15))
    i = int((time.time() if t is None else t) // alt) % 2
    return ("todo", "calendar")[i], (i, 2)


def render(data, portrait=False):
    """Desenha a tela em pé (800x480 paisagem ou 480x800 retrato). A rotação para o
    painel físico (sempre 800x480) é feita por quem chama."""
    now = data.get("now") or datetime.now()
    size = (H, W) if portrait else (W, H)
    img = Image.new("RGB", size, BG)
    rows = effective_rows(data.get("layout"), portrait)
    data["_banners"] = banners_of(data)               # queda de rede / avisos temporários
    if data["_banners"] or data.get("ha_notices") or data.get("ha_timed"):   # ... ou do HA
        rows = with_notices(rows)
    # aviso e bolinhas de página vão no primeiro relógio; sem relógio, num canto da tela
    extras = {"warning": data.get("warning"), "page": data.get("page")}
    for block, (x0, y0, x1, y1) in layout_boxes(rows, size, data):
        # cada bloco num recorte próprio: nada vaza para o vizinho
        tile = Image.new("RGB", (x1 - x0 + 1, y1 - y0 + 1), BG)
        try:
            _draw_block(ImageDraw.Draw(tile), block, (0, 0, x1 - x0, y1 - y0), data, now, extras,
                        tile)
        except Exception as e:  # noqa: BLE001  — um bloco com problema não derruba a tela
            print(f"render: bloco {block}: {e!r}", file=sys.stderr, flush=True)
        img.paste(tile, (x0, y0))
        if block == "radar" and "_radar_box" not in data:
            data["_radar_box"] = (x0, y0, x1, y1)        # para a animação redesenhar só ele
    d = ImageDraw.Draw(img)
    if extras.get("warning"):
        fw = font(14, "bold")
        t = fit(d, extras["warning"], fw, size[0] // 2)
        tw = d.textlength(t, font=fw)
        d.rounded_rectangle([size[0] - tw - 34, 4, size[0] - 6, 28], radius=10, fill=RED)
        d.text((size[0] - 20 - tw, 7), t, font=fw, fill=TEXT)
    if extras.get("page"):
        _dots(d, extras["page"], size[0] - 2, size[1] - 6)
    return img


def sample_data():
    now = datetime(2026, 11, 27, 23, 58)
    return {
        "now": now,
        "weather": {"condition": "cloudy", "temperature": 22.3, "apparent": 22.6,
                    "humidity": 78, "high": 27, "low": 19},
        "energy": {"power": 363.1, "kwh": 14.106, "cost": 14.106 * 1.2445,
                   "devices": [
                       {"name": "Computador", "power": 75.4, "kwh": 1.84},
                       {"name": "Ar do quarto", "power": 2.64, "kwh": 0.06},
                       {"name": "Switch", "power": 13.3, "kwh": 0.32},
                   ]},
        "rooms": [
            {"name": "Meu quarto", "temperature": 31.5, "humidity": 48.9},
            {"name": "Externa", "temperature": 21.9},
        ],
        "people": [
            {"name": "Ana", "state": "home"},
            {"name": "Bruno", "state": "not_home"},
            {"name": "Carla", "state": "home"},
        ],
        "events": [
            {"summary": "Aniversário da Carla", "start": now.replace(hour=0, minute=0),
             "all_day": True},
            {"summary": "Mercado", "start": now + timedelta(hours=10, minutes=2)},
            {"summary": "Dentista — Dr. Paulo, consultório centro",
             "start": now + timedelta(days=1, hours=-9)},
            {"summary": "Feriado municipal", "start": now + timedelta(days=4), "all_day": True},
            {"summary": "Revisão do carro", "start": now + timedelta(days=5, hours=-14)},
        ],
    }


if __name__ == "__main__":
    if "--preview" in sys.argv:
        sd = sample_data()
        if "--pages" in sys.argv:
            sd["page"] = (1, 3)
        if "--todo" in sys.argv:
            n = sd["now"]
            sd["agenda_mode"] = "todo"
            sd["todos"] = [
                {"summary": "Pagar conta de luz", "due": n - timedelta(days=1)},
                {"summary": "Comprar ração", "due": n.replace(hour=0, minute=0)},
                {"summary": "Ligar para o dentista", "due": n + timedelta(hours=10), "has_time": True},
                {"summary": "Revisar automação do porta-retrato", "due": n + timedelta(days=3)},
                {"summary": "Trocar filtro do ar-condicionado"},
                {"summary": "Atualizar firmware do Deco"},
                {"summary": "Organizar fotos"},
            ]
        sd["sensors"] = [
            {"name": "Sala", "state": "24.6", "unit": "°C", "domain": "sensor"},
            {"name": "Porta da frente", "state": "off", "domain": "binary_sensor",
             "device_class": "door"},
            {"name": "Caixa d'água", "state": "82", "unit": "%", "domain": "sensor"},
            {"name": "Internet", "state": "312.4", "unit": "Mbit/s", "domain": "sensor"},
            {"name": "Ar da sala", "state": "cool", "domain": "climate"},
            {"name": "Bateria iPhone", "state": "57", "unit": "%", "domain": "sensor"},
        ]
        # --layout 'clock,weather/energy,rooms,people/agenda'  --clock big|compact|strip
        # --sensors N (quantos sensores de exemplo)
        args = sys.argv
        if "--layout" in args:
            sd["layout"] = [r.split(",") for r in args[args.index("--layout") + 1].split("/")]
        if "--clock" in args:
            sd["clock_style"] = args[args.index("--clock") + 1]
        if "--sensors" in args:
            sd["sensors"] = sd["sensors"][:int(args[args.index("--sensors") + 1])]
        if "--radar" in args:
            def fake(w, h):
                out = []
                for k in range(13):
                    im = Image.new("RGB", (w, h), (36, 38, 42))
                    dd = ImageDraw.Draw(im)
                    cx = int(w * (0.2 + 0.05 * k))
                    dd.ellipse([cx - 60, h // 2 - 40, cx + 60, h // 2 + 40], fill=(40, 120, 220))
                    out.append((time.time() - (12 - k) * 600, im))
                return out
            sd["radar"] = {"get": fake, "idx": None}
        if "--forecast" in args:
            today = sd["now"].date()
            rows_ = [("rainy", 26.9, 21.5, 5.38, 60), ("rainy", 24.6, 22.7, 4.66, 45),
                     ("cloudy", 26.1, 23.2, 6.71, 55), ("cloudy", 28.1, 23.4, 1.15, 35),
                     ("lightning-rainy", 33.6, 24.2, 24.38, 75), ("rainy", 25.8, 20.8, 10.48, 50),
                     ("cloudy", 23.7, 21.2, 0.01, 15)]
            sd["forecast"] = {"current": sd["weather"], "rooms": sd["rooms"],
                              "days": [{"date": today + timedelta(days=k), "condition": c, "high": a,
                                        "low": b, "mm": m, "prob": pr}
                                       for k, (c, a, b, m, pr) in enumerate(rows_)]}
        hops = [{"name": "Switch", "ms": 24.7, "ok": True}, {"name": "Deco", "ms": 1.4, "ok": True}]
        sd["internet"] = {"online": True, "ping": 14.9, "configured": True, "hops": hops,
                          "since": sd["now"] - timedelta(days=3, hours=2)}
        if "--offline" in args:
            sd["internet"] = {"online": False, "ping": None, "configured": True, "hops": hops,
                              "since": sd["now"] - timedelta(minutes=7)}
        if "--speed" in args:
            sd["internet"]["speed"] = {"down": 312.4, "up": 98.2, "unit": "Mbit/s",
                                       "at": sd["now"] - timedelta(hours=2)}
        if "--verse" in args:
            sd["verse"] = {"text": "Porque Deus amou ao mundo de tal maneira que deu o seu Filho "
                                   "unigênito, para que todo o que nele crê não pereça, mas tenha "
                                   "a vida eterna.", "ref": "João 3:16", "with": "energy",
                           "show_s": 20, "other_s": 10}
            if "--verse-text" in args:
                sd["verse"]["text"] = args[args.index("--verse-text") + 1]
                sd["verse"]["ref"] = args[args.index("--verse-text") + 2]
            if "--verse-now" in args:
                sd["verse"]["other_s"], sd["verse"]["show_s"] = 2, 10 ** 9
        if "--deco-off" in args:
            hops[1]["ok"] = False
            hops[1]["ms"] = None
        if "--no-hops" in args:
            sd["internet"]["hops"] = []
        if "--ping" in args:
            sd["internet"]["ping"] = float(args[args.index("--ping") + 1])
        if "--warn" in args:
            sd["warning"] = "sem conexão com o HA"
        img = render(sd, portrait="--portrait" in sys.argv)
        img.save(sys.stdout.buffer, "PNG")
