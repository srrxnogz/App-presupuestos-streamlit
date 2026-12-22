# -*- coding: utf-8 -*-
"""Página «Series»: el taller mete ventanas ya fabricadas y la aplicación saca los descuentos y se comprueba sola."""
import uuid

import pandas as pd
import streamlit as st

import modulo_series as ms
from interfaz import rotulo, texto

TIPOS = ["Practicable", "Corredera", "Abatible", "Fijo", "Balconera"]
ESTADO = {"catalogo": "de catálogo, sin comprobar", "comprobada": "comprobada", "pendiente": "faltan ventanas", "falla": "no acierta"}


def _num(v):
    return None if v is None or pd.isna(v) else float(v)


def _guardar(series):
    try:
        ms.guardar_series(series)
        return True
    except OSError as e:
        st.error(f"No se ha podido guardar: {e}")
        return False


def _alta(series, perfiles):
    with st.expander("Añadir una serie", expanded=not series):
        c1, c2, c3 = st.columns([2, 1, 1])
        perfil = c1.selectbox("Perfilería", [*perfiles, "Otra (escribirla)"], key="serie_perfil")
        if perfil == "Otra (escribirla)":
            perfil = c1.text_input("Nombre, igual que en la partida", key="serie_otra").strip()
        tipo = c2.selectbox("Apertura", TIPOS, key="serie_tipo")
        hojas = c3.number_input("Hojas", 1, 6, 2 if tipo == "Corredera" else 1, key=f"serie_hojas_{tipo}")
        variante = st.checkbox("Lleva zócalo o travesaño", key="serie_variante")
        if st.button("Crear serie", key="serie_crear"):
            hojas = 1 if tipo == "Fijo" else (max(2, int(hojas)) if tipo == "Corredera" else int(hojas))
            if not perfil:
                st.error("Escribe el nombre de la perfilería.")
            elif ms.buscar(series, (ms.norm(perfil), tipo, hojas, variante)):
                st.error("Esa serie ya existe.")
            else:
                series.append(ms.nueva_serie(perfil, tipo, hojas, variante))
                if _guardar(series):
                    st.rerun()


def _piezas(serie):
    st.subheader("1. Piezas que se cortan")
    st.caption("Quita, añade o corrige filas hasta que sea como en el taller.")
    df = pd.DataFrame(serie["piezas"], columns=["id", "pieza", "categoria", "base", "divisor", "uds", "angulo",
                                                "perfil_ref", "ajuste"])
    df["ajuste"] = pd.to_numeric(df["ajuste"])
    ed = st.data_editor(
        df, key=f"piezas_{serie['id']}", num_rows="dynamic", hide_index=True, width="stretch", placeholder="",
        column_config={
            "id": None,
            "pieza": st.column_config.TextColumn("Pieza", required=True),
            "categoria": st.column_config.SelectboxColumn(
                "Tipo", options=["Marco", "Hoja", "Travesaño / Montante", "Junquillo"], required=True),
            "base": st.column_config.SelectboxColumn("Se calcula con", options=["Ancho", "Alto"], required=True),
            "divisor": st.column_config.NumberColumn("Dividido entre", min_value=1, step=1, required=True),
            "uds": st.column_config.NumberColumn("Unidades", min_value=1, step=1, required=True),
            "angulo": st.column_config.SelectboxColumn("Corte", options=["45/45", "90/90", "45/90"], required=True),
            "perfil_ref": st.column_config.TextColumn("Ref. del perfil"),
            "ajuste": st.column_config.NumberColumn(
                "Descuento fijo (mm)", help="Vacío: se calcula solo con las ventanas. Negativo si se resta.")})
    piezas = []
    for f in ed.to_dict("records"):
        if any(pd.isna(f[k]) or f[k] == "" for k in ("pieza", "categoria", "base", "divisor", "uds", "angulo")):
            continue
        piezas.append({"id": f["id"] if isinstance(f["id"], str) and f["id"] else uuid.uuid4().hex[:8],
                       "pieza": str(f["pieza"]).strip(), "categoria": f["categoria"], "base": f["base"],
                       "divisor": int(f["divisor"]), "uds": int(f["uds"]), "angulo": f["angulo"],
                       "perfil_ref": "" if pd.isna(f["perfil_ref"]) else str(f["perfil_ref"]).strip(),
                       "ajuste": _num(f["ajuste"])})
    return piezas


