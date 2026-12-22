# -*- coding: utf-8 -*-
"""Guardado de datos: carpeta propia, historial en SQLite con versiones y copias diarias."""
import hashlib
import json
import re
import os
import shutil
import sqlite3
from contextlib import closing
from datetime import date, datetime

APP_DIR = os.path.dirname(os.path.abspath(__file__))


def carpeta():
    d = os.environ.get("APP_DATOS") or os.path.join(APP_DIR, "datos")
    os.makedirs(d, exist_ok=True)
    return d


def ruta(nombre):
    """Ruta en la carpeta de datos. La primera vez copia el fichero antiguo, si lo había."""
    nueva = os.path.join(carpeta(), nombre)
    vieja = os.path.join(APP_DIR, nombre)
    if not os.environ.get("APP_DATOS") and not os.path.exists(nueva) and os.path.exists(vieja):
        shutil.copy2(vieja, nueva)
    return nueva


def guardar_json(nombre, datos):
    """Escribe entero o no escribe: un corte de luz no deja el fichero a medias."""
    destino = ruta(nombre)
    tmp = f"{destino}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, destino)


def huella(nombre):
    """Para saber si otro ha cambiado el fichero desde que se leyó."""
    try:
        with open(ruta(nombre), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except FileNotFoundError:
        return ""


def leer_json(nombre, defecto):
    r = ruta(nombre)
    if not os.path.exists(r):
        return defecto
    with open(r, "r", encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ HISTORIAL
def _bd():
    con = sqlite3.connect(os.path.join(carpeta(), "presupuestos.db"), timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS presupuestos(
        id INTEGER PRIMARY KEY, numero TEXT NOT NULL, cliente TEXT NOT NULL, fecha TEXT NOT NULL,
        datos TEXT NOT NULL, partidas TEXT NOT NULL, guardado TEXT NOT NULL, borrado TEXT)""")
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] == 0:
            with con:
                for h in leer_json("historial.json", []):
                    _insertar(con, h.get("datos_factura", {}), h.get("partidas", []))
                con.execute("PRAGMA user_version=1")
    except Exception:
        con.close()
        raise
    return con


def _insertar(con, datos, partidas):
    con.execute("INSERT INTO presupuestos(numero,cliente,fecha,datos,partidas,guardado) VALUES(?,?,?,?,?,?)",
                (datos.get("n_factura", ""), datos.get("cliente_nombre", ""), datos.get("fecha", ""),
                 json.dumps(datos, ensure_ascii=False), json.dumps(partidas, ensure_ascii=False),
                 datetime.now().isoformat(timespec="seconds")))


def _copia_diaria(con):
    d = os.path.join(carpeta(), "copias")
    os.makedirs(d, exist_ok=True)
    destino = os.path.join(d, f"presupuestos_{date.today().isoformat()}.db")
    if not os.path.exists(destino):
        with closing(sqlite3.connect(destino)) as c:
            con.backup(c)


def _entrada(f):
    return {"id": f["id"], "n_factura": f["numero"], "cliente_nombre": f["cliente"], "fecha": f["fecha"],
            "guardado": f["guardado"], "borrado": f["borrado"],
            "datos_factura": json.loads(f["datos"]), "partidas": json.loads(f["partidas"])}


def cargar_historial():
    """Última versión de cada presupuesto no borrado."""
    with closing(_bd()) as con:
        filas = con.execute("""SELECT * FROM presupuestos WHERE id IN
            (SELECT MAX(id) FROM presupuestos WHERE borrado IS NULL GROUP BY numero)""").fetchall()
    return sorted((_entrada(f) for f in filas), key=lambda h: (h["cliente_nombre"].lower(), h["n_factura"]))


def versiones_anteriores():
    """Todo lo que no sale en la lista: versiones sustituidas y presupuestos borrados."""
    with closing(_bd()) as con:
        filas = con.execute("""SELECT * FROM presupuestos WHERE id NOT IN
            (SELECT MAX(id) FROM presupuestos WHERE borrado IS NULL GROUP BY numero) ORDER BY id DESC""").fetchall()
    return [_entrada(f) for f in filas]


def _sin_letra(numero):
    return re.sub(r"^[PpFf]-", "", str(numero or "").strip())


def _nif(x):
    return re.sub(r"[^A-Z0-9]", "", str(x or "").upper())


def numero_de_otro_cliente(datos):
    """Quién usa ya este número, o None. P-1 y F-1 chocan: las dos facturas saldrían como F-1."""
    for h in cargar_historial():
        if _sin_letra(h["n_factura"]) != _sin_letra(datos.get("n_factura")):
            continue
        nifs = {_nif(h["datos_factura"].get("cliente_nif")), _nif(datos.get("cliente_nif"))} - {""}
        if h["n_factura"] != datos.get("n_factura") or len(nifs) > 1 or \
                h["cliente_nombre"].strip().lower() != str(datos.get("cliente_nombre", "")).strip().lower():
            return f"{h['cliente_nombre'] or 'un cliente sin nombre'} ({h['n_factura']})"
    return None


def guardar_en_historial(datos, partidas):
    with closing(_bd()) as con:
        _copia_diaria(con)
        with con:
            _insertar(con, datos, partidas)


def eliminar_del_historial(numero):
    """No borra de verdad: lo quita de la lista y se puede recuperar."""
    with closing(_bd()) as con, con:
        con.execute("UPDATE presupuestos SET borrado=? WHERE numero=? AND borrado IS NULL",
                    (datetime.now().isoformat(timespec="seconds"), numero))
