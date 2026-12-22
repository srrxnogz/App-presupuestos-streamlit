# -*- coding: utf-8 -*-
"""Presupuestos de carpintería metálica: ventanas, importes, PDF y corte."""
import json
import os
import re
import sqlite3
from datetime import date, timedelta

import pymupdf
import streamlit as st

import interfaz as ui
import modulo_acceso
import modulo_cutter as cutter
import modulo_datos
import modulo_ejemplos
import panel_tarifas
import panel_ventanas
from catalogo_opciones import PERFILES
from modulo_catalogos import cargar_catalogos
from modulo_cuentas import cent, cuentas, iban_ok, nif_ok, num, siguiente_numero
from modulo_pdf import generar_pdf_factura, generar_pdf_factura_fiscal
from modulo_series import cargar_series
from panel_series import mostrar_panel_series

LOGO = os.path.join(ui.APP_DIR, "logo_empresa.jpg")
PAGOS = ["Transferencia Bancaria", "Pagare / Cheque", "Contado / Efectivo", "Domiciliación Bancaria", "Bizum", "Giro Bancario"]
CAMPOS = {"n_factura": "", "vencimiento": "", "emisor_nombre": "Alexsa", "emisor_nif": "", "emisor_direccion": "",
          "emisor_telefono": "", "emisor_iban": "", "cliente_nombre": "", "cliente_nif": "", "cliente_direccion": "",
          "forma_pago": PAGOS[0], "descuento_pct": 0.0, "con_iva": True}
PAGINAS = {"Presupuesto": "request_quote", "Taller": "carpenter", "Historial": "folder_open", "Tarifas": "sell",
           "Series": "straighten", "Ajustes": "settings"}
PAGINAS_MOVIL = {"Historial": "folder_open", "Taller": "carpenter"}
CLIENTE = ("cliente_nombre", "cliente_nif", "cliente_direccion")
MAX_FILAS = 40


# ------------------------------------------------------------------ ESTADO
def poner_datos(d):
    """Vuelca los datos en los campos de la pantalla."""
    s = st.session_state
    for k, defecto in CAMPOS.items():
        v = d.get(k, defecto)
        s["d_" + k] = min(50.0, max(0.0, float(v or 0))) if k == "descuento_pct" else bool(v) if k == "con_iva" else str(v or "")
    if s.d_forma_pago not in PAGOS:
        s.d_forma_pago = PAGOS[0]
    # El presupuesto siempre sale con la fecha de hoy
    s.d_vencimiento = (date.today() + timedelta(days=30)).strftime("%d/%m/%Y")


def datos():
    s = st.session_state
    return {**{k: s["d_" + k] for k in CAMPOS}, "fecha": date.today().strftime("%d/%m/%Y")}


def _leer(nombre):
    try:
        x = modulo_datos.leer_json(nombre, {})
        return x if isinstance(x, dict) else {}
    except (OSError, ValueError):
        return {}


def _foto():
    return json.dumps([datos(), st.session_state.partidas], sort_keys=True)


def preparar(movil):
    s = st.session_state
    if "partidas" not in s:
        s.huella = modulo_datos.huella("cache_presupuesto.json")
        trabajo = {} if movil else _leer("cache_presupuesto.json")
        s.partidas = trabajo.get("partidas") or []
        poner_datos({"n_factura": f"P-{date.today().year}-001", **_leer("config_datos.json"), **(trabajo.get("datos_factura") or {})})
        s.guardado = _foto()
    s.setdefault("pagina", "Presupuesto")
    for k in CAMPOS:
        s["d_" + k] = s["d_" + k]  # Streamlit olvida los campos de las páginas que no se ven; así no
    panel_ventanas.preparar()


def autoguardar():
    d, actual = datos(), _foto()
    if st.session_state.get("guardado") == actual:
        return
    try:
        modulo_datos.guardar_json("config_datos.json", d)
        modulo_datos.guardar_json("cache_presupuesto.json", {"partidas": st.session_state.partidas, "datos_factura": d})
        st.session_state.guardado, st.session_state.huella = actual, modulo_datos.huella("cache_presupuesto.json")
    except OSError as e:
        st.error(f"No se ha podido guardar el trabajo en curso: {ui.texto(e)}")


