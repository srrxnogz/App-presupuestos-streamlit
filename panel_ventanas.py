# -*- coding: utf-8 -*-
"""Pantalla de ventanas: hacer una rápida, cambiarla hueco a hueco y corregir las que ya están en el presupuesto."""
import base64
import copy
import io
import json

import streamlit as st
from PIL import Image, ImageChops

import modulo_iwindoor as iw
from catalogo_opciones import MANUAL, PERFILES, VIDRIOS
import interfaz as ui
from interfaz import texto
from modulo_cuentas import cent, importe

TIPOS = ["Practicable", "Corredera", "Abatible", "Fijo", "Balconera"]
COLORES = list(iw.COLOR_MAP_IWD)
ORIENTACIONES = {"Practicable": ["Izquierda", "Derecha", "Fija"], "Abatible": ["Arriba", "Abajo", "Fija"],
                 "Balconera": ["Izquierda", "Derecha", "Fija"]}
INICIO = {"f_concepto": "", "f_ancho": 1200, "f_alto": 1400, "f_tipo": "Practicable", "f_hojas": 2,
          "f_perfil": PERFILES[0], "f_perfil_txt": "", "f_vidrio": VIDRIOS[0], "f_vidrio_txt": "",
          "f_color": COLORES[0], "f_color_txt": "", "f_trav": False, "f_pers": False, "f_osc": False,
          "f_cant": 1, "f_precio": 0.0}

# ------------------------------------------------------------------ DIBUJO EN EL QUE SE PINCHA
_JS = """
export default function ({ data, parentElement, setTriggerValue }) {
  const raiz = parentElement.querySelector('.lienzo');
  const NS = 'http://www.w3.org/2000/svg', [X, Y, W, H] = data.vista, L = 700;
  raiz.style.setProperty('--w', W); raiz.style.setProperty('--h', H);
  const img = document.createElement('img');
  img.src = data.imagen; img.alt = data.texto;
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', `${X} ${Y} ${W} ${H}`);
  img.style.cssText = `width:${100 * L / W}%;left:${-100 * X / W}%;top:${-100 * Y / H}%`;
  raiz.replaceChildren(img, svg);
  if (!data.activo) return;
  const poner = (etiqueta, atributos) => {
    const e = document.createElementNS(NS, etiqueta);
    for (const [k, v] of Object.entries(atributos)) e.setAttribute(k, v);
    svg.appendChild(e); return e;
  };
  for (const [c, f, x0, y0, x1, y1] of data.geo.huecos) {
    const sel = data.sel[0] === c && data.sel[1] === f;
    const h = poner('rect', { x: x0, y: y0, width: Math.max(1, x1 - x0), height: Math.max(1, y1 - y0),
      class: sel ? 'hueco elegido' : 'hueco', tabindex: 0, role: 'button', 'aria-pressed': sel,
      'aria-label': `Cuerpo ${c + 1}, hueco ${f + 1}` });
    const elegir = () => setTriggerValue('sel', [c, f]);
    h.onclick = elegir;
    h.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); elegir(); } };
  }
  const asa = (vertical, c, f, a, b, d, mm) => {
    const pos = (p) => vertical ? { x1: p, y1: b, x2: p, y2: d } : { x1: b, y1: p, x2: d, y2: p };
    const linea = poner('line', { ...pos(a), class: vertical ? 'asa v' : 'asa h' });
    const cota = poner('text', { x: vertical ? a : (b + d) / 2, y: vertical ? b + 24 : a - 12, class: 'cota' });
    let desde = null, nuevo = mm;
    linea.onpointerdown = (e) => { desde = vertical ? e.clientX : e.clientY; linea.setPointerCapture(e.pointerId); linea.classList.add('viva'); };
    linea.onpointermove = (e) => {
      if (desde === null) return;
      const u = ((vertical ? e.clientX : e.clientY) - desde) * W / svg.getBoundingClientRect().width;
      nuevo = Math.round((mm + u / data.geo.escala) / 5) * 5;
      for (const [k, v] of Object.entries(pos(a + (nuevo - mm) * data.geo.escala))) linea.setAttribute(k, v);
      cota.textContent = `${nuevo} mm`;
    };
    linea.onpointerup = () => { if (desde !== null && nuevo !== mm) setTriggerValue('mover', [c, f, nuevo]); desde = null; };
  };
  for (const [c, x, y0, y1, mm] of data.geo.montantes) asa(true, c, -1, x, y0, y1, mm);
  for (const [c, f, x0, y, x1, mm] of data.geo.travesanos) asa(false, c, f, y, x0, x1, mm);
}
"""
_CSS = """
.lienzo { position: relative; overflow: hidden; width: min(100%, 50vh * var(--w) / var(--h)); aspect-ratio: var(--w) / var(--h); margin: 0 auto; }
.lienzo img { position: absolute; max-width: none; height: auto; mix-blend-mode: multiply; }
.lienzo svg { position: absolute; inset: 0; width: 100%; height: 100%; }
.hueco { fill: transparent; cursor: pointer; }
.hueco:hover { fill: color-mix(in srgb, #d99a00 10%, transparent); }
.hueco.elegido { stroke: #d99a00; stroke-width: 4; fill: color-mix(in srgb, #d99a00 8%, transparent); }
.hueco:focus-visible { outline: 3px solid var(--st-text-color); }
.asa { stroke: transparent; stroke-width: 22; touch-action: none; }
.asa.v { cursor: ew-resize; } .asa.h { cursor: ns-resize; }
.asa:hover, .asa.viva { stroke: color-mix(in srgb, #d99a00 45%, transparent); stroke-width: 10; }
/* borde del color del fondo: se lee encima de la barra */
.cota { font: 700 22px var(--st-font); fill: #8a5f00; stroke: var(--st-background-color); stroke-width: 6; paint-order: stroke; text-anchor: middle; pointer-events: none; }
"""
_lienzo = st.components.v2.component("lienzo_ventana", html='<div class="lienzo"></div>', css=_CSS, js=_JS)


