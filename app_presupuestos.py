import sys
import os
import io
import re
import math
import json
import fitz
from datetime import date, timedelta
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image as PILImage, ImageDraw, ImageFont

from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage, KeepTogether, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

APP_DIR = os.path.dirname(os.path.abspath(__file__))

# Función auxiliar para la ruta de configuración
def get_config_path():
    import sys
    if getattr(sys, 'frozen', False):
        return os.path.join(os.path.dirname(sys.executable), "config_datos.json")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "config_datos.json")

HISTORIAL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "historial.json")

# ------------------------------------------------------------------
# FUNCIONES DE HISTORIAL
# ------------------------------------------------------------------
def cargar_historial():
    if os.path.exists(HISTORIAL_FILE):
        try:
            with open(HISTORIAL_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []

def guardar_en_historial(datos_factura, partidas):
    historial = cargar_historial()
    entrada = {
        "n_factura": datos_factura.get("n_factura", ""),
        "cliente_nombre": datos_factura.get("cliente_nombre", ""),
        "fecha": datos_factura.get("fecha", ""),
        "datos_factura": dict(datos_factura),
        "partidas": list(partidas)
    }
    # Reemplazar si ya existe mismo número de documento
    historial = [h for h in historial if h.get("n_factura") != entrada["n_factura"]]
    historial.append(entrada)
    # Ordenar: por cliente, luego por número de documento
    historial.sort(key=lambda h: (h.get("cliente_nombre", "").lower(), h.get("n_factura", "")))
    try:
        with open(HISTORIAL_FILE, "w", encoding="utf-8") as f:
            json.dump(historial, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        return False

def eliminar_del_historial(n_factura):
    historial = cargar_historial()
    historial = [h for h in historial if h.get("n_factura") != n_factura]
    try:
        with open(HISTORIAL_FILE, "w", encoding="utf-8") as f:
            json.dump(historial, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

# ------------------------------------------------------------------
# GENERADOR DE FACTURA FISCAL (SIN CROQUIS)
# ------------------------------------------------------------------
def generar_pdf_factura_fiscal(datos_factura, partidas, n_factura_fiscal):
    """PDF simplificado sin croquis, orientado a contabilidad y Agencia Tributaria."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('FT', parent=styles['Heading1'], fontSize=18, leading=22,
                                  textColor=colors.HexColor('#0F172A'), fontName='Helvetica-Bold')
    header_style = ParagraphStyle('FH', fontSize=9, leading=13, textColor=colors.HexColor('#334155'))
    cell_style = ParagraphStyle('FC', fontSize=8.5, leading=12, textColor=colors.HexColor('#1E293B'))
    cell_bold = ParagraphStyle('FCB', fontSize=8.5, leading=12, textColor=colors.HexColor('#0F172A'),
                                fontName='Helvetica-Bold')
    story = []

    # Cabecera: logo/empresa + datos factura
    logo_path = os.path.join(APP_DIR, "logo_empresa.jpg")
    if os.path.exists(logo_path):
        try:
            logo_img = RLImage(logo_path, width=145, height=80)
        except Exception:
            logo_img = Paragraph(f"<b>{datos_factura['emisor_nombre']}</b>", title_style)
    else:
        logo_img = Paragraph(f"<b>{datos_factura['emisor_nombre']}</b>", title_style)

    con_iva = datos_factura.get('con_iva', True)
    factura_info = f"""
    <font color="#0F172A" size="15"><b>FACTURA</b></font><br/><br/>
    <b>Nº Factura:</b> {n_factura_fiscal}<br/>
    <b>Fecha:</b> {datos_factura.get('fecha','')}<br/>
    <b>Vencimiento:</b> {datos_factura.get('vencimiento','')}<br/>
    <b>Régimen IVA:</b> {"Con IVA (21%)" if con_iva else "Sin IVA (ISP / Exento)"}
    """
    h_data = [[logo_img, Paragraph(factura_info, header_style)]]
    t_h = Table(h_data, colWidths=[310, 200])
    t_h.setStyle(TableStyle([('VALIGN', (0,0), (-1,-1), 'TOP'), ('ALIGN', (1,0), (1,0), 'RIGHT')]))
    story.append(t_h)
    story.append(Spacer(1, 12))

    # Bloques Emisor / Cliente
    emisor = f"""<b>EMISOR</b><br/>
    <b>{datos_factura.get('emisor_nombre','')}</b><br/>
    NIF: {datos_factura.get('emisor_nif','')}<br/>
    {datos_factura.get('emisor_direccion','')}<br/>
    Tel: {datos_factura.get('emisor_telefono','')}<br/>
    IBAN: {datos_factura.get('emisor_iban','')}"""
    cliente = f"""<b>CLIENTE</b><br/>
    <b>{datos_factura.get('cliente_nombre','')}</b><br/>
    NIF/CIF: {datos_factura.get('cliente_nif','')}<br/>
    {datos_factura.get('cliente_direccion','')}"""
    bl_data = [[Paragraph(emisor, header_style), Paragraph(cliente, header_style)]]
    t_bl = Table(bl_data, colWidths=[255, 255])
    t_bl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (0,0), colors.HexColor('#F8FAFC')),
        ('BACKGROUND', (1,0), (1,0), colors.HexColor('#F1F5F9')),
        ('BOX', (0,0), (0,0), 0.5, colors.HexColor('#CBD5E1')),
        ('BOX', (1,0), (1,0), 0.5, colors.HexColor('#CBD5E1')),
        ('PADDING', (0,0), (-1,-1), 8), ('VALIGN', (0,0), (-1,-1), 'TOP'),
    ]))
    story.append(t_bl)
    story.append(Spacer(1, 16))

    # Tabla de líneas de factura (SIN CROQUIS)
    hdrs = [
        Paragraph("<font color='white'><b>Nº</b></font>", cell_bold),
        Paragraph("<font color='white'><b>Descripción del Producto / Servicio</b></font>", cell_bold),
        Paragraph("<font color='white'><b>Ud.</b></font>", cell_bold),
        Paragraph("<font color='white'><b>P. Unit. (€)</b></font>", cell_bold),
        Paragraph("<font color='white'><b>Total (€)</b></font>", cell_bold),
    ]
    rows = [hdrs]
    subtotal = 0.0
    for idx, item in enumerate(partidas, start=1):
        importe = item['cantidad'] * item['precio_unitario']
        subtotal += importe
        desc = f"<b>{item['concepto']}</b><br/>{item.get('tipo','')}, {item.get('num_hojas',2)}H, {int(item.get('ancho',0))}x{int(item.get('alto',0))} mm | {item.get('perfil','')} | {item.get('vidrio','')} | {item.get('color','')}"
        rows.append([
            Paragraph(str(idx), cell_style),
            Paragraph(desc, cell_style),
            Paragraph(str(item['cantidad']), cell_style),
            Paragraph(f"{item['precio_unitario']:,.2f}", cell_style),
            Paragraph(f"{importe:,.2f}", cell_bold),
        ])
    t_items = Table(rows, colWidths=[25, 305, 35, 65, 80])
    t_items.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0F172A')),
        ('GRID', (0,0), (-1,-1), 0.4, colors.HexColor('#E2E8F0')),
        ('PADDING', (0,0), (-1,-1), 6),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('ALIGN', (2,1), (-1,-1), 'RIGHT'),
    ]))
    story.append(t_items)
    story.append(Spacer(1, 12))

    # Totales
    desc_pct = datos_factura.get('descuento_pct', 0.0)
    desc_val = subtotal * (desc_pct / 100.0)
    base = subtotal - desc_val
    iva_pct = 21.0 if con_iva else 0.0
    cuota = base * (iva_pct / 100.0)
    total = base + cuota

    tot_rows = []
    if desc_pct > 0:
        tot_rows.append([Paragraph("Subtotal:", cell_style), Paragraph(f"{subtotal:,.2f} €", cell_style)])
        tot_rows.append([Paragraph(f"Descuento ({desc_pct}%):", cell_style), Paragraph(f"-{desc_val:,.2f} €", cell_style)])
    tot_rows.append([Paragraph("<b>Base Imponible:</b>", cell_style), Paragraph(f"<b>{base:,.2f} €</b>", cell_bold)])
    tot_rows.append([Paragraph(f"<b>IVA ({int(iva_pct)}%):</b>", cell_style), Paragraph(f"{cuota:,.2f} €", cell_bold)])
    tot_rows.append([Paragraph("<font size='11'><b>TOTAL FACTURA:</b></font>", cell_bold), Paragraph(f"<font size='11'><b>{total:,.2f} €</b></font>", cell_bold)])
    t_tot = Table(tot_rows, colWidths=[150, 110])
    t_tot.setStyle(TableStyle([
        ('ALIGN', (0,0), (-1,-1), 'RIGHT'), ('PADDING', (0,0), (-1,-1), 5),
        ('BACKGROUND', (0,-1), (-1,-1), colors.HexColor('#F1F5F9')),
        ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#CBD5E1')),
    ]))
    wrapper = Table([[Paragraph("", header_style), t_tot]], colWidths=[250, 260])
    wrapper.setStyle(TableStyle([('ALIGN', (1,0), (1,0), 'RIGHT')]))
    story.append(wrapper)
    story.append(Spacer(1, 16))

    # Pie legal
    forma_pago = datos_factura.get('forma_pago', 'Transferencia Bancaria')
    iban = datos_factura.get('emisor_iban', '')
    legal_isp = "* Operación sujeta y exenta del IVA por inversión del sujeto pasivo (Art. 84.Uno.2º Ley 37/1992). El destinatario es el sujeto pasivo." if not con_iva else ""
    pie = f"""<b>CONDICIONES DE PAGO:</b><br/>
    Forma de pago: {forma_pago} | IBAN: <b>{iban}</b><br/>
    En cumplimiento de la Ley 37/1992 del IVA y el Real Decreto 1619/2012 sobre obligaciones de facturación.<br/>
    {legal_isp}"""
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#CBD5E1'), spaceAfter=8))
    story.append(Paragraph(pie, header_style))

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()

# ------------------------------------------------------------------
# CONFIGURACIÓN DE PÁGINA STREAMLIT
# ------------------------------------------------------------------
st.set_page_config(
    page_title="Generador de Presupuestos - Carpintería Metálica",
    page_icon="📜",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Estilo visual clásico y cuadriculado (estilo ERP/Windows clásico)
st.markdown("""
<style>
    body {
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    }
    .main .block-container {
        padding-top: 1rem;
        padding-bottom: 2rem;
        max-width: 1200px;
    }
    /* Estilo cuadriculado y sin bordes redondeados */
    .stButton>button {
        border-radius: 0px !important;
        font-weight: bold;
        background-color: #E0E0E0;
        border: 2px solid #808080;
        border-right-color: #404040;
        border-bottom-color: #404040;
        color: #000;
    }
    .stButton>button:active {
        border: 2px solid #404040;
        border-right-color: #E0E0E0;
        border-bottom-color: #E0E0E0;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.6rem;
        font-weight: bold;
        color: #000080; /* Azul clásico */
    }
    .header-box {
        background-color: #000080; /* Azul clásico de barras de título */
        color: white;
        padding: 15px 20px;
        border: 2px solid #000;
        margin-bottom: 20px;
    }
    .header-box h1 {
        color: white !important;
        margin: 0;
        font-size: 1.6rem;
        font-weight: bold;
        font-family: 'Tahoma', sans-serif;
    }
    .header-box p {
        color: #C0C0C0 !important;
        margin: 4px 0 0 0;
        font-size: 0.9rem;
    }
    .stTextInput input, .stSelectbox div[data-baseweb="select"] {
        border-radius: 0px !important;
        border: 1px solid #808080 !important;
    }
    .card-box {
        background-color: #F0F0F0;
        border: 1px solid #808080;
        border-radius: 0px;
        padding: 18px;
        margin-bottom: 15px;
    }
    /* Ocultar completamente 'Press Enter to apply' e instrucciones de inputs en Streamlit */
    [data-testid="InputInstructions"],
    div[data-testid="InputInstructions"],
    span[data-testid="InputInstructions"],
    .stTextInput [data-testid="InputInstructions"],
    .stNumberInput [data-testid="InputInstructions"],
    .stTextArea [data-testid="InputInstructions"],
    div[data-testid="stTextInputInstructions"],
    div[data-testid="stNumberInputInstructions"],
    div[data-testid="stTextAreaInstructions"],
    div[data-baseweb="input"] ~ div,
    div[data-baseweb="base-input"] ~ div {
        display: none !important;
        visibility: hidden !important;
        height: 0px !important;
        min-height: 0px !important;
        max-height: 0px !important;
        margin: 0px !important;
        padding: 0px !important;
        opacity: 0 !important;
        pointer-events: none !important;
    }
</style>
""", unsafe_allow_html=True)

# Inyectar script JS para eliminar "Enter to apply" y guardar cada pulsación de tecla
st.html("""
<script>
// Escuchar cada carácter tecleado en tiempo real
document.addEventListener('input', function(e) {
    if (e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA')) {
        const inst = document.querySelectorAll('[data-testid="InputInstructions"]');
        inst.forEach(el => { 
            el.style.display = 'none'; 
            el.style.visibility = 'hidden';
            el.style.opacity = '0'; 
        });
        try {
            const formData = JSON.parse(localStorage.getItem('alexsa_presupuesto_realtime') || '{}');
            const key = e.target.getAttribute('aria-label') || e.target.id || e.target.name || 'input';
            formData[key] = e.target.value;
            localStorage.setItem('alexsa_presupuesto_realtime', JSON.stringify(formData));
        } catch(err) {}
    }
}, true);
</script>
""")


# ------------------------------------------------------------------
# MOTOR DE DIBUJO TÉCNICO 2D PARAMÉTRICO (PIL)
# ------------------------------------------------------------------
COLOR_MAP = {
    "Blanco": {"hex": "#F8FAFC", "border": "#CBD5E1", "text": "#334155"},
    "Gris Antracita (RAL 7016)": {"hex": "#374151", "border": "#1F2937", "text": "#111827"},
    "Madera / Roble Dorado": {"hex": "#854D0E", "border": "#713F12", "text": "#451A03"},
    "Madera / Nogal": {"hex": "#4A2E10", "border": "#311C07", "text": "#E2E8F0"},
    "Madera / Embero": {"hex": "#905E26", "border": "#664015", "text": "#000000"},
    "Negro (RAL 9005)": {"hex": "#18181B", "border": "#09090B", "text": "#000000"},
    "Bronce": {"hex": "#4A3E3D", "border": "#2D2424", "text": "#1C1717"},
    "Plata / Anodizado": {"hex": "#94A3B8", "border": "#64748B", "text": "#334155"},
    "Verde Carruaje (RAL 6005)": {"hex": "#14532D", "border": "#064E3B", "text": "#F8FAFC"},
    "Rojo Burdeos (RAL 3005)": {"hex": "#7F1D1D", "border": "#450A0A", "text": "#F8FAFC"},
    "Crema / Hueso (RAL 9001)": {"hex": "#FEF3C7", "border": "#FDE68A", "text": "#451A03"}
}

def generar_croquis_2d(ancho_mm, alto_mm, tipo_apertura="Practicable", color_nombre="Blanco", 
                       num_hojas=2, con_travesano=False, con_persiana=False, es_oscilobatiente=False, orientaciones_hojas=None):
    """
    Genera una imagen PIL con el croquis técnico 2D paramétrico de la ventana o balconera.
    Incluye marco exterior, hojas, cristal reflectante, manetillas, líneas de apertura, persiana, oscilobatiente y cotas mm.
    """
    canvas_w, canvas_h = 700, 700
    img = PILImage.new("RGBA", (canvas_w, canvas_h), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Margen para cotas
    margin_left = 110
    margin_right = 60
    margin_top = 100
    margin_bottom = 60

    drawing_area_w = canvas_w - margin_left - margin_right
    drawing_area_h = canvas_h - margin_top - margin_bottom

    # Relación de aspecto
    aspect_real = ancho_mm / max(alto_mm, 1)
    aspect_box = drawing_area_w / drawing_area_h

    if aspect_real > aspect_box:
        win_w = drawing_area_w
        win_h = drawing_area_w / aspect_real
    else:
        win_h = drawing_area_h
        win_w = drawing_area_h * aspect_real

    # Centrar la ventana en el área de dibujo
    x0 = margin_left + (drawing_area_w - win_w) / 2
    y0 = margin_top + (drawing_area_h - win_h) / 2
    x1 = x0 + win_w
    y1 = y0 + win_h

    # Colores de perfil
    profile_info = COLOR_MAP.get(color_nombre, COLOR_MAP["Blanco"])
    fill_profile = profile_info["hex"]
    border_profile = profile_info["border"]

    # 1. MARCO EXTERIOR Y PERSIANA
    marco_thick = max(14, int(min(win_w, win_h) * 0.05))
    
    if con_persiana:
        shutter_h = max(40, int(win_h * 0.15))
        win_h = win_h - shutter_h
        y0_win = y0 + shutter_h
        draw.rectangle([x0, y0, x1, y0_win], fill="#F1F5F9", outline="#94A3B8", width=2)
        num_lamas = 5
        for l in range(1, num_lamas):
            ly = y0 + (shutter_h / num_lamas) * l
            draw.line([x0, ly, x1, ly], fill="#CBD5E1", width=1)
        y0 = y0_win
    
    draw.rectangle([x0, y0, x1, y1], fill=fill_profile, outline=border_profile, width=3)

    # Hueco interior del marco
    ix0 = x0 + marco_thick
    iy0 = y0 + marco_thick
    ix1 = x1 - marco_thick
    iy1 = y1 - marco_thick

    draw.rectangle([ix0, iy0, ix1, iy1], outline=border_profile, width=2)

    # DIBUJO DE HOJAS Y CRISTAL SEGÚN TIPO
    glass_border = (147, 197, 253, 255)

    def draw_glass_pane(gx0, gy0, gx1, gy1):
        # Dibujar gradiente simple de arriba a abajo para el cristal
        gw = int(gx1 - gx0)
        gh = int(gy1 - gy0)
        if gw > 0 and gh > 0:
            for y in range(gh):
                # Interpolar de gris/azulado claro a blanco
                ratio = y / float(gh)
                r = int(220 + (255 - 220) * ratio)
                g = int(230 + (255 - 230) * ratio)
                b = int(240 + (255 - 240) * ratio)
                draw.line([(gx0, gy0 + y), (gx1, gy0 + y)], fill=(r, g, b, 255), width=1)
        # Borde del cristal
        draw.rectangle([gx0, gy0, gx1, gy1], outline=glass_border, width=2)

    def draw_handle(hx, hy, side="left"):
        # Manetilla ergonomica
        h_h = max(24, int(win_h * 0.08))
        h_w = 6
        draw.rectangle([hx - h_w/2, hy - h_h/2, hx + h_w/2, hy + h_h/2], fill="#475569", outline="#0F172A", width=1)
        lever_len = 16
        rx0 = hx if side == "right" else hx - lever_len
        rx1 = hx + lever_len if side == "right" else hx
        draw.rectangle([rx0, hy - 4, rx1, hy + 4], fill="#64748B", outline="#0F172A", width=1)

    hoja_thick = max(10, int(marco_thick * 0.75))

    if tipo_apertura == "Fijo":
        draw_glass_pane(ix0, iy0, ix1, iy1)

    elif tipo_apertura == "Balconera":
        # Puerta/Balconera alta con marco perimetral y opcional travesaño
        if con_travesano or (alto_mm > 1800):
            transom_y = iy0 + (iy1 - iy0) * 0.65
            # Hoja superior (vidrio)
            draw.rectangle([ix0, iy0, ix1, transom_y], fill=fill_profile, outline=border_profile, width=2)
            draw_glass_pane(ix0 + hoja_thick, iy0 + hoja_thick, ix1 - hoja_thick, transom_y - hoja_thick)
            # Hoja inferior (panel o vidrio)
            draw.rectangle([ix0, transom_y, ix1, iy1], fill=fill_profile, outline=border_profile, width=2)
            draw_glass_pane(ix0 + hoja_thick, transom_y + hoja_thick, ix1 - hoja_thick, iy1 - hoja_thick)
        else:
            draw.rectangle([ix0, iy0, ix1, iy1], fill=fill_profile, outline=border_profile, width=2)
            draw_glass_pane(ix0 + hoja_thick, iy0 + hoja_thick, ix1 - hoja_thick, iy1 - hoja_thick)
        draw_handle(ix1 - hoja_thick/2, iy0 + (iy1 - iy0)*0.5, side="left")

    elif tipo_apertura in ["Practicable", "Abatible"]:
        w_hoja = (ix1 - ix0) / num_hojas
        mid_y = (iy0 + iy1) / 2
        
        # Fallback por si no se especifica
        if not orientaciones_hojas or len(orientaciones_hojas) != num_hojas:
            orientaciones_hojas = ["Izquierda"] * num_hojas
            
        for i in range(num_hojas):
            hx0 = ix0 + i * w_hoja
            hx1 = hx0 + w_hoja
            draw.rectangle([hx0, iy0, hx1, iy1], fill=fill_profile, outline=border_profile, width=2)
            draw_glass_pane(hx0 + hoja_thick, iy0 + hoja_thick, hx1 - hoja_thick, iy1 - hoja_thick)
            
            ori = orientaciones_hojas[i]
            
            if ori == "Fija":
                # Si es fija, no dibujamos líneas de apertura ni maneta
                continue
            
            # 1. Dibujo de apertura horizontal (Practicable) o Oscilobatiente
            if tipo_apertura == "Practicable" or es_oscilobatiente:
                if ori == "Izquierda":
                    # Bisagras a la Izquierda (hx0), Maneta a la Derecha (hx1) -> Vértice apunta a hx1
                    draw.line([hx0, iy0, hx1, mid_y], fill="#64748B", width=2)
                    draw.line([hx0, iy1, hx1, mid_y], fill="#64748B", width=2)
                elif ori == "Derecha":
                    # Bisagras a la Derecha (hx1), Maneta a la Izquierda (hx0) -> Vértice apunta a hx0
                    draw.line([hx1, iy0, hx0, mid_y], fill="#64748B", width=2)
                    draw.line([hx1, iy1, hx0, mid_y], fill="#64748B", width=2)
            
            # 2. Dibujo de apertura vertical (Abatible inclinada) o Oscilobatiente
            if tipo_apertura == "Abatible" or es_oscilobatiente:
                # Si es practicable + oscilobatiente y le han puesto izquierda/derecha, la batiente la hacemos desde arriba
                if ori in ["Izquierda", "Derecha", "Arriba"]:
                    # Abre desde arriba (bisagras abajo, vértice arriba)
                    draw.line([hx0, iy1, (hx0+hx1)/2, iy0], fill="#0284C7", width=2)
                    draw.line([hx1, iy1, (hx0+hx1)/2, iy0], fill="#0284C7", width=2)
                elif ori == "Abajo":
                    # Abre desde abajo (bisagras arriba, vértice abajo)
                    draw.line([hx0, iy0, (hx0+hx1)/2, iy1], fill="#0284C7", width=2)
                    draw.line([hx1, iy0, (hx0+hx1)/2, iy1], fill="#0284C7", width=2)

            # Dibujo de las manetas
            if ori == "Izquierda" or ori == "Arriba":
                # Si la siguiente hoja es "Derecha", omitimos esta maneta para no dibujar 2.
                # La dibujará la hoja Derecha (sesgando la maneta a la hoja derecha como pide el usuario).
                if i < num_hojas - 1 and orientaciones_hojas[i+1] == "Derecha":
                    pass
                else:
                    draw_handle(hx1 - hoja_thick/2, mid_y, side="left")
            elif ori == "Derecha" or ori == "Abajo":
                draw_handle(hx0 + hoja_thick/2, mid_y, side="right")

    elif tipo_apertura == "Corredera":
        if num_hojas == 1:
            draw.rectangle([ix0, iy0, ix1, iy1], fill=fill_profile, outline=border_profile, width=2)
            draw_glass_pane(ix0 + hoja_thick, iy0 + hoja_thick, ix1 - hoja_thick, iy1 - hoja_thick)
        else: 
            total_w = ix1 - ix0
            solape = hoja_thick * 1.5
            w_hoja = (total_w + solape * (num_hojas - 1)) / num_hojas
            for i in range(num_hojas):
                hx0 = ix0 + i * (w_hoja - solape)
                hx1 = hx0 + w_hoja
                draw.rectangle([hx0, iy0, hx1, iy1], fill=fill_profile, outline=border_profile, width=2)
                draw_glass_pane(hx0 + hoja_thick, iy0 + hoja_thick, hx1 - hoja_thick, iy1 - hoja_thick)
                
                cx = (hx0 + hx1) / 2
                arr_y = iy0 + (iy1 - iy0) * (0.3 if i % 2 == 0 else 0.7)
                if i < num_hojas / 2.0:
                    draw.line([cx - 15, arr_y, cx + 15, arr_y], fill="#0284C7", width=3)
                    draw.line([cx + 5, arr_y - 6, cx + 15, arr_y], fill="#0284C7", width=3)
                    draw.line([cx + 5, arr_y + 6, cx + 15, arr_y], fill="#0284C7", width=3)
                else:
                    draw.line([cx - 15, arr_y, cx + 15, arr_y], fill="#0284C7", width=3)
                    draw.line([cx - 5, arr_y - 6, cx - 15, arr_y], fill="#0284C7", width=3)
                    draw.line([cx - 5, arr_y + 6, cx - 15, arr_y], fill="#0284C7", width=3)

    # --------------------------------------------------
    # LÍNEAS DE COTA (COTAS TÉCNICAS EXTERIORES EN MM)
    # --------------------------------------------------
    cota_color = "#334155"
    cota_dist = 30

    # Cota Superior (ANCHO)
    cy_top = y0 - cota_dist
    draw.line([x0, cy_top, x1, cy_top], fill=cota_color, width=2)
    # Trazos auxiliares de cota
    draw.line([x0, y0 - 5, x0, cy_top - 10], fill=cota_color, width=1)
    draw.line([x1, y0 - 5, x1, cy_top - 10], fill=cota_color, width=1)
    # Remates a 45º
    draw.line([x0 - 6, cy_top - 6, x0 + 6, cy_top + 6], fill=cota_color, width=2)
    draw.line([x1 - 6, cy_top - 6, x1 + 6, cy_top + 6], fill=cota_color, width=2)

    # Cota Izquierda (ALTO)
    cx_left = x0 - cota_dist
    draw.line([cx_left, y0, cx_left, y1], fill=cota_color, width=2)
    # Trazos auxiliares
    draw.line([x0 - 5, y0, cx_left - 10, y0], fill=cota_color, width=1)
    draw.line([x0 - 5, y1, cx_left - 10, y1], fill=cota_color, width=1)
    # Remates a 45º
    draw.line([cx_left - 6, y0 - 6, cx_left + 6, y0 + 6], fill=cota_color, width=2)
    draw.line([cx_left - 6, y1 - 6, cx_left + 6, y1 + 6], fill=cota_color, width=2)

    # Textos de Cotas (utilizando fuente predeterminada limpia)
    try:
        font_cota = ImageFont.truetype("arial.ttf", 22)
    except IOError:
        font_cota = ImageFont.load_default()

    txt_ancho = f"{int(ancho_mm)} mm"
    txt_alto = f"{int(alto_mm)} mm"

    # Texto Ancho (Arriba centrado)
    bbox_w = draw.textbbox((0, 0), txt_ancho, font=font_cota)
    tw = bbox_w[2] - bbox_w[0]
    th = bbox_w[3] - bbox_w[1]
    draw.rectangle([(x0 + x1)/2 - tw/2 - 6, cy_top - th - 8, (x0 + x1)/2 + tw/2 + 6, cy_top - 2], fill=(255, 255, 255, 230))
    draw.text(((x0 + x1)/2 - tw/2, cy_top - th - 5), txt_ancho, fill=cota_color, font=font_cota)

    # Texto Alto (Izquierda rotado)
    txt_img = PILImage.new("RGBA", (180, 40), (255, 255, 255, 0))
    txt_draw = ImageDraw.Draw(txt_img)
    txt_draw.text((10, 5), txt_alto, fill=cota_color, font=font_cota)
    txt_rot = txt_img.rotate(90, expand=True)
    img.paste(txt_rot, (int(cx_left - 45), int((y0 + y1)/2 - txt_rot.height/2)), txt_rot)

    return img


# ------------------------------------------------------------------
# GENERADOR DE FACTURA EN PDF (REPORTLAB)
# ------------------------------------------------------------------
def generar_pdf_factura(datos_factura, partidas, con_iva=True):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=35,
        rightMargin=35,
        topMargin=35,
        bottomMargin=35
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor('#0F172A'),
        fontName='Helvetica-Bold'
    )
    header_style = ParagraphStyle(
        'HeaderStyle',
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#334155')
    )
    table_cell_style = ParagraphStyle(
        'TableCell',
        fontSize=8.5,
        leading=11.5,
        textColor=colors.HexColor('#1E293B')
    )
    table_cell_bold = ParagraphStyle(
        'TableCellBold',
        fontSize=8.5,
        leading=11.5,
        textColor=colors.HexColor('#0F172A'),
        fontName='Helvetica-Bold'
    )

    story = []

    # 1. ENCABEZADO Y LOGO
    logo_path = os.path.join(APP_DIR, "logo_empresa.jpg")
    if os.path.exists(logo_path):
        try:
            logo_img = RLImage(logo_path, width=145, height=80)
        except Exception:
            logo_img = Paragraph(f"<b>{datos_factura['emisor_nombre']}</b>", title_style)
    else:
        logo_img = Paragraph(f"<b>{datos_factura['emisor_nombre']}</b>", title_style)

    empresa_info = f"""
    <b>{datos_factura['emisor_nombre']}</b><br/>
    NIF: {datos_factura['emisor_nif']}<br/>
    {datos_factura['emisor_direccion']}<br/>
    Teléfono: {datos_factura['emisor_telefono']}<br/>
    IBAN: {datos_factura['emisor_iban']}
    """

    factura_info = f"""
    <font color="#0F172A" size="16"><b>PRESUPUESTO</b></font><br/><br/>
    <b>Número:</b> {datos_factura['n_factura']}<br/>
    <b>Fecha:</b> {datos_factura['fecha']}<br/>
    <b>Vencimiento:</b> {datos_factura['vencimiento']}<br/>
    <b>Régimen IVA:</b> {"Con IVA (21%)" if con_iva else "Sin IVA (0% Exento / ISP)"}
    """

    header_table_data = [
        [logo_img, Paragraph(factura_info, header_style)]
    ]
    t_header = Table(header_table_data, colWidths=[320, 200])
    t_header.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('ALIGN', (1,0), (1,0), 'RIGHT'),
    ]))
    story.append(t_header)
    story.append(Spacer(1, 15))

    # 2. BLOQUE DE DATOS EMISOR Y CLIENTE
    cliente_info = f"""
    <b>DATOS DEL CLIENTE</b><br/>
    <b>Nombre:</b> {datos_factura['cliente_nombre']}<br/>
    <b>NIF/CIF:</b> {datos_factura['cliente_nif']}<br/>
    <b>Dirección:</b> {datos_factura['cliente_direccion']}
    """

    blocks_data = [
        [
            Paragraph(f"<b>EMISOR</b><br/>{empresa_info}", header_style),
            Paragraph(cliente_info, header_style)
        ]
    ]
    t_blocks = Table(blocks_data, colWidths=[260, 260])
    t_blocks.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (0,0), colors.HexColor('#F8FAFC')),
        ('BACKGROUND', (1,0), (1,0), colors.HexColor('#F1F5F9')),
        ('PADDING', (0,0), (-1,-1), 10),
        ('BOX', (0,0), (0,0), 1, colors.HexColor('#E2E8F0')),
        ('BOX', (1,0), (1,0), 1, colors.HexColor('#CBD5E1')),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
    ]))
    story.append(t_blocks)
    story.append(Spacer(1, 20))

    # 3. TABLA DE PARTIDAS Y CROQUIS
    table_headers = [
        Paragraph("<font color='white'><b>Nº</b></font>", table_cell_bold),
        Paragraph("<font color='white'><b>Croquis Técnico</b></font>", table_cell_bold),
        Paragraph("<font color='white'><b>Descripción y Especificaciones</b></font>", table_cell_bold),
        Paragraph("<font color='white'><b>Cant.</b></font>", table_cell_bold),
        Paragraph("<font color='white'><b>P. Unit (€)</b></font>", table_cell_bold),
        Paragraph("<font color='white'><b>Total (€)</b></font>", table_cell_bold),
    ]
    table_rows = [table_headers]

    subtotal_general = 0.0

    for idx, item in enumerate(partidas, start=1):
        pil_croquis = generar_croquis_2d(
            ancho_mm=item['ancho'],
            alto_mm=item['alto'],
            tipo_apertura=item['tipo'],
            color_nombre=item['color'],
            num_hojas=item.get('num_hojas', 2),
            con_travesano=item.get('con_travesano', False),
            con_persiana=item.get('con_persiana', False),
            es_oscilobatiente=item.get('es_oscilobatiente', False),
            orientaciones_hojas=item.get('orientaciones_hojas', None)
        )
        img_buffer = io.BytesIO()
        pil_croquis.save(img_buffer, format='PNG')
        img_buffer.seek(0)
        rl_croquis = RLImage(img_buffer, width=80, height=80)

        complementos = []
        if item.get('con_persiana', False):
            complementos.append("Cajón de Persiana")
        if item.get('es_oscilobatiente', False):
            complementos.append("Oscilobatiente")
            
        comp_str = f"<br/>• <b>Complementos:</b> {', '.join(complementos)}" if complementos else ""
        
        or_hojas = item.get('orientaciones_hojas', [])
        if or_hojas and item['tipo'] in ["Practicable", "Abatible"]:
            if item.get('num_hojas', 2) == 1:
                or_str = or_hojas[0]
            else:
                or_str = ", ".join([f"H{i+1}: {ori}" for i, ori in enumerate(or_hojas)])
            orientacion_str = f"<br/>• <b>Orientación:</b> {or_str}"
        else:
            orientacion_str = ""

        desc_text = f"""
        <b>{item['concepto']}</b><br/>
        • <b>Tipo:</b> {item['tipo']} ({item.get('num_hojas', 2)} hojas)<br/>
        • <b>Medidas:</b> {int(item['ancho'])} x {int(item['alto'])} mm<br/>
        • <b>Perfilería:</b> {item['perfil']}<br/>
        • <b>Vidrio:</b> {item['vidrio']}<br/>
        • <b>Color:</b> {item['color']}{comp_str}{orientacion_str}
        """

        importe_total = item['cantidad'] * item['precio_unitario']
        subtotal_general += importe_total

        row = [
            Paragraph(str(idx), table_cell_style),
            rl_croquis,
            Paragraph(desc_text, table_cell_style),
            Paragraph(str(item['cantidad']), table_cell_style),
            Paragraph(f"{item['precio_unitario']:,.2f} €", table_cell_style),
            Paragraph(f"{importe_total:,.2f} €", table_cell_bold),
        ]
        table_rows.append(row)

    col_widths = [25, 95, 230, 40, 65, 65]
    t_items = Table(table_rows, colWidths=col_widths)

    t_items_style = [
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0F172A')),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('ALIGN', (3,1), (-1,-1), 'RIGHT'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('PADDING', (0,0), (-1,-1), 6),
    ]

    t_items.setStyle(TableStyle(t_items_style))
    story.append(t_items)
    story.append(Spacer(1, 15))

    # 4. DESGLOSE DE IMPUESTOS Y TOTALES
    descuento_pct = datos_factura.get('descuento_pct', 0.0)
    descuento_val = subtotal_general * (descuento_pct / 100.0)
    base_imponible = subtotal_general - descuento_val

    tipo_iva_pct = 21.0 if con_iva else 0.0
    cuota_iva = base_imponible * (tipo_iva_pct / 100.0)
    total_factura = base_imponible + cuota_iva

    totales_data = []
    if descuento_pct > 0:
        totales_data.append([Paragraph("Subtotal:", table_cell_style), Paragraph(f"{subtotal_general:,.2f} €", table_cell_style)])
        totales_data.append([Paragraph(f"Descuento ({descuento_pct}%):", table_cell_style), Paragraph(f"-{descuento_val:,.2f} €", table_cell_style)])

    totales_data.append([Paragraph("<b>Base Imponible:</b>", table_cell_style), Paragraph(f"<b>{base_imponible:,.2f} €</b>", table_cell_bold)])
    totales_data.append([Paragraph(f"<b>IVA ({int(tipo_iva_pct)}%):</b>", table_cell_style), Paragraph(f"{cuota_iva:,.2f} €", table_cell_bold)])
    totales_data.append([Paragraph("<font size='11'><b>TOTAL PRESUPUESTO:</b></font>", table_cell_bold), Paragraph(f"<font size='11'><b>{total_factura:,.2f} €</b></font>", table_cell_bold)])

    t_totales = Table(totales_data, colWidths=[140, 100])
    t_totales.setStyle(TableStyle([
        ('ALIGN', (0,0), (-1,-1), 'RIGHT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('BACKGROUND', (0,-1), (-1,-1), colors.HexColor('#F1F5F9')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))

    t_wrapper = Table([[Paragraph("", header_style), t_totales]], colWidths=[280, 240])
    t_wrapper.setStyle(TableStyle([('ALIGN', (1,0), (1,0), 'RIGHT')]))
    story.append(t_wrapper)

    story.append(Spacer(1, 20))

    # 5. PIE DE PÁGINA / FORMA DE PAGO
    obs_text = f"""
    <b>CONDICIONES DE PAGO Y OBSERVACIONES:</b><br/>
    • Forma de Pago: {datos_factura.get('forma_pago', 'Transferencia Bancaria')}<br/>
    • Ingreso en cuenta IBAN: <b>{datos_factura['emisor_iban']}</b><br/>
    • Ley de Vencimientos: Pago a la recepción de la factura salvo pacto expreso.<br/>
    <i>{"* Presupuesto exento de IVA según Art. 84.Uno.2º LIVA (Inversión del Sujeto Pasivo) / Operación Intracomunitaria." if not con_iva else ""}</i>
    """
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#CBD5E1'), spaceAfter=10))
    story.append(Paragraph(obs_text, header_style))

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()


# ------------------------------------------------------------------
# INTERFAZ PRINCIPAL DE STREAMLIT
# ------------------------------------------------------------------
def main():
    config_file = get_config_path()
    CACHE_FILE = "cache_presupuesto.json"

    # Cargar caché si existe (solo la primera vez que se carga la sesión)
    if 'cache_cargada' not in st.session_state:
        st.session_state.cache_cargada = True
        if os.path.exists(CACHE_FILE):
            try:
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    cache_data = json.load(f)
                    if "partidas" in cache_data:
                        st.session_state.partidas = cache_data["partidas"]
                    if "datos_factura" in cache_data:
                        st.session_state.datos_factura = cache_data["datos_factura"]
            except Exception:
                pass

    # Inicialización de Session State (si no había caché)
    if 'partidas' not in st.session_state:
        st.session_state.partidas = []

    if 'datos_factura' not in st.session_state:
        # Buscar ruta del escritorio por defecto
        user_home = os.path.expanduser("~")
        def_desk = os.path.join(user_home, "Desktop")
        if not os.path.exists(def_desk): def_desk = os.path.join(user_home, "Escritorio")
        
        datos_defecto = {
            "n_factura": f"P-2026-001",
            "fecha": date.today().strftime("%d/%m/%Y"),
            "vencimiento": (date.today() + timedelta(days=30)).strftime("%d/%m/%Y"),
            "emisor_nombre": "Alexsa",
            "emisor_nif": "B-12345678",
            "emisor_direccion": "13195 Poblete",
            "emisor_telefono": "647 42 24 12 - 649 16 57 06",
            "emisor_iban": "ES12 3456 7890 1234 5678 9012",
            "cliente_nombre": "Reformas y Construcciones Madrid S.A.",
            "cliente_nif": "A-87654321",
            "cliente_direccion": "Calle Mayor 45, 3ºB, Madrid",
            "forma_pago": "Transferencia Bancaria",
            "descuento_pct": 0.0,
            "con_iva": True,
            "ruta_guardado": def_desk
        }
        if os.path.exists(config_file):
            try:
                with open(config_file, "r", encoding="utf-8") as f:
                    datos_guardados = json.load(f)
                    datos_defecto.update(datos_guardados)
            except Exception:
                pass
        st.session_state.datos_factura = datos_defecto

    # La fecha de emisión siempre refleja el día actual
    st.session_state.datos_factura['fecha'] = date.today().strftime("%d/%m/%Y")
    st.session_state.datos_factura['vencimiento'] = (date.today() + timedelta(days=30)).strftime("%d/%m/%Y")

    # Encabezado visual
    st.markdown("""
    <div class="header-box">
        <h1>📜 Generador Portable de Presupuestos con Croquis 2D</h1>
        <p>Sistema profesional para carpintería metálica y PVC con motor gráfico de planos técnicos paramétricos.</p>
    </div>
    """, unsafe_allow_html=True)

    # --------------------------------------------------
    # SIDEBAR: HISTORIAL DE PRESUPUESTOS
    # --------------------------------------------------
    with st.sidebar:
        st.markdown("## 📂 Historial de Presupuestos")
        historial = cargar_historial()
        if not historial:
            st.info("Aún no hay presupuestos en el historial. Se guardan automáticamente al generar el PDF.")
        else:
            cliente_actual = None
            for h in historial:
                nombre_cliente = h.get("cliente_nombre", "(Sin nombre)")
                if nombre_cliente != cliente_actual:
                    st.markdown(f"### 👤 {nombre_cliente}")
                    cliente_actual = nombre_cliente
                n_fac = h.get("n_factura", "?")
                fecha = h.get("fecha", "")
                importe = sum(p['cantidad'] * p['precio_unitario'] for p in h.get("partidas", []))
                st.markdown(f"**{n_fac}** — {fecha}  \n💶 {importe:,.2f} €")

                col_h1, col_h2, col_h3 = st.columns([1, 1, 1])
                with col_h1:
                    if st.button("🔄 Cargar", key=f"load_{n_fac}", use_container_width=True):
                        st.session_state.partidas = h["partidas"]
                        st.session_state.datos_factura = h["datos_factura"]
                        st.success(f"Cargado: {n_fac}")
                        st.rerun()
                with col_h2:
                    # Generar factura fiscal desde historial
                    n_fiscal = n_fac.replace("P-", "F-").replace("p-", "F-")
                    fac_bytes = generar_pdf_factura_fiscal(
                        h["datos_factura"], h["partidas"], n_fiscal
                    )
                    st.download_button(
                        label="🧾 Factura",
                        data=fac_bytes,
                        file_name=f"Factura_{n_fiscal}.pdf",
                        mime="application/pdf",
                        key=f"fac_{n_fac}",
                        use_container_width=True
                    )
                with col_h3:
                    if st.button("🗑️", key=f"del_h_{n_fac}", use_container_width=True, help="Eliminar del historial"):
                        eliminar_del_historial(n_fac)
                        st.rerun()
                st.markdown("---")


    # Navegación en pestañas
    tab1, tab2, tab3, tab4 = st.tabs([
        "📄 1. Datos Generales",
        "🪟 2. Partidas & Croquis 2D",
        "💰 3. Impuestos y Totales",
        "📥 4. Vista Previa & PDF"
    ])

    # --------------------------------------------------
    # TAB 1: DATOS GENERALES
    # --------------------------------------------------
    with tab1:
        st.subheader("Datos del Presupuesto y Cliente")

        col1, col2 = st.columns(2)

        with col1:
            st.markdown("### 🏢 Datos de la Empresa (Emisor)")
            logo_path = os.path.join(APP_DIR, "logo_empresa.jpg")
            if os.path.exists(logo_path):
                st.image(logo_path, width=200)
            st.session_state.datos_factura['emisor_nombre'] = st.text_input(
                "Nombre Empresa / Autónomo", st.session_state.datos_factura['emisor_nombre']
            )
            st.session_state.datos_factura['emisor_nif'] = st.text_input(
                "NIF / CIF", st.session_state.datos_factura['emisor_nif']
            )
            st.session_state.datos_factura['emisor_direccion'] = st.text_input(
                "Dirección Completa", st.session_state.datos_factura['emisor_direccion']
            )
            st.session_state.datos_factura['emisor_telefono'] = st.text_input(
                "Teléfono de Contacto", st.session_state.datos_factura['emisor_telefono']
            )
            st.session_state.datos_factura['emisor_iban'] = st.text_input(
                "Cuenta Bancaria (IBAN)", st.session_state.datos_factura['emisor_iban']
            )

        with col2:
            st.markdown("### 👤 Datos del Cliente y Documento")
            st.session_state.datos_factura['n_factura'] = st.text_input(
                "Nº Presupuesto", st.session_state.datos_factura['n_factura']
            )
            st.session_state.datos_factura['fecha'] = st.text_input(
                "Fecha Emisión", st.session_state.datos_factura['fecha']
            )
            st.session_state.datos_factura['vencimiento'] = st.text_input(
                "Fecha Vencimiento", st.session_state.datos_factura['vencimiento']
            )
            st.session_state.datos_factura['cliente_nombre'] = st.text_input(
                "Nombre Cliente / Razón Social", st.session_state.datos_factura['cliente_nombre']
            )
            st.session_state.datos_factura['cliente_nif'] = st.text_input(
                "NIF / CIF Cliente", st.session_state.datos_factura['cliente_nif']
            )
            st.session_state.datos_factura['cliente_direccion'] = st.text_input(
                "Dirección Cliente", st.session_state.datos_factura['cliente_direccion']
            )
            st.session_state.datos_factura['forma_pago'] = st.selectbox(
                "Forma de Pago",
                ["Transferencia Bancaria", "Pagare / Cheque", "Contado / Efectivo", "Domiciliación Bancaria", "Bizum", "Giro Bancario"],
                index=["Transferencia Bancaria", "Pagare / Cheque", "Contado / Efectivo", "Domiciliación Bancaria", "Bizum", "Giro Bancario"].index(st.session_state.datos_factura.get('forma_pago', 'Transferencia Bancaria'))
            )
            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                if st.button("🧹 Limpiar Datos del Cliente", use_container_width=True):
                    st.session_state.datos_factura['cliente_nombre'] = ""
                    st.session_state.datos_factura['cliente_nif'] = ""
                    st.session_state.datos_factura['cliente_direccion'] = ""
                    st.rerun()
            with col_btn2:
                if st.button("🗑️ Nuevo Presupuesto (Todo)", type="primary", use_container_width=True):
                    st.session_state.confirmar_borrado = True
                    
            if st.session_state.get('confirmar_borrado', False):
                st.warning("⚠️ ¿Estás seguro? Perderás todas las partidas y datos del cliente actual.")
                col_y, col_n = st.columns(2)
                with col_y:
                    if st.button("✔️ Sí, Borrar Todo", type="primary", use_container_width=True):
                        st.session_state.partidas = []
                        # Limpiar datos del cliente únicamente
                        for k in ['cliente_nombre', 'cliente_nif', 'cliente_direccion']:
                            st.session_state.datos_factura[k] = ""
                        if os.path.exists(CACHE_FILE):
                            try:
                                os.remove(CACHE_FILE)
                            except:
                                pass
                        st.session_state.confirmar_borrado = False
                        st.rerun()
                with col_n:
                    if st.button("❌ Cancelar", use_container_width=True):
                        st.session_state.confirmar_borrado = False
                        st.rerun()

    # --------------------------------------------------
    # TAB 2: PARTIDAS & CROQUIS 2D
    # --------------------------------------------------
    with tab2:
        st.subheader("Gestión de Partidas con Motor de Dibujo 2D Paramétrico")

        col_form, col_preview = st.columns([1.1, 0.9])

        with col_form:
            st.markdown("### ➕ Añadir / Editar Elemento")

            concepto = st.text_input("Concepto / Título Producto", "Ventana Oscilobatiente 2H Cortizo")

            col_dim1, col_dim2 = st.columns(2)
            with col_dim1:
                ancho = st.number_input("Ancho (mm)", min_value=300, max_value=4000, value=1200, step=50)
            with col_dim2:
                alto = st.number_input("Alto (mm)", min_value=300, max_value=3500, value=1400, step=50)

            col_tp1, col_tp2 = st.columns(2)
            with col_tp1:
                tipo = st.selectbox("Tipo Apertura", ["Practicable", "Corredera", "Abatible", "Fijo", "Balconera"])
            with col_tp2:
                num_hojas = st.selectbox("Número de Hojas", [1, 2, 3, 4, 5, 6], index=1)

            opciones_perfil = [
                # Simer
                "Simer A.55 RPT / 4800 (Practicable RPT)",
                "Simer Serie 6000 (Corredera)",
                "Simer Serie 5000 (Practicable Fría)",
                "Simer Corredera Perimetral RPT",
                # Galisur
                "Galisur AR50 (Abatible RPT)",
                "Galisur AR60 (Abatible RPT alta eficiencia)",
                "Galisur GP-R62 / GP-R72 (Abatible RPT)",
                "Galisur GP-40 / GP-45 (Abatible Fría)",
                "Galisur CR60 (Corredera Panorámica RPT)",
                "Galisur C60 (Corredera Básica)",
                # Otras Marcas / Histórico
                "Cortizo Cor-70 Industrial (Aluminio RPT)",
                "Cortizo Cor-60 (Aluminio RPT)",
                "Cortizo 4200 Corredera (Aluminio)",
                "Kömmerling 76 mm MD (PVC)",
                "Kömmerling EuroFutur Elegance (PVC)",
                "Schüco Living 82 (PVC)",
                "Schüco AWS 70.HI (Aluminio RPT)",
                "Veka Softline 70 / 82 (PVC)",
                "Rehau Synego 80 (PVC)",
                "Aluplast Ideal 4000 (PVC)",
                "Strugal S45 / S52 (Aluminio RPT)",
                "Technal Soleal (Aluminio RPT)",
                "Alumafel Mono-Rail (Aluminio)",
                "Serie Europea Genérica (Aluminio)",
                "-- Escribir manualmente --"
            ]
            perfil_sel = st.selectbox("Perfilería / Sistema", opciones_perfil)
            if perfil_sel == "-- Escribir manualmente --":
                perfil = st.text_input("Escribe el nombre del perfil / sistema:")
            else:
                perfil = perfil_sel

            opciones_vidrio = [
                "Climalit 4/6/4", "Climalit 4/8/4", "Climalit 4/10/4", "Climalit 4/12/4", "Climalit 4/14/4", "Climalit 4/16/4", "Climalit 4/18/4",
                "Guardian Sun 4/6/4", "Guardian Sun 4/8/4", "Guardian Sun 4/10/4", "Guardian Sun 4/12/4", "Guardian Sun 4/14/4", "Guardian Sun 4/16/4", "Guardian Sun 4/18/4",
                "Planitherm 4S",
                "4/16/4 Climalit Planitherm (Bajo Emisivo)",
                "4/16/4 Climalit Estandar",
                "4/14/4 Bajo Emisivo Argón",
                "3+3/12/4 Seguridad Laminado Acústico",
                "4+4/16/4+4 Seguridad Doble Laminado",
                "4/20/4 Control Solar (Guardian Sun)",
                "6/16/6 Acústico Silhouette",
                "Translúcido / Carglass 4mm",
                "Vidrio Simple 4mm / 6mm",
                "-- Escribir manualmente --"
            ]
            vidrio_sel = st.selectbox("Tipo de Vidrio", opciones_vidrio)
            if vidrio_sel == "-- Escribir manualmente --":
                vidrio = st.text_input("Escribe el tipo de vidrio:")
            else:
                vidrio = vidrio_sel

            opciones_color = list(COLOR_MAP.keys()) + ["-- Escribir manualmente --"]
            color_sel = st.selectbox("Color Perfilería", opciones_color, index=0)
            if color_sel == "-- Escribir manualmente --":
                color_texto = st.text_input("Escribe el color (Ej: RAL 7016):")
                # Fallback to white for drawing if custom color
                color_dibujo = "Blanco" 
                color_final = color_texto
            else:
                color_dibujo = color_sel
                color_final = color_sel

            con_travesano = st.checkbox("Incluir Travesaño Central (para balconeras/ventanas altas)")
            con_persiana = st.checkbox("Con Persiana")
            es_oscilobatiente = st.checkbox("Oscilobatiente") if tipo == "Practicable" else False
            
            orientaciones_hojas = []
            if tipo in ["Practicable", "Abatible"]:
                st.markdown("#### Orientación por Hoja")
                cols_hojas = st.columns(num_hojas)
                opciones_ori = ["Izquierda", "Derecha", "Fija"] if tipo == "Practicable" else ["Arriba", "Abajo", "Fija"]
                
                # Para un efecto más natural, en 2 hojas sugerimos Izquierda/Derecha por defecto
                defaults_2hojas = ["Izquierda", "Derecha"] if tipo == "Practicable" else ["Arriba", "Arriba"]
                
                for i in range(num_hojas):
                    with cols_hojas[i]:
                        def_idx = 0
                        if num_hojas == 2:
                            def_idx = opciones_ori.index(defaults_2hojas[i])
                        elif num_hojas == 3:
                            # 3 hojas: Izquierda / Fija / Derecha
                            defaults_3 = ["Izquierda", "Fija", "Derecha"] if tipo == "Practicable" else ["Arriba", "Fija", "Arriba"]
                            def_idx = opciones_ori.index(defaults_3[i])
                        elif num_hojas > 3:
                            # 4+: alternas Izquierda/Derecha desde los extremos hacia el centro
                            if tipo == "Practicable":
                                mitad = num_hojas // 2
                                if i < mitad:
                                    def_idx = opciones_ori.index("Izquierda")
                                else:
                                    def_idx = opciones_ori.index("Derecha")
                                    
                        ori = st.radio(f"Hoja {i+1}", opciones_ori, index=def_idx, key=f"ori_hoja_{i}")
                        orientaciones_hojas.append(ori)

            col_p1, col_p2 = st.columns(2)
            with col_p1:
                cant = st.number_input("Cantidad", min_value=1, value=1, step=1)
            with col_p2:
                precio_u = st.number_input("Precio Unitario (€)", min_value=0.0, value=350.0, step=10.0)

            if st.button("➕ Añadir Partida al Presupuesto", type="primary", use_container_width=True):
                st.session_state.partidas.append({
                    "concepto": concepto,
                    "ancho": ancho,
                    "alto": alto,
                    "tipo": tipo,
                    "num_hojas": num_hojas,
                    "perfil": perfil,
                    "vidrio": vidrio,
                    "color": color_final,
                    "cantidad": cant,
                    "precio_unitario": precio_u,
                    "con_travesano": con_travesano,
                    "con_persiana": con_persiana,
                    "es_oscilobatiente": es_oscilobatiente,
                    "orientaciones_hojas": orientaciones_hojas
                })
                st.success("Partida añadida correctamente.")

        with col_preview:
            st.markdown("### 📐 Previsualización Plano Técnico 2D")
            img_croquis = generar_croquis_2d(
                ancho_mm=ancho,
                alto_mm=alto,
                tipo_apertura=tipo,
                color_nombre=color_dibujo,
                num_hojas=num_hojas,
                con_travesano=con_travesano,
                con_persiana=con_persiana,
                es_oscilobatiente=es_oscilobatiente,
                orientaciones_hojas=orientaciones_hojas
            )
            st.image(img_croquis, caption=f"Croquis Técnico Vectorial: {ancho} x {alto} mm - {tipo}", use_container_width=True)

        st.markdown("---")
        st.markdown("### 📋 Partidas Incluidas en el Presupuesto")

        if not st.session_state.partidas:
            st.info("No hay partidas añadidas en el presupuesto aún.")
        else:
            for i, p in enumerate(st.session_state.partidas):
                with st.expander(f"Partida {i+1}: {p['concepto']} - {p['cantidad']} ud x {p['precio_unitario']:,.2f} € = {p['cantidad']*p['precio_unitario']:,.2f} €", expanded=True):
                    col_p_img, col_p_det, col_p_act = st.columns([0.3, 0.5, 0.2])

                    with col_p_img:
                        croquis_item = generar_croquis_2d(
                            ancho_mm=p['ancho'],
                            alto_mm=p['alto'],
                            tipo_apertura=p['tipo'],
                            color_nombre=p['color'],
                            num_hojas=p.get('num_hojas', 2),
                            con_travesano=p.get('con_travesano', False),
                            con_persiana=p.get('con_persiana', False),
                            es_oscilobatiente=p.get('es_oscilobatiente', False),
                            orientaciones_hojas=p.get('orientaciones_hojas', None)
                        )
                        st.image(croquis_item, width=150)

                    with col_p_det:
                        st.markdown(f"""
                        **Tipo:** {p['tipo']} ({p.get('num_hojas', 2)}H) | **Medidas:** {p['ancho']} x {p['alto']} mm<br/>
                        **Perfil:** {p['perfil']} | **Color:** {p['color']}<br/>
                        **Vidrio:** {p['vidrio']}
                        """, unsafe_allow_html=True)

                    with col_p_act:
                        if st.button(f"🗑️ Eliminar", key=f"del_{i}"):
                            st.session_state.partidas.pop(i)
                            st.rerun()

    # --------------------------------------------------
    # TAB 3: IMPUESTOS Y TOTALES
    # --------------------------------------------------
    with tab3:
        st.subheader("Configuración de Impuestos y Desglose Financiero")

        col_tax1, col_tax2 = st.columns(2)

        with col_tax1:
            st.markdown("### 💶 Configuración de IVA")
            regimen_iva = st.radio(
                "Selecciona el Régimen de IVA:",
                ["Con IVA (21% General)", "Sin IVA / Exento (0% Inversión Sujeto Pasivo / Intracomunitario)"],
                index=0 if st.session_state.datos_factura['con_iva'] else 1
            )
            st.session_state.datos_factura['con_iva'] = (regimen_iva == "Con IVA (21% General)")

            st.session_state.datos_factura['descuento_pct'] = st.number_input(
                "Descuento Comercial Global (%)",
                min_value=0.0,
                max_value=50.0,
                value=float(st.session_state.datos_factura.get('descuento_pct', 0.0)),
                step=1.0
            )

        with col_tax2:
            st.markdown("### 📊 Resumen de Importes")

            subtotal = sum(p['cantidad'] * p['precio_unitario'] for p in st.session_state.partidas)
            desc_val = subtotal * (st.session_state.datos_factura['descuento_pct'] / 100.0)
            base_imp = subtotal - desc_val

            iva_pct = 21.0 if st.session_state.datos_factura['con_iva'] else 0.0
            cuota_iva = base_imp * (iva_pct / 100.0)
            total_fac = base_imp + cuota_iva

            st.metric("Base Imponible", f"{base_imp:,.2f} €")
            st.metric(f"IVA ({int(iva_pct)}%)", f"{cuota_iva:,.2f} €")
            st.metric("TOTAL PRESUPUESTO", f"{total_fac:,.2f} €")

    # --------------------------------------------------
    # TAB 4: VISTA PREVIA Y PDF
    # --------------------------------------------------
    with tab4:
        st.subheader("Generación de Documento PDF de Presupuesto")
        st.info("💡 Haz clic en el botón inferior para generar y descargar el presupuesto en formato PDF. Es 100% compatible con la nube y ejecuciones locales.")

        col_dl1, col_dl2 = st.columns([0.4, 0.6])

        with col_dl1:
            if st.button("🚀 Generar y Descargar Presupuesto PDF", type="primary", use_container_width=True):
                if not st.session_state.partidas:
                    st.error("⚠️ No hay partidas en el presupuesto.")
                else:
                    try:
                        with st.spinner("Generando planos y componiendo el PDF..."):
                            datos = st.session_state.datos_factura
                            pdf_bytes = generar_pdf_factura(datos, st.session_state.partidas, datos['con_iva'])
                            
                            if pdf_bytes:
                                n_fac_clean = re.sub(r'[^A-Za-z0-9_-]', '_', datos['n_factura'])
                                nombre_archivo = f"Presupuesto_{n_fac_clean}.pdf"
                                
                                st.success("¡Presupuesto generado con éxito!")
                                
                                st.download_button(
                                    label="📥 Descargar PDF a tu equipo",
                                    data=pdf_bytes,
                                    file_name=nombre_archivo,
                                    mime="application/pdf",
                                    use_container_width=True
                                )
                                
                                # Guardar los bytes en sesión para la vista previa
                                st.session_state['last_pdf_bytes'] = pdf_bytes

                                # Guardar en historial con el número actual (antes de incrementar)
                                guardar_en_historial(st.session_state.datos_factura, st.session_state.partidas)

                                # Incrementar número de presupuesto automáticamente
                                n_actual = datos['n_factura']
                                match = re.search(r'(\d+)$', n_actual)
                                if match:
                                    num = int(match.group(1))
                                    nuevo_num = str(num + 1).zfill(len(match.group(1)))
                                    n_siguiente = n_actual[:match.start()] + nuevo_num
                                    st.session_state.datos_factura['n_factura'] = n_siguiente
                                
                    except Exception as e:
                        st.error(f"❌ Error al generar la factura: {e}")

        with col_dl2:
            st.markdown("### 👁️ Vista Previa del Documento")
            if 'last_pdf_bytes' in st.session_state:
                try:
                    doc_fitz = fitz.open(stream=st.session_state['last_pdf_bytes'], filetype="pdf")
                    page = doc_fitz.load_page(0)
                    pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0))
                    st.image(pix.tobytes("png"), caption="Previsualización de la primera página", use_container_width=True)
                except Exception as e:
                    st.warning("No se pudo cargar la vista previa del PDF.")
            else:
                st.info("La vista previa aparecerá aquí cuando generes el presupuesto.")

    # Guardar automáticamente los datos de la factura en el archivo config
    try:
        with open(get_config_path(), "w", encoding="utf-8") as f:
            json.dump(st.session_state.datos_factura, f, ensure_ascii=False, indent=4)
    except Exception:
        pass

    # ==================================================
    # AUTOGUARDADO EN CACHÉ AL FINAL DE LA EJECUCIÓN
    # ==================================================
    # Guardamos los datos de la sesión actual en el archivo JSON
    # Esto ocurre al final de CADA rerun de Streamlit, asegurando que cualquier cambio se guarde.
    CACHE_FILE = "cache_presupuesto.json"
    try:
        cache_data = {
            "partidas": st.session_state.partidas,
            "datos_factura": st.session_state.datos_factura
        }
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache_data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        st.sidebar.error(f"Error guardando caché temporal: {e}")

if __name__ == "__main__":
    main()

