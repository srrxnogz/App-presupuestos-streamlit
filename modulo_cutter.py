# -*- coding: utf-8 -*-
"""
MÓDULO CUTTER (clon) - Despiece de perfilería, optimización de corte lineal 1D,
comparativa de costes por proveedor e informe PDF profesional.
"""
import io
import random
import os
import re
import unicodedata
from datetime import date

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
                                Image as RLImage, KeepTogether, CondPageBreak)
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.graphics.shapes import Drawing, Rect, String, Line

from modulo_iwindoor import PARTE_BAJA, diseno_de_partida
import modulo_series
from modulo_cuentas import escapar

CATEGORIAS = ["Marco", "Hoja", "Travesaño / Montante", "Junquillo"]

COLOR_CAT = {
    "Marco": ("#1D4ED8", "#DBEAFE"),
    "Hoja": ("#0F766E", "#CCFBF1"),
    "Travesaño / Montante": ("#B45309", "#FEF3C7"),
    "Junquillo": ("#7C3AED", "#EDE9FE"),
}

PARAMS_DEFECTO = {
    "largo_barra": 6000,       # mm
    "kerf": 4,                 # mm grosor disco
    "despunte": 10,            # mm por extremo
    "retal_min": 500,          # mm retal aprovechable
    "marco_visto": 50,         # mm
    "montante_visto": 60,      # mm
    "solape_hoja": 8,          # mm que la hoja monta sobre la luz por lado
    "cruce_central": 0,        # mm extra por cruce entre hojas batientes
    "cruce_corredera": 40,     # mm de solape entre hojas correderas
    "hoja_visto": 70,          # mm visto de hoja (para junquillo)
    "altura_cajon": 180,       # mm cajón persiana
    "incluir_junquillo": True,
}


# ------------------------------------------------------------------
# 1. DESPIECE
# ------------------------------------------------------------------
def _pieza(cat, sistema, color, ref, desc, largo, angulo):
    return {"cat": cat, "sistema": sistema, "color": color, "ref": ref,
            "desc": desc, "largo": int(round(largo)), "angulo": angulo}


def despiece_partida(p, ref, P):
    """Lista de piezas (1 unidad) de una partida."""
    d = diseno_de_partida(p, P["altura_cajon"])
    sis, col = p.get("perfil", "Genérico"), p.get("color", "Blanco")
    mv, mt, sh = P["marco_visto"], P["montante_visto"], P["solape_hoja"]
    hv = P["hoja_visto"]
    piezas = []
    A = d["ancho"]
    H = d["alto"] - (d.get("altura_cajon", P["altura_cajon"]) if d.get("con_persiana") else 0)

    # Marco perimetral (inglete 45º)
    piezas += [_pieza("Marco", sis, col, ref, "Marco horizontal", A, "45/45")] * 2
    piezas += [_pieza("Marco", sis, col, ref, "Marco vertical", H, "45/45")] * 2

    cols = d["columnas"]
    # Montantes verticales entre cuerpos
    for _ in range(len(cols) - 1):
        piezas.append(_pieza("Travesaño / Montante", sis, col, ref, "Montante vertical", H - 2 * mv, "90/90"))

    def junq(w, h, desc):
        if P.get("incluir_junquillo", True) and w > 0 and h > 0:
            piezas.extend([_pieza("Junquillo", sis, col, ref, f"Junquillo {desc} horiz.", w, "45/45")] * 2)
            piezas.extend([_pieza("Junquillo", sis, col, ref, f"Junquillo {desc} vert.", h, "45/45")] * 2)

    for j, c in enumerate(cols):
        dl = mv if j == 0 else mt / 2
        dr = mv if j == len(cols) - 1 else mt / 2
        luz_w = c["ancho"] - dl - dr
        filas = c["filas"]
        for r, f in enumerate(filas):
            dt = mv if r == 0 else mt / 2
            db = mv if r == len(filas) - 1 else mt / 2
            luz_h = f["alto"] - dt - db
            if r < len(filas) - 1:
                piezas.append(_pieza("Travesaño / Montante", sis, col, ref, "Travesaño horizontal", luz_w, "90/90"))
            t = f.get("tipo", "Fijo")
            if t in ("Fijo", "Panel ciego"):
                junq(luz_w, luz_h, "fijo" if t == "Fijo" else "panel")
            elif t == "Corredera":
                n = max(2, int(f.get("num_hojas", 2)))
                hw = (luz_w + (n - 1) * P["cruce_corredera"]) / n
                hh = luz_h + 2 * sh
                for _ in range(n):
                    piezas += [_pieza("Hoja", sis, col, ref, "Hoja corredera horiz.", hw, "45/45")] * 2
                    piezas += [_pieza("Hoja", sis, col, ref, "Hoja corredera vert.", hh, "45/45")] * 2
            else:  # Practicable, Abatible, Puerta
                n = max(1, int(f.get("num_hojas", 1)))
                hw = (luz_w + 2 * sh + (n - 1) * P["cruce_central"]) / n
                hh = luz_h + 2 * sh
                etiqueta = {"Practicable": "practicable", "Abatible": "abatible", "Puerta": "puerta"}.get(t, "")
                for _ in range(n):
                    piezas += [_pieza("Hoja", sis, col, ref, f"Hoja {etiqueta} horiz.", hw, "45/45")] * 2
                    piezas += [_pieza("Hoja", sis, col, ref, f"Hoja {etiqueta} vert.", hh, "45/45")] * 2
                    gw, gh = hw - 2 * hv, hh - 2 * hv
                    if f.get("zocalo") or f.get("travesano"):
                        piezas.append(_pieza("Travesaño / Montante", sis, col, ref, "Travesaño de hoja", gw, "90/90"))
                        h_zoc = gh * PARTE_BAJA
                        junq(gw, gh - h_zoc - mt / 2, "vidrio")
                        junq(gw, h_zoc - mt / 2, "zócalo" if f.get("zocalo") else "vidrio bajo")
                    else:
                        junq(gw, gh, "vidrio")
    return [dict(x) for x in piezas]