@st.cache_data(max_entries=300, show_spinner=False)
def plano(diseno_json):
    img = iw.generar_croquis_avanzado(json.loads(diseno_json))
    b = io.BytesIO()
    img.convert("RGB").save(b, "PNG")
    return b.getvalue(), img.info["geometria"]


def _png(d):
    return plano(json.dumps(d, sort_keys=True))


@st.cache_data(max_entries=300, show_spinner=False)
def miniatura(diseno_json):
    """El mismo dibujo sin el papel que le sobra alrededor, y qué trozo del plano ocupa: x, y, ancho, alto."""
    img = Image.open(io.BytesIO(plano(diseno_json)[0]))
    x0, y0, x1, y1 = ImageChops.difference(img, Image.new("RGB", img.size, "white")).getbbox() or (0, 0, *img.size)
    x0, y0, x1, y1 = max(0, x0 - 6), max(0, y0 - 6), min(img.width, x1 + 6), min(img.height, y1 + 6)
    b = io.BytesIO()
    img.crop((x0, y0, x1, y1)).save(b, "PNG")
    return b.getvalue(), [x0, y0, x1 - x0, y1 - y0]


# ------------------------------------------------------------------ ESTADO
def preparar():
    s = st.session_state
    for k, v in INICIO.items():
        s.setdefault(k, v)
    for i in range(6):
        s.setdefault(f"f_ori_{i}", "Derecha" if i == 1 else "Izquierda")
    for k in [k for k in s if isinstance(k, str) and k.startswith("f_")]:
        s[k] = s[k]  # Streamlit olvida los campos que una pasada no pinta; así no
    for k, v in (("diseno", None), ("sel", [0, 0]), ("ver", 0), ("editando", None), ("modo", "lista")):
        s.setdefault(k, v)


def _orientar():
    """Manos por defecto: dos hojas enfrentadas, tres con la del centro fija."""
    s, n = st.session_state, st.session_state.f_hojas
    if s.f_tipo == "Corredera":
        s.f_hojas = max(2, n)
    for i in range(6):
        if s.f_tipo == "Abatible":
            v = "Fija" if n == 3 and i == 1 else "Arriba"
        else:
            v = "Fija" if n == 3 and i == 1 else "Derecha" if n > 1 and i >= n // 2 else "Izquierda"
        s[f"f_ori_{i}"] = v


def _elegido(campo):
    s = st.session_state
    return s[f"{campo}_txt"].strip() if s[campo] == MANUAL else s[campo]


def _hojas():
    s = st.session_state
    return 1 if s.f_tipo == "Fijo" else max(2, s.f_hojas) if s.f_tipo == "Corredera" else s.f_hojas


