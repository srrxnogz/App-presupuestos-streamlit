# -*- coding: utf-8 -*-
"""Puerta de entrada. En el ordenador entra directo; en una web pide clave, si hay una puesta, y frena los intentos."""
import base64
import hashlib
import hmac
import os
import threading
import time

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

N, R, P = 2 ** 15, 8, 1
INACTIVIDAD = 4 * 3600
ABIERTA = True  # decisión del dueño, 22-dic-2026: sin clave puesta entra cualquiera. Con clave_hash en los secrets, la pide


def crear_hash(clave):
    sal = os.urandom(16)
    h = hashlib.scrypt(clave.encode(), salt=sal, n=N, r=R, p=P, maxmem=2 ** 26, dklen=32)
    return base64.b64encode(sal + h).decode()


def comprobar(clave, guardado):
    try:
        b = base64.b64decode(guardado, validate=True)
        h = hashlib.scrypt(clave.encode(), salt=b[:16], n=N, r=R, p=P, maxmem=2 ** 26, dklen=32)
        return len(b) == 48 and hmac.compare_digest(h, b[16:])
    except ValueError:
        return False


class Freno:
    """Común a todos los visitantes: tras 5 fallos seguidos, cada intento espera el doble, hasta un minuto.
    Con una clave larga basta, y nadie puede dejar fuera al dueño mucho rato a base de fallar."""

    def __init__(self):
        self.fallos, self.hasta, self.candado = 0, 0.0, threading.Lock()

    def probar(self, funcion, ahora=time.monotonic):
        with self.candado:
            falta = self.hasta - ahora()
            if falta > 0:
                return None, int(falta) + 1
            if funcion():
                self.fallos = 0
                return True, 0
            self.fallos += 1
            if self.fallos >= 5:
                self.hasta = ahora() + min(60, 15 * 2 ** min(self.fallos - 5, 4))
            return False, 0


@st.cache_resource
def _freno():
    return Freno()


def en_este_ordenador():
    return os.environ.get("APP_LOCAL") == "1" and st.get_option("server.address") in ("127.0.0.1", "localhost")


def _clave_puesta():
    """La clave guardada, "" si no hay ninguna o None si no se ha podido saber (entonces no se abre)."""
    try:
        return str(st.secrets.get("clave_hash", ""))
    except StreamlitSecretNotFoundError:
        return ""
    except Exception:
        return None


def es_publica():
    return not en_este_ordenador() and ABIERTA and _clave_puesta() == ""


def exigir():
    if en_este_ordenador() or es_publica():
        return
    s, ahora = st.session_state, time.monotonic()
    if s.get("acceso_ok") and ahora - s.get("acceso_visto", 0) < INACTIVIDAD:
        s.acceso_visto = ahora
        return
    s.pop("acceso_ok", None)
    guardado = _clave_puesta()
    st.title("Presupuestos")
    if not guardado:
        st.error("Aplicación cerrada: falta configurar la clave de acceso.")
        st.stop()
    with st.form("entrada"):
        clave = st.text_input("Clave de acceso", type="password", max_chars=200)
        if st.form_submit_button("Entrar", type="primary"):
            ok, espera = _freno().probar(lambda: comprobar(clave, guardado))
            if ok:
                s.acceso_ok, s.acceso_visto = True, ahora
                st.rerun()
            st.error(f"Demasiados intentos. Espera {espera} segundos." if ok is None else "Clave incorrecta.")
    st.stop()