def despiece_medido(p, ref, P):
    """Despiece con los descuentos de la serie si los hay; si no, el general. Devuelve (piezas, medidas)."""
    clave, A, H, motivo = modulo_series.clave_partida(p, P["altura_cajon"])
    serie = modulo_series.buscar(P.get("series") or [], clave) if clave else None
    if serie is None:
        texto = motivo or "esta serie no tiene descuentos guardados"
        return despiece_partida(p, ref, P), {"comprobada": False, "texto": f"cálculo general: {texto}"}
    ev = modulo_series.evaluar(serie)
    lista = modulo_series.cortes(serie, A, H)
    if lista is None:
        return despiece_partida(p, ref, P), {"comprobada": False, "texto": f"cálculo general: {ev['texto']}"}
    if any(largo <= 0 for _, largo in lista):
        return despiece_partida(p, ref, P), {"comprobada": False,
                                             "texto": "cálculo general: la serie da una pieza sin largo para esta medida"}
    sis, col = p.get("perfil", "Genérico"), p.get("color", "Blanco")
    piezas = []
    for z, largo in lista:
        if z["categoria"] == "Junquillo" and not P.get("incluir_junquillo", True):
            continue
        for _ in range(int(z["uds"])):
            x = _pieza(z["categoria"], sis, col, ref, z["pieza"], largo, z["angulo"])
            x["perfil_ref"] = z.get("perfil_ref") or ""
            piezas.append(x)
    return piezas, {"comprobada": ev["estado"] == "comprobada", "catalogo": ev["estado"] == "catalogo",
                    "texto": f"descuentos de la serie: {ev['texto']}"}


def despiece_presupuesto(partidas, P):
    """Devuelve (piezas_expandidas, despiece_por_partida)."""
    todas, por_partida = [], []
    for i, p in enumerate(partidas, start=1):
        ref = f"V{i}"
        unidad, medidas = despiece_medido(p, ref, P)
        if any(x["largo"] <= 0 for x in unidad):
            unidad = [x for x in unidad if x["largo"] > 0]
            medidas = {"comprobada": False, "texto": "con estas medidas sale alguna pieza sin largo: no se puede fabricar así"}
        cant = int(p.get("cantidad", 1) or 1)
        por_partida.append({"ref": ref, "partida": p, "piezas": unidad, "cantidad": cant, "medidas": medidas})
        for _ in range(cant):
            todas.extend(dict(x) for x in unidad)
    return todas, por_partida


def agrupar_despiece_unidad(piezas):
    """Agrupa piezas idénticas: (cat, desc, largo, angulo) -> uds."""
    out = {}
    for x in piezas:
        k = (x["cat"], x["desc"], x["largo"], x["angulo"])
        out[k] = out.get(k, 0) + 1
    orden = {c: i for i, c in enumerate(CATEGORIAS)}
    return sorted(((k, v) for k, v in out.items()), key=lambda kv: (orden.get(kv[0][0], 9), -kv[0][2]))


# ------------------------------------------------------------------
# 2. OPTIMIZACIÓN 1D (FFD + BFD, se elige la mejor)
# ------------------------------------------------------------------
def _empaquetar(piezas, util, kerf, best_fit):
    barras = []
    for pz in piezas:
        consumo = pz["largo"] + kerf
        elegido, mejor_resto = None, None
        for b in barras:
            resto = util - b["usado"]
            if resto >= pz["largo"]:
                if not best_fit:
                    elegido = b
                    break
                if mejor_resto is None or resto < mejor_resto:
                    elegido, mejor_resto = b, resto
        if elegido is None:
            elegido = {"piezas": [], "usado": 0, "excede": False}
            barras.append(elegido)
        elegido["piezas"].append(pz)
        elegido["usado"] += consumo
    return barras