def _partida():
    s, n = st.session_state, _hojas()
    p = {"concepto": s.f_concepto.strip(), "ancho": int(s.f_ancho), "alto": int(s.f_alto), "tipo": s.f_tipo,
         "num_hojas": n, "perfil": _elegido("f_perfil"), "vidrio": _elegido("f_vidrio"), "color": _elegido("f_color"),
         "cantidad": int(s.f_cant), "precio_unitario": float(cent(s.f_precio)),
         "con_travesano": bool(s.f_trav and s.f_tipo in ("Practicable", "Balconera")), "con_persiana": bool(s.f_pers),
         "es_oscilobatiente": bool(s.f_osc and s.f_tipo == "Practicable"),
         "orientaciones_hojas": [s[f"f_ori_{i}"] for i in range(n)] if s.f_tipo in ORIENTACIONES else []}
    if s.diseno:
        d = copy.deepcopy(s.diseno)
        d["color"] = p["color"]
        p.update(diseno=d, tipo="Composición", num_hojas=1, con_travesano=False, es_oscilobatiente=False,
                 orientaciones_hojas=[])
    p["concepto"] = p["concepto"] or ("Ventana a medida" if s.diseno else {
        "Fijo": "Ventana fija", "Balconera": "Balconera"}.get(s.f_tipo, f"Ventana {s.f_tipo.lower()}")
        + ("" if n == 1 else f" de {n} hojas"))
    return p


def _exteriores():
    s = st.session_state
    if s.diseno:
        iw.cambiar_total(s.diseno, s.f_ancho, s.f_alto, s.f_pers)
        s.ver += 1


def _a_huecos():
    s = st.session_state
    s.diseno, s.sel = iw.diseno_de_partida(_partida()), [0, 0]
    s.ver += 1


def _a_rapida():
    st.session_state.diseno = None


def _terminar():
    s = st.session_state
    s.editando, s.diseno, s.sel, s.modo = None, None, [0, 0], "lista"


def _nueva():
    s = st.session_state
    _terminar()
    s.f_concepto, s.f_cant, s.f_precio, s.modo = "", 1, 0.0, "ventana"


def _guardar(otra=False):
    s = st.session_state
    p = _partida()
    fallos = iw.validar_diseno(iw.diseno_de_partida(p))
    if not (p["perfil"] and p["vidrio"] and p["color"]):
        fallos.append("Falta escribir la perfilería, el vidrio o el color.")
    if fallos:
        s.aviso = ("error", " ".join(fallos))
        return
    if s.editando is None:
        s.partidas.append(p)
        s.aviso = ("success", "Ventana añadida." + ("" if p["precio_unitario"] else " Está sin precio."))
    else:
        s.partidas[s.editando] = p
        s.aviso = ("success", f"Ventana V{s.editando + 1} corregida.")
    if otra:
        _nueva()
    else:
        _terminar()


def _editar(i):
    s = st.session_state
    p = s.partidas[i]
    s.f_concepto, s.f_ancho, s.f_alto = p["concepto"], int(p["ancho"]), int(p["alto"])
    s.f_tipo = p["tipo"] if p["tipo"] in TIPOS else "Practicable"
    s.f_hojas = min(6, max(1, int(p.get("num_hojas") or 1)))
    for campo, lista in (("perfil", PERFILES), ("vidrio", VIDRIOS), ("color", COLORES)):
        v = p.get(campo) or ""
        s[f"f_{campo}"], s[f"f_{campo}_txt"] = (v, "") if v in lista else (MANUAL, v)
    s.f_trav, s.f_pers = bool(p.get("con_travesano")), bool(p.get("con_persiana"))
    s.f_osc = bool(p.get("es_oscilobatiente"))
    s.f_cant, s.f_precio = int(p["cantidad"]), float(p["precio_unitario"])
    _orientar()
    for j, o in enumerate((p.get("orientaciones_hojas") or [])[:6]):
        if o in ORIENTACIONES.get(s.f_tipo, []):
            s[f"f_ori_{j}"] = o
    s.diseno = copy.deepcopy(p["diseno"]) if p.get("diseno") else None
    s.editando, s.sel, s.modo = i, [0, 0], "ventana"
    s.ver += 1


def _duplicar(i):
    st.session_state.partidas.insert(i + 1, copy.deepcopy(st.session_state.partidas[i]))
    _terminar()


def _quitar_partida(i):
    st.session_state.partidas.pop(i)
    _terminar()


