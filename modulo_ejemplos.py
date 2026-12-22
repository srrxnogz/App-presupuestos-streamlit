# -*- coding: utf-8 -*-
"""Presupuestos, serie y tarifas INVENTADOS para enseñar la página abierta. En el ordenador del taller no se cargan."""
import os
from datetime import date

import modulo_catalogos
import modulo_datos
import modulo_iwindoor as iw

MARCA = "ejemplos.json"  # si existe, ya se cargaron una vez: quitarlos es para siempre
SERIE = "Serie de ejemplo (inventada)"
A55, C22, C29 = "Simer A.55 RPT / 4800 (Practicable RPT)", "Simer 5000 C.22 a testa", "Simer 6900 C.29 RPT perimetral"


def _v(concepto, tipo, hojas, ancho, alto, perfil, cantidad, precio, manos=(), color="Blanco", vidrio="Climalit 4/16/4", **mas):
    return {"concepto": concepto, "tipo": tipo, "num_hojas": hojas, "ancho": ancho, "alto": alto, "perfil": perfil, "color": color,
            "vidrio": vidrio, "cantidad": cantidad, "precio_unitario": float(precio), "con_travesano": False, "con_persiana": False,
            "es_oscilobatiente": False, "orientaciones_hojas": list(manos), **mas}


def _escaparate():
    """Puerta con zócalo a la izquierda; a la derecha, abatible arriba y fijo abajo."""
    d = iw.diseno_desde_rapido(2400, 2300, "Fijo", 1, color="Gris Antracita")
    iw.dividir(d, 0, 0, "vertical")
    iw.cambiar_ancho(d, 0, 900)
    iw.poner_tipo(d, 0, 0, "Puerta")
    d["columnas"][0]["filas"][0]["zocalo"] = True
    iw.dividir(d, 1, 0, "horizontal")
    iw.cambiar_alto(d, 1, 0, 600)
    iw.poner_tipo(d, 1, 0, "Abatible")
    return {**_v("Escaparate con puerta", "Composición", 1, 2400, 2300, A55, 1, 1480, color="Gris Antracita",
                 vidrio="3+3/12/4 Seguridad Laminado Acústico"), "diseno": d}


def presupuestos():
    dos = ("Izquierda", "Derecha")
    return [
        ("P-DEMO-012", "Ejemplo: reforma de un piso", "Calle Inventada 1", 5.0, [
            _v("Corredera salón", "Corredera", 2, 1600, 1200, SERIE, 2, 420),
            _v("Corredera cocina", "Corredera", 2, 1300, 1050, SERIE, 1, 345)]),
        ("P-DEMO-013", "Ejemplo: casa de campo", "Camino Inventado 2", 0.0, [
            _v("Corredera cocina", "Corredera", 2, 1500, 1200, C22, 2, 310),
            _v("Corredera salón", "Corredera", 3, 2400, 1300, C29, 1, 690),
            _v("Ventana dormitorio", "Practicable", 2, 1200, 1480, A55, 3, 365, dos, con_persiana=True, es_oscilobatiente=True)]),
        ("P-DEMO-014", "Ejemplo: local comercial", "Plaza Inventada 3", 0.0, [
            _escaparate(), _v("Fijo escalera", "Fijo", 1, 800, 2100, A55, 1, 240, color="Gris Antracita")])]


def _serie():
    z = [("mh", "Marco horizontal", "Marco", "Ancho", 1, 2, 0), ("mv", "Marco vertical", "Marco", "Alto", 1, 2, 0),
         ("hh", "Hoja horizontal", "Hoja", "Ancho", 2, 4, 13), ("hv", "Hoja vertical", "Hoja", "Alto", 1, 4, -87),
         ("jh", "Junquillo horizontal", "Junquillo", "Ancho", 2, 4, -51), ("jv", "Junquillo vertical", "Junquillo", "Alto", 1, 4, -160)]
    return {"id": "ejemplo", "perfil": SERIE, "tipo": "Corredera", "hojas": 2, "variante": False,
            "piezas": [{"id": i, "pieza": n, "categoria": c, "base": b, "divisor": d, "uds": u, "angulo": "45/45", "perfil_ref": "",
                        "ajuste": None} for i, n, c, b, d, u, _ in z],
            "ventanas": [{"nota": f"Trabajo {k + 1}", "ancho": a, "alto": h, "medidas": {
                i: float((a if b == "Ancho" else h) / d + x) for i, _, _, b, d, _, x in z}}
                for k, (a, h) in enumerate(((1000, 900), (1150, 1010), (1300, 1120), (1450, 1230), (1600, 1340)))]}


def _tarifas():
    def prov(i, nombre, precios):
        return {"id": f"ejemplo{i}", "nombre": nombre, "archivos": [], "tarifas": [
            {"serie": "*", "categoria": c, "color": "*", "unidad": u, "precio": p, "referencia": ""}
            for c, (p, u) in zip(modulo_catalogos.CATEGORIAS, precios)]}
    m, b = "€/m", "€/barra"
    return [prov(1, "Proveedor inventado A", ((7.4, m), (8.1, m), (7.9, m), (2.1, m))),
            prov(2, "Proveedor inventado B", ((41.5, b), (50.0, b), (45.0, b), (13.2, b)))]


def cargar():
    """Una sola vez, y sin tocar nada de lo que ya hubiera."""
    if os.path.exists(modulo_datos.ruta(MARCA)):
        return
    modulo_datos.guardar_json(MARCA, {"cargados": date.today().isoformat()})
    hoy = date.today().strftime("%d/%m/%Y")
    ya = {h["n_factura"] for h in modulo_datos.cargar_historial()}
    todos = [({"n_factura": n, "fecha": hoy, "emisor_nombre": "Alexsa", "cliente_nombre": c, "cliente_direccion": dire,
               "forma_pago": "Transferencia Bancaria", "descuento_pct": dto, "con_iva": True}, ps)
             for n, c, dire, dto, ps in presupuestos()]
    for d, ps in todos:
        if d["n_factura"] not in ya:
            modulo_datos.guardar_en_historial(d, ps)
    for nombre, contenido in (("series.json", [_serie()]), ("catalogos.json", _tarifas()),
                              ("cache_presupuesto.json", {"datos_factura": todos[0][0], "partidas": todos[0][1]})):
        if not os.path.exists(modulo_datos.ruta(nombre)):
            modulo_datos.guardar_json(nombre, contenido)


def hay():
    return any(h["n_factura"].startswith("P-DEMO-") for h in modulo_datos.cargar_historial())


def quitar():
    for h in modulo_datos.cargar_historial():
        if h["n_factura"].startswith("P-DEMO-"):
            modulo_datos.eliminar_del_historial(h["n_factura"])
    for nombre, es in (("series.json", lambda x: x["id"] == "ejemplo"), ("catalogos.json", lambda x: x["id"].startswith("ejemplo"))):
        lista = modulo_datos.leer_json(nombre, [])
        if any(map(es, lista)):
            modulo_datos.guardar_json(nombre, [x for x in lista if not es(x)])
