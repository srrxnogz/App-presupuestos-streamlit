# -*- coding: utf-8 -*-
import os, sys, tempfile, unittest
from unittest import mock
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
import modulo_catalogos, modulo_cutter as mc, modulo_datos as md, modulo_series as ms


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = mock.patch.dict(os.environ, {"APP_DATOS": self.d.name, "APP_LOCAL": "1"})
        self.p.start()
        from streamlit import config
        config.set_option("server.address", "127.0.0.1")

    def tearDown(self):
        self.p.stop(); self.d.cleanup()


def serie_inventada(n=5, error=0):
    s = ms.nueva_serie("Serie Inventada", "Corredera", 2)
    aj = dict(zip([z["id"] for z in s["piezas"]], (0, 0, 13, -87, -51, -160)))
    for k in range(n):
        a, h = 1000 + 150 * k, 900 + 110 * k
        s["ventanas"].append({"nota": f"V{k}", "ancho": a, "alto": h, "medidas": {
            z["id"]: ms._base(z, a, h) + aj[z["id"]] + (error * (-1) ** k * (k + 1)) for z in s["piezas"]}})
    return s


PARTIDA = {"concepto": "Ventana", "tipo": "Corredera", "num_hojas": 2, "ancho": 1600, "alto": 1200,
           "perfil": "Serie Inventada", "color": "Blanco", "cantidad": 2,
           "vidrio": "4/16/4", "precio_unitario": 100.0}


class Historial(Base):
    def test_versiones_borrado_y_recuperacion(self):
        d = {"n_factura": "P-1", "cliente_nombre": "Ana Prueba", "fecha": "2026-01-01"}
        md.guardar_en_historial(d, [{"a": 1}]); md.guardar_en_historial(d, [{"a": 2}])
        self.assertEqual([h["partidas"] for h in md.cargar_historial()], [[{"a": 2}]])
        self.assertEqual(len(md.versiones_anteriores()), 1)
        self.assertEqual(md.numero_de_otro_cliente({"n_factura": "P-1", "cliente_nombre": "Otro"}), "Ana Prueba (P-1)")
        self.assertIsNone(md.numero_de_otro_cliente(d))
        md.eliminar_del_historial("P-1")
        self.assertEqual(md.cargar_historial(), [])
        self.assertEqual(len(md.versiones_anteriores()), 2)
        self.assertTrue(os.listdir(os.path.join(self.d.name, "copias")))

    def test_importa_el_historial_antiguo_una_vez(self):
        md.guardar_json("historial.json", [{"datos_factura": {"n_factura": "P-9", "cliente_nombre": "X"}, "partidas": []}])
        self.assertEqual(len(md.cargar_historial()), 1); self.assertEqual(len(md.cargar_historial()), 1)

    def test_historial_antiguo_danado_no_se_pisa(self):
        r = os.path.join(self.d.name, "historial.json")
        open(r, "w").write("{roto")
        with self.assertRaises(ValueError): md.cargar_historial()
        self.assertEqual(open(r).read(), "{roto")


class Series(Base):
    def test_acierta_y_corta(self):
        s = serie_inventada()
        self.assertEqual(ms.evaluar(s)["estado"], "comprobada")
        opt = mc.optimizar_presupuesto([PARTIDA], {**mc.PARAMS_DEFECTO, "series": [s]})
        self.assertEqual(opt["sin_comprobar"], [])
        largos = {x["desc"]: x["largo"] for x in opt["por_partida"][0]["piezas"]}
        self.assertEqual(largos["Hoja horizontal"], 813); self.assertEqual(largos["Hoja vertical"], 1113)

    def test_pocas_o_malas_no_se_dan_por_buenas(self):
        self.assertEqual(ms.evaluar(serie_inventada(2))["estado"], "pendiente")
        self.assertEqual(ms.evaluar(serie_inventada(6, error=4))["estado"], "falla")

    def test_sin_serie_avisa(self):
        opt = mc.optimizar_presupuesto([PARTIDA], dict(mc.PARAMS_DEFECTO))
        self.assertEqual(len(opt["sin_comprobar"]), 1)

    def test_casos_que_no_sabe_calcular(self):
        self.assertEqual(ms.clave_partida({**PARTIDA, "tipo": "Balconera"})[0][1:3], ("Puerta", 2))
        self.assertIsNone(ms.clave_partida({**PARTIDA, "tipo": "Practicable", "orientaciones_hojas": ["Fija", "Izquierda"]})[0])
        self.assertTrue(ms.clave_partida({**PARTIDA, "tipo": "Practicable", "con_travesano": True})[0][3])

    def test_pdf(self):
        for series in ([], [serie_inventada()]):
            opt = mc.optimizar_presupuesto([PARTIDA], {**mc.PARAMS_DEFECTO, "series": series})
            pdf = mc.generar_pdf_optimizacion({"n_factura": "P-1", "emisor_nombre": "Taller"}, [PARTIDA], opt, [], 100)
            import pymupdf as fitz
            txt = "".join(p.get_text() for p in fitz.open(stream=pdf, filetype="pdf"))
            self.assertEqual("NO CORTAR" in txt, not series)


