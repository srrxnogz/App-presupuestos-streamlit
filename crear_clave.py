# -*- coding: utf-8 -*-
"""Crea la línea para los «secrets» de la web. La clave no se guarda ni se enseña."""
import getpass

from modulo_acceso import crear_hash

a = getpass.getpass("Clave nueva (mínimo 14 caracteres): ")
if len(a) < 14:
    raise SystemExit("Demasiado corta.")
if a != getpass.getpass("Repítela: "):
    raise SystemExit("No coinciden.")
print(f'\nclave_hash = "{crear_hash(a)}"')
