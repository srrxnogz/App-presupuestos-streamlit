# -*- coding: utf-8 -*-
"""
MÓDULO iWinDoor (clon) - Editor de diseño avanzado de ventanas por cuerpos y huecos.

Modelo de datos de un diseño:
{
    "ancho": 1800, "alto": 1400, "color": "Blanco",
    "con_persiana": False, "altura_cajon": 180,
    "columnas": [
        {"ancho": 600, "filas": [
            {"alto": 400, "tipo": "Fijo"},
            {"alto": 1000, "tipo": "Practicable", "num_hojas": 1,
             "orientaciones": ["Izquierda"], "zocalo": False}
        ]},
        ...
    ]
}
Las medidas de columnas/filas son a ejes y suman el ancho/alto total
(el alto de filas suma alto - cajón cuando hay persiana).
"""
import copy
from PIL import Image as PILImage, ImageDraw, ImageFont

TIPOS_HUECO = ["Fijo", "Practicable", "Abatible", "Corredera", "Puerta", "Panel ciego"]

ORIENT_PRACTICABLE = ["Izquierda", "Derecha", "Oscilobatiente Izq.", "Oscilobatiente Der.", "Fija"]
ORIENT_ABATIBLE = ["Arriba", "Abajo", "Fija"]
ORIENT_PUERTA = ["Izquierda", "Derecha", "Fija"]

COLOR_MAP_IWD = {
    "Blanco": {"hex": "#F8FAFC", "border": "#CBD5E1"},
    "Gris Antracita (RAL 7016)": {"hex": "#374151", "border": "#1F2937"},
    "Madera / Roble Dorado": {"hex": "#854D0E", "border": "#713F12"},
    "Madera / Nogal": {"hex": "#4A2E10", "border": "#311C07"},
    "Madera / Embero": {"hex": "#905E26", "border": "#664015"},
    "Negro (RAL 9005)": {"hex": "#18181B", "border": "#09090B"},
    "Bronce": {"hex": "#4A3E3D", "border": "#2D2424"},
    "Plata / Anodizado": {"hex": "#94A3B8", "border": "#64748B"},
    "Verde Carruaje (RAL 6005)": {"hex": "#14532D", "border": "#064E3B"},
    "Rojo Burdeos (RAL 3005)": {"hex": "#7F1D1D", "border": "#450A0A"},
    "Crema / Hueso (RAL 9001)": {"hex": "#FEF3C7", "border": "#FDE68A"},
}


