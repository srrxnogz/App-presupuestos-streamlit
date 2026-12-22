# -*- coding: utf-8 -*-
"""Una sola cuenta para pantalla y PDF: céntimos exactos y formato español. Y el filtro de textos de los PDF."""
import re
from decimal import ROUND_HALF_UP, Decimal
from xml.sax.saxutils import escape

CENT = Decimal("0.01")


def _d(x):
    return Decimal(str(x or 0))


def cent(x):
    return _d(x).quantize(CENT, ROUND_HALF_UP)


def importe(p):
    return cent(_d(p["cantidad"]) * _d(p["precio_unitario"]))


def cuentas(partidas, descuento_pct=0, con_iva=True):
    """subtotal - descuento = base; base + iva = total. Siempre cuadra al céntimo."""
    subtotal = sum((importe(p) for p in partidas), Decimal("0.00"))
    descuento = cent(subtotal * _d(descuento_pct) / 100)
    base = subtotal - descuento
    pct = Decimal(21 if con_iva else 0)
    iva = cent(base * pct / 100)
    return {"subtotal": subtotal, "descuento": descuento, "base": base, "iva_pct": int(pct), "iva": iva,
            "total": base + iva}


def num(x, dec=2):
    """1234.5 -> 1.234,50"""
    v = _d(x).quantize(Decimal(1).scaleb(-dec), ROUND_HALF_UP)
    return f"{v:,f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(x):
    return num(x, 2).rstrip("0").rstrip(",")


def escapar(x):
    """Copia con todos los textos neutralizados, para que nada escrito en un campo sea código en el PDF."""
    if isinstance(x, str):
        return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", x))
    if isinstance(x, dict):
        return {k: escapar(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return type(x)(escapar(v) for v in x)
    return x


def siguiente_numero(actual, usados):
    """P-009 -> P-010, sin pisar ninguno que ya exista con el mismo prefijo."""
    m = re.search(r"(\d+)$", actual)
    if not m:
        return actual
    pre, n = actual[:m.start()], int(m.group(1))
    for u in usados:
        k = re.fullmatch(re.escape(pre) + r"(\d+)", u or "")
        if k:
            n = max(n, int(k.group(1)))
    return pre + str(n + 1).zfill(len(m.group(1)))


def iban_ok(x):
    s = re.sub(r"\s", "", str(x or "")).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s) or (s.startswith("ES") and len(s) != 24):
        return False
    return int("".join(str(int(c, 36)) for c in s[4:] + s[:4])) % 97 == 1


def nif_ok(x):
    """DNI, NIE o CIF con su letra o dígito de control bien puesto."""
    s = re.sub(r"[\s.-]", "", str(x or "")).upper()
    if re.fullmatch(r"[XYZ\d]\d{7}[A-Z]", s):
        return "TRWAGMYFPDXBNJZSQVHLCKE"[int(s[:-1].translate(str.maketrans("XYZ", "012"))) % 23] == s[-1]
    if re.fullmatch(r"[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]", s):
        suma = sum(int(c) for c in s[2:8:2]) + sum(sum(map(int, str(2 * int(c)))) for c in s[1:8:2])
        c = (10 - suma % 10) % 10
        return s[-1] in (str(c), "JABCDEFGHI"[c])
    return False