def _ventanas(serie):
    st.subheader("2. Ventanas ya fabricadas")
    st.caption("Medidas reales de corte, en mm. El alto, sin el cajón de la persiana.")
    cols = {z["id"]: z["pieza"] for z in serie["piezas"]}
    df = pd.DataFrame([{"nota": w.get("nota", ""), "ancho": w["ancho"], "alto": w["alto"],
                        **{i: w["medidas"].get(i) for i in cols}} for w in serie["ventanas"]],
                      columns=["nota", "ancho", "alto", *cols])
    for k in ["ancho", "alto", *cols]:
        df[k] = pd.to_numeric(df[k])
    df["nota"] = df["nota"].astype(str)
    ed = st.data_editor(
        df, key=f"ventanas_{serie['id']}_{'_'.join(cols)}", num_rows="dynamic", hide_index=True,
        width="stretch", placeholder="",
        column_config={"nota": st.column_config.TextColumn("Trabajo"),
                       "ancho": st.column_config.NumberColumn("Ancho", min_value=1),
                       "alto": st.column_config.NumberColumn("Alto", min_value=1),
                       **{i: st.column_config.NumberColumn(n, min_value=1) for i, n in cols.items()}})
    out = []
    for f in ed.to_dict("records"):
        if _num(f["ancho"]) is None or _num(f["alto"]) is None:
            continue
        out.append({"nota": "" if pd.isna(f["nota"]) else str(f["nota"]), "ancho": _num(f["ancho"]),
                    "alto": _num(f["alto"]),
                    "medidas": {i: _num(f[i]) for i in cols if _num(f[i]) is not None}})
    return out


def _resultado(serie):
    ev = ms.evaluar(serie)
    st.subheader("3. Resultado")
    {"comprobada": st.success, "catalogo": st.warning, "pendiente": st.warning, "falla": st.error}[ev["estado"]](
        texto(f"{ms.nombre_serie(serie)}: {ev['texto']}"))
    if ev["incompletas"]:
        st.caption(f"{ev['incompletas']} ventana(s) sin todas las medidas: no cuentan.")
    st.caption("Cada ventana se calcula con los descuentos sacados de las demás, no con los suyos. Bajo cada pieza, la diferencia en mm.")
    if ev["filas"]:
        fijas = lambda f: {"Trabajo": f["ventana"].get("nota", ""), "Ancho": f["ventana"]["ancho"], "Alto": f["ventana"]["alto"],
                           "¿Acierta?": "Sí" if f["ok"] else "No"}
        st.dataframe(pd.DataFrame([{**fijas(f), **{f"{k} (dif.)" if k in fijas(f) else k: v for k, v in f["diferencias"].items()}}
                                   for f in ev["filas"]]),
            hide_index=True, width="stretch")
    st.dataframe(pd.DataFrame([{
        "Pieza": z["pieza"],
        "Fórmula": z["base"] + (f" / {z['divisor']}" if z["divisor"] != 1 else ""),
        "Descuento (mm)": ev["ajustes"][z["id"]],
        "Origen": ("del catálogo" if serie.get("fuente") else "escrito a mano") if z.get("ajuste") is not None else "calculado con las ventanas"}
        for z in serie["piezas"]]), hide_index=True, width="stretch")


def mostrar_panel_series(perfiles):
    rotulo("Series", "Descuentos de corte de cada perfilería.")
    st.write("Mete ventanas que ya fabricasteis y salieron bien. La aplicación saca los descuentos y comprueba si acierta. "
             "Mientras una serie no esté comprobada, sus medidas salen marcadas como orientativas.")
    try:
        series = ms.cargar_series()
    except (OSError, ValueError) as e:
        st.error(f"El fichero de series no se puede leer y no se va a tocar: {e}")
        return
    _alta(series, perfiles)
    if not series:
        return
    serie = st.selectbox("Serie", series, key="serie_sel",
                         format_func=lambda s: f"{ms.nombre_serie(s)}: {ESTADO[ms.evaluar(s)['estado']]}")
    with st.container(key="hoja_piezas"):
        piezas = _piezas(serie)
        if piezas != serie["piezas"]:
            if st.button("Guardar piezas", key="guardar_piezas", type="primary"):
                serie["piezas"] = piezas
                serie.pop("fuente", None)  # ya no es lo que dice el catálogo
                if _guardar(series):
                    st.rerun()
            st.info("Guarda las piezas antes de seguir con las ventanas.")
            return
    with st.container(key="hoja_fabricadas"):
        ventanas = _ventanas(serie)
        if ventanas != serie["ventanas"]:
            if st.button("Guardar ventanas", key="guardar_ventanas", type="primary"):
                serie["ventanas"] = ventanas
                if _guardar(series):
                    st.rerun()
            st.info("Hay ventanas sin guardar.")
    with st.container(key="hoja_resultado"):
        _resultado(serie)