def fuente(size):
    """Fuente TrueType robusta (Windows y Linux/Streamlit Cloud)."""
    for nombre in ("arial.ttf", "Arial.ttf", "DejaVuSans.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                   "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(nombre, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


# ------------------------------------------------------------------
# CONVERSIÓN CONFIGURACIÓN RÁPIDA -> DISEÑO
# ------------------------------------------------------------------
def _hueco_desde_rapido(tipo, num_hojas, orientaciones, es_ob, con_travesano, alto):
    num_hojas = int(num_hojas or 1)
    if tipo == "Fijo":
        return {"tipo": "Fijo"}
    if tipo == "Corredera":
        return {"tipo": "Corredera", "num_hojas": max(2, num_hojas)}
    if tipo == "Balconera":
        ori = list(orientaciones or [])
        if len(ori) != num_hojas:
            ori = {1: ["Izquierda"], 2: ["Izquierda", "Derecha"]}.get(num_hojas, ["Izquierda"] * num_hojas)
        return {"tipo": "Puerta", "num_hojas": num_hojas, "orientaciones": ori,
                "travesano": bool(con_travesano or alto > 1800)}
    if tipo == "Abatible":
        ori = list(orientaciones or [])
        if len(ori) != num_hojas:
            ori = ["Arriba"] * num_hojas
        return {"tipo": "Abatible", "num_hojas": num_hojas, "orientaciones": ori}
    # Practicable
    ori = list(orientaciones or [])
    if len(ori) != num_hojas:
        ori = ["Izquierda"] * num_hojas
    if es_ob:
        ori = [("Oscilobatiente Izq." if o == "Izquierda" else
                "Oscilobatiente Der." if o == "Derecha" else o) for o in ori]
    return {"tipo": "Practicable", "num_hojas": num_hojas, "orientaciones": ori, "travesano": bool(con_travesano)}


def diseno_desde_rapido(ancho, alto, tipo, num_hojas, orientaciones=None, es_oscilobatiente=False,
                        con_travesano=False, con_persiana=False, color="Blanco", altura_cajon=180):
    alto_util = alto - (altura_cajon if con_persiana else 0)
    hueco = _hueco_desde_rapido(tipo, num_hojas, orientaciones, es_oscilobatiente, con_travesano, alto)
    hueco["alto"] = alto_util
    return {
        "ancho": int(ancho), "alto": int(alto), "color": color,
        "con_persiana": bool(con_persiana), "altura_cajon": int(altura_cajon),
        "columnas": [{"ancho": int(ancho), "filas": [hueco]}],
    }


def diseno_de_partida(p, altura_cajon=180):
    """Devuelve el diseño de una partida (avanzado si existe, si no convertido)."""
    if p.get("diseno"):
        return copy.deepcopy(p["diseno"])
    return diseno_desde_rapido(
        p.get("ancho", 1000), p.get("alto", 1000), p.get("tipo", "Practicable"),
        p.get("num_hojas", 2), p.get("orientaciones_hojas"), p.get("es_oscilobatiente", False),
        p.get("con_travesano", False), p.get("con_persiana", False), p.get("color", "Blanco"),
        altura_cajon,
    )


def _txt_hueco(h):
    t = h.get("tipo", "Fijo")
    n = int(h.get("num_hojas") or (2 if t == "Corredera" else 1))
    hojas = f"{n} hoja" + ("s" if n > 1 else "")
    if t in ("Practicable", "Abatible", "Puerta"):
        extra = " con zócalo" if h.get("zocalo") else " con travesaño" if h.get("travesano") else ""
        return f"{t} de {hojas} ({', '.join(h.get('orientaciones', [])).lower()}){extra}"
    return f"Corredera de {hojas}" if t == "Corredera" else t


def describir(p):
    """Lo mismo que se dibuja y se corta, en palabras. Vale para cualquier partida."""
    t = resumen_diseno(diseno_de_partida(p))
    return t.replace("Puerta", "Balconera") if p.get("tipo") == "Balconera" and not p.get("diseno") else t


def resumen_diseno(d):
    """Texto legible de la composición para PDF y listados."""
    partes = []
    cols = d.get("columnas", [])
    for j, c in enumerate(cols, start=1):
        filas = c.get("filas", [])
        if len(filas) == 1:
            desc = _txt_hueco(filas[0])
        else:
            desc = " / ".join(f"{_txt_hueco(f)}, {int(f.get('alto', 0))} mm" for f in filas)
        pref = f"C{j} ({int(c.get('ancho', 0))} mm): " if len(cols) > 1 else ""
        partes.append(pref + desc)
    if d.get("con_persiana"):
        partes.append(f"Cajón persiana {int(d.get('altura_cajon', 180))} mm")
    return "; ".join(partes)


def validar_diseno(d):
    errores = []
    if sum(c["ancho"] for c in d["columnas"]) != d["ancho"]:
        errores.append("La suma de anchos de los cuerpos no coincide con el ancho total.")
    alto_util = d["alto"] - (d.get("altura_cajon", 0) if d.get("con_persiana") else 0)
    for j, c in enumerate(d["columnas"], start=1):
        if c["ancho"] < 150:
            errores.append(f"El cuerpo {j} es demasiado estrecho (mín. 150 mm).")
        if sum(f["alto"] for f in c["filas"]) != alto_util:
            errores.append(f"Las alturas del cuerpo {j} no suman el alto útil ({alto_util} mm).")
        for f in c["filas"]:
            hojas = int(f.get("num_hojas") or 1)
            if hojas > 1 and c["ancho"] / hojas < MIN_HOJA:
                errores.append(f"En el cuerpo {j} las hojas quedan de menos de {MIN_HOJA} mm: pon menos hojas o más ancho.")
            if f["alto"] < 150:
                errores.append(f"Hay un hueco en el cuerpo {j} demasiado bajo (mín. 150 mm).")
    return errores


# ------------------------------------------------------------------
# EDICIÓN HUECO A HUECO. Todas dejan el diseño cuadrado: lo que gana una pieza lo pierde su vecina.
# ------------------------------------------------------------------
MIN_HUECO = 150
MIN_HOJA = 180
PARTE_BAJA = 0.33  # sitio del travesaño de hoja, contado desde abajo
MAX_CUERPOS, MAX_FILAS = 6, 5


def alto_util(d):
    return d["alto"] - (d.get("altura_cajon", 180) if d.get("con_persiana") else 0)


def _repartir(total, pesos):
    """Reparte `total` mm en enteros según los pesos; la suma es exacta."""
    suma, acum, hecho, out = float(sum(pesos)), 0.0, 0, []
    for p in pesos:
        acum += p
        hasta = int(round(total * acum / suma))
        out.append(hasta - hecho)
        hecho = hasta
    return out


def cambiar_total(d, ancho=None, alto=None, con_persiana=None):
    """Cambia las medidas exteriores y reparte la diferencia en proporción."""
    if ancho is not None:
        d["ancho"] = int(ancho)
    if alto is not None:
        d["alto"] = int(alto)
    if con_persiana is not None:
        d["con_persiana"] = bool(con_persiana)
    for c, w in zip(d["columnas"], _repartir(d["ancho"], [c["ancho"] for c in d["columnas"]])):
        c["ancho"] = w
        for f, h in zip(c["filas"], _repartir(alto_util(d), [f["alto"] for f in c["filas"]])):
            f["alto"] = h


def _mover(lista, campo, i, mm):
    if len(lista) < 2:
        return
    vecino = i + 1 if i < len(lista) - 1 else i - 1
    juntos = lista[i][campo] + lista[vecino][campo]
    nuevo = max(MIN_HUECO, min(juntos - MIN_HUECO, int(round(mm))))
    lista[i][campo], lista[vecino][campo] = nuevo, juntos - nuevo


def cambiar_ancho(d, c, mm):
    _mover(d["columnas"], "ancho", c, mm)


def cambiar_alto(d, c, f, mm):
    _mover(d["columnas"][c]["filas"], "alto", f, mm)


def se_puede_dividir(d, c, f, sentido):
    col = d["columnas"][c]
    if sentido == "vertical":
        return len(d["columnas"]) < MAX_CUERPOS and col["ancho"] >= 2 * MIN_HUECO
    return len(col["filas"]) < MAX_FILAS and col["filas"][f]["alto"] >= 2 * MIN_HUECO


def dividir(d, c, f, sentido):
    """Vertical: parte el cuerpo entero con un montante. Horizontal: parte el hueco con un travesaño."""
    if not se_puede_dividir(d, c, f, sentido):
        return
    col = d["columnas"][c]
    if sentido == "vertical":
        a, b = _repartir(col["ancho"], [1, 1])
        nueva = {"ancho": b, "filas": [{"alto": x["alto"], "tipo": "Fijo"} for x in col["filas"]]}
        col["ancho"] = a
        d["columnas"].insert(c + 1, nueva)
    else:
        a, b = _repartir(col["filas"][f]["alto"], [1, 1])
        col["filas"][f]["alto"] = a
        col["filas"].insert(f + 1, {"alto": b, "tipo": "Fijo"})


def quitar(d, c, f):
    """Quita un hueco y da su sitio al vecino. El último hueco no se puede quitar."""
    filas = d["columnas"][c]["filas"]
    if len(filas) > 1:
        x = filas.pop(f)
        filas[min(f, len(filas) - 1)]["alto"] += x["alto"]
    elif len(d["columnas"]) > 1:
        x = d["columnas"].pop(c)
        d["columnas"][min(c, len(d["columnas"]) - 1)]["ancho"] += x["ancho"]


def igualar(d):
    """Mismo ancho para todos los cuerpos y mismo alto para los huecos de cada cuerpo."""
    for c, w in zip(d["columnas"], _repartir(d["ancho"], [1] * len(d["columnas"]))):
        c["ancho"] = w
        for f, h in zip(c["filas"], _repartir(alto_util(d), [1] * len(c["filas"]))):
            f["alto"] = h


def poner_tipo(d, c, f, tipo):
    alto = d["columnas"][c]["filas"][f]["alto"]
    d["columnas"][c]["filas"][f] = {"alto": alto, "tipo": tipo, **{
        "Practicable": {"num_hojas": 1, "orientaciones": ["Izquierda"]},
        "Abatible": {"num_hojas": 1, "orientaciones": ["Arriba"]},
        "Corredera": {"num_hojas": 2},
        "Puerta": {"num_hojas": 1, "orientaciones": ["Izquierda"], "zocalo": True}}.get(tipo, {})}


def poner_hojas(d, c, f, n):
    h = d["columnas"][c]["filas"][f]
    h["num_hojas"] = int(n)
    if h["tipo"] != "Corredera":
        if h["tipo"] == "Abatible":
            h["orientaciones"] = ["Arriba"] * n
        else:
            h["orientaciones"] = {1: ["Izquierda"], 2: ["Izquierda", "Derecha"],
                                  3: ["Izquierda", "Fija", "Derecha"]}[n]


# ------------------------------------------------------------------
# MOTOR DE DIBUJO AVANZADO (mismo estilo visual que el croquis rápido)
# ------------------------------------------------------------------
def generar_croquis_avanzado(d, canvas_w=700, canvas_h=700):
    img = PILImage.new("RGBA", (canvas_w, canvas_h), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img)

    def rect(caja, **k):
        if caja[2] >= caja[0] and caja[3] >= caja[1]:  # un hueco minúsculo no se dibuja, pero no rompe
            draw.rectangle(caja, **k)

    cols = d["columnas"]
    ancho_mm = max(1, d["ancho"])
    alto_mm = max(1, d["alto"])
    cajon_mm = d.get("altura_cajon", 180) if d.get("con_persiana") else 0

    multi_col = len(cols) > 1
    multi_fila = any(len(c["filas"]) > 1 for c in cols)
    margin_left = 115 + (55 if multi_fila or cajon_mm else 0)
    margin_right = 40 + (60 if multi_fila and multi_col else 0)
    margin_top = 85
    margin_bottom = 40 + (55 if multi_col else 0)

    area_w = canvas_w - margin_left - margin_right
    area_h = canvas_h - margin_top - margin_bottom
    esc = min(area_w / ancho_mm, area_h / alto_mm)
    win_w, win_h = ancho_mm * esc, alto_mm * esc
    x0 = margin_left + (area_w - win_w) / 2
    y0 = margin_top + (area_h - win_h) / 2
    x1, y1 = x0 + win_w, y0 + win_h

    info = COLOR_MAP_IWD.get(d.get("color", "Blanco"), COLOR_MAP_IWD["Blanco"])
    fill_profile, border_profile = info["hex"], info["border"]
    glass_border = (147, 197, 253, 255)

    marco_thick = max(12, int(min(win_w, win_h) * 0.045))
    mont_thick = max(10, int(marco_thick * 0.85))
    hoja_thick = max(8, int(marco_thick * 0.7))

    # --- Persiana
    y_marco = y0
    if cajon_mm:
        sh = cajon_mm * esc
        rect([x0, y0, x1, y0 + sh], fill="#F1F5F9", outline="#94A3B8", width=2)
        for l in range(1, 5):
            ly = y0 + sh / 5 * l
            draw.line([x0, ly, x1, ly], fill="#CBD5E1", width=1)
        y_marco = y0 + sh

    rect([x0, y_marco, x1, y1], fill=fill_profile, outline=border_profile, width=3)
    ix0, iy0, ix1, iy1 = x0 + marco_thick, y_marco + marco_thick, x1 - marco_thick, y1 - marco_thick
    rect([ix0, iy0, ix1, iy1], outline=border_profile, width=2)

    def glass(gx0, gy0, gx1, gy1):
        gw, gh = int(gx1 - gx0), int(gy1 - gy0)
        if gw > 0 and gh > 0:
            for yy in range(gh):
                r = yy / float(gh)
                draw.line([(gx0, gy0 + yy), (gx1, gy0 + yy)],
                          fill=(int(220 + 35 * r), int(230 + 25 * r), int(240 + 15 * r), 255), width=1)
            rect([gx0, gy0, gx1, gy1], outline=glass_border, width=2)

    def panel(gx0, gy0, gx1, gy1):
        if gx1 - gx0 <= 2 or gy1 - gy0 <= 2:
            return
        rect([gx0, gy0, gx1, gy1], fill="#E2E8F0", outline="#94A3B8", width=2)
        paso = max(10, int((gy1 - gy0) / 8))
        yy = gy0 + paso
        while yy < gy1 - 3:
            draw.line([gx0 + 3, yy, gx1 - 3, yy], fill="#CBD5E1", width=1)
            yy += paso

    def handle(hx, hy, side, ref_h):
        h_h = max(20, int(ref_h * 0.08))
        rect([hx - 3, hy - h_h / 2, hx + 3, hy + h_h / 2], fill="#475569", outline="#0F172A", width=1)
        lv = 14
        rx0 = hx if side == "right" else hx - lv
        rx1 = hx + lv if side == "right" else hx
        rect([rx0, hy - 4, rx1, hy + 4], fill="#64748B", outline="#0F172A", width=1)

    def hojas_batientes(cx0, cy0, cx1, cy1, h):
        n = max(1, int(h.get("num_hojas", 1)))
        oris = list(h.get("orientaciones", []))
        if len(oris) != n:
            oris = ["Izquierda"] * n
        w = (cx1 - cx0) / n
        for i in range(n):
            hx0, hx1 = cx0 + i * w, cx0 + (i + 1) * w
            rect([hx0, cy0, hx1, cy1], fill=fill_profile, outline=border_profile, width=2)
            gx0, gy0, gx1, gy1 = hx0 + hoja_thick, cy0 + hoja_thick, hx1 - hoja_thick, cy1 - hoja_thick
            if h.get("zocalo") or h.get("travesano"):
                yz = gy1 - (gy1 - gy0) * PARTE_BAJA
                glass(gx0, gy0, gx1, yz - hoja_thick / 2)
                rect([gx0, yz - hoja_thick / 2, gx1, yz + hoja_thick / 2],
                               fill=fill_profile, outline=border_profile, width=1)
                (panel if h.get("zocalo") else glass)(gx0, yz + hoja_thick / 2, gx1, gy1)
            else:
                glass(gx0, gy0, gx1, gy1)
            o = oris[i]
            if o == "Fija":
                continue
            mid_y = (cy0 + cy1) / 2
            # Apertura lateral
            if o in ("Izquierda", "Oscilobatiente Izq."):
                draw.line([hx0, cy0, hx1, mid_y], fill="#64748B", width=2)
                draw.line([hx0, cy1, hx1, mid_y], fill="#64748B", width=2)
            elif o in ("Derecha", "Oscilobatiente Der."):
                draw.line([hx1, cy0, hx0, mid_y], fill="#64748B", width=2)
                draw.line([hx1, cy1, hx0, mid_y], fill="#64748B", width=2)
            # Apertura basculante
            if o.startswith("Oscilobatiente") or o == "Arriba":
                draw.line([hx0, cy1, (hx0 + hx1) / 2, cy0], fill="#0284C7", width=2)
                draw.line([hx1, cy1, (hx0 + hx1) / 2, cy0], fill="#0284C7", width=2)
            elif o == "Abajo":
                draw.line([hx0, cy0, (hx0 + hx1) / 2, cy1], fill="#0284C7", width=2)
                draw.line([hx1, cy0, (hx0 + hx1) / 2, cy1], fill="#0284C7", width=2)
            # Manetas
            ref_h = cy1 - cy0
            if o in ("Izquierda", "Oscilobatiente Izq."):
                sig = oris[i + 1] if i < n - 1 else None
                if sig not in ("Derecha", "Oscilobatiente Der."):
                    handle(hx1 - hoja_thick / 2, mid_y, "left", ref_h)
            elif o in ("Derecha", "Oscilobatiente Der."):
                handle(hx0 + hoja_thick / 2, mid_y, "right", ref_h)
            elif o == "Arriba":
                rect([(hx0 + hx1) / 2 - 10, cy0 + hoja_thick / 2 - 3,
                                (hx0 + hx1) / 2 + 10, cy0 + hoja_thick / 2 + 3],
                               fill="#64748B", outline="#0F172A", width=1)
            elif o == "Abajo":
                rect([(hx0 + hx1) / 2 - 10, cy1 - hoja_thick / 2 - 3,
                                (hx0 + hx1) / 2 + 10, cy1 - hoja_thick / 2 + 3],
                               fill="#64748B", outline="#0F172A", width=1)

    def corredera(cx0, cy0, cx1, cy1, h):
        n = max(2, int(h.get("num_hojas", 2)))
        solape = hoja_thick * 1.5
        w = ((cx1 - cx0) + solape * (n - 1)) / n
        for i in range(n):
            hx0 = cx0 + i * (w - solape)
            hx1 = hx0 + w
            rect([hx0, cy0, hx1, cy1], fill=fill_profile, outline=border_profile, width=2)
            glass(hx0 + hoja_thick, cy0 + hoja_thick, hx1 - hoja_thick, cy1 - hoja_thick)
            cx = (hx0 + hx1) / 2
            ay = cy0 + (cy1 - cy0) * (0.3 if i % 2 == 0 else 0.7)
            draw.line([cx - 15, ay, cx + 15, ay], fill="#0284C7", width=3)
            if i < n / 2.0:
                draw.line([cx + 5, ay - 6, cx + 15, ay], fill="#0284C7", width=3)
                draw.line([cx + 5, ay + 6, cx + 15, ay], fill="#0284C7", width=3)
            else:
                draw.line([cx - 5, ay - 6, cx - 15, ay], fill="#0284C7", width=3)
                draw.line([cx - 5, ay + 6, cx - 15, ay], fill="#0284C7", width=3)

    # --- Cuerpos (columnas) y huecos (filas)
    acum_x = 0
    limites_x = []  # (xa, xb) en px a ejes
    geo = {"huecos": [], "montantes": [], "travesanos": [], "escala": esc}  # para pinchar en el dibujo
    for j, c in enumerate(cols):
        xa = x0 + acum_x * esc
        acum_x += c["ancho"]
        xb = x0 + acum_x * esc
        limites_x.append((xa, xb, c["ancho"]))
        cx0 = ix0 if j == 0 else xa + mont_thick / 2
        cx1 = ix1 if j == len(cols) - 1 else xb - mont_thick / 2
        acum_y = 0
        filas = c["filas"]
        for r, f in enumerate(filas):
            ya = y_marco + acum_y * esc
            acum_y += f["alto"]
            yb = y_marco + acum_y * esc
            cy0 = iy0 if r == 0 else ya + mont_thick / 2
            cy1 = iy1 if r == len(filas) - 1 else yb - mont_thick / 2
            geo["huecos"].append([j, r, cx0, cy0, cx1, cy1])
            if r < len(filas) - 1:
                geo["travesanos"].append([j, r, cx0, yb, cx1, f["alto"]])
            t = f.get("tipo", "Fijo")
            if t == "Fijo":
                glass(cx0, cy0, cx1, cy1)
            elif t == "Panel ciego":
                panel(cx0, cy0, cx1, cy1)
            elif t == "Corredera":
                corredera(cx0, cy0, cx1, cy1, f)
            elif t == "Puerta":
                hojas_batientes(cx0, cy0, cx1, cy1, f)
            else:
                hojas_batientes(cx0, cy0, cx1, cy1, f)
            # Travesaño bajo esta fila
            if r < len(filas) - 1:
                rect([cx0 - (0 if j == 0 else 0), yb - mont_thick / 2, cx1, yb + mont_thick / 2],
                               fill=fill_profile, outline=border_profile, width=2)
        # Montante a la derecha de este cuerpo
        if j < len(cols) - 1:
            geo["montantes"].append([j, xb, iy0, iy1, c["ancho"]])
            rect([xb - mont_thick / 2, iy0, xb + mont_thick / 2, iy1],
                           fill=fill_profile, outline=border_profile, width=2)

    # --- COTAS
    cota_color = "#334155"
    f_tot = fuente(22)
    f_par = fuente(16)

    def caja_texto(cx, cy, txt, f):
        bb = draw.textbbox((0, 0), txt, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        rect([cx - tw / 2 - 5, cy - th / 2 - 5, cx + tw / 2 + 5, cy + th / 2 + 5],
                       fill=(255, 255, 255, 235))
        draw.text((cx - tw / 2 - bb[0], cy - th / 2 - bb[1]), txt, fill=cota_color, font=f)

    def cota_h(xa, xb, y, ref_y, txt, f, grosor=2):
        draw.line([xa, y, xb, y], fill=cota_color, width=grosor)
        draw.line([xa, ref_y, xa, y + (6 if y > ref_y else -6)], fill=cota_color, width=1)
        draw.line([xb, ref_y, xb, y + (6 if y > ref_y else -6)], fill=cota_color, width=1)
        for xx in (xa, xb):
            draw.line([xx - 5, y + 5, xx + 5, y - 5], fill=cota_color, width=2)
        caja_texto((xa + xb) / 2, y, txt, f)

    def cota_v(ya, yb, x, ref_x, txt, f, grosor=2):
        draw.line([x, ya, x, yb], fill=cota_color, width=grosor)
        d_ext = 6 if x > ref_x else -6
        draw.line([ref_x, ya, x + d_ext, ya], fill=cota_color, width=1)
        draw.line([ref_x, yb, x + d_ext, yb], fill=cota_color, width=1)
        for yy in (ya, yb):
            draw.line([x - 5, yy + 5, x + 5, yy - 5], fill=cota_color, width=2)
        bb = draw.textbbox((0, 0), txt, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        timg = PILImage.new("RGBA", (int(tw + 12), int(th + 12)), (255, 255, 255, 235))
        ImageDraw.Draw(timg).text((6 - bb[0], 6 - bb[1]), txt, fill=cota_color, font=f)
        trot = timg.rotate(90, expand=True)
        img.paste(trot, (int(x - trot.width / 2), int((ya + yb) / 2 - trot.height / 2)), trot)

    # Total ancho (arriba)
    cota_h(x0, x1, y0 - 38, y0 - 4, f"{int(ancho_mm)} mm", f_tot)
    # Total alto (izquierda, exterior)
    x_tot = x0 - (95 if (multi_fila or cajon_mm) else 40)
    cota_v(y0, y1, x_tot, x0 - 4, f"{int(alto_mm)} mm", f_tot)
    # Parciales ancho (abajo)
    if multi_col:
        for xa, xb, w_mm in limites_x:
            cota_h(xa, xb, y1 + 34, y1 + 4, f"{int(w_mm)}", f_par, grosor=1)
    # Parciales alto: primer cuerpo a la izquierda (y cajón)
    if multi_fila or cajon_mm:
        x_par = x0 - 38
        if cajon_mm:
            cota_v(y0, y_marco, x_par, x0 - 4, f"{int(cajon_mm)}", f_par, grosor=1)
        acum = 0
        for f in cols[0]["filas"]:
            ya = y_marco + acum * esc
            acum += f["alto"]
            yb = y_marco + acum * esc
            if len(cols[0]["filas"]) > 1 or cajon_mm:
                cota_v(ya, yb, x_par, x0 - 4, f"{int(f['alto'])}", f_par, grosor=1)
    # Parciales alto del último cuerpo (derecha) si difiere del primero
    if multi_col and len(cols[-1]["filas"]) > 1:
        alturas_0 = [f["alto"] for f in cols[0]["filas"]]
        alturas_n = [f["alto"] for f in cols[-1]["filas"]]
        if alturas_0 != alturas_n:
            acum = 0
            for f in cols[-1]["filas"]:
                ya = y_marco + acum * esc
                acum += f["alto"]
                yb = y_marco + acum * esc
                cota_v(ya, yb, x1 + 38, x1 + 4, f"{int(f['alto'])}", f_par, grosor=1)
    img.info["geometria"] = geo
    return img
