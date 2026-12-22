# -*- coding: utf-8 -*-
"""Descuentos de corte por serie, sacados de ventanas ya fabricadas y comprobados contra ellas.

Cada pieza se corta a: (Ancho o Alto) / divisor + ajuste. El ajuste lo escribe el taller o se
calcula con las ventanas reales. El Alto es siempre sin el cajón de la persiana.
"""
import re
import unicodedata
import uuid
from statistics import median

import modulo_datos
from catalogo_series import series_de_catalogo
from modulo_iwindoor import diseno_de_partida

TOLERANCIA = 1       # mm
MIN_MEDIDAS = 3      # ventanas de medidas distintas
MIN_ACIERTO = 0.9


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def cargar_series():
    """Las del taller y, detrás, las de catálogo que el taller no haya cambiado."""
    propias = modulo_datos.leer_json("series.json", [])
    return propias + [s for s in series_de_catalogo() if buscar(propias, clave_serie(s)) is None]


def guardar_series(series):
    de_fabrica = series_de_catalogo()
    modulo_datos.guardar_json("series.json", [s for s in series if s not in de_fabrica])


def _pz(nombre, cat, base, divisor, uds, angulo="45/45"):
    return {"id": uuid.uuid4().hex[:8], "pieza": nombre, "categoria": cat, "base": base, "divisor": divisor,
            "uds": uds, "angulo": angulo, "perfil_ref": "", "ajuste": None}


def nueva_serie(perfil, tipo, hojas, variante=False):
    """Plantilla de piezas SIN descuentos: los pone el taller."""
    piezas = [_pz("Marco horizontal", "Marco", "Ancho", 1, 2), _pz("Marco vertical", "Marco", "Alto", 1, 2)]
    n = 1 if tipo in ("Fijo", "Panel ciego") else hojas
    if tipo not in ("Fijo", "Panel ciego"):
        piezas += [_pz("Hoja horizontal", "Hoja", "Ancho", n, 2 * n), _pz("Hoja vertical", "Hoja", "Alto", 1, 2 * n)]
    piezas += [_pz("Junquillo horizontal", "Junquillo", "Ancho", n, 2 * n),
               _pz("Junquillo vertical", "Junquillo", "Alto", 1, 2 * n)]
    return {"id": uuid.uuid4().hex[:8], "perfil": perfil, "tipo": tipo, "hojas": hojas,
            "variante": bool(variante), "piezas": piezas, "ventanas": []}


def nombre_serie(s):
    extra = " con zócalo o travesaño" if s.get("variante") else ""
    return f"{s['perfil']}, {s['tipo'].lower()} de {s['hojas']} hoja{'s' if int(s['hojas']) > 1 else ''}{extra}"


def clave_partida(p, altura_cajon=180):
    """((perfil, tipo, hojas, variante), ancho, alto, None) o (None, ancho, alto, motivo)."""
    d = diseno_de_partida(p, altura_cajon)
    A = d["ancho"]
    H = d["alto"] - (d.get("altura_cajon", altura_cajon) if d.get("con_persiana") else 0)
    if len(d["columnas"]) != 1 or len(d["columnas"][0]["filas"]) != 1:
        return None, A, H, "tiene varios cuerpos"
    f = d["columnas"][0]["filas"][0]
    if d["columnas"][0]["ancho"] != A or f["alto"] != H:
        return None, A, H, "las medidas de los huecos no suman el total"
    if "Fija" in (f.get("orientaciones") or []):
        return None, A, H, "lleva una hoja fija"
    tipo = f.get("tipo", "Fijo")
    hojas = {"Fijo": 1, "Panel ciego": 1, "Corredera": max(2, int(f.get("num_hojas") or 2))}.get(
        tipo, max(1, int(f.get("num_hojas") or 1)))
    variante = bool(f.get("zocalo") or f.get("travesano"))
    return (norm(p.get("perfil")), tipo, hojas, variante), A, H, None