class DeCatalogo(Base):
    def _l(self, perfil, hojas, L=1500, H=1200):
        s = ms.buscar(ms.cargar_series(), (ms.norm(perfil), "Corredera", hojas, False))
        return {z["pieza"]: (round(v, 2), z["uds"]) for z, v in ms.cortes(s, L, H)}

    def test_medidas_copiadas_del_catalogo(self):
        for perfil, n, pieza, largo, uds in (
                ("Simer 5000 C.22 a testa", 2, "Hoja horizontal", 733.5, 4), ("Simer 5000 C.22 a testa", 2, "Hoja vertical", 1140, 2),
                ("Simer 5000 C.22 cerco perimetral", 2, "Hoja horizontal", 715.5, 4),
                ("Simer 6500 C.19 a testa", 3, "Hoja horizontal", 504.07, 6), ("Simer 6500 C.19 a testa", 4, "Tapa", 1159, 2),
                ("Simer 6500 C.19 perimetral", 2, "Hoja horizontal", 745.75, 4),
                ("Simer 6700 C.29 perimetral", 2, "Hoja horizontal", 751.5, 4),
                ("Simer 6900 C.29 RPT perimetral", 3, "Hoja horizontal", 525.33, 6),
                ("Simer 7500 C.34P RPT perimetral", 2, "Hoja horizontal", 743.9, 4)):
            self.assertAlmostEqual(self._l(perfil, n)[pieza][0], largo, delta=0.02); self.assertEqual(self._l(perfil, n)[pieza][1], uds)

    def test_cuadra_con_los_dibujos(self):
        """Las hojas perimetrales, montadas con su solape, llenan justo el hueco entre cercos (cotas del dibujo)."""
        for perfil, n, cerco, solape, junta in (
                ("Simer 6500 C.19 perimetral", 2, 34, 59.5, 0), ("Simer 6500 C.19 perimetral", 3, 34, 59.5, 0),
                ("Simer 6500 C.19 perimetral", 4, 34, 59.5, 2.4), ("Simer 6500 C.19 tricarril perimetral", 3, 33.8, 59.5, 0),
                ("Simer 6500 C.19 tricarril perimetral", 6, 33.8, 59.5, 2.4), ("Simer 6700 C.29 perimetral", 2, 35, 73, 0),
                ("Simer 6700 C.29 perimetral", 3, 35, 73, 0), ("Simer 6900 C.29 RPT perimetral", 2, 35, 73, 0),
                ("Simer 6900 C.29 RPT perimetral", 3, 35, 73, 0)):
            solapes = n - 1 - (1 if junta else 0)
            hoja = self._l(perfil, n, 3000)["Hoja horizontal"][0]
            self.assertAlmostEqual(n * hoja - solapes * solape + junta, 3000 - 2 * cerco, delta=0.6, msg=f"{perfil} {n}")

    def test_errata_corregida_con_las_cotas(self):
        for n, solapes, encuentro in ((2, 2, 0), (3, 4, 0), (4, 4, 33.6)):
            m = self._l("Simer 6500 C.19 cerco perimetral y hoja a testa", n, 3000)
            self.assertAlmostEqual(n * m["Hoja horizontal"][0], 3000 - 2 * 48.3 + solapes * 23.7 - encuentro, delta=0.05)

    def test_todas_son_razonables(self):
        for s in (x for x in ms.cargar_series() if x.get("fuente")):
            m, n = {z["pieza"]: (v, z["uds"]) for z, v in ms.cortes(s, 3000, 1500)}, s["hojas"]
            self.assertEqual(m["Hoja horizontal"][1], 2 * n)
            self.assertTrue(0.9 < n * m["Hoja horizontal"][0] / 3000 < 1.1, s["perfil"])
            verticales = sum(u for k, (_, u) in m.items() if k in ("Hoja vertical", "Hoja central", "Hoja lateral", "Hoja de cruce"))
            self.assertEqual(verticales, 2 * n, s["perfil"])

    def test_estado_y_avisos(self):
        p = {**PARTIDA, "perfil": "Simer 5000 C.22 a testa", "ancho": 1500, "alto": 1200}; p.pop("diseno", None)
        P = lambda: {**mc.PARAMS_DEFECTO, "series": ms.cargar_series()}
        opt = mc.optimizar_presupuesto([p], P()); self.assertEqual((opt["sin_comprobar"], opt["de_catalogo"]), ([], ["V1"]))
        import pymupdf
        txt = "".join(x.get_text() for x in pymupdf.open(stream=mc.generar_pdf_optimizacion({"n_factura": "P"}, [p], opt, [], 100), filetype="pdf"))
        self.assertIn("ventana de prueba", " ".join(txt.split())); self.assertNotIn("NO CORTAR", txt)
        series = ms.cargar_series(); s = ms.buscar(series, ms.clave_partida(p)[0])
        for a, h in ((1000, 900), (1500, 1200), (1800, 1000)):
            s["ventanas"].append({"nota": "", "ancho": a, "alto": h, "medidas": {z["id"]: round(v) for z, v in ms.cortes(s, a, h)}})
        ms.guardar_series(series)
        self.assertEqual(len(md.leer_json("series.json", [])), 1)  # solo se guarda la tocada
        opt = mc.optimizar_presupuesto([p], P()); self.assertEqual((opt["sin_comprobar"], opt["de_catalogo"]), ([], []))
        s["ventanas"] = s["ventanas"][:1]; s["ventanas"][0]["medidas"][s["piezas"][0]["id"]] += 5
        self.assertEqual(ms.evaluar(s)["estado"], "falla")