# ------------------------------------------------------------------ EDITOR DE HUECOS
def _hacer(funcion, *extra, clave=None):
    """Aplica un cambio al hueco elegido. `clave` es el campo del que sale el valor."""
    s = st.session_state
    c, f = s.sel
    funcion(s.diseno, c, f, *extra, *([s[clave]] if clave else []))
    c = min(c, len(s.diseno["columnas"]) - 1)
    s.sel = [c, min(f, len(s.diseno["columnas"][c]["filas"]) - 1)]
    s.ver += 1


def _mano(d, c, f, i, valor):
    d["columnas"][c]["filas"][f]["orientaciones"][i] = valor


def _bajo(d, c, f, valor):
    h = d["columnas"][c]["filas"][f]
    h["zocalo"], h["travesano"] = valor == "Zócalo", valor == "Travesaño"


def del_dibujo(sel, mover):
    """Lo que llega del navegador se comprueba antes de usarlo. Devuelve si ha cambiado algo."""
    s = st.session_state
    cols = s.diseno["columnas"]

    def vale(x, n):
        return isinstance(x, (list, tuple)) and len(x) == n and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and -1 <= v < 100000 for v in x)
    if vale(sel, 2) and 0 <= sel[0] < len(cols) and 0 <= sel[1] < len(cols[int(sel[0])]["filas"]):
        s.sel = [int(sel[0]), int(sel[1])]
    elif vale(mover, 3) and 0 <= mover[0] < len(cols):
        c, f, mm = int(mover[0]), int(mover[1]), mover[2]
        if f < 0:
            iw.cambiar_ancho(s.diseno, c, mm)
        elif f < len(cols[c]["filas"]):
            iw.cambiar_alto(s.diseno, c, f, mm)
    else:
        return False
    s.ver += 1
    return True


def _editor():
    s = st.session_state
    d, (c, f) = s.diseno, s.sel
    col = d["columnas"][c]
    h = col["filas"][f]

    def k(x):
        return f"g_{s.ver}_{x}"
    huecos = [(i, j) for i, x in enumerate(d["columnas"]) for j in range(len(x["filas"]))]
    st.selectbox("Hueco elegido", huecos, huecos.index((c, f)), key=k("hueco"),
                 format_func=lambda x: f"Cuerpo {x[0] + 1}, hueco {x[1] + 1}: "
                                       f"{d['columnas'][x[0]]['filas'][x[1]]['tipo'].lower()}, "
                                       f"{d['columnas'][x[0]]['ancho']} x {d['columnas'][x[0]]['filas'][x[1]]['alto']}",
                 on_change=lambda: s.update(sel=list(s[k("hueco")]), ver=s.ver + 1),
                 help="También puedes pincharlo en el dibujo y arrastrar las divisiones.")
    a, b = st.columns(2)
    a.selectbox("Qué lleva", iw.TIPOS_HUECO, iw.TIPOS_HUECO.index(h["tipo"]), key=k("tipo"),
                on_change=_hacer, args=(iw.poner_tipo,), kwargs={"clave": k("tipo")})
    if h["tipo"] in ("Practicable", "Abatible", "Corredera", "Puerta"):
        op = [2, 3, 4, 5, 6] if h["tipo"] == "Corredera" else [1, 2, 3]
        n = int(h.get("num_hojas") or op[0])
        op = sorted({*op, n})
        b.selectbox("Hojas", op, op.index(n), key=k("hojas"), on_change=_hacer, args=(iw.poner_hojas,),
                    kwargs={"clave": k("hojas")})
    opciones = {"Practicable": iw.ORIENT_PRACTICABLE, "Abatible": iw.ORIENT_ABATIBLE, "Puerta": iw.ORIENT_PUERTA}.get(h["tipo"])
    if opciones:
        for i, (sitio, o) in enumerate(zip(st.columns(len(h["orientaciones"])), h["orientaciones"])):
            sitio.selectbox(f"Hoja {i + 1}", opciones, opciones.index(o) if o in opciones else 0, key=k(f"mano{i}"),
                            on_change=_hacer, args=(_mano, i), kwargs={"clave": k(f"mano{i}")})
    if h["tipo"] in ("Practicable", "Puerta"):
        op = ["Vidrio entero", "Travesaño", "Zócalo"]
        st.radio("Parte baja", op, 2 if h.get("zocalo") else 1 if h.get("travesano") else 0, key=k("bajo"),
                 horizontal=True, on_change=_hacer, args=(_bajo,), kwargs={"clave": k("bajo")})
    a, b = st.columns(2)
    varios, altos = len(d["columnas"]) > 1, len(col["filas"]) > 1
    a.number_input("Ancho del cuerpo (mm)", 1, 10000, int(col["ancho"]), 10, key=k("ancho"), disabled=not varios,
                   on_change=_hacer, args=(lambda d, c, f, v: iw.cambiar_ancho(d, c, v),), kwargs={"clave": k("ancho")})
    b.number_input("Alto del hueco (mm)", 1, 10000, int(h["alto"]), 10, key=k("alto"), disabled=not altos,
                   on_change=_hacer, args=(iw.cambiar_alto,), kwargs={"clave": k("alto")})
    a, b = st.columns(2)
    a.button("Partir con montante", key="g_montante", width="stretch", on_click=_hacer, args=(iw.dividir, "vertical"),
             disabled=not iw.se_puede_dividir(d, c, f, "vertical"))
    b.button("Partir con travesaño", key="g_travesano", width="stretch", on_click=_hacer, args=(iw.dividir, "horizontal"),
             disabled=not iw.se_puede_dividir(d, c, f, "horizontal"))
    a, b = st.columns(2)
    a.button("Quitar este hueco", key="g_quitar", width="stretch", on_click=_hacer, args=(iw.quitar,), disabled=len(huecos) < 2)
    b.button("Igualar medidas", key="g_igualar", width="stretch", on_click=_hacer, args=(lambda d, c, f: iw.igualar(d),),
             disabled=len(huecos) < 2)
    st.button("Volver a la ventana rápida", key="g_rapida", on_click=_a_rapida, type="tertiary",
              help="Descarta las divisiones de este dibujo.")