def _seguir_aqui():
    st.session_state.huella, st.session_state.guardado = modulo_datos.huella("cache_presupuesto.json"), None


def _abrir_lo_ultimo():
    del st.session_state["partidas"]
    panel_ventanas._terminar()


def pisado():
    """Otra ventana del navegador ha cambiado el trabajo en curso: no se guarda encima sin preguntar."""
    if modulo_datos.huella("cache_presupuesto.json") == st.session_state.huella:
        return False
    st.warning("Este presupuesto se ha cambiado en otra ventana. Lo que hagas aquí no se guarda hasta que elijas.")
    with st.container(horizontal=True):
        st.button("Abrir lo último", key="abrir_ultimo", type="primary", on_click=_abrir_lo_ultimo)
        st.button("Quedarme con lo de aquí", key="seguir_aqui", on_click=_seguir_aqui)
    return True


def fichero(prefijo, numero):
    return f"{prefijo}_{re.sub(r'[^A-Za-z0-9_-]', '_', numero)[:60]}.pdf"


# ------------------------------------------------------------------ MENÚ
def _ir(pagina):
    st.session_state.pagina = pagina


def menu(movil):
    s = st.session_state
    if movil:
        st.segmented_control("Ver", list(PAGINAS_MOVIL), key="pagina", required=True, width="stretch", label_visibility="collapsed",
                             format_func={"Historial": "Presupuestos", "Taller": "Cortes"}.get)
        return
    with st.sidebar:
        ui.lema(s.d_emisor_nombre)
        for p, icono in PAGINAS.items():
            st.button(p, key=f"ir_{p}", icon=f":material/{icono}:", width="stretch", on_click=_ir, args=(p,),
                      type="primary" if s.pagina == p else "secondary")


# ------------------------------------------------------------------ HISTORIAL
def _abrir(h, pagina="Presupuesto"):
    s = st.session_state
    s.partidas = h["partidas"]
    poner_datos(h["datos_factura"])
    s.pop("pdf", None)
    panel_ventanas._terminar()
    s.pagina = pagina


def _quitar_presupuesto(numero):
    modulo_datos.eliminar_del_historial(numero)
    st.session_state.aviso = ("success", "Quitado de la lista. Se puede recuperar abajo.")


def _acciones(h, movil):
    d, i, n = h["datos_factura"], h["id"], re.sub(r"^[Pp]-", "F-", h["n_factura"])
    if not movil:
        st.button("Abrir", key=f"hist_abrir_{i}", on_click=_abrir, args=(h,))
    if h["partidas"]:
        st.download_button("Presupuesto", lambda: generar_pdf_factura(d, h["partidas"], d.get("con_iva", True)),
                           fichero("Presupuesto", h["n_factura"]), "application/pdf", key=f"hist_pdf_{i}", on_click="ignore",
                           icon=":material/download:")
    st.download_button("Factura", lambda: generar_pdf_factura_fiscal(d, h["partidas"], n), fichero("Factura", n),
                       "application/pdf", key=f"hist_factura_{i}", on_click="ignore", icon=":material/download:")
    if movil:
        st.button("Cortes", key=f"hist_cortes_{i}", on_click=_abrir, args=(h, "Taller"))
    else:
        st.button("Quitar", key=f"hist_quitar_{i}", type="tertiary", on_click=_quitar_presupuesto, args=(h["n_factura"],),
                  icon=":material/delete:")


def _quitar_ejemplos():
    modulo_ejemplos.quitar()
    st.session_state.aviso = ("success", "Ejemplos quitados. Los presupuestos se pueden recuperar abajo.")


