# -*- coding: utf-8 -*-
"""Listas que se eligen al hacer una ventana."""
from catalogo_series import NOMBRES

MANUAL = "Otro (escribirlo)"

PERFILES = [
    # Simer
    "Simer A.55 RPT / 4800 (Practicable RPT)",
    "Simer 6000 / A.61 RPT (Practicable RPT)",
    *NOMBRES,  # correderas con las medidas de corte de su catálogo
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
    "Serie Europea Genérica (Aluminio)"
]

VIDRIOS = [f"{m} 4/{c}/4" for m in ("Climalit", "Guardian Sun") for c in (6, 8, 10, 12, 14, 16, 18)] + [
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
]