def clave_serie(s):
    return (norm(s["perfil"]), {"Balconera": "Puerta"}.get(s["tipo"], s["tipo"]), int(s["hojas"]), bool(s.get("variante")))


def buscar(series, clave):
    for s in series:
        if clave_serie(s) == clave:
            return s
    return None


def _base(pz, ancho, alto):
    return (ancho if pz["base"] == "Ancho" else alto) / float(pz["divisor"])


def ajustes(serie, sin_medida=None):
    """Ajuste de cada pieza: el escrito a mano o la mediana de las ventanas reales."""
    out = {}
    for pz in serie["piezas"]:
        if pz.get("ajuste") is not None:
            out[pz["id"]] = float(pz["ajuste"])
            continue
        v = [w["medidas"][pz["id"]] - _base(pz, w["ancho"], w["alto"]) for w in serie["ventanas"]
             if w["medidas"].get(pz["id"]) is not None and (w["ancho"], w["alto"]) != sin_medida]
        out[pz["id"]] = median(v) if v else None
    return out


def evaluar(serie):
    """Comprueba cada ventana con los descuentos sacados de LAS DEMÁS (o los escritos a mano)."""
    filas, aciertos = [], 0
    completas = [w for w in serie["ventanas"]
                 if serie["piezas"] and all(w["medidas"].get(z["id"]) is not None for z in serie["piezas"])]
    for w in completas:
        aj = ajustes(serie, (w["ancho"], w["alto"]))
        difs = {z["id"]: (None if aj[z["id"]] is None else
                             round(_base(z, w["ancho"], w["alto"]) + aj[z["id"]] - w["medidas"][z["id"]], 1))
                for z in serie["piezas"]}
        ok = all(x is not None and abs(x) <= TOLERANCIA for x in difs.values())
        aciertos += ok
        nombres = [z["pieza"] for z in serie["piezas"]]
        filas.append({"ventana": w, "ok": ok, "diferencias": {
            n if nombres.count(n) == 1 else f"{n} ({nombres[:i].count(n) + 1})": x
            for i, (n, x) in enumerate(zip(nombres, difs.values()))}})
    n = len(completas)
    medidas = {(w["ancho"], w["alto"]) for w in completas}
    if serie.get("fuente") and aciertos < n and n < MIN_MEDIDAS:
        estado, texto = "falla", f"el {serie['fuente']} no coincide con {n - aciertos} de {n} ventanas reales (±{TOLERANCIA} mm)"
    elif serie.get("fuente") and len(medidas) < MIN_MEDIDAS:
        estado, texto = "catalogo", f"{serie['fuente']}. Sin comprobar en el taller: haced antes una ventana de prueba"
    elif len(medidas) < MIN_MEDIDAS or len({a for a, _ in medidas}) < 2 or len({h for _, h in medidas}) < 2:
        estado, texto = "pendiente", (f"faltan ventanas: hay {len(medidas)} de medidas distintas y hacen falta al menos "
                                      f"{MIN_MEDIDAS}, cambiando ancho y alto")
    elif aciertos / n >= MIN_ACIERTO:
        estado, texto = "comprobada", f"acierta {aciertos} de {n} ventanas reales (±{TOLERANCIA} mm)"
    else:
        estado, texto = "falla", f"solo acierta {aciertos} de {n} ventanas reales (±{TOLERANCIA} mm)"
    return {"estado": estado, "texto": texto, "aciertos": aciertos, "n": n, "filas": filas,
            "ajustes": ajustes(serie), "incompletas": len(serie["ventanas"]) - n}


def cortes(serie, ancho, alto):
    """Lista (pieza, largo) o None si a alguna pieza le falta el descuento."""
    aj = ajustes(serie)
    if not serie["piezas"] or any(v is None for v in aj.values()):
        return None
    return [(z, _base(z, ancho, alto) + aj[z["id"]]) for z in serie["piezas"]]