class Catalogos(Base):
    def test_ida_y_vuelta(self):
        c = modulo_catalogos.cargar_catalogos(); modulo_catalogos.guardar_catalogos(c)
        self.assertEqual(modulo_catalogos.cargar_catalogos(), c)


class Pantalla(Base):
    def _b(self, a, k):
        a.button(key=k).click().run(); self.assertFalse(a.exception, a.exception); return a

    def _app(self):
        from streamlit.testing.v1 import AppTest
        return AppTest.from_file(os.path.join(RAIZ, "app_presupuestos.py"), default_timeout=90)

    def test_arranca_vacia_y_con_datos(self):
        a = self._app().run(); self.assertFalse(a.exception, a.exception)
        ms.guardar_series([serie_inventada()])
        md.guardar_en_historial({"n_factura": "P-1", "cliente_nombre": "Ana", "fecha": "2026-01-01"}, [PARTIDA])
        b = self._app().run(); self.assertFalse(b.exception, b.exception)

    def test_historial_danado_avisa(self):
        open(os.path.join(self.d.name, "historial.json"), "w").write("{roto")
        a = self._app().run(); self.assertFalse(a.exception, a.exception)
        self.assertTrue(any("no se puede leer" in e.value for e in a.error))

    def test_crear_serie_desde_la_pantalla(self):
        a = self._app().run(); a.button(key="ir_Series").click().run()
        a.button(key="serie_crear").click().run(); self.assertFalse(a.exception, a.exception)
        self.assertEqual(len(md.leer_json("series.json", [])), 1)

    def test_ejemplos_solo_en_la_pagina_abierta(self):
        import modulo_catalogos, modulo_cutter, modulo_ejemplos as ej, modulo_iwindoor as iw
        a = self._app().run(); self.assertEqual((md.cargar_historial(), a.session_state.partidas), ([], []))
        md.guardar_json("cache_presupuesto.json", {"partidas": [PARTIDA], "datos_factura": {"cliente_nombre": "Lo mío"}})
        with mock.patch.dict(os.environ, {"APP_LOCAL": ""}):
            a = self._app().run(); self.assertFalse(a.exception, a.exception)
            self.assertEqual((a.session_state.d_cliente_nombre, len(md.cargar_historial())), ("Lo mío", 3))
            for h in md.cargar_historial():
                for p in h["partidas"]: self.assertEqual(iw.validar_diseno(iw.diseno_de_partida(p)), [])
                self._b(a, "ir_Historial"); self._b(a, f"hist_abrir_{h['id']}"); self._b(a, "ir_Taller")
            self.assertEqual([ms.evaluar(s)["estado"] for s in ms.cargar_series() if s["perfil"] == ej.SERIE], ["comprobada"])
            opt = modulo_cutter.optimizar_presupuesto(ej.presupuestos()[0][4], {**mc.PARAMS_DEFECTO, "series": ms.cargar_series()})
            self.assertEqual(opt["sin_comprobar"], [])
            self.assertTrue(all(x["completo"] for x in mc.comparativa_proveedores(opt, modulo_catalogos.cargar_catalogos())))
            self._b(a, "ir_Historial"); self._b(a, "quitar_ejemplos"); self.assertEqual(md.cargar_historial(), [])
            b = self._app().run(); self.assertEqual(md.cargar_historial(), []); self.assertFalse(b.exception)
        self.assertFalse(any(s["perfil"] == ej.SERIE for s in ms.cargar_series()))

    def test_abierta_sin_clave_puesta(self):
        import modulo_acceso as ma
        with mock.patch.dict(os.environ, {"APP_LOCAL": ""}):
            a = self._app().run(); self.assertFalse(a.exception, a.exception); a.button(key="ir_Historial").click().run()
            self.assertTrue(any("está abierta" in w.value for w in a.warning))
            with mock.patch.object(ma, "_clave_puesta", lambda: None): b = self._app().run()
        self.assertEqual([x.key for x in b.button if x.key == "generar"], [])

    def test_sin_clave_no_abre(self):
        import modulo_acceso as ma
        with mock.patch.dict(os.environ, {"APP_LOCAL": ""}), mock.patch.object(ma, "ABIERTA", False):
            a = self._app().run()
        self.assertTrue(any("cerrada" in e.value for e in a.error)); self.assertEqual([b.key for b in a.button if b.key == "generar"], [])