def pagina_historial(movil):
    ui.rotulo("Presupuestos" if movil else "Historial", "" if movil else "Cada presupuesto se guarda aquí solo al generar su PDF.")
    if modulo_acceso.es_publica():
        st.warning("Esta página está abierta: cualquiera con el enlace ve y puede cambiar estos presupuestos. "
                   "Además pueden borrarse al reiniciarse la web: descarga siempre el PDF.")
    if not movil and modulo_ejemplos.hay():
        with st.container(horizontal=True, vertical_alignment="center"):
            st.caption("Los P-DEMO son ejemplos inventados, con su serie y sus tarifas.", width="stretch")
            st.button("Quitar los ejemplos", key="quitar_ejemplos", type="tertiary", on_click=_quitar_ejemplos)
    lista, anteriores = modulo_datos.cargar_historial(), modulo_datos.versiones_anteriores()
    busca = st.text_input("Buscar", key="hist_buscar", max_chars=80, live="300ms", label_visibility="collapsed",
                          placeholder="Buscar por cliente o número",
                          icon=":material/search:").strip().lower()
    hallados = [h for h in lista if busca in f"{h['cliente_nombre']} {h['n_factura']}".lower()]
    if not hallados:
        with st.container(key="hoja_sin_historial"):
            ui.vacio("Nada con ese nombre" if lista else "Todavía no hay presupuestos",
                     "Prueba con otra parte del nombre o del número." if lista else "El primero aparecerá al generar su PDF.")
    for h in hallados[:MAX_FILAS]:
        d, i = h["datos_factura"], h["id"]
        with st.container(key=f"fila_{i}"):
            a, b, c = st.columns([1.7, 1, 3.3], vertical_alignment="center")
            with a:
                ui.quien(h["cliente_nombre"] or "Sin nombre", f"{h['n_factura']}, {h['fecha']}")
            with b:
                ui.dinero(cuentas(h["partidas"], d.get("descuento_pct", 0), d.get("con_iva", True))["total"])
            with c.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", gap="small"):
                _acciones(h, movil)
    if len(hallados) > MAX_FILAS:
        st.caption(f"Se ven {MAX_FILAS} de {len(hallados)}. Busca para encontrar los demás.")
    if anteriores and not movil:
        with st.expander(f"Recuperar borrados y versiones anteriores ({len(anteriores)})"):
            v = st.selectbox("Versión", anteriores, key="sel_recuperar", format_func=lambda h:
                             f"{h['n_factura']}, {h['cliente_nombre'] or 'Sin nombre'}, {h['guardado'].replace('T', ' ')}"
                             + (", borrado" if h["borrado"] else ""))
            st.button("Abrir esta versión", key="btn_recuperar", on_click=_abrir, args=(v,))


# ------------------------------------------------------------------ PRESUPUESTO
def _limpiar_cliente():
    for k in CLIENTE:
        st.session_state["d_" + k] = ""


def _nuevo():
    _limpiar_cliente()
    st.session_state.partidas = []
    st.session_state.confirmar = False
    st.session_state.pop("pdf", None)
    panel_ventanas._terminar()


def _campo(sitio, etiqueta, k, largo=120):
    return sitio.text_input(etiqueta, key="d_" + k, max_chars=largo, live="500ms")


def _cliente():
    s = st.session_state
    with st.container(key="hoja_cliente"):
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.subheader("Cliente", anchor=False, width="stretch")
            st.button("Limpiar cliente", key="limpiar", type="tertiary", on_click=_limpiar_cliente, icon=":material/backspace:")
            st.button("Nuevo presupuesto", key="nuevo", type="tertiary", on_click=lambda: s.update(confirmar=True),
                      icon=":material/note_add:")
        if s.get("confirmar"):
            st.warning("Se borran las ventanas y los datos del cliente que hay en pantalla.")
            with st.container(horizontal=True):
                st.button("Sí, empezar de cero", key="nuevo_si", type="primary", on_click=_nuevo)
                st.button("Cancelar", key="nuevo_no", on_click=lambda: s.update(confirmar=False))
        a, b, c = st.columns([1.8, 1, 1.25])
        _campo(a, "Nombre o razón social", "cliente_nombre")
        nif = _campo(b, "NIF o CIF", "cliente_nif", 20)
        _campo(c, "Número de presupuesto", "n_factura", 30)
        a, b, c = st.columns([1.8, 1, 1.25])
        _campo(a, "Dirección", "cliente_direccion", 200)
        b.text_input("Vence", key="d_vencimiento", max_chars=20, help="La fecha de emisión es siempre la de hoy.")
        c.selectbox("Forma de pago", PAGOS, key="d_forma_pago")
        if nif.strip() and not nif_ok(nif):
            st.warning("Ese NIF no cuadra con su letra o dígito de control. Repásalo.")