# ------------------------------------------------------------------ PANTALLA
def _con_manual(sitio, etiqueta, campo, lista):
    sitio.selectbox(etiqueta, [*lista, MANUAL], key=campo)
    if st.session_state[campo] == MANUAL:
        sitio.text_input(f"{etiqueta}: escríbelo", key=f"{campo}_txt", max_chars=80)


def _formulario():
    s = st.session_state
    with st.container(key="hoja_medidas"):
        st.subheader("Medidas y apertura")
        a, b = st.columns(2)
        a.number_input("Ancho (mm)", 300, 4000, step=10, key="f_ancho", on_change=_exteriores)
        b.number_input("Alto (mm)", 300, 3500, step=10, key="f_alto", on_change=_exteriores)
        if s.diseno:
            _editor()
        else:
            st.segmented_control("Apertura", TIPOS, key="f_tipo", on_change=_orientar, required=True, width="stretch")
            if s.f_tipo != "Fijo":
                st.segmented_control("Hojas", [2, 3, 4, 5, 6] if s.f_tipo == "Corredera" else [1, 2, 3, 4, 5, 6],
                                     key="f_hojas", on_change=_orientar, required=True, width="stretch")
            if s.f_tipo in ORIENTACIONES:
                for i in range(0, s.f_hojas, 3):
                    for j, sitio in enumerate(st.columns(min(3, s.f_hojas)), start=i):
                        if j < s.f_hojas:
                            sitio.selectbox(f"Hoja {j + 1} abre a" if s.f_tipo != "Abatible" else f"Hoja {j + 1} abre hacia",
                                            ORIENTACIONES[s.f_tipo], key=f"f_ori_{j}")
        with st.container(key="extras", horizontal=True, gap="medium"):
            if not s.diseno and s.f_tipo == "Practicable":
                st.toggle("Oscilobatiente", key="f_osc")
            if not s.diseno and s.f_tipo in ("Practicable", "Balconera"):
                st.toggle("Travesaño en la hoja", key="f_trav", help="La balconera de más de 1.800 mm lo lleva siempre.")
            st.toggle("Cajón de persiana", key="f_pers", on_change=_exteriores, help="180 mm, incluidos en el alto.")
        if not s.diseno:
            st.button("Dividir y editar hueco a hueco", key="a_huecos", on_click=_a_huecos, width="stretch",
                      icon=":material/space_dashboard:", help="Parte esta ventana en cuerpos y elige qué lleva cada hueco.")
    with st.container(key="hoja_material"):
        st.subheader("Materiales")
        _con_manual(st, "Perfilería", "f_perfil", PERFILES)
        a, b = st.columns(2)
        _con_manual(a, "Vidrio", "f_vidrio", VIDRIOS)
        _con_manual(b, "Color", "f_color", COLORES)