class Cuentas(Base):
    def test_siempre_cuadra_y_coincide_con_el_pdf(self):
        import random, pymupdf as fitz, modulo_cuentas as mk, modulo_pdf
        from decimal import Decimal
        azar = random.Random(7)
        for _ in range(3000):
            ps = [{"cantidad": azar.randint(1, 40), "precio_unitario": round(azar.uniform(0, 3000), 2)} for _ in range(azar.randint(1, 9))]
            k = mk.cuentas(ps, round(azar.uniform(0, 50), 2), azar.random() < .8)
            self.assertEqual(k["subtotal"], sum(Decimal(str(p["precio_unitario"])) * p["cantidad"] for p in ps))
            self.assertEqual(k["subtotal"] - k["descuento"] + k["iva"], k["total"])
        ps = [{**PARTIDA, "precio_unitario": 333.33, "cantidad": 3}, {**PARTIDA, "precio_unitario": 0.05}]
        d = {"n_factura": "P-1", "descuento_pct": 7.5, **{c: "x" for c in ("fecha", "vencimiento", "emisor_nombre", "emisor_nif",
             "emisor_direccion", "emisor_telefono", "emisor_iban", "cliente_nombre", "cliente_nif", "cliente_direccion")}}
        k = mk.cuentas(ps, 7.5, True)
        for pdf in (modulo_pdf.generar_pdf_factura(d, ps, True), modulo_pdf.generar_pdf_factura_fiscal(d, ps, "F-1")):
            txt = "".join(p.get_text() for p in fitz.open(stream=pdf, filetype="pdf"))
            for v in ("base", "iva", "total"):
                self.assertIn(mk.num(k[v]), txt)

    def test_redondeo_de_medio_centimo(self):
        import modulo_cuentas as mk
        self.assertEqual(str(mk.importe({"cantidad": 1, "precio_unitario": 1.005})), "1.01")
        self.assertEqual(mk.num(-1234.5), "-1.234,50")

    def test_precios_de_tarifas(self):
        for t, v in (("1.250", 1250), ("12,50 €", 12.5), ("1.234,56", 1234.56), ("1,234.56", 1234.56), ("0.125", .125), ("", None), ("consultar", None)):
            self.assertEqual(modulo_catalogos._a_precio(t), v, t)


class Corte(Base):
    def test_ninguna_barra_se_pasa_y_no_falta_nada(self):
        import random
        azar = random.Random(3)
        for _ in range(60):
            P = {**mc.PARAMS_DEFECTO, "largo_barra": 6000, "kerf": azar.randint(1, 10), "despunte": azar.randint(0, 100)}
            ps = [{"largo": azar.randint(200, 6200), "ref": str(i)} for i in range(azar.randint(1, 40))]
            bs = mc.optimizar_grupo([dict(p) for p in ps], P)
            self.assertEqual(sorted(z["largo"] for b in bs for z in b["piezas"]), sorted(p["largo"] for p in ps))
            for b in bs:
                if not b["excede"]:
                    usado = sum(z["largo"] for z in b["piezas"]) + P["kerf"] * (len(b["piezas"]) - 1) + 2 * P["despunte"]
                    self.assertLessEqual(usado, 6000)

    def test_el_travesano_y_las_hojas_se_cortan(self):
        import modulo_iwindoor as iw
        p = {**PARTIDA, "tipo": "Practicable", "orientaciones_hojas": ["Izquierda", "Derecha"]}
        def n(p, x): return sum(x in z["desc"] for z in mc.despiece_partida(p, "V1", mc.PARAMS_DEFECTO))
        self.assertEqual((n(p, "Travesaño de hoja"), n({**p, "con_travesano": True}, "Travesaño de hoja")), (0, 2))
        self.assertEqual(n({**PARTIDA, "tipo": "Balconera"}, "Hoja puerta vert"), 4)
        self.assertIn("2 hojas", iw.describir({**PARTIDA, "tipo": "Balconera"}))


