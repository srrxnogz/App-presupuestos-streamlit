# -*- coding: utf-8 -*-
"""Medidas de corte publicadas por el fabricante. NO están comprobadas en el taller.

Fuente: catálogos de perfiles de Simer (simer-sa.es, catálogo, descargas), leídos el 22-dic-2026.
El propio catálogo avisa: «medidas orientativas, no absolutas; se recomienda hacer las comprobaciones pertinentes».
Solo perfiles de aluminio: los de PVC (P6916, P6917, P-7514) y las juntas no están.

Erratas corregidas: serie 6500, cerco perimetral con hojas a testa (página 02.05).
- 2 hojas: pone (L-49,2)/4 y es (L-49,2)/2. Cotas del dibujo: L - 2 x 48,3 + 2 x 23,7 = L-49,2 entre las 2 hojas.
- 4 hojas: pone 8 centrales y 12 horizontales, que son las unidades de 6 hojas (página 02.06); son 4 y 8, como en
  la 02.01. El largo sí cuadra: L - 2 x 48,3 + 4 x 23,7 - 33,6 = L-35,4 entre las 4 hojas.
"""
import re

A, B = "45/45", "90/90"

# nombre: (página, hojas, [(pieza, tipo, unidades, fórmula, corte, referencia)])
_T = [
    ("Simer 5000 C.22 a testa", "serie 5000, página 02.02", 2, [
        ("Cerco inferior", "Marco", 1, "L-43", B, "5003"), ("Cerco superior", "Marco", 1, "L-43", B, "5001"),
        ("Cerco lateral", "Marco", 2, "H", B, "5002"), ("Hoja vertical", "Hoja", 2, "H-60", B, "5005"),
        ("Hoja horizontal", "Hoja", 4, "(L-33)/2", B, "5006"), ("Hoja central", "Hoja", 2, "H-60", B, "5007")]),
    ("Simer 5000 C.22 cerco perimetral", "serie 5000, página 02.04", 2, [
        ("Cerco vertical", "Marco", 2, "H", A, "5020"), ("Cerco horizontal", "Marco", 2, "L", A, "5020"),
        ("Hoja vertical", "Hoja", 2, "H-83", B, "5005"), ("Hoja horizontal", "Hoja", 4, "(L-69)/2", B, "5006"),
        ("Hoja central", "Hoja", 2, "H-83", B, "5007")]),
    *[("Simer 6500 C.19 a testa", "serie 6500, página 02.01", n, [
        ("Cerco inferior", "Marco", 1, "L-47", B, "6543"), ("Cerco superior", "Marco", 1, "L-47", B, "6541"),
        ("Cerco lateral", "Marco", 2, "H", B, "6542"), ("Hoja vertical", "Hoja", v, "H-61", B, "6509"),
        ("Hoja horizontal", "Hoja", 2 * n, ancho, B, "6507"), ("Hoja central", "Hoja", c, "H-61", B, "6508"),
        *([("Acople de hojas", "Hoja", 1, "H-61", B, "6516")] if n == 4 else []),
        ("Tapa", "Marco", 2, "H-41", B, "6518/6554")])
      for n, v, c, ancho in ((2, 2, 2, "(L-35.2)/2"), (3, 2, 4, "(L+12.2)/3"), (4, 4, 4, "(L-22.4)/4"))],
    *[("Simer 6500 C.19 perimetral", "serie 6500, página 02.03", n, [
        ("Cerco vertical", "Marco", 2, "H", A, "6567"), ("Cerco horizontal", "Marco", 2, "L", A, "6567"),
        ("Hoja vertical", "Hoja", 2 * n, "H-68", A, "6561"), ("Hoja horizontal", "Hoja", 2 * n, ancho, A, "6561"),
        ("Enganche", "Hoja", e, "H-68", B, "6559"),
        *([("Acople de hojas", "Hoja", 1, "H-68", B, "6564")] if n == 4 else [])])
      for n, e, ancho in ((2, 2, "(L-8.5)/2"), (3, 4, "(L+51)/3"), (4, 4, "(L+48.4)/4"))],
    *[("Simer 6500 C.19 cerco perimetral y hoja a testa", f"serie 6500, página 02.05{nota}", n, [
        ("Cerco vertical", "Marco", 2, "H", A, "6567"), ("Cerco horizontal", "Marco", 2, "L", A, "6567"),
        ("Hoja lateral", "Hoja", v, "H-68", B, "6539"), ("Hoja central", "Hoja", c, "H-68", B, "6538"),
        ("Hoja horizontal", "Hoja", 2 * n, ancho, B, "6537"), ("Vierteaguas superior", "Marco", 1, "L", B, "AN40X20"),
        *([("Acople de hojas", "Hoja", 1, "H-68", B, "6516")] if n == 4 else [])])
      for n, v, c, ancho, nota in ((2, 2, 2, "(L-49.2)/2", ", errata corregida con las cotas del dibujo"),
                                   (3, 2, 4, "(L-1.8)/3", ""),
                                   (4, 4, 4, "(L-35.4)/4", ", errata corregida con las cotas del dibujo"))],
    *[("Simer 6500 C.19 tricarril, hoja a testa", "serie 6500, página 02.06", n, [
        ("Cerco vertical", "Marco", 2, "H", A, "6590"), ("Cerco horizontal", "Marco", 2, "L", A, "6590"),
        ("Hoja lateral", "Hoja", v, "H-67.6", B, "6539"), ("Hoja central", "Hoja", c, "H-67.6", B, "6538"),
        ("Hoja horizontal", "Hoja", 2 * n, ancho, B, "6537"), ("Vierteaguas superior", "Marco", 1, "L", B, "AN20X40"),
        *([("Acople de hojas", "Hoja", 1, "H-67.6", B, "6516")] if n == 6 else [])])
      for n, v, c, ancho in ((3, 2, 4, "(L-1.5)/3"), (6, 4, 8, "(L+59.8)/6"))],
    *[("Simer 6500 C.19 tricarril perimetral", "serie 6500, página 02.07", n, [
        ("Cerco vertical", "Marco", 2, "H", A, "6590"), ("Cerco horizontal", "Marco", 2, "L", A, "6590"),
        ("Hoja vertical", "Hoja", 2 * n, "H-67.6", A, "6561"), ("Hoja horizontal", "Hoja", 2 * n, ancho, A, "6561"),
        ("Enganche", "Hoja", e, "H-67.6", B, "6559"), ("Unión de cercos", "Marco", 1, "L", B, "6547"),
        *([("Acople de hojas", "Hoja", 1, "H-67.6", B, "6564")] if n == 6 else [])])
      for n, e, ancho in ((3, 4, "(L+51.4)/3"), (6, 8, "(L+167.6)/6"))],
    *[("Simer 6700 C.29 perimetral", f"serie 6700, {pag}", n, [
        ("Cerco vertical", "Marco", 2, "H", A, cerco), ("Cerco horizontal", "Marco", 2, "L", A, cerco),
        ("Hoja vertical", "Hoja", 2 * n, "H-73", A, "6703"), ("Hoja horizontal", "Hoja", 2 * n, ancho, A, "6703"),
        ("Perfil de cruce", "Hoja", e, "H-73", B, "6704"), ("Carril de rodadura", "Marco", 2, "L-90", B, "6919")])
      for n, e, ancho, cerco, pag in ((2, 2, "(L+3)/2", "6701", "hoja 9 del PDF"),
                                      (3, 4, "(L+76)/3", "6702", "hoja 13 del PDF"))],
    *[("Simer 6900 C.29 RPT perimetral", f"serie 6900, página {pag}", n, [
        ("Cerco vertical", "Marco", 2, "H", A, cerco), ("Cerco horizontal", "Marco", 2, "L", A, cerco),
        ("Hoja vertical", "Hoja", 2, "H-73", A, "6922"), ("Hoja horizontal", "Hoja", 2 * n, ancho, A, "6922"),
        ("Hoja de cruce", "Hoja", e, "H-73", A, "6923"), ("Carril de rodadura", "Marco", 2, "L-90", B, "6919")])
      for n, e, ancho, cerco, pag in ((2, 2, "(L+3)/2", "6920", "02.02"), (3, 4, "(L+76)/3", "6921", "02.10"))],
    *[("Simer 6900 C.29 RPT cerco perimetral y hoja a testa", f"serie 6900, página {pag}", n, [
        ("Cerco vertical", "Marco", 2, "H", A, cerco), ("Cerco horizontal", "Marco", 2, "L", A, cerco),
        ("Hoja horizontal", "Hoja", 2 * n, ancho, B, "6904"), ("Hoja vertical", "Hoja", 2, "H-73", B, vert),
        ("Hoja de cruce", "Hoja", e, "H-73", B, "6911"), ("Carril de rodadura", "Marco", 2, "L-90", B, "6919")])
      for n, e, ancho, cerco, vert, pag in ((2, 2, "(L-173)/2", "6920", "6915", "02.06"),
                                            (3, 4, "(L-176)/3", "6921", "6905", "02.12"))],
    ("Simer 7500 C.34P RPT perimetral", "serie 7500, hoja 17 del PDF", 2, [
        ("Cerco vertical", "Marco", 2, "H", A, "7501"), ("Cerco horizontal", "Marco", 2, "L", A, "7501"),
        ("Remate superior del cerco", "Marco", 1, "L", B, "7502"), ("Hoja vertical", "Hoja", 4, "H-89.2", A, "7504"),
        ("Hoja horizontal", "Hoja", 4, "(L-12.2)/2", A, "7504"), ("Cruce de hojas", "Hoja", 2, "H-149", B, "7510"),
        ("Carril vertical", "Marco", 2, "H-86.8", B, "7503"), ("Carril horizontal", "Marco", 2, "L-86.8", B, "7503")]),
]


def _formula(t):
    m = re.fullmatch(r"\(?([LH])([+-][\d.]+)?\)?(?:/(\d))?", t)
    base, suma, div = m[1], float(m[2] or 0), int(m[3] or 1)
    return {"base": "Ancho" if base == "L" else "Alto", "divisor": div, "ajuste": round(suma / div, 3)}


def _serie(nombre, fuente, hojas, piezas):
    sid = "cat" + re.sub(r"[^a-z0-9]", "", nombre.lower()) + str(hojas)
    return {"id": sid, "perfil": nombre, "tipo": "Corredera", "hojas": hojas, "variante": False,
            "fuente": f"catálogo de Simer, {fuente}", "ventanas": [], "piezas": [
                {"id": f"{sid}{i}", "pieza": n, "categoria": cat, "uds": uds, "angulo": ang, "perfil_ref": ref, **_formula(f)}
                for i, (n, cat, uds, f, ang, ref) in enumerate(piezas)]}


def series_de_catalogo():
    return [_serie(*x) for x in _T]


NOMBRES = list(dict.fromkeys(x[0] for x in _T))