def optimizar_grupo(piezas, P):
    largo, kerf, desp = P["largo_barra"], P["kerf"], P["despunte"]
    util = largo - 2 * desp
    normales = sorted([p for p in piezas if p["largo"] <= util], key=lambda x: -x["largo"])
    excedidas = [p for p in piezas if p["largo"] > util]
    candidatos = [_empaquetar(normales, util, kerf, False), _empaquetar(normales, util, kerf, True)]

    def clave(bs):
        restos = [util - b["usado"] for b in bs]
        return (len(bs), -max(restos) if restos else 0)
    barras = min(candidatos, key=clave)
    # Mínimo teórico: si no se alcanza, se prueban otros órdenes por si sale una barra menos
    minimo = -(-sum(p["largo"] + kerf for p in normales) // (util + kerf)) if normales else 0
    if len(barras) > minimo and len(normales) <= 400:
        azar = random.Random(1)
        for _ in range(150):
            orden = sorted(normales, key=lambda x: -x["largo"] * azar.uniform(0.8, 1.2))
            otra = _empaquetar(orden, util, kerf, True)
            if clave(otra) < clave(barras):
                barras = otra
                if len(barras) <= minimo:
                    break
    for pz in excedidas:
        barras.append({"piezas": [pz], "usado": pz["largo"], "excede": True})
    for b in barras:
        b["retal"] = max(0, util - b["usado"]) if not b["excede"] else 0
        b["piezas"].sort(key=lambda x: -x["largo"])
    # Barras con más material primero
    barras.sort(key=lambda b: (b["excede"], b["retal"]))
    return barras


def optimizar_presupuesto(partidas, P):
    piezas, por_partida = despiece_presupuesto(partidas, P)
    grupos = {}
    for pz in piezas:
        grupos.setdefault((pz["cat"], pz["sistema"], pz["color"], pz.get("perfil_ref", "")), []).append(pz)
    orden = {c: i for i, c in enumerate(CATEGORIAS)}
    resultado = []
    for (cat, sis, col, pref), lst in sorted(grupos.items(), key=lambda kv: (orden.get(kv[0][0], 9),) + kv[0][1:]):
        barras = optimizar_grupo(lst, P)
        netos = sum(x["largo"] for x in lst) / 1000.0
        brutos = len(barras) * P["largo_barra"] / 1000.0
        resultado.append({
            "cat": cat, "sistema": sis, "color": col, "perfil_ref": pref, "piezas": lst,
            "nombre": f"{sis} · perfil {pref}" if pref else sis, "barras": barras,
            "n_piezas": len(lst), "n_barras": len(barras), "m_netos": netos, "m_brutos": brutos,
            "aprov": (netos / brutos * 100) if brutos else 0,
            "retal_total": sum(b["retal"] for b in barras) / 1000.0,
            "retales_aprov": [b["retal"] for b in barras if b["retal"] >= P["retal_min"]],
            "excede": any(b["excede"] for b in barras),
        })
    de_catalogo = [x["ref"] for x in por_partida if x["medidas"].get("catalogo")]
    sin_comprobar = [x["ref"] for x in por_partida if not x["medidas"]["comprobada"] and x["ref"] not in de_catalogo]
    return {"grupos": resultado, "por_partida": por_partida, "params": dict(P), "sin_comprobar": sin_comprobar,
            "de_catalogo": de_catalogo}


def resumen_por_categoria(opt):
    res = {}
    for g in opt["grupos"]:
        r = res.setdefault(g["cat"], {"m_netos": 0, "m_brutos": 0, "n_barras": 0, "n_piezas": 0, "retal": 0})
        r["m_netos"] += g["m_netos"]
        r["m_brutos"] += g["m_brutos"]
        r["n_barras"] += g["n_barras"]
        r["n_piezas"] += g["n_piezas"]
        r["retal"] += g["retal_total"]
    for r in res.values():
        r["aprov"] = (r["m_netos"] / r["m_brutos"] * 100) if r["m_brutos"] else 0
    return [(c, res[c]) for c in CATEGORIAS if c in res]


# ------------------------------------------------------------------
# 3. CRUCE CON CATÁLOGOS DE PROVEEDORES
# ------------------------------------------------------------------
def _norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


COMODINES = {"", "todos", "todas", "generico", "generica", "cualquiera", "any"}


def buscar_tarifa(proveedor, cat, sistema, color, perfil="", perfiles=()):
    """Devuelve (tarifa, puntuación) más específica o (None, -1).
    Manda la referencia del perfil; una tarifa puesta para otro de los `perfiles` no vale para este."""
    mejor, mejor_p = None, -1
    perfil, perfiles = _norm(perfil), {_norm(x) for x in perfiles} - {""}
    ns, nc = _norm(sistema), _norm(color)
    for t in proveedor.get("tarifas", []):
        if _norm(t.get("categoria")) != _norm(cat):
            continue
        try:
            if float(t.get("precio") or 0) <= 0:
                continue
        except (TypeError, ValueError):
            continue
        ts, tc = _norm(t.get("serie")), _norm(t.get("color"))
        tr = _norm(t.get("referencia"))
        if tr in perfiles and tr != perfil:
            continue
        p = 4 if tr and tr == perfil else 0
        if ts in COMODINES or str(t.get("serie", "")).strip() == "*":
            p += 0
        elif ts and (ts in ns or ns in ts):
            p += 2
        else:
            continue
        if tc in COMODINES or str(t.get("color", "")).strip() == "*":
            p += 0
        elif tc and (tc in nc or nc in tc):
            p += 1
        else:
            continue
        if p > mejor_p:
            mejor, mejor_p = t, p
    return mejor, mejor_p


def coste_grupo(tarifa, grupo, P):
    precio = float(tarifa.get("precio") or 0)
    unidad = str(tarifa.get("unidad", "€/m"))
    if "barra" in unidad.lower():
        return grupo["n_barras"] * precio
    return grupo["m_brutos"] * precio


def comparativa_proveedores(opt, proveedores):
    """Por proveedor: costes por categoría, total, líneas y faltantes."""
    out = []
    for prov in proveedores:
        lineas, por_cat, total, faltan = [], {}, 0.0, 0
        for g in opt["grupos"]:
            t, _ = buscar_tarifa(prov, g["cat"], g["sistema"], g["color"], g["perfil_ref"],
                                 [x["perfil_ref"] for x in opt["grupos"]])
            if t is None:
                faltan += 1
                lineas.append({"grupo": g, "tarifa": None, "importe": None})
                continue
            imp = coste_grupo(t, g, opt["params"])
            total += imp
            por_cat[g["cat"]] = por_cat.get(g["cat"], 0) + imp
            lineas.append({"grupo": g, "tarifa": t, "importe": imp})
        out.append({"proveedor": prov, "nombre": prov.get("nombre", "Proveedor"), "lineas": lineas,
                    "por_cat": por_cat, "total": total, "faltan": faltan,
                    "completo": faltan == 0 and len(opt["grupos"]) > 0})
    completos = [c for c in out if c["completo"]]
    mejor = min(completos, key=lambda c: c["total"]) if completos else None
    for c in out:
        c["es_mejor"] = mejor is not None and c is mejor
    return out


# ------------------------------------------------------------------
# 4. INFORME PDF
# ------------------------------------------------------------------
NAVY = colors.HexColor("#0F172A")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
LINE = colors.HexColor("#E2E8F0")
SOFT = colors.HexColor("#F8FAFC")
GREEN = colors.HexColor("#15803D")
GREEN_BG = colors.HexColor("#DCFCE7")
RED = colors.HexColor("#B91C1C")


def _fmt(n, dec=2):
    s = f"{n:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _eur(n):
    return f"{_fmt(n)} €"


class _CanvasNumerado(rl_canvas.Canvas):
    """Canvas con 'Página X de Y' y cabecera/pie en todas las páginas."""
    meta = {}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._estados = []

    def showPage(self):
        self._estados.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._estados)
        for est in self._estados:
            self.__dict__.update(est)
            self._decorar(total)
            super().showPage()
        super().save()

    def _decorar(self, total):
        w, h = A4
        m = self.meta
        self.saveState()
        # Cabecera fina (a partir de la página 2)
        if self._pageNumber > 1:
            self.setFillColor(NAVY)
            self.rect(0, h - 6, w, 6, stroke=0, fill=1)
            self.setFont("Helvetica-Bold", 8)
            self.setFillColor(NAVY)
            self.drawString(36, h - 24, f"{m.get('empresa', '')}  ·  Informe de optimización de corte")
            self.setFont("Helvetica", 8)
            self.setFillColor(MUTED)
            self.drawRightString(w - 36, h - 24, f"Presupuesto {m.get('n_doc', '')}  ·  {m.get('cliente', '')}"[:90])
            self.setStrokeColor(LINE)
            self.line(36, h - 30, w - 36, h - 30)
        # Pie
        self.setStrokeColor(LINE)
        self.line(36, 34, w - 36, 34)
        self.setFont("Helvetica", 7.5)
        self.setFillColor(MUTED)
        self.drawString(36, 22, "Documento interno de taller y compras — no entregar al cliente")
        self.drawRightString(w - 36, 22, f"Página {self._pageNumber} de {total}")
        self.restoreState()