class Huecos(Base):
    def test_todo_cambio_deja_el_dibujo_cuadrado(self):
        import random, modulo_iwindoor as iw
        azar = random.Random(5)
        for _ in range(150):
            d = iw.diseno_desde_rapido(azar.randint(1000, 4000), azar.randint(1000, 3500), "Practicable", 1)
            for _ in range(15):
                c = azar.randrange(len(d["columnas"])); f = azar.randrange(len(d["columnas"][c]["filas"]))
                azar.choice([lambda: iw.dividir(d, c, f, "vertical"), lambda: iw.dividir(d, c, f, "horizontal"), lambda: iw.quitar(d, c, f),
                             lambda: iw.cambiar_ancho(d, c, azar.randint(-50, 5000)), lambda: iw.cambiar_alto(d, c, f, azar.randint(-50, 5000)),
                             lambda: iw.igualar(d), lambda: iw.poner_tipo(d, c, f, azar.choice(iw.TIPOS_HUECO)),
                             lambda: iw.cambiar_total(d, d["ancho"], d["alto"], azar.random() < .5)])()
                fallos = [x for x in iw.validar_diseno(d) if "suma" in x or "coincide" in x]
                self.assertEqual(fallos, [])
            iw.generar_croquis_avanzado(d)


class Ataques(Base):
    MALO = '<img src="file:///C:/Windows/win.ini"/><b>x</b> & </para> <script>alert(1)</script> \x00'

    def test_los_pdf_no_ejecutan_lo_que_se_escribe(self):
        import pymupdf as fitz, modulo_pdf
        d = {c: self.MALO for c in ("n_factura", "fecha", "vencimiento", "emisor_nombre", "emisor_nif", "emisor_direccion",
             "emisor_telefono", "emisor_iban", "cliente_nombre", "cliente_nif", "cliente_direccion", "forma_pago")}
        p = {**PARTIDA, "concepto": self.MALO, "perfil": self.MALO, "vidrio": self.MALO, "color": self.MALO}
        opt = mc.optimizar_presupuesto([p], dict(mc.PARAMS_DEFECTO))
        comp = mc.comparativa_proveedores(opt, [{"id": "1", "nombre": self.MALO, "tarifas": [{"serie": "*", "categoria": "Marco", "color": "*", "unidad": "€/m", "precio": 3}]}])
        for pdf in (modulo_pdf.generar_pdf_factura(d, [p]), modulo_pdf.generar_pdf_factura_fiscal(d, [p], self.MALO),
                    mc.generar_pdf_optimizacion(d, [p], opt, comp, 100)):
            self.assertIn("<img", "".join(x.get_text() for x in fitz.open(stream=pdf, filetype="pdf")))

    def test_la_pantalla_no_ejecuta_lo_que_se_escribe(self):
        import interfaz
        vistos = []
        with mock.patch.object(interfaz.st, "html", vistos.append):
            interfaz.ventana(1, {**PARTIDA, **{c: self.MALO for c in ("concepto", "perfil", "vidrio", "color")}}, self.MALO, 1)
            for f in (interfaz.rotulo, interfaz.quien, interfaz.titular, interfaz.vacio): f(self.MALO, self.MALO)
            interfaz.lema(self.MALO); interfaz.cifras([(self.MALO, self.MALO)])
            for opt in ({"sin_comprobar": [self.MALO], "de_catalogo": []}, {"sin_comprobar": [], "de_catalogo": [self.MALO]}): interfaz.sello(opt)
            interfaz.tabla([self.MALO], [[self.MALO]])
            opt = mc.optimizar_presupuesto([PARTIDA], dict(mc.PARAMS_DEFECTO)); interfaz.barras(opt["grupos"][0], opt["params"])
        self.assertFalse([v for v in vistos if "<script" in v or "<img" in v])
        self.assertNotIn("![", interfaz.texto("![a](http://x/y.png)"))

    def test_clave_y_freno(self):
        import modulo_acceso as ma
        h = ma.crear_hash("una clave larga de prueba")
        self.assertTrue(ma.comprobar("una clave larga de prueba", h)); self.assertFalse(ma.comprobar("otra", h))
        self.assertFalse(ma.comprobar("x", "basura")); self.assertFalse(ma.comprobar("", ""))
        t = [0.0]; f = ma.Freno()
        for _ in range(5): self.assertEqual(f.probar(lambda: False, lambda: t[0])[0], False)
        self.assertIsNone(f.probar(lambda: True, lambda: t[0])[0])
        t[0] = 100; self.assertTrue(f.probar(lambda: True, lambda: t[0])[0])

    def test_archivos_hostiles(self):
        import io, zipfile
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z: z.writestr("xl/x.xml", b"0" * 120_000_000)
        for nombre, c in (("a.xlsx", b.getvalue()), ("a.xlsx", b"no soy un excel"), ("a.pdf", b"%PDF-roto"), ("a.csv", b"\xff\x00;;;"), ("a.exe", b"MZ"), ("a.csv", b"x" * (11 * 2**20))):
            self.assertEqual(modulo_catalogos.extraer_tarifas(nombre, c)[0], [], nombre)
        r = modulo_catalogos.guardar_archivo("abc", "..\\..\\../../fuera.csv", b"1")
        self.assertTrue(os.path.realpath(os.path.join(self.d.name, r)).startswith(os.path.realpath(self.d.name)))

    def test_el_dibujo_no_acepta_basura(self):
        import modulo_iwindoor as iw, panel_ventanas as pv
        class S(dict): __getattr__ = dict.__getitem__; __setattr__ = dict.__setitem__
        s = S(diseno=iw.diseno_desde_rapido(1200, 1400, "Fijo", 1), sel=[0, 0], ver=0)
        with mock.patch.object(pv.st, "session_state", s):
            for x in ([9, 9], [0, -1], ["a", 0], "xx", [True, 0], [0], {"a": 1}, [float("nan"), 0]): self.assertFalse(pv.del_dibujo(x, None), x)
            for x in ([0, 9, 50], [7, -1, 50], [0, 0, "9"], [0, 0, 1e12]): pv.del_dibujo(None, x)
            self.assertEqual(iw.validar_diseno(s.diseno), []); self.assertTrue(pv.del_dibujo([0, 0], None))