def fallos_taller():
    s, out = st.session_state, []
    if not nif_ok(s.d_emisor_nif):
        out.append("El NIF del taller falta o no es válido.")
    if not iban_ok(s.d_emisor_iban):
        out.append("El IBAN del taller falta o no es válido: el cliente pagaría a una cuenta que no existe.")
    return out


def _contenido():
    """Lo que sale en el PDF, sin el número: si cambia, el PDF generado ya no es el de la pantalla."""
    return json.dumps([{**datos(), "n_factura": ""}, st.session_state.partidas], sort_keys=True)


def _generar():
    s, d = st.session_state, datos()
    if not s.partidas:
        s.aviso = ("error", "No hay ventanas en el presupuesto.")
        return
    if not d["n_factura"].strip():
        s.aviso = ("error", "Falta el número de presupuesto.")
        return
    try:
        otro = modulo_datos.numero_de_otro_cliente(d)
        if otro:
            s.aviso = ("error", f"El número {d['n_factura']} ya es de {otro}. Cámbialo.")
            return
        pdf = generar_pdf_factura(d, s.partidas, d["con_iva"])
        modulo_datos.guardar_en_historial(d, s.partidas)
        s.pdf = (fichero("Presupuesto", d["n_factura"]), pdf, _contenido(), d["n_factura"])
        s.d_n_factura = siguiente_numero(d["n_factura"], [h["n_factura"] for h in modulo_datos.cargar_historial()])
        s.aviso = ("success", f"Presupuesto {d['n_factura']} generado y guardado en el historial.")
    except Exception as e:  # el usuario tiene que saber que no se ha hecho
        s.aviso = ("error", f"No se ha podido generar: {e}")


@st.cache_data(max_entries=20, show_spinner=False)
def _primera_pagina(pdf):
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        return doc[0].get_pixmap(matrix=pymupdf.Matrix(1.6, 1.6)).tobytes("png"), doc.page_count


def _resumen(k, opt):
    s = st.session_state
    with st.container(key="resumen"):
        ui.resumen_cuentas(k, s.d_descuento_pct)
        st.toggle("Con IVA (21 %)", key="d_con_iva", help="Sin IVA: inversión del sujeto pasivo o intracomunitaria.")
        st.number_input("Descuento (%)", 0.0, 50.0, step=1.0, format="%.2f", key="d_descuento_pct")
        st.button("Generar presupuesto", key="generar", type="primary", width="stretch", on_click=_generar,
                  icon=":material/picture_as_pdf:")
        if s.get("pdf") and s.pdf[2] != _contenido():
            st.caption(f"Has cambiado algo desde el {ui.texto(s.pdf[3])}: genera otro PDF. El anterior está en Historial.")
        elif s.get("pdf"):
            st.download_button(f"Descargar {ui.texto(s.pdf[3])}", s.pdf[1], s.pdf[0], "application/pdf", key="bajar", width="stretch",
                               on_click="ignore", icon=":material/download:")
            png, paginas = _primera_pagina(s.pdf[1])
            st.image(png, width="stretch", caption=f"Página 1 de {paginas}", alt="Primera página del presupuesto")
        if s.partidas:
            ui.sello(opt)
        if fallos_taller():
            for fallo in fallos_taller():
                st.caption(fallo)
            st.button("Completar los datos del taller", key="a_ajustes", width="stretch", on_click=_ir, args=("Ajustes",))


def pagina_presupuesto(k, opt):
    s = st.session_state
    if s.modo == "ventana":
        panel_ventanas.editor_de_ventana()
        return
    ui.rotulo(s.d_n_factura or "Sin número", s.d_cliente_nombre or "Sin cliente todavía")
    izq, der = st.columns([2.7, 1], gap="medium")
    with izq:
        _cliente()
        panel_ventanas.lista_de_ventanas()
    with der:
        _resumen(k, opt)


# ------------------------------------------------------------------ AJUSTES
def pagina_ajustes():
    ui.rotulo("Datos del taller", "Salen en cada presupuesto y en cada factura.")
    with st.container(key="hoja_ajustes"):
        a, b = st.columns([2.4, 1], gap="large")
        with a:
            c, d = st.columns(2)
            _campo(c, "Nombre", "emisor_nombre")
            _campo(d, "NIF o CIF", "emisor_nif", 20)
            _campo(c, "Dirección", "emisor_direccion", 200)
            _campo(d, "Teléfono", "emisor_telefono", 60)
            _campo(st, "IBAN", "emisor_iban", 40)
        if os.path.exists(LOGO):
            b.image(LOGO, width="stretch", caption="Logo de los PDF")
    for fallo in fallos_taller():
        st.warning(fallo)


