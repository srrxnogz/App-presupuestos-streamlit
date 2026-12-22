# -*- coding: utf-8 -*-
"""
MÓDULO CATÁLOGOS - Gestión de proveedores y tarifas de perfilería.
Permite subir catálogos (Excel, CSV o PDF), extraer tarifas y editarlas.
"""
import io
import os
import re
import uuid
import zipfile
import unicodedata
from datetime import datetime

import modulo_datos
from modulo_cutter import CATEGORIAS

APP_DIR = os.path.dirname(os.path.abspath(__file__))

CATEGORIAS_TARIFA = CATEGORIAS + ["Sin clasificar"]
UNIDADES = ["€/m", "€/barra"]
MAX_BYTES, MAX_PAGINAS, MAX_FILAS_ARCHIVO = 10 * 1024 * 1024, 300, 20000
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
    data = modulo_datos.leer_json("catalogos.json", None)
    return data if isinstance(data, list) else [nuevo_proveedor(1), nuevo_proveedor(2)]


def guardar_catalogos(proveedores):
    modulo_datos.guardar_json("catalogos.json", proveedores)


def guardar_archivo(prov_id, nombre, contenido):
    """Guarda una copia del catálogo original. Devuelve la ruta relativa o None."""
    try:
        carpeta = os.path.join(modulo_datos.carpeta(), "catalogos_archivos", prov_id)
        os.makedirs(carpeta, exist_ok=True)
        limpio = uuid.uuid4().hex[:8] + "_" + re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(nombre))[-80:]
        ruta = os.path.join(carpeta, limpio)
        with open(ruta, "wb") as f:
            f.write(contenido)
        return os.path.relpath(ruta, modulo_datos.carpeta())
    except Exception:
        return None


def ruta_absoluta(rel):
    return os.path.join(modulo_datos.carpeta(), rel) if rel else None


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
    m = re.search(r"-?\d(?:[\d.,]|\s(?=\d{3}\b))*", str(v))
    if not m:
        return None
    s = re.sub(r"\s", "", m.group(0)).rstrip(".,")
    if "," in s and "." in s:                       # el último separador es el decimal
        mil = "." if s.rfind(",") > s.rfind(".") else ","
        s = s.replace(mil, "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", "") if s.count(",") > 1 else s.replace(",", ".")
    elif re.fullmatch(r"-?[1-9]\d{0,2}(\.\d{3})+", s):  # 1.250 = mil doscientos cincuenta
        s = s.replace(".", "")
    try:
        return float(s)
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
        import pymupdf
    except Exception:
        return [], "PyMuPDF no disponible para leer PDF."
    out = []
    try:
        doc = pymupdf.open(stream=contenido, filetype="pdf")
        if doc.page_count > MAX_PAGINAS:
            return [], f"El PDF tiene más de {MAX_PAGINAS} páginas: sube solo las de precios."
        for page in doc:
            for linea in page.get_text().splitlines():
                l = linea.strip()
                hallados = list(re.finditer(r"((?:\d{1,3}\.)*\d{1,4}[.,]\d{2,3})\s*(€|eur)?\s*(/\s*(m|ml|barra))?", l, re.I))
                if not hallados:
                    continue
                m = next((x for x in hallados if x.group(2)), hallados[-1])  # el que lleva €, o el último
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
    if len(contenido) > MAX_BYTES:
        return [], "El archivo pasa de 10 MB."
    if ext == ".pdf":
        return _filas_desde_pdf(contenido)
    try:
        import pandas as pd
    except Exception:
        return [], "pandas no disponible."
    try:
        if ext == ".xlsx":
            with zipfile.ZipFile(io.BytesIO(contenido)) as z:
                if sum(i.file_size for i in z.infolist()) > 10 * MAX_BYTES:
                    return [], "El Excel ocupa demasiado al abrirlo."
            hojas = pd.read_excel(io.BytesIO(contenido), sheet_name=None, header=None, nrows=MAX_FILAS_ARCHIVO)
            total = []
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
            df = pd.read_csv(io.StringIO(texto), sep=None, engine="python", header=None, dtype=str, nrows=MAX_FILAS_ARCHIVO)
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