class Revision(Base):
    """Un caso por cada fallo encontrado en la revisión externa del 22-dic-2026."""
    _app = Pantalla._app
    D = {"n_factura": "P-1", "cliente_nombre": "Ana", "cliente_nif": "12345678Z", "fecha": "2026-01-01"}

    def _b(self, a, k):
        a.button(key=k).click().run(); self.assertFalse(a.exception, a.exception); return a

    def test_dos_piezas_con_el_mismo_nombre_no_tapan_el_error(self):
        s = serie_inventada(3)
        for z in s["piezas"][:2]: z["pieza"] = "Marco"
        for w, x in zip(s["ventanas"], (0, 40, -40)): w["medidas"][s["piezas"][0]["id"]] += x
        ev = ms.evaluar(s); self.assertEqual(ev["estado"], "falla")
        self.assertIn("Marco (2)", ev["filas"][0]["diferencias"])

    def test_numeros_que_darian_la_misma_factura(self):
        md.guardar_en_historial(self.D, [PARTIDA])
        self.assertIsNone(md.numero_de_otro_cliente(self.D)); self.assertIsNone(md.numero_de_otro_cliente({**self.D, "cliente_nif": ""}))
        self.assertIsNone(md.numero_de_otro_cliente({**self.D, "cliente_nif": "12.345.678-z"}))
        for otro in ({"n_factura": "F-1"}, {"cliente_nif": "87654321X"}, {"cliente_nombre": "Luis"}):
            self.assertIn("Ana", md.numero_de_otro_cliente({**self.D, **otro}), otro)

    def test_ninguna_pieza_sin_largo(self):
        p = {**PARTIDA, "ancho": 360, "alto": 900, "tipo": "Practicable", "num_hojas": 2, "con_travesano": True,
             "perfil": "Perfil sin datos", "orientaciones_hojas": ["Izquierda", "Derecha"]}
        opt = mc.optimizar_presupuesto([p], dict(mc.PARAMS_DEFECTO))
        self.assertTrue(all(x["largo"] > 0 for g in opt["grupos"] for x in g["piezas"])); self.assertEqual(opt["sin_comprobar"], ["V1"])

    def test_cada_perfil_con_su_tarifa(self):
        def t(ref, precio): return {"serie": "*", "categoria": "Marco", "color": "*", "unidad": "€/m", "precio": precio, "referencia": ref}
        prov = {"tarifas": [t("5001", 1), t("5002", 2), t("", 9)]}; refs = ["5001", "5002", "5003"]
        self.assertEqual([mc.buscar_tarifa(prov, "Marco", "S", "Blanco", r, refs)[0]["precio"] for r in refs], [1, 2, 9])
        self.assertEqual(mc.buscar_tarifa({"tarifas": [t("COD-77", 5)]}, "Marco", "S", "Blanco", "5001", refs)[0]["precio"], 5)

    def test_dos_ventanas_del_navegador_no_se_pisan(self):
        a = self._app().run(); b = self._app().run()
        a.text_input(key="d_cliente_nombre").set_value("Ana").run(); self._b(a, "anadir"); self._b(a, "guardar_ventana")
        self.assertFalse([w for w in a.warning if "otra ventana" in w.value])
        b.text_input(key="d_cliente_nombre").set_value("Luis").run(); self.assertFalse(b.exception, b.exception)
        self.assertEqual(len(md.leer_json("cache_presupuesto.json", {})["partidas"]), 1)
        self._b(b, "abrir_ultimo"); self.assertEqual((b.session_state.d_cliente_nombre, len(b.session_state.partidas)), ("Ana", 1))
        a.text_input(key="d_cliente_nombre").set_value("Eva").run()
        b.text_input(key="d_cliente_nombre").set_value("Luis").run(); self._b(b, "seguir_aqui")
        self.assertEqual(md.leer_json("cache_presupuesto.json", {})["datos_factura"]["cliente_nombre"], "Luis")

    def test_las_descargas_funcionan_en_otro_hilo_y_el_pdf_viejo_no_se_ofrece(self):
        import threading, streamlit as st
        a = self._app().run(); self._b(a, "anadir"); a.number_input(key="f_precio").set_value(10.005).run(); self._b(a, "guardar_ventana")
        self.assertEqual(a.session_state.partidas[0]["precio_unitario"], 10.01)
        vistos, real = {}, st.download_button
        def espia(nombre, data, *r, **k): vistos[k.get("key")] = data; return real(nombre, data, *r, **k)
        with mock.patch.object(st, "download_button", espia):
            self._b(a, "generar"); self.assertIn("bajar", vistos); vistos.clear()
            a.text_input(key="d_cliente_nombre").set_value("Otro").run(); self.assertNotIn("bajar", vistos)
            self._b(a, "ir_Taller"); self._b(a, "ir_Historial")
        salidas = {}
        def corre(k, f):
            try: salidas[k] = f()
            except BaseException as e: salidas[k] = repr(e)
        hilos = [threading.Thread(target=corre, args=x) for x in vistos.items() if callable(x[1])]
        [h.start() for h in hilos]; [h.join() for h in hilos]
        self.assertEqual(len(salidas), 3); self.assertIn("bajar_corte", salidas)
        for k, v in salidas.items(): self.assertTrue(isinstance(v, bytes) and v[:4] == b"%PDF", (k, v[:200]))

    def test_el_movil_no_ensena_el_borrador(self):
        import interfaz
        md.guardar_json("cache_presupuesto.json", {"partidas": [PARTIDA], "datos_factura": {"cliente_nombre": "Borrador"}})
        with mock.patch.object(interfaz, "en_movil", lambda: True):
            a = self._app().run(); a.segmented_control(key="pagina").set_value("Taller").run()
        self.assertFalse(a.exception, a.exception); self.assertEqual(a.session_state.partidas, [])