# ------------------------------------------------------------------ CORTE
@st.cache_data(max_entries=50, show_spinner=False)
def _optimizar(partidas_json, P_json):
    return cutter.optimizar_presupuesto(json.loads(partidas_json), json.loads(P_json))


def corte():
    """Despiece de lo que hay en pantalla, con los datos de taller elegidos."""
    s = st.session_state
    for k, v in {"cfg_largo_barra": 6000, "cfg_kerf": 4, "cfg_despunte": 10, "cfg_retal_min": 500, "cfg_marco_visto": 50,
                 "cfg_incluir_junquillo": True}.items():
        s.setdefault(k, v)
        s[k] = s[k]
    try:
        series = cargar_series()
    except (OSError, ValueError):
        series = []  # la pestaña Series explica el fallo; aquí las medidas salen como orientativas
    P = {**cutter.PARAMS_DEFECTO, **{k[4:]: s[k] for k in s if isinstance(k, str) and k.startswith("cfg_")}, "series": series}
    return _optimizar(json.dumps(s.partidas, sort_keys=True), json.dumps(P, sort_keys=True))


def pagina_taller(opt, k, movil):
    s = st.session_state
    if not s.partidas:
        ui.rotulo("Taller")
        with st.container(key="hoja_sin_corte", horizontal_alignment="center"):
            ui.vacio("Nada que cortar", "Elige un presupuesto de la lista y pulsa «Cortes»." if movil else
                     "Los cortes salen de las ventanas del presupuesto.")
            if not movil:
                st.button("Ir al presupuesto", key="a_presupuesto", type="primary", on_click=_ir, args=("Presupuesto",))
        return
    P, resumen = opt["params"], cutter.resumen_por_categoria(opt)
    try:
        comparativa = cutter.comparativa_proveedores(opt, cargar_catalogos())
    except (OSError, ValueError):
        comparativa = []
    con_precio = [x for x in comparativa if x["total"]]
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        with st.container(width="stretch"):
            ui.rotulo("Cortes" if movil else "Taller", f"{s.d_n_factura}, {s.d_cliente_nombre or 'sin cliente'}")
        if not movil:
            with st.popover("Barra y disco", icon=":material/tune:"):
                st.number_input("Largo de la barra (mm)", 3000, 12000, step=500, key="cfg_largo_barra")
                st.number_input("Grosor del disco (mm)", 1, 10, step=1, key="cfg_kerf")
                st.number_input("Despunte por extremo (mm)", 0, 100, step=5, key="cfg_despunte")
                st.number_input("Retal que se guarda desde (mm)", 100, 3000, step=50, key="cfg_retal_min")
                st.number_input("Marco visto (mm)", 20, 120, step=5, key="cfg_marco_visto")
                st.checkbox("Contar junquillos", key="cfg_incluir_junquillo")
        d, partidas = datos(), list(s.partidas)  # la descarga corre en otro hilo, sin acceso a la sesión
        st.download_button("Hoja de taller", lambda: cutter.generar_pdf_optimizacion(
            d, partidas, opt, comparativa, k["base"], LOGO if os.path.exists(LOGO) else None),
            fichero("Corte", s.d_n_factura), "application/pdf", key="bajar_corte", type="primary", on_click="ignore",
            icon=":material/download:")
    netos, brutos = sum(r["m_netos"] for _, r in resumen), sum(r["m_brutos"] for _, r in resumen)
    ui.cifras([("Barras que hacen falta", sum(r["n_barras"] for _, r in resumen)), ("Perfil cortado", f"{num(netos, 1)} m"),
               ("Aprovechado", f"{num(netos / brutos * 100 if brutos else 0, 1)} %"),
               ("Perfilería más barata", next((ui.eur(x["total"]) for x in con_precio if x["es_mejor"]), "Sin tarifa"))])
    if opt["sin_comprobar"]:
        st.error(f"Medidas orientativas: no cortes {', '.join(opt['sin_comprobar'])} sin repasarlas a mano. "
                 "Se arregla en Series, con ventanas ya fabricadas.")
    if opt["de_catalogo"]:
        st.warning(f"{', '.join(opt['de_catalogo'])}: medidas del catálogo del fabricante, sin comprobar en el taller. "
                   "Cortad y montad antes una ventana de prueba.")
    if not opt["sin_comprobar"] and not opt["de_catalogo"]:
        st.success("Todas las series están comprobadas con ventanas ya fabricadas.")
    if any(g["excede"] for g in opt["grupos"]):
        st.error("Hay piezas más largas que la barra: esas no se pueden sacar enteras y el gasto sale corto.")
    if con_precio and not movil:
        with st.container(key="hoja_gasto"):
            st.subheader("Gasto por proveedor")
            ui.tabla(["Proveedor", "Perfilería", "Sobre la venta", "Estado"], [[
                x["nombre"], ui.eur(x["total"]),
                f"{num(cent(x['total']) / k['base'] * 100, 1)} %" if k["base"] else "Sin precio",
                "El más barato" if x["es_mejor"] else "Completo" if x["completo"] else f"Faltan {x['faltan']} tarifas"]
                for x in con_precio], (1, 2))

    with st.container(key="hoja_cortes"):
        barras, por_ventana = st.tabs(["Barra a barra", "Ventana a ventana"])
        with barras:
            for g in opt["grupos"]:
                n = g["n_barras"]
                ui.titular(f"{g['cat']}. {g['nombre']}", f"{g['color']}. {n} barra{'s' if n != 1 else ''} de "
                           f"{num(P['largo_barra'] / 1000)} m, sobran {num(g['retal_total'])} m")
                ui.barras(g, P)
        with por_ventana:
            for pp in opt["por_partida"]:
                p = pp["partida"]
                ui.titular(f"{pp['ref']}. {p['concepto']}", f"{pp['cantidad']} ud. de {p['ancho']} x {p['alto']} mm")
                st.caption(ui.texto(pp["medidas"]["texto"].capitalize()))
                ui.tabla(["Pieza", "Largo (mm)", "Corte", "Por ventana", "Total"],
                         [[desc, largo, ang, n, n * pp["cantidad"]]
                          for (_, desc, largo, ang), n in cutter.agrupar_despiece_unidad(pp["piezas"])], (1, 3, 4))


