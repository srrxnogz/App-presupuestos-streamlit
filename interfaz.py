# -*- coding: utf-8 -*-
"""Piezas visuales. Todo texto escrito por alguien pasa por escape() antes de llegar a la pantalla."""
import os
import re
from html import escape

import streamlit as st

from modulo_cuentas import num, pct

APP_DIR = os.path.dirname(os.path.abspath(__file__))


def eur(x):
    return f"{num(x)} €"


def texto(x):
    """Para avisos de Streamlit, que interpretan Markdown: lo deja como texto corriente."""
    return re.sub(r"([\\`*_{}\[\]()#+\-!|<>~:$])", r"\\\1", str(x or ""))


@st.cache_data(show_spinner=False)
def _css(version):  # sin guion bajo delante: Streamlit no miraría si ha cambiado
    partes = []
    for f in ("tokens.css", "app.css"):
        with open(os.path.join(APP_DIR, "estilo", f), encoding="utf-8") as x:
            partes.append(x.read())
    return "\n".join(partes)


def estilo():
    st.html(f"<style>{_css(tuple(os.path.getmtime(os.path.join(APP_DIR, 'estilo', f)) for f in ('tokens.css', 'app.css')))}</style>")


def en_movil():
    """Un teléfono solo consulta. Una tableta cuenta como ordenador."""
    return bool(re.search(r"iPhone|iPod|Android.*Mobile|Windows Phone", st.context.headers.get("User-Agent") or ""))


def aviso():
    """El resultado de lo último que se ha pulsado."""
    if st.session_state.get("aviso"):
        tipo, mensaje = st.session_state.pop("aviso")
        getattr(st, tipo)(texto(mensaje))


def lema(nombre):
    n = escape(nombre.strip()[:24] or "Presupuestos")
    st.html(f'<div class="lema"><b>{n}<i>.</i></b><span>Presupuestos y corte</span></div>')


def rotulo(titulo, detalle=""):
    st.html(f'<div class="rotulo"><h1>{escape(titulo)}</h1><p>{escape(detalle)}</p></div>')


def sello(opt):
    """Si las medidas de corte se pueden usar o no."""
    if opt["sin_comprobar"]:
        clase, titulo, detalle = "no", "No cortar todavía", f"{', '.join(opt['sin_comprobar'])}: medidas de corte orientativas."
    elif opt["de_catalogo"]:
        clase, titulo, detalle = "ojo", "Haced antes una de prueba", f"{', '.join(opt['de_catalogo'])}: medidas de catálogo."
    else:
        clase, titulo, detalle = "si", "Medidas comprobadas", "Con ventanas ya fabricadas en el taller."
    st.html(f'<div class="sello {clase}"><div><b>{titulo}</b>{escape(detalle)}</div></div>')


def resumen_cuentas(k, descuento_pct):
    filas = []
    if k["descuento"]:
        filas += [("Suma de ventanas", eur(k["subtotal"])), (f"Descuento {pct(descuento_pct)} %", f"-{eur(k['descuento'])}")]
    filas += [("Base imponible", eur(k["base"])), (f"IVA {k['iva_pct']} %", eur(k["iva"]))]
    st.html(f'<div class="total"><span>Total del presupuesto</span><strong>{eur(k["total"])}</strong></div>')
    st.html('<dl class="cuentas">' + "".join(f"<div><dt>{a}</dt><dd>{b}</dd></div>" for a, b in filas) + "</dl>")


def ventana(i, p, descripcion, total):
    st.html(f'<div class="ventana"><div class="linea"><b>{escape(str(p["concepto"]))}</b><span class="ref">V{i}</span></div>'
            f'<p>{int(p["ancho"])} x {int(p["alto"])} mm. {escape(descripcion)}</p>'
            f'<p>{escape(str(p["perfil"]))}. {escape(str(p["vidrio"]))}. {escape(str(p["color"]))}.</p>'
            f'<div class="linea pie"><span>{int(p["cantidad"])} x {eur(p["precio_unitario"])}</span><b>{eur(total) if total else "Sin precio"}</b></div></div>')


def vacio(titulo, detalle):
    st.html('<div class="vacio"><i></i>'
            f'<b>{escape(titulo)}</b><p>{escape(detalle)}</p></div>')


def cifras(pares):
    st.html('<div class="cifras">' + "".join(f"<div><span>{escape(a)}</span><strong>{escape(str(b))}</strong></div>"
                                             for a, b in pares) + "</div>")


def quien(nombre, detalle):
    st.html(f'<div class="quien"><b>{escape(nombre)}</b><span>{escape(detalle)}</span></div>')


def dinero(x):
    st.html(f'<div class="dinero">{eur(x)}</div>')


def titular(titulo, detalle):
    st.html(f'<div class="titular"><b>{escape(titulo)}</b><span>{escape(detalle)}</span></div>')


def tabla(cabecera, filas, numericas=()):
    def fila(t, xs):
        return "<tr>" + "".join(f'<{t} class="{"n" if j in numericas else ""}">{escape(str(x))}</{t}>'
                                for j, x in enumerate(xs)) + "</tr>"
    st.html(f'<table class="libro">{fila("th", cabecera)}{"".join(fila("td", f) for f in filas)}</table>')


def barras(grupo, P):
    """Cada barra a escala: lo que mide en pantalla es proporcional a lo que se corta."""
    largo, out = P["largo_barra"], []
    clase = "c-" + grupo["cat"].split()[0]
    for n, b in enumerate(grupo["barras"], start=1):
        trozos = "".join(
            f'<div class="trozo {clase}" style="width:{min(100, 100 * z["largo"] / largo):.3f}%" '
            f'title="{escape(z["desc"])}, {z["largo"]} mm, {escape(z["ref"])}"><b>{z["largo"]}</b><br>{escape(z["ref"])}</div>'
            for z in b["piezas"])
        sobra = "No cabe en la barra" if b["excede"] else f"sobran {b['retal']} mm" + (
            "<b>Retal para guardar</b>" if b["retal"] >= P["retal_min"] else "")
        out.append(f'<div class="barra{" mala" if b["excede"] else ""}"><span>Barra {n}</span>'
                   f'<div class="tubo">{trozos}</div><span class="sobra">{sobra}</span></div>')
    st.html(f'<div class="grupo">{"".join(out)}</div>')
