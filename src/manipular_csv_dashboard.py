"""Filtra o selecciona columnas de las tablas CSV preparadas para el dashboard.

Guarda siempre el resultado en data/dashboard/ediciones para proteger las tablas
canónicas. Usa filtros exactos por igualdad; varios filtros se combinan con AND.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = ROOT / "data" / "dashboard"
EDITIONS = DASHBOARD / "ediciones"
TABLES = {
    "accidentes": DASHBOARD / "accidentes.csv",
    "personas": DASHBOARD / "personas.csv",
    "paneles": DASHBOARD / "paneles.csv",
    "fases_paneles": DASHBOARD / "fases_paneles.csv",
    "calendario": DASHBOARD / "calendario.csv",
}


def parse_assignments(values: list[str], option: str) -> list[tuple[str, str]]:
    parsed = []
    for item in values:
        if "=" not in item:
            raise ValueError(f"{option} requiere formato COLUMNA=VALOR: {item!r}")
        column, value = item.split("=", 1)
        column, value = column.strip(), value.strip()
        if not column:
            raise ValueError(f"Falta el nombre de columna en {item!r}")
        parsed.append((column, value))
    return parsed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tabla", choices=TABLES, required=True, help="Tabla CSV que quieres editar")
    columns = parser.add_mutually_exclusive_group()
    columns.add_argument("--quitar-columnas", help="Columnas separadas por coma que se eliminarán")
    columns.add_argument("--conservar-columnas", help="Lista separada por coma de las únicas columnas que se conservarán")
    parser.add_argument("--donde", action="append", default=[], metavar="COLUMNA=VALOR", help="Conservar filas con ese valor; se pueden repetir (AND)")
    parser.add_argument("--excluir", action="append", default=[], metavar="COLUMNA=VALOR", help="Eliminar filas con ese valor; se pueden repetir")
    parser.add_argument("--salida", required=True, help="Nombre de salida dentro de data/dashboard/ediciones/")
    parser.add_argument("--sobrescribir", action="store_true", help="Permite reemplazar un archivo de salida existente")
    args = parser.parse_args()

    source = TABLES[args.tabla]
    frame = pd.read_csv(source, encoding="utf-8-sig", dtype="string", keep_default_na=False, low_memory=False)
    where = parse_assignments(args.donde, "--donde")
    exclude = parse_assignments(args.excluir, "--excluir")

    for column, _ in where + exclude:
        if column not in frame.columns:
            raise ValueError(f"La columna {column!r} no existe en {args.tabla}. Columnas: {', '.join(frame.columns)}")

    mask = pd.Series(True, index=frame.index)
    for column, value in where:
        mask &= frame[column].eq(value)
    for column, value in exclude:
        mask &= ~frame[column].eq(value)
    frame = frame.loc[mask].copy()

    if args.quitar_columnas:
        requested = [col.strip() for col in args.quitar_columnas.split(",") if col.strip()]
        missing = [col for col in requested if col not in frame.columns]
        if missing:
            raise ValueError(f"Columnas inexistentes: {', '.join(missing)}")
        frame = frame.drop(columns=requested)
    elif args.conservar_columnas:
        requested = [col.strip() for col in args.conservar_columnas.split(",") if col.strip()]
        missing = [col for col in requested if col not in frame.columns]
        if missing:
            raise ValueError(f"Columnas inexistentes: {', '.join(missing)}")
        frame = frame.loc[:, requested]

    relative_output = Path(args.salida)
    output = (ROOT / relative_output).resolve() if not relative_output.is_absolute() else relative_output.resolve()
    editions = EDITIONS.resolve()
    if output == editions or editions not in output.parents:
        raise ValueError(f"La salida debe estar dentro de {editions}")
    if output.suffix.lower() != ".csv":
        raise ValueError("La salida debe tener extensión .csv")
    if output.exists() and not args.sobrescribir:
        raise FileExistsError(f"Ya existe {output}; elige otro nombre o añade --sobrescribir")

    output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output, index=False, encoding="utf-8-sig")
    print(f"Fuente: {source.relative_to(ROOT)}")
    print(f"Salida: {output.relative_to(ROOT)}")
    print(f"Filas: {len(frame):,} | Columnas: {len(frame.columns)}")
    print("Columnas finales: " + ", ".join(frame.columns))


if __name__ == "__main__":
    main()
