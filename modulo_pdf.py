# -*- coding: utf-8 -*-
"""Presupuesto y factura en PDF."""
import io
import os

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import HRFlowable, Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from modulo_cuentas import cuentas, escapar, importe, num, pct
from modulo_iwindoor import describir, diseno_de_partida, generar_croquis_avanzado

APP_DIR = os.path.dirname(os.path.abspath(__file__))


def generar_pdf_factura_fiscal(datos_factura, partidas, n_factura_fiscal):
    """PDF simplificado sin croquis, orientado a contabilidad y Agencia Tributaria."""
    datos_factura, partidas, n_factura_fiscal = escapar((datos_factura, partidas, n_factura_fiscal))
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
    for idx, item in enumerate(partidas, start=1):
        desc = f"<b>{item['concepto']}</b><br/>{describir(item)}, {int(item.get('ancho',0))}x{int(item.get('alto',0))} mm | {item.get('perfil','')} | {item.get('vidrio','')} | {item.get('color','')}"
        rows.append([
            Paragraph(str(idx), cell_style),
            Paragraph(desc, cell_style),
            Paragraph(str(item['cantidad']), cell_style),
            Paragraph(f"{num(item['precio_unitario'])}", cell_style),
            Paragraph(f"{num(importe(item))}", cell_bold),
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
    k = cuentas(partidas, datos_factura.get('descuento_pct', 0), con_iva)
    subtotal, desc_val, base, iva_pct, cuota, total = (k[c] for c in ("subtotal", "descuento", "base", "iva_pct", "iva", "total"))
    desc_pct = datos_factura.get('descuento_pct', 0) or 0

    tot_rows = []
    if desc_pct > 0:
        tot_rows.append([Paragraph("Subtotal:", cell_style), Paragraph(f"{num(subtotal)} €", cell_style)])
        tot_rows.append([Paragraph(f"Descuento ({pct(desc_pct)} %):", cell_style), Paragraph(f"-{num(desc_val)} €", cell_style)])
    tot_rows.append([Paragraph("<b>Base Imponible:</b>", cell_style), Paragraph(f"<b>{num(base)} €</b>", cell_bold)])
    tot_rows.append([Paragraph(f"<b>IVA ({int(iva_pct)}%):</b>", cell_style), Paragraph(f"{num(cuota)} €", cell_bold)])
    tot_rows.append([Paragraph("<font size='11'><b>TOTAL FACTURA:</b></font>", cell_bold), Paragraph(f"<font size='11'><b>{num(total)} €</b></font>", cell_bold)])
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
    legal_isp = "* Inversión del sujeto pasivo (art. 84.Uno.2º de la Ley 37/1992) u operación intracomunitaria exenta. El IVA lo declara el destinatario." if not con_iva else ""
    pie = f"""<b>CONDICIONES DE PAGO:</b><br/>
    Forma de pago: {forma_pago} | IBAN: <b>{iban}</b><br/>
    En cumplimiento de la Ley 37/1992 del IVA y el Real Decreto 1619/2012 sobre obligaciones de facturación.<br/>
    {legal_isp}"""
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#CBD5E1'), spaceAfter=8))
    story.append(Paragraph(pie, header_style))

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()


def generar_pdf_factura(datos_factura, partidas, con_iva=True):
    datos_factura, partidas = escapar(datos_factura), escapar(partidas)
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


    for idx, item in enumerate(partidas, start=1):
        pil_croquis = generar_croquis_avanzado(diseno_de_partida(item))
        img_buffer = io.BytesIO()
        pil_croquis.save(img_buffer, format='PNG')
        img_buffer.seek(0)
        rl_croquis = RLImage(img_buffer, width=80, height=80)

        desc_text = f"""
        <b>{item['concepto']}</b><br/>
        {describir(item)}<br/>
        Medidas: {int(item['ancho'])} x {int(item['alto'])} mm<br/>
        Perfilería: {item['perfil']}<br/>
        Vidrio: {item['vidrio']}<br/>
        Color: {item['color']}
        """

        importe_total = importe(item)

        row = [
            Paragraph(str(idx), table_cell_style),
            rl_croquis,
            Paragraph(desc_text, table_cell_style),
            Paragraph(str(item['cantidad']), table_cell_style),
            Paragraph(f"{num(item['precio_unitario'])} €", table_cell_style),
            Paragraph(f"{num(importe_total)} €", table_cell_bold),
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
    k = cuentas(partidas, datos_factura.get('descuento_pct', 0), con_iva)
    subtotal_general, descuento_val, base_imponible, tipo_iva_pct, cuota_iva, total_factura = (
        k[c] for c in ("subtotal", "descuento", "base", "iva_pct", "iva", "total"))
    descuento_pct = datos_factura.get('descuento_pct', 0) or 0

    totales_data = []
    if descuento_pct > 0:
        totales_data.append([Paragraph("Subtotal:", table_cell_style), Paragraph(f"{num(subtotal_general)} €", table_cell_style)])
        totales_data.append([Paragraph(f"Descuento ({pct(descuento_pct)} %):", table_cell_style), Paragraph(f"-{num(descuento_val)} €", table_cell_style)])

    totales_data.append([Paragraph("<b>Base Imponible:</b>", table_cell_style), Paragraph(f"<b>{num(base_imponible)} €</b>", table_cell_bold)])
    totales_data.append([Paragraph(f"<b>IVA ({int(tipo_iva_pct)}%):</b>", table_cell_style), Paragraph(f"{num(cuota_iva)} €", table_cell_bold)])
    totales_data.append([Paragraph("<font size='11'><b>TOTAL PRESUPUESTO:</b></font>", table_cell_bold), Paragraph(f"<font size='11'><b>{num(total_factura)} €</b></font>", table_cell_bold)])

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
    <i>{"* Sin IVA por inversión del sujeto pasivo (art. 84.Uno.2º de la Ley 37/1992) u operación intracomunitaria." if not con_iva else ""}</i>
    """
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#CBD5E1'), spaceAfter=10))
    story.append(Paragraph(obs_text, header_style))

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()