class Editor(Base):
    _app = Pantalla._app

    def _b(self, a, k):
        a.button(key=k).click().run(); self.assertFalse(a.exception, a.exception); return a

    def test_anadir_y_editar_sustituye(self):
        a = self._app().run(); self.assertFalse(a.exception, a.exception); self._b(a, "anadir")
        a.number_input(key="f_ancho").set_value(1500).run(); a.number_input(key="f_precio").set_value(200.0).run()
        self._b(a, "guardar_ventana"); self.assertEqual(len(a.session_state.partidas), 1)
        self._b(a, "editar_0"); self.assertEqual(a.number_input(key="f_ancho").value, 1500)
        self._b(a, "a_huecos"); self._b(a, "g_montante"); self._b(a, "g_travesano")
        d = a.session_state.diseno; self.assertEqual([c["ancho"] for c in d["columnas"]], [750, 750])
        v = a.session_state.ver
        a.number_input(key=f"g_{v}_ancho").set_value(500).run()
        self.assertEqual([c["ancho"] for c in a.session_state.diseno["columnas"]], [500, 1000])
        a.selectbox(key=f"g_{a.session_state.ver}_tipo").set_value("Corredera").run(); self.assertFalse(a.exception, a.exception)
        self.assertEqual(a.session_state.diseno["columnas"][0]["filas"][0]["tipo"], "Corredera")
        a.number_input(key="f_ancho").set_value(1800).run()
        self.assertEqual([c["ancho"] for c in a.session_state.diseno["columnas"]], [600, 1200])
        self._b(a, "g_igualar"); self.assertEqual([c["ancho"] for c in a.session_state.diseno["columnas"]], [900, 900])
        self._b(a, "guardar_ventana")
        self.assertEqual(len(a.session_state.partidas), 1); self.assertEqual(a.session_state.partidas[0]["ancho"], 1800)
        self._b(a, "editar_0"); self._b(a, "g_quitar"); self._b(a, "cancelar_ventana")
        self.assertEqual(len(a.session_state.partidas[0]["diseno"]["columnas"][0]["filas"]), 2)
        self._b(a, "duplicar_0"); self._b(a, "quitar_0"); self.assertEqual(len(a.session_state.partidas), 1)

    def test_generar_guarda_y_sube_el_numero(self):
        a = self._app().run()
        self._b(a, "generar"); self.assertTrue(any("No hay ventanas" in e.value for e in a.error))
        self._b(a, "anadir"); self._b(a, "guardar_ventana"); n = a.session_state.d_n_factura; self._b(a, "generar")
        self.assertEqual(md.cargar_historial()[0]["n_factura"], n); self.assertNotEqual(a.session_state.d_n_factura, n)
        self._b(a, "nuevo"); self._b(a, "nuevo_si"); self.assertEqual(a.session_state.partidas, [])
        self._b(a, "ir_Historial"); self._b(a, f"hist_abrir_{md.cargar_historial()[0]['id']}"); self.assertEqual((len(a.session_state.partidas), a.session_state.d_n_factura), (1, n))
        b = self._app().run(); self.assertEqual(len(b.session_state.partidas), 1)

    def test_las_paginas_abren_y_no_pierden_lo_escrito(self):
        md.guardar_en_historial({"n_factura": "P-1", "cliente_nombre": "Ana", "fecha": "2026-01-01"}, [PARTIDA])
        a = self._app().run(); a.text_input(key="d_cliente_nombre").set_value("Luisa").run()
        self._b(a, "anadir"); a.number_input(key="f_ancho").set_value(1330).run(); self._b(a, "guardar_otra")
        self.assertEqual((a.session_state.modo, len(a.session_state.partidas)), ("ventana", 1))
        for p in ("Taller", "Historial", "Tarifas", "Series", "Ajustes", "Presupuesto"): self._b(a, f"ir_{p}")
        self.assertEqual((a.session_state.d_cliente_nombre, a.session_state.f_ancho, a.session_state.modo), ("Luisa", 1330, "ventana"))
        self._b(a, "cancelar_ventana"); self.assertEqual(a.text_input(key="d_cliente_nombre").value, "Luisa")

    def test_el_movil_solo_consulta(self):
        import interfaz
        md.guardar_en_historial({"n_factura": "P-1", "cliente_nombre": "Ana", "fecha": "2026-01-01"}, [PARTIDA])
        md.guardar_json("cache_presupuesto.json", {"partidas": [], "datos_factura": {"cliente_nombre": "En curso"}})
        antes = md.leer_json("cache_presupuesto.json", {}); i = md.cargar_historial()[0]["id"]
        with mock.patch.object(interfaz, "en_movil", lambda: True):
            a = self._app().run(); self.assertFalse(a.exception, a.exception)
            self.assertEqual([b.key for b in a.button], [f"hist_cortes_{i}"]); self.assertEqual(len(a.number_input), 0)
            self._b(a, f"hist_cortes_{i}"); self.assertEqual(a.session_state.pagina, "Taller"); self.assertEqual(len(a.session_state.partidas), 1)
            self.assertEqual((len(a.button), len(a.number_input), len(a.text_input)), (0, 0, 0))
            a.segmented_control(key="pagina").set_value("Historial").run(); self.assertFalse(a.exception, a.exception)
        self.assertEqual(md.leer_json("cache_presupuesto.json", {}), antes)

    def test_cada_apertura(self):
        a = self._app().run()
        for t in ("Corredera", "Abatible", "Fijo", "Balconera", "Practicable"):
            self._b(a, "anadir"); a.segmented_control(key="f_tipo").set_value(t).run(); self.assertFalse(a.exception, (t, a.exception)); self._b(a, "guardar_ventana")
        self.assertEqual(len(a.session_state.partidas), 5)
        for i in range(5): self._b(a, f"editar_{i}"); self._b(a, "a_huecos"); self._b(a, "guardar_ventana")
        self.assertEqual(len(a.session_state.partidas), 5)

    def test_web_pide_clave_y_abre_con_ella(self):
        import modulo_acceso as ma
        with mock.patch.dict(os.environ, {"APP_LOCAL": ""}):
            a = self._app(); a.secrets["clave_hash"] = ma.crear_hash("clave larga de prueba"); a.run()
            self.assertEqual([b.key for b in a.button if b.key == "generar"], [])
            a.text_input[0].set_value("mala"); a.button[0].click().run(); self.assertEqual([b.key for b in a.button if b.key == "generar"], [])
            a.text_input[0].set_value("clave larga de prueba"); a.button[0].click().run()
            self.assertFalse(a.exception, a.exception); a.button(key="generar")


if __name__ == "__main__":
    unittest.main()
