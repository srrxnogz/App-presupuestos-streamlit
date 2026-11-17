# -*- coding: utf-8 -*-
"""
MÓDULO CATÁLOGOS - Gestión de proveedores y tarifas de perfilería.
Permite subir catálogos (Excel, CSV o PDF), extraer tarifas y editarlas.
"""
import io
import os
import re
import json
import uuid
import unicodedata
from datetime import datetime

from modulo_cutter import CATEGORIAS

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CATALOGOS_FILE = os.path.join(APP_DIR, "catalogos.json")
ARCHIVOS_DIR = os.path.join(APP_DIR, "catalogos_archivos")

CATEGORIAS_TARIFA = CATEGORIAS + ["Sin clasificar"]
UNIDADES = ["€/m", "€/barra"]
COLUMNAS_TARIFA = ["serie", "categoria", "color", "unidad", "precio", "referencia"]


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return s.strip()


# ------------------------------------------------------------------
# PERSISTENCIA
# ------------------------------------------------------------------
def nuevo_proveedor(numero):
    return {"id": uuid.uuid4().hex[:10], "nombre": f"Proveedor {numero}", "tarifas": [], "archivos": []}


def cargar_catalogos():
    if os.path.exists(CATALOGOS_FILE):
        try:
            with open(CATALOGOS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return [nuevo_proveedor(1), nuevo_proveedor(2)]


def guardar_catalogos(proveedores):
    try:
        with open(CATALOGOS_FILE, "w", encoding="utf-8") as f:
            json.dump(proveedores, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def guardar_archivo(prov_id, nombre, contenido):
    """Guarda una copia del catálogo original. Devuelve la ruta relativa o None."""
    try:
        carpeta = os.path.join(ARCHIVOS_DIR, prov_id)
        os.makedirs(carpeta, exist_ok=True)
        limpio = re.sub(r"[^A-Za-z0-9._-]", "_", nombre)
        ruta = os.path.join(carpeta, limpio)
        with open(ruta, "wb") as f:
            f.write(contenido)
        return os.path.relpath(ruta, APP_DIR)
    except Exception:
        return None


def ruta_absoluta(rel):
    return os.path.join(APP_DIR, rel) if rel else None


# ------------------------------------------------------------------
# EXTRACCIÓN DE TARIFAS
# ------------------------------------------------------------------
CLAVES = {
    "serie": ["serie", "sistema", "perfil", "familia", "modelo", "descripcion", "articulo", "producto", "denominacion"],
    "categoria": ["categoria", "tipo", "elemento", "uso", "clase", "funcion"],
    "color": ["color", "acabado", "lacado", "ral", "terminacion"],
    "unidad": ["unidad", "ud.", "u.m", "medida"],
    "precio": ["precio", "pvp", "importe", "tarifa", "eur", "€", "coste", "neto"],
    "referencia": ["ref", "referencia", "codigo", "cod."],
}


def inferir_categoria(texto):
    t = _norm(texto)
    if "junquillo" in t:
        return "Junquillo"
    if any(k in t for k in ("travesa", "montante", "inversor", "poste", "mainel")):
        return "Travesaño / Montante"
    if "hoja" in t:
        return "Hoja"
    if "marco" in t or "cerco" in t:
        return "Marco"
    return "Sin clasificar"


def _a_precio(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if v == v else None  # NaN
    s = str(v).replace("€", "").replace("EUR", "").strip()
    m = re.search(r"-?\d[\d.\s]*,\d+|-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    num = m.group(0).replace(" ", "")
    if "," in num:
        num = num.replace(".", "").replace(",", ".")
    try:
        return float(num)
    except ValueError:
        return None


def _mapear_columnas(cabeceras):
    mapa = {}
    for idx, h in enumerate(cabeceras):
        hn = _norm(h)
        if not hn:
            continue
        for campo, claves in CLAVES.items():
            if campo in mapa:
                continue
            if any(k in hn for k in claves):
                mapa[campo] = idx
                break
    return mapa


def _filas_desde_tabla(filas_crudas):
    """filas_crudas: lista de listas (sin cabecera conocida)."""
    cab_idx, mapa = None, {}
    for i, fila in enumerate(filas_crudas[:25]):
        m = _mapear_columnas(fila)
        if "precio" in m and len(m) >= 2:
            cab_idx, mapa = i, m
            break
    if cab_idx is None:
        return [], "No se encontró una fila de cabecera con columna de precio."
    cab = [str(x or "") for x in filas_crudas[cab_idx]]
    unidad_col = "€/barra" if "barra" in _norm(cab[mapa["precio"]]) else "€/m"
    out = []
    for fila in filas_crudas[cab_idx + 1:]:
        def val(campo):
            i = mapa.get(campo)
            return fila[i] if i is not None and i < len(fila) else None
        precio = _a_precio(val("precio"))
        if precio is None or precio <= 0:
            continue
        texto_fila = " ".join(str(x) for x in fila if x is not None)
        serie = str(val("serie") or "").strip()
        cat_txt = str(val("categoria") or "")
        cat = inferir_categoria(cat_txt) if cat_txt else "Sin clasificar"
        if cat == "Sin clasificar":
            cat = inferir_categoria(texto_fila)
        unidad = unidad_col
        u = _norm(val("unidad"))
        if u:
            unidad = "€/barra" if "barra" in u or u in ("ud", "u", "unidad") else "€/m"
        out.append({
            "serie": serie[:80], "categoria": cat, "color": str(val("color") or "").strip()[:40],
            "unidad": unidad, "precio": round(precio, 4), "referencia": str(val("referencia") or "").strip()[:30],
        })
    return out, f"{len(out)} tarifas detectadas."


def _filas_desde_pdf(contenido):
    try:
        import fitz
    except Exception:
        return [], "PyMuPDF no disponible para leer PDF."
    out = []
    try:
        doc = fitz.open(stream=contenido, filetype="pdf")
        for page in doc:
            for linea in page.get_text().splitlines():
                l = linea.strip()
                m = re.search(r"(\d{1,4}[.,]\d{2,3})\s*(€|eur)?\s*(/\s*(m|ml|barra))?", l, re.I)
                if not m:
                    continue
                cat = inferir_categoria(l)
                if cat == "Sin clasificar":
                    continue
                precio = _a_precio(m.group(1))
                if not precio:
                    continue
                unidad = "€/barra" if (m.group(4) or "").lower() == "barra" else "€/m"
                serie = re.sub(r"\s+", " ", l[:m.start()]).strip(" .:-")
                out.append({"serie": serie[:80], "categoria": cat, "color": "", "unidad": unidad,
                            "precio": precio, "referencia": ""})
    except Exception as e:
        return [], f"No se pudo leer el PDF: {e}"
    msg = (f"{len(out)} tarifas propuestas desde el PDF (revísalas)." if out else
           "El PDF se ha guardado, pero no se detectaron tarifas automáticamente: introdúcelas en la tabla.")
    return out, msg


def extraer_tarifas(nombre, contenido):
    """Devuelve (lista_tarifas, mensaje)."""
    ext = os.path.splitext(nombre.lower())[1]
    if ext == ".pdf":
        return _filas_desde_pdf(contenido)
    try:
        import pandas as pd
    except Exception:
        return [], "pandas no disponible."
    try:
        if ext in (".xlsx", ".xlsm", ".xls"):
            hojas = pd.read_excel(io.BytesIO(contenido), sheet_name=None, header=None)
            total, msgs = [], []
            for nombre_hoja, df in hojas.items():
                filas = df.where(df.notna(), None).values.tolist()
                t, m = _filas_desde_tabla(filas)
                total += t
            return total, (f"{len(total)} tarifas detectadas en {len(hojas)} hoja(s)." if total else
                           "No se detectaron tarifas: comprueba que el Excel tenga columnas de serie/precio.")
        if ext in (".csv", ".txt"):
            texto = None
            for enc in ("utf-8-sig", "latin-1"):
                try:
                    texto = contenido.decode(enc)
                    break
                except Exception:
                    continue
            df = pd.read_csv(io.StringIO(texto), sep=None, engine="python", header=None, dtype=str)
            return _filas_desde_tabla(df.where(df.notna(), None).values.tolist())
    except ImportError:
        return [], "Falta la librería 'openpyxl' para leer Excel (está incluida en requirements.txt)."
    except Exception as e:
        return [], f"No se pudo leer el archivo: {e}"
    return [], "Formato no soportado. Usa Excel (.xlsx), CSV o PDF."


def plantilla_csv():
    filas = [
        "serie;categoria;color;unidad;precio;referencia",
        "A.55 RPT;Marco;Blanco;€/m;12,50;SM-5501",
        "A.55 RPT;Hoja;Blanco;€/m;14,20;SM-5502",
        "A.55 RPT;Travesaño / Montante;Blanco;€/m;11,80;SM-5503",
        "A.55 RPT;Junquillo;Blanco;€/m;2,10;SM-5509",
        "A.55 RPT;Marco;RAL 7016;€/m;15,90;SM-5501-L",
        "*;Marco;*;€/barra;60,00;GENERICO",
    ]
    return ("\n".join(filas)).encode("utf-8-sig")


def marca_tiempo():
    return datetime.now().strftime("%d/%m/%Y %H:%M")