def _dibujo_barra(barra, largo_total, P, ancho_pt, etiqueta, veces):
    alto_barra = 22
    h = alto_barra + 16
    dw = Drawing(ancho_pt, h)
    x_lab = 46
    bar_w = ancho_pt - x_lab - 4
    esc = bar_w / float(largo_total)
    y = 12
    # Etiqueta
    dw.add(String(0, y + 8, etiqueta, fontName="Helvetica-Bold", fontSize=8.5, fillColor=NAVY))
    if veces > 1:
        dw.add(String(0, y - 2, f"x {veces} barras", fontName="Helvetica", fontSize=7, fillColor=MUTED))
    # Fondo de barra
    dw.add(Rect(x_lab, y, bar_w, alto_barra, fillColor=colors.HexColor("#F1F5F9"),
                strokeColor=colors.HexColor("#94A3B8"), strokeWidth=0.6))
    x = x_lab + P["despunte"] * esc
    # Despunte inicial
    dw.add(Rect(x_lab, y, P["despunte"] * esc, alto_barra, fillColor=colors.HexColor("#CBD5E1"),
                strokeColor=None))
    for pz in barra["piezas"]:
        borde, fondo = COLOR_CAT.get(pz["cat"], ("#334155", "#E2E8F0"))
        w = pz["largo"] * esc
        dw.add(Rect(x, y, w, alto_barra, fillColor=colors.HexColor(fondo),
                    strokeColor=colors.HexColor(borde), strokeWidth=0.8))
        # Marcas de inglete 45º
        if pz["angulo"] == "45/45" and w > 10:
            dw.add(Line(x, y, x + 4, y + alto_barra, strokeColor=colors.HexColor(borde), strokeWidth=0.5))
            dw.add(Line(x + w, y, x + w - 4, y + alto_barra, strokeColor=colors.HexColor(borde), strokeWidth=0.5))
        txt = f"{pz['largo']}"
        if w > 34:
            dw.add(String(x + w / 2, y + 12, txt, fontName="Helvetica-Bold", fontSize=7.5,
                          fillColor=colors.HexColor(borde), textAnchor="middle"))
            if w > 26:
                dw.add(String(x + w / 2, y + 3.5, pz["ref"], fontName="Helvetica", fontSize=6,
                              fillColor=SLATE, textAnchor="middle"))
        elif w > 16:
            dw.add(String(x + w / 2, y + 8, txt, fontName="Helvetica", fontSize=5.5,
                          fillColor=colors.HexColor(borde), textAnchor="middle"))
        x += w + P["kerf"] * esc
    # Retal
    if barra["retal"] > 0:
        rw = barra["retal"] * esc
        aprovechable = barra["retal"] >= P["retal_min"]
        col_r = colors.HexColor("#16A34A") if aprovechable else colors.HexColor("#94A3B8")
        if rw > 3:
            for k in range(0, int(rw), 5):
                xx = x + k
                dw.add(Line(xx, y, min(xx + 6, x + rw), y + alto_barra, strokeColor=col_r, strokeWidth=0.35))
        if rw > 40:
            dw.add(String(x + rw / 2, y + 8, f"Retal {barra['retal']}", fontName="Helvetica-Bold",
                          fontSize=6.5, fillColor=col_r, textAnchor="middle"))
    if barra.get("excede"):
        dw.add(String(x_lab + bar_w, y + alto_barra + 3, "¡PIEZA MAYOR QUE LA BARRA!", fontName="Helvetica-Bold",
                      fontSize=7, fillColor=RED, textAnchor="end"))
    # Uso de la barra
    usado = sum(p["largo"] for p in barra["piezas"])
    pct = usado / float(largo_total) * 100
    dw.add(String(x_lab + bar_w, y - 9, f"Usado {_fmt(usado / 1000, 3)} m  ·  {_fmt(pct, 1)} %",
                  fontName="Helvetica", fontSize=6.5, fillColor=MUTED, textAnchor="end"))
    return dw