def _precio():
    s = st.session_state
    with st.container(key="hoja_precio"):
        a, b, c = st.columns([1.5, 0.8, 1.15])
        a.text_input("Nombre en el presupuesto", key="f_concepto", max_chars=120, placeholder=_partida()["concepto"])
        b.number_input("Unidades", 1, 999, step=1, key="f_cant")
        c.number_input("Precio (€, sin IVA)", 0.0, 1000000.0, step=10.0, format="%.2f", key="f_precio")
        ui.aviso()
        nueva = s.editando is None
        with st.container(horizontal=True, gap="small"):
            total = importe(_partida())
            st.button(("Añadir" if nueva else "Guardar") + (f" por {ui.eur(total)}" if total else " sin precio"), key="guardar_ventana",
                      type="primary", width="stretch", on_click=_guardar)
            if nueva:
                st.button("Añadir y hacer otra", key="guardar_otra", on_click=_guardar, args=(True,))


def _dibujo():
    s = st.session_state
    d = iw.diseno_de_partida(_partida())
    png, geo = _png(d)
    with st.container(key="escena"):
        r = _lienzo(key="lienzo", data={
            "imagen": "data:image/png;base64," + base64.b64encode(png).decode(), "geo": geo, "sel": s.sel,
            "vista": miniatura(json.dumps(d, sort_keys=True))[1],
            "activo": bool(s.diseno), "texto": f"Plano de {s.f_ancho} por {s.f_alto} milímetros"},
            on_sel_change=lambda: None, on_mover_change=lambda: None)
        st.caption("Pincha un hueco para elegirlo. Arrastra una división para moverla." if s.diseno
                   else texto(iw.resumen_diseno(d)))
        if s.diseno and (r.sel or r.mover) and del_dibujo(r.sel, r.mover):
            st.rerun()


def editor_de_ventana():
    s = st.session_state
    a, b = st.columns([2.6, 1], vertical_alignment="center")
    with a:
        ui.rotulo("Ventana nueva" if s.editando is None else f"Ventana V{s.editando + 1}",
                  "" if s.editando is None else s.partidas[s.editando]["concepto"])
    b.button("Descartar", key="cancelar_ventana", width="stretch", on_click=_terminar, icon=":material/arrow_back:")
    izq, der = st.columns([1.25, 1], gap="medium")
    with izq:
        _dibujo()
        _precio()
    with der:
        _formulario()


def lista_de_ventanas():
    s = st.session_state
    if not s.partidas:
        with st.container(key="hoja_vacia", horizontal_alignment="center"):
            ui.vacio("Empieza por la primera ventana", "Pon las medidas, elige la apertura y mira cómo queda dibujada antes de añadirla.")
            st.button("Añadir ventana", key="anadir", type="primary", on_click=_nueva, icon=":material/add:")
        return
    n = sum(int(p["cantidad"]) for p in s.partidas)
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader(f"{n} ventana{'s' if n != 1 else ''}", anchor=False, width="stretch")
        st.button("Añadir ventana", key="anadir", on_click=_nueva, icon=":material/add:")
    por_fila = 3 if len(s.partidas) > 2 else 2
    for fila in range(0, len(s.partidas), por_fila):
        for i, sitio in enumerate(st.columns(por_fila, gap="small"), start=fila):
            if i >= len(s.partidas):
                break
            p = s.partidas[i]
            with sitio.container(key=f"tarjeta_{i}"):
                st.image(miniatura(json.dumps(iw.diseno_de_partida(p), sort_keys=True))[0], width="stretch", alt=f"Dibujo de la ventana V{i + 1}")
                ui.ventana(i + 1, p, iw.describir(p), importe(p))
                with st.container(key=f"botones_{i}", horizontal=True, gap="small"):
                    st.button("Editar", key=f"editar_{i}", type="tertiary", on_click=_editar, args=(i,))
                    st.button("Duplicar", key=f"duplicar_{i}", type="tertiary", on_click=_duplicar, args=(i,))
                    st.button("Quitar", key=f"quitar_{i}", type="tertiary", on_click=_quitar_partida, args=(i,))