# ------------------------------------------------------------------ PÁGINA
def main():
    st.set_page_config(page_title="Presupuestos", page_icon=os.path.join(ui.APP_DIR, "LOGO-APP.ico"), layout="wide", initial_sidebar_state=232)
    ui.estilo()
    modulo_acceso.exigir()
    movil = ui.en_movil()
    if modulo_acceso.es_publica():
        try:
            modulo_ejemplos.cargar()
        except (OSError, ValueError, sqlite3.Error):
            pass  # sin ejemplos se trabaja igual; si el historial está mal, lo dice más abajo
    preparar(movil)
    s = st.session_state
    if movil and s.pagina not in PAGINAS_MOVIL:
        s.pagina = "Historial"
    menu(movil)
    if not (s.pagina == "Presupuesto" and s.modo == "ventana"):  # ahí sale junto al botón
        ui.aviso()
    choque = not movil and pisado()
    try:
        modulo_datos.cargar_historial()
    except (OSError, ValueError, sqlite3.Error) as e:
        st.error(f"El historial no se puede leer. No se ha tocado nada. Hay copias en datos/copias. {ui.texto(e)}")
        st.stop()
    if s.pagina == "Historial":
        pagina_historial(movil)
    elif s.pagina == "Tarifas":
        panel_tarifas.mostrar()
    elif s.pagina == "Series":
        mostrar_panel_series(PERFILES)
    elif s.pagina == "Ajustes":
        pagina_ajustes()
    else:
        k, opt = cuentas(s.partidas, s.d_descuento_pct, s.d_con_iva), corte()
        if s.pagina == "Taller":
            pagina_taller(opt, k, movil)
        else:
            pagina_presupuesto(k, opt)
    if not movil and not choque:  # el teléfono mira; el trabajo en curso es del ordenador
        autoguardar()


if __name__ == "__main__":
    main()