def _leyenda(ancho_pt):
    dw = Drawing(ancho_pt, 14)
    x = 0
    for cat in CATEGORIAS:
        borde, fondo = COLOR_CAT[cat]
        dw.add(Rect(x, 2, 10, 9, fillColor=colors.HexColor(fondo), strokeColor=colors.HexColor(borde), strokeWidth=0.8))
        dw.add(String(x + 14, 3.5, cat, fontName="Helvetica", fontSize=7.5, fillColor=SLATE))
        x += 30 + len(cat) * 4.2
    dw.add(Rect(x, 2, 10, 9, fillColor=colors.HexColor("#CBD5E1"), strokeColor=None))
    dw.add(String(x + 14, 3.5, "Despunte", fontName="Helvetica", fontSize=7.5, fillColor=SLATE))
    x += 62
    dw.add(Line(x, 2, x + 8, 11, strokeColor=colors.HexColor("#16A34A"), strokeWidth=0.8))
    dw.add(Line(x + 4, 2, x + 10, 9, strokeColor=colors.HexColor("#16A34A"), strokeWidth=0.8))
    dw.add(String(x + 14, 3.5, "Retal aprovechable", fontName="Helvetica", fontSize=7.5, fillColor=SLATE))
    return dw


def generar_pdf_optimizacion(datos_factura, partidas, opt, comparativa, base_imponible, logo_path=None):
    meta = {"empresa": datos_factura.get("emisor_nombre", ""), "n_doc": datos_factura.get("n_factura", ""),
            "cliente": datos_factura.get("cliente_nombre", "")}
    comparativa = [{**cp, "nombre": cp["nombre"][:28]} for cp in comparativa]
    datos_factura, partidas, opt, comparativa = (escapar(x) for x in (datos_factura, partidas, opt, comparativa))
    base_imponible = float(base_imponible or 0)
    buf = io.BytesIO()
    W = A4[0] - 72
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=42, bottomMargin=46,
                            title=f"Optimización {datos_factura.get('n_factura', '')}",
                            author=datos_factura.get("emisor_nombre", ""))
    P = opt["params"]

    st_h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=NAVY)
    st_h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=NAVY,
                           spaceBefore=14, spaceAfter=6)
    st_h3 = ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=9.5, leading=12, textColor=NAVY,
                           spaceBefore=8, spaceAfter=4)
    st_txt = ParagraphStyle("t", fontName="Helvetica", fontSize=8.5, leading=11.5, textColor=SLATE)
    st_small = ParagraphStyle("s", fontName="Helvetica", fontSize=7.5, leading=10, textColor=MUTED)
    st_c = ParagraphStyle("c", fontName="Helvetica", fontSize=8, leading=10, textColor=SLATE)
    st_cb = ParagraphStyle("cb", parent=st_c, fontName="Helvetica-Bold", textColor=NAVY)
    st_hd = ParagraphStyle("hd", fontName="Helvetica-Bold", fontSize=7.8, leading=10, textColor=colors.white)
    st_kpi_v = ParagraphStyle("kv", fontName="Helvetica-Bold", fontSize=14, leading=17, textColor=NAVY, alignment=1)
    st_kpi_l = ParagraphStyle("kl", fontName="Helvetica", fontSize=7, leading=9, textColor=MUTED, alignment=1)

    def hd(t, align=0):
        return Paragraph(t, ParagraphStyle("hdx", parent=st_hd, alignment=align))

    def c(t, align=0, bold=False):
        return Paragraph(str(t), ParagraphStyle("cx", parent=st_cb if bold else st_c, alignment=align))

    def tabla_base(data, widths, zebra=True, total_row=False):
        t = Table(data, colWidths=widths, repeatRows=1)
        s = [("BACKGROUND", (0, 0), (-1, 0), NAVY),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
             ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5)]
        if zebra:
            for i in range(1, len(data)):
                if i % 2 == 0:
                    s.append(("BACKGROUND", (0, i), (-1, i), SOFT))
        if total_row:
            s += [("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                  ("LINEABOVE", (0, -1), (-1, -1), 1, NAVY)]
        t.setStyle(TableStyle(s))
        return t

    story = []
    # ---------------- PORTADA / CABECERA
    if logo_path and os.path.exists(logo_path):
        try:
            logo = RLImage(logo_path, width=130, height=72)
        except Exception:
            logo = Paragraph(f"<b>{datos_factura.get('emisor_nombre', '')}</b>", st_h1)
    else:
        logo = Paragraph(f"<b>{datos_factura.get('emisor_nombre', '')}</b>", st_h1)
    n_vent = sum(int(p.get("cantidad", 1) or 1) for p in partidas)
    info = Paragraph(
        f"<font size='14'><b>INFORME DE OPTIMIZACIÓN</b></font><br/>"
        f"<font size='9.5' color='#334155'><b>Corte de perfilería y costes por proveedor</b></font><br/><br/>"
        f"<b>Presupuesto:</b> {datos_factura.get('n_factura', '')}<br/>"
        f"<b>Cliente:</b> {datos_factura.get('cliente_nombre', '') or '—'}<br/>"
        f"<b>Fecha del informe:</b> {date.today().strftime('%d/%m/%Y')}<br/>"
        f"<b>Partidas / unidades:</b> {len(partidas)} / {n_vent}",
        ParagraphStyle("inf", parent=st_txt, alignment=2, leading=12.5, textColor=NAVY))
    th = Table([[logo, info]], colWidths=[W * 0.45, W * 0.55])
    th.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story += [th, Spacer(1, 8)]
    # Banda de parámetros
    par = Paragraph(
        f"<b>Parámetros de corte:</b> barra comercial {_fmt(P['largo_barra'], 0)} mm  ·  disco {P['kerf']} mm  ·  "
        f"despunte {P['despunte']} mm por extremo  ·  retal aprovechable desde {P['retal_min']} mm  ·  "
        f"marco visto {P['marco_visto']} mm  ·  montante {P['montante_visto']} mm",
        ParagraphStyle("par", parent=st_small, textColor=colors.white, leading=10.5))
    tb = Table([[par]], colWidths=[W])
    tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story += [tb, Spacer(1, 12)]

    def aviso_medidas():
        refs, cat = opt["sin_comprobar"], opt["de_catalogo"]
        prueba = (f"<b>{', '.join(cat)}: medidas del catálogo del fabricante, sin comprobar en el taller.</b> "
                  "Cortad y montad antes una ventana de prueba.") if cat else ""
        if not refs and cat:
            txt, fondo, borde = prueba, colors.HexColor("#FEF3C7"), colors.HexColor("#92400E")
        elif refs:
            txt, fondo, borde = (f"<b>MEDIDAS ORIENTATIVAS: NO CORTAR {', '.join(refs)}</b> sin repasarlas a mano. "
                                 "Su serie no está comprobada con ventanas ya fabricadas." + (f"<br/>{prueba}" if cat else ""),
                                 colors.HexColor("#FEE2E2"), RED)
        else:
            txt, fondo, borde = ("<b>Medidas de series comprobadas</b> con ventanas ya fabricadas en el taller.",
                                 GREEN_BG, GREEN)
        t = Table([[Paragraph(txt, ParagraphStyle("av", parent=st_txt, textColor=borde))]], colWidths=[W])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), fondo), ("BOX", (0, 0), (-1, -1), 1, borde),
                               ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 5),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        return [t, Spacer(1, 8)]

    story += aviso_medidas()

    # ---------------- KPIs
    resumen = resumen_por_categoria(opt)
    rc = dict(resumen)
    tot_net = sum(r["m_netos"] for _, r in resumen)
    tot_bru = sum(r["m_brutos"] for _, r in resumen)
    tot_bar = sum(r["n_barras"] for _, r in resumen)
    kpis = []
    for cat, etiqueta in (("Marco", "MARCO"), ("Hoja", "HOJA")):
        r = rc.get(cat, {"m_netos": 0, "n_barras": 0})
        kpis.append((f"{_fmt(r['m_netos'])} m", f"{etiqueta} · metros netos", COLOR_CAT[cat][0]))
        kpis.append((f"{r['n_barras']}", f"{etiqueta} · barras de {P['largo_barra'] / 1000:g} m", COLOR_CAT[cat][0]))
    kpis.append((f"{_fmt((tot_net / tot_bru * 100) if tot_bru else 0, 1)} %", "APROVECHAMIENTO GLOBAL", "#15803D"))
    celdas = []
    for v, l, colr in kpis:
        celdas.append([Paragraph(f"<font color='{colr}'>{v}</font>", st_kpi_v), Paragraph(l, st_kpi_l)])
    kt = Table([[Table([[a], [b]], colWidths=[W / 5 - 6]) for a, b in celdas]], colWidths=[W / 5] * 5)
    ks = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
    for i in range(5):
        ks += [("BOX", (i, 0), (i, 0), 0.8, LINE), ("BACKGROUND", (i, 0), (i, 0), SOFT),
               ("TOPPADDING", (i, 0), (i, 0), 7), ("BOTTOMPADDING", (i, 0), (i, 0), 7)]
    kt.setStyle(TableStyle(ks))
    story += [kt]

    # ---------------- 1. RESUMEN POR TIPO
    story.append(Paragraph("1. Resumen de perfilería por tipo", st_h2))
    data = [[hd("Tipo de perfil"), hd("Piezas", 2), hd("Metros netos", 2), hd("Barras", 2),
             hd("Metros brutos", 2), hd("Retal total", 2), hd("Aprovech.", 2)]]
    for cat, r in resumen:
        data.append([c(f"<font color='{COLOR_CAT[cat][0]}'><font size='11'>•</font></font>  <b>{cat}</b>"), c(r["n_piezas"], 2),
                     c(f"{_fmt(r['m_netos'])} m", 2), c(r["n_barras"], 2), c(f"{_fmt(r['m_brutos'])} m", 2),
                     c(f"{_fmt(r['retal'])} m", 2), c(f"{_fmt(r['aprov'], 1)} %", 2, True)])
    data.append([c("TOTAL", bold=True), c(sum(r["n_piezas"] for _, r in resumen), 2, True),
                 c(f"{_fmt(tot_net)} m", 2, True), c(tot_bar, 2, True), c(f"{_fmt(tot_bru)} m", 2, True),
                 c(f"{_fmt(sum(r['retal'] for _, r in resumen))} m", 2, True),
                 c(f"{_fmt((tot_net / tot_bru * 100) if tot_bru else 0, 1)} %", 2, True)])
    story.append(tabla_base(data, [W * .25, W * .1, W * .14, W * .1, W * .14, W * .13, W * .14], total_row=True))

    # Detalle por sistema y acabado
    story.append(Paragraph("Detalle por sistema y acabado (pedido de barras)", st_h3))
    data = [[hd("Tipo"), hd("Sistema / serie"), hd("Acabado"), hd("Piezas", 2), hd("m netos", 2),
             hd("Barras", 2), hd("Aprov.", 2)]]
    for g in opt["grupos"]:
        data.append([c(f"<font color='{COLOR_CAT[g['cat']][0]}'><b>{g['cat']}</b></font>"), c(g["nombre"]),
                     c(g["color"]), c(g["n_piezas"], 2), c(_fmt(g["m_netos"]), 2), c(f"<b>{g['n_barras']}</b>", 2),
                     c(f"{_fmt(g['aprov'], 1)} %", 2)])
    story.append(tabla_base(data, [W * .17, W * .33, W * .18, W * .08, W * .09, W * .07, W * .08]))
    if any(g["excede"] for g in opt["grupos"]):
        story.append(Spacer(1, 4))
        story.append(Paragraph("<font color='#B91C1C'><b>Atención:</b> hay piezas más largas que la barra comercial. "
                               "Revise medidas o utilice barras de mayor longitud.</font>", st_txt))

    # ---------------- 2. COMPARATIVA PROVEEDORES
    story.append(CondPageBreak(160))
    story.append(Paragraph("2. Comparativa de costes de perfilería por proveedor", st_h2))
    if not comparativa:
        story.append(Paragraph("No hay catálogos de proveedores cargados. Añádelos en la pestaña "
                               "<b>Tarifas</b> para obtener el presupuesto de gasto.", st_txt))
    else:
        n = len(comparativa)
        wcat = W * 0.26
        wprov = (W - wcat) / n
        data = [[hd("Concepto")] + [hd(cp["nombre"], 2) for cp in comparativa]]
        cats_presentes = [cat for cat, _ in resumen]
        for cat in cats_presentes:
            fila = [c(f"<font color='{COLOR_CAT[cat][0]}'><font size='11'>•</font></font>  {cat}")]
            for cp in comparativa:
                v = cp["por_cat"].get(cat)
                fila.append(c(_eur(v) if v is not None else "<font color='#B91C1C'>sin tarifa</font>", 2))
            data.append(fila)
        fila_tot = [c("TOTAL PERFILERÍA", bold=True)]
        for cp in comparativa:
            txt = _eur(cp["total"])
            if not cp["completo"]:
                txt += f"<br/><font size='6.5' color='#B91C1C'>incompleto ({cp['faltan']} sin precio)</font>"
            elif cp["es_mejor"]:
                txt += "<br/><font size='6.5' color='#15803D'>OPCIÓN MÁS ECONÓMICA</font>"
            fila_tot.append(c(txt, 2, True))
        data.append(fila_tot)
        if base_imponible and base_imponible > 0:
            fila_p = [c("Peso sobre la venta (base imp.)")]
            for cp in comparativa:
                fila_p.append(c(f"{_fmt(cp['total'] / base_imponible * 100, 1)} %" if cp["total"] else "—", 2))
            data.append(fila_p)
        t = tabla_base(data, [wcat] + [wprov] * n, zebra=False)
        idx_tot = 1 + len(cats_presentes)
        estilos = [("BACKGROUND", (0, idx_tot), (-1, idx_tot), colors.HexColor("#E2E8F0")),
                   ("LINEABOVE", (0, idx_tot), (-1, idx_tot), 1, NAVY)]
        for i, cp in enumerate(comparativa, start=1):
            if cp["es_mejor"]:
                estilos += [("BACKGROUND", (i, 1), (i, -1), GREEN_BG), ("BOX", (i, 0), (i, -1), 1.2, GREEN)]
        t.setStyle(TableStyle(estilos))
        story.append(t)
        mejores = [cp for cp in comparativa if cp["es_mejor"]]
        if mejores and base_imponible:
            m = mejores[0]
            story.append(Spacer(1, 5))
            story.append(Paragraph(
                f"Con <b>{m['nombre']}</b> la perfilería cuesta <b>{_eur(m['total'])}</b>, el "
                f"{_fmt(m['total'] / base_imponible * 100, 1)} % de la base imponible del presupuesto "
                f"({_eur(base_imponible)}). Importes calculados sobre barras completas, sin IVA.", st_small))
        else:
            story.append(Spacer(1, 5))
            story.append(Paragraph("Importes calculados sobre barras completas (metros brutos), sin IVA.", st_small))

        # Lista de precios por proveedor
        story.append(Paragraph("3. Lista de precios aplicada por proveedor", st_h2))
        for cp in comparativa:
            bloque = []
            etiqueta = cp["nombre"] + ("   — opción más económica" if cp["es_mejor"] else "")
            bloque.append(Paragraph(etiqueta, ParagraphStyle(
                "pv", parent=st_h3, textColor=GREEN if cp["es_mejor"] else NAVY)))
            data = [[hd("Tipo"), hd("Sistema / acabado del presupuesto"), hd("Tarifa aplicada"),
                     hd("Precio", 2), hd("Cantidad", 2), hd("Importe", 2)]]
            for ln in cp["lineas"]:
                g, t_ = ln["grupo"], ln["tarifa"]
                if t_ is None:
                    data.append([c(g["cat"]), c(f"{g['nombre']}<br/><font color='#64748B'>{g['color']}</font>"),
                                 c("<font color='#B91C1C'>Sin tarifa en catálogo</font>"), c("—", 2),
                                 c(f"{g['n_barras']} barras", 2), c("—", 2)])
                    continue
                es_barra = "barra" in str(t_.get("unidad", "")).lower()
                ref = f" · Ref. {t_.get('referencia')}" if t_.get("referencia") else ""
                desc_t = f"{t_.get('serie') or 'Genérica'} · {t_.get('color') or 'Todos'}{ref}"
                cantidad = f"{g['n_barras']} barras" if es_barra else f"{_fmt(g['m_brutos'])} m"
                data.append([c(g["cat"]), c(f"{g['nombre']}<br/><font color='#64748B'>{g['color']}</font>"),
                             c(desc_t), c(f"{_fmt(float(t_.get('precio') or 0))} {t_.get('unidad', '€/m')}", 2),
                             c(cantidad, 2), c(_eur(ln["importe"]), 2, True)])
            data.append([c("Total", bold=True), c(""), c(""), c(""), c(""), c(_eur(cp["total"]), 2, True)])
            bloque.append(tabla_base(data, [W * .14, W * .30, W * .24, W * .11, W * .10, W * .11], total_row=True))
            bloque.append(Spacer(1, 6))
            story.append(KeepTogether(bloque))

    # ---------------- DESPIECE POR PARTIDA
    sec = 4 if comparativa else 3
    story.append(CondPageBreak(200))
    story.append(Paragraph(f"{sec}. Despiece por partida (medidas de corte)", st_h2))
    story.append(Paragraph("Longitudes exteriores en mm. Corte 45/45 = inglete en ambos extremos; 90/90 = corte recto. "
                           "Unidades por ventana; el total multiplica por la cantidad.", st_small))
    story.append(Spacer(1, 4))
    for pp in opt["por_partida"]:
        p = pp["partida"]
        cab = Paragraph(f"<b>{pp['ref']}</b> — {p.get('concepto', '')}  ·  {int(p.get('ancho', 0))} x "
                        f"{int(p.get('alto', 0))} mm  ·  {p.get('perfil', '')}  ·  {p.get('color', '')}  ·  "
                        f"<b>Cantidad: {pp['cantidad']}</b><br/><font color='{'#15803D' if pp['medidas']['comprobada'] else '#92400E' if pp['medidas'].get('catalogo') else '#B91C1C'}'>"
                        f"{pp['medidas']['texto']}</font>", st_txt)
        data = [[hd("Tipo"), hd("Pieza"), hd("Longitud", 2), hd("Corte", 1), hd("Ud/ventana", 2), hd("Total uds", 2)]]
        for (cat, desc, largo, ang), uds in agrupar_despiece_unidad(pp["piezas"]):
            data.append([c(f"<font color='{COLOR_CAT[cat][0]}'><font size='11'>•</font></font> {cat}"), c(desc), c(f"<b>{largo}</b>", 2),
                         c(ang, 1), c(uds, 2), c(uds * pp["cantidad"], 2, True)])
        story.append(KeepTogether([cab, Spacer(1, 3),
                                   tabla_base(data, [W * .22, W * .34, W * .12, W * .1, W * .11, W * .11]),
                                   Spacer(1, 8)]))

    # ---------------- PLAN DE CORTE
    story.append(CondPageBreak(220))
    story.append(Paragraph(f"{sec + 1}. Plan de corte barra a barra", st_h2))
    story += aviso_medidas()
    story.append(_leyenda(W))
    story.append(Spacer(1, 4))
    for g in opt["grupos"]:
        borde, _ = COLOR_CAT.get(g["cat"], ("#334155", ""))
        cab = Paragraph(
            f"<font color='{borde}'><b>{g['cat'].upper()}</b></font>  ·  {g['nombre']}  ·  {g['color']}  —  "
            f"{g['n_barras']} barras  ·  {_fmt(g['m_netos'])} m netos  ·  aprovechamiento {_fmt(g['aprov'], 1)} %",
            st_h3)
        # Agrupar barras idénticas
        patrones = []
        for b in g["barras"]:
            firma = (tuple((p["largo"], p["ref"], p["cat"]) for p in b["piezas"]), b.get("excede", False))
            for pt in patrones:
                if pt["firma"] == firma:
                    pt["veces"] += 1
                    break
            else:
                patrones.append({"firma": firma, "barra": b, "veces": 1})
        elementos = []
        n_b = 1
        for pt in patrones:
            etiqueta = f"B{n_b}" if pt["veces"] == 1 else f"B{n_b}-{n_b + pt['veces'] - 1}"
            elementos.append(_dibujo_barra(pt["barra"], P["largo_barra"], P, W, etiqueta, pt["veces"]))
            n_b += pt["veces"]
        story.append(KeepTogether([cab] + elementos[:3]))
        story.extend(elementos[3:])
        retales = g["retales_aprov"]
        if retales:
            story.append(Paragraph(f"Retales aprovechables a almacén: {', '.join(str(r) + ' mm' for r in sorted(retales, reverse=True))}",
                                   st_small))
        story.append(Spacer(1, 6))

    # Una clase por documento: con dos usuarios a la vez no se mezclan las cabeceras
    doc.build(story, canvasmaker=type("Canvas", (_CanvasNumerado,), {"meta": meta}))
    buf.seek(0)
    return buf.getvalue()
