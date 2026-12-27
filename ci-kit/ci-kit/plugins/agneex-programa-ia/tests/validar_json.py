#!/usr/bin/env python3
"""Valida los JSON del plugin: que todos se lean, que cada esquema sea un esquema válido y que los datos
que tienen esquema lo cumplan. Se corre en CI (y en el equipo) con:  python tests/validar_json.py
Sale con código 1 si algo falla. Agregar un par nuevo = una línea en PARES."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from jsonschema import validators

PLUGIN = Path(__file__).resolve().parents[1]

# esquema -> patrones de los archivos que deben cumplirlo (relativos al plugin)
PARES = {
    "casos": ["tests/fixtures/casos.json"],
    "formulario": ["nucleo/formulario.json"],
    "sector": ["paquetes/sectores/*.json"],
    "taller-decisiones": ["tests/fixtures/decisiones-empresa-demo.json"],
    "taller-propuesta": ["tests/fixtures/propuesta-empresa-demo.json"],
}
IGNORAR = {"__pycache__", "node_modules", ".git"}


def leer(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    fallas = 0
    jsons = [p for p in PLUGIN.rglob("*.json") if not (IGNORAR & set(p.parts))]
    for p in sorted(jsons):
        try:
            leer(p)
        except ValueError as e:
            print(f"  ✗ no es JSON válido: {p.relative_to(PLUGIN)}: {e}")
            fallas += 1
    if not fallas:
        print(f"  ✓ {len(jsons)} archivos JSON se leen")

    esquemas = {}
    for p in sorted((PLUGIN / "esquemas").glob("*.schema.json")):
        sc = leer(p)
        cls = validators.validator_for(sc)
        try:
            cls.check_schema(sc)
            esquemas[p.name.removesuffix(".schema.json")] = (cls, sc)
            print(f"  ✓ esquema válido: {p.name}")
        except Exception as e:  # noqa: BLE001
            print(f"  ✗ esquema inválido: {p.name}: {str(e)[:150]}")
            fallas += 1

    for nombre, patrones in PARES.items():
        if nombre not in esquemas:
            print(f"  ✗ falta el esquema {nombre}.schema.json")
            fallas += 1
            continue
        cls, sc = esquemas[nombre]
        archivos = sorted({f for pat in patrones for f in PLUGIN.glob(pat)})
        if not archivos:
            print(f"  ✗ ningún archivo para {nombre}: {patrones}")
            fallas += 1
        for f in archivos:
            errs = sorted(cls(sc).iter_errors(leer(f)), key=lambda e: list(e.path))
            if errs:
                fallas += 1
                print(f"  ✗ {f.relative_to(PLUGIN)} no cumple {nombre}: {errs[0].message[:150]} (en {'/'.join(map(str, errs[0].path))})")
            else:
                print(f"  ✓ {f.relative_to(PLUGIN)} cumple {nombre}")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
