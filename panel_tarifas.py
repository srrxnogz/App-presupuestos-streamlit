# -*- coding: utf-8 -*-
"""Página «Tarifas»: lo que cobra cada proveedor por la perfilería."""
import pandas as pd
import streamlit as st

import modulo_catalogos as mc
from interfaz import rotulo, texto


def _guardar(provs):
    try:
        mc.guardar_catalogos(provs)
        return True
    except OSError as e:
        st.error(f"No se ha podido guardar: {texto(e)}")
        return False


def mostrar():
    rotulo("Tarifas", "Lo que cobra cada proveedor por la perfilería.")
    try:
        provs = mc.cargar_catalogos()
    except (OSError, ValueError) as e:
        st.error(f"El fichero de tarifas no se puede leer y no se va a tocar: {texto(e)}")
        return
    a, b, c = st.columns([2, 1, 1], vertical_alignment="bottom", gap="small")
    ids = [p["id"] for p in provs]
    if ids:
        elegido = a.selectbox("Proveedor", ids, key="prov_sel",
                              format_func=lambda i: next((f"{p.get('nombre', '')}, {len(p.get('tarifas', []))} tarifas"
                                                          for p in provs if p["id"] == i), i))
    if b.button("Añadir proveedor", key="prov_nuevo", width="stretch"):
        provs.append(mc.nuevo_proveedor(len(provs) + 1))
        if _guardar(provs):
            st.rerun()
    c.download_button("Plantilla para rellenar", mc.plantilla_csv(), "plantilla_tarifas.csv", "text/csv", width="stretch")
    if not ids:
        st.info("No hay proveedores.")
        return
    prov = next(p for p in provs if p["id"] == elegido)

    with st.container(key="hoja_proveedor"):
        nombre = st.text_input("Nombre", prov.get("nombre", ""), key=f"pname_{prov['id']}", max_chars=60)
        if nombre != prov.get("nombre", ""):
            prov["nombre"] = nombre
            _guardar(provs)

        archivo = st.file_uploader("Subir tarifa en Excel (.xlsx), CSV o PDF, hasta 10 MB", type=["xlsx", "csv", "pdf"],
                                   key=f"uploader_{prov['id']}")
        if archivo is not None and st.button("Leer las tarifas del archivo", key=f"btn_proc_{prov['id']}"):
            contenido = archivo.getvalue()
            nuevas, mensaje = mc.extraer_tarifas(archivo.name, contenido)
            if nuevas:
                prov.setdefault("tarifas", []).extend(nuevas)
                prov.setdefault("archivos", []).append({"nombre": archivo.name[:120],
                                                        "ruta": mc.guardar_archivo(prov["id"], archivo.name, contenido)})
                if _guardar(provs):
                    st.session_state.aviso = ("success", f"{mensaje} Repásalas en la tabla.")
                    st.rerun()
            else:
                st.warning(texto(mensaje))
        if prov.get("archivos"):
            st.caption("Archivos leídos: " + texto(", ".join(x.get("nombre", "") for x in prov["archivos"])))

    with st.container(key="hoja_tarifas"):
        st.caption("Un asterisco en serie o color vale para todos. El precio por barra es el de la barra entera.")
        df = pd.DataFrame(prov.get("tarifas", []), columns=mc.COLUMNAS_TARIFA)
        df["precio"] = pd.to_numeric(df["precio"], errors="coerce")
        editado = st.data_editor(
            df, num_rows="dynamic", hide_index=True, width="stretch", placeholder="", key=f"editor_{prov['id']}_{len(df)}",
            column_config={
                "serie": st.column_config.TextColumn("Serie", required=True),
                "categoria": st.column_config.SelectboxColumn("Pieza", options=mc.CATEGORIAS_TARIFA, required=True),
                "color": st.column_config.TextColumn("Color"),
                "unidad": st.column_config.SelectboxColumn("Unidad", options=mc.UNIDADES, required=True),
                "precio": st.column_config.NumberColumn("Precio", format="euro", min_value=0.0, step=0.01, required=True),
                "referencia": st.column_config.TextColumn("Referencia")})
        a, b = st.columns(2)
        if a.button("Guardar tarifas", key=f"save_{prov['id']}", type="primary", width="stretch"):
            filas = editado.astype(object).where(editado.notna(), "").to_dict("records")
            prov["tarifas"] = [{**{k: str(f[k]).strip() for k in mc.COLUMNAS_TARIFA if k != "precio"},
                                "precio": float(f["precio"])} for f in filas if f["precio"] != "" and float(f["precio"]) > 0]
            if _guardar(provs):
                st.session_state.aviso = ("success", "Tarifas guardadas.")
                st.rerun()
        with b.popover("Quitar proveedor", width="stretch"):
            st.write("Se quitan también sus tarifas.")
            if st.button("Quitarlo", key=f"del_{prov['id']}"):
                if _guardar([p for p in provs if p["id"] != prov["id"]]):
                    st.session_state.pop("prov_sel", None)
                    st.rerun()
