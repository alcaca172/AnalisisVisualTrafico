"""Perfilado inicial reproducible de data/accidentes_combinados.csv."""

from __future__ import annotations

import hashlib
from html import escape
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "accidentes_combinados.csv"
REPORT_DIR = ROOT / "reports" / "perfilado_inicial"


def variable_type(column: str, values: pd.Series) -> str:
    name = column.strip().casefold()
    if name in {"fecha"}:
        return "Fecha"
    if name in {"hora", "rango horario"}:
        return "Hora / tramo horario"
    if name in {"archivo_origen"}:
        return "Metadato de procedencia (categórica)"
    if "coordenada_" in name:
        return "Numérica continua (coordenada; almacenada como texto)"
    if "victimas" in name:
        return "Numérica discreta (recuento; verificar semántica)"
    if name in {"num_expediente", "numero", "nº", "nº parte", "cod_distrito", "cod_lesividad"}:
        return "Identificador / código (no magnitud)"
    if name in {"positiva_alcohol", "positiva_droga"} or name.startswith("cpfa ") or name.startswith("cpsv "):
        return "Categórica / indicador (dominio por validar)"
    if name in {"fecha", "dia semana"}:
        return "Temporal/categórica"
    return "Categórica (nominal u ordinal; validar dominio)"


def numeric_values(series: pd.Series) -> pd.Series:
    cleaned = series.astype("string").str.strip().str.replace(",", ".", regex=False)
    return pd.to_numeric(cleaned, errors="coerce")


def main() -> None:
    if not DATA.exists():
        raise FileNotFoundError(DATA)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(DATA, sep=";", encoding="utf-8-sig", low_memory=False)
    source_counts = df["archivo_origen"].value_counts(dropna=False).to_dict()
    # Source files use one schema each. Detect the schema from the date field
    # present in their rows so this script remains reproducible from the merged
    # dataset alone.
    family_by_source = {}
    for source, group in df.groupby("archivo_origen", sort=False):
        legacy_dates = int(group["FECHA"].notna().sum()) if "FECHA" in df else 0
        detailed_dates = int(group["fecha"].notna().sum()) if "fecha" in df else 0
        family_by_source[source] = "legacy" if legacy_dates > detailed_dates else "detailed"

    detailed_column_names = {
        "num_expediente", "fecha", "hora", "localizacion", "numero", "cod_distrito",
        "distrito", "tipo_accidente", "estado_meteorológico", "tipo_vehiculo",
        "tipo_persona", "rango_edad", "sexo", "cod_lesividad", "lesividad",
        "coordenada_x_utm", "coordenada_y_utm", "positiva_alcohol", "positiva_droga",
    }
    legacy_columns = set(df.columns) - detailed_column_names - {"archivo_origen"}
    legacy_sources = [source for source, family in family_by_source.items() if family == "legacy"]
    detailed_sources = [source for source, family in family_by_source.items() if family == "detailed"]
    legacy_victim_count_sources = {
        "* Nº VICTIMAS": [source for source in legacy_sources if "300228-13-" in source],
        "Nº VICTIMAS * ": [source for source in legacy_sources if "300228-14-" in source],
        "Nº VICTIMAS *": [source for source in legacy_sources if "300228-14-" not in source and "300228-13-" not in source],
    }

    header_sources = {
        column: (
            list(family_by_source) if column == "archivo_origen"
            else legacy_victim_count_sources[column] if column in legacy_victim_count_sources
            else legacy_sources if column in legacy_columns
            else detailed_sources
        )
        for column in df.columns
    }
    records = []
    for column in df.columns:
        nonmissing = df[column].dropna()
        sources = header_sources.get(column, [])
        in_schema_rows = int(sum(source_counts.get(source, 0) for source in sources))
        schema_frame = df[df["archivo_origen"].isin(sources)] if sources else df.iloc[0:0]
        schema_missing = int(schema_frame[column].isna().sum()) if in_schema_rows else 0
        example_values = " | ".join(str(x) for x in nonmissing.astype(str).drop_duplicates().head(4))
        records.append(
            {
                "variable": column,
                "tipo_inferido_semantico": variable_type(column, df[column]),
                "tipo_almacenamiento": str(df[column].dtype),
                "n_no_ausente": int(nonmissing.size),
                "n_ausente_global": int(df[column].isna().sum()),
                "pct_ausente_global": round(100 * float(df[column].isna().mean()), 3),
                "n_ausente_en_esquema": schema_missing,
                "pct_ausente_en_esquema": round(100 * schema_missing / in_schema_rows, 3) if in_schema_rows else None,
                "n_unicos_no_ausentes": int(nonmissing.nunique()),
                "ejemplos": example_values,
                "n_filas_esquema": in_schema_rows,
            }
        )
    variable_profile = pd.DataFrame(records)
    variable_profile.to_csv(REPORT_DIR / "perfil_variables.csv", index=False, sep=";", encoding="utf-8-sig")

    candidate_columns = [
        column for column in df.columns
        if "coordenada_" in column.casefold() or "victimas" in column.casefold()
    ]
    outlier_records = []
    for column in candidate_columns:
        sources = header_sources.get(column, [])
        subset = df[df["archivo_origen"].isin(sources)]
        numbers = numeric_values(subset[column]).dropna()
        if numbers.empty:
            continue
        q1, q3 = numbers.quantile([0.25, 0.75])
        iqr = q3 - q1
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        flags = numbers[(numbers < lower) | (numbers > upper)]
        outlier_records.append(
            {
                "variable": column,
                "n_numerico": int(numbers.size),
                "n_no_convertible_en_esquema": int(subset[column].notna().sum() - numbers.size),
                "min": float(numbers.min()),
                "q1": float(q1),
                "mediana": float(numbers.median()),
                "q3": float(q3),
                "max": float(numbers.max()),
                "limite_inferior_iqr": float(lower),
                "limite_superior_iqr": float(upper),
                "n_atipicos_iqr": int(flags.size),
                "pct_atipicos_iqr": round(100 * flags.size / numbers.size, 4),
                "n_ceros": int((numbers == 0).sum()) if "coordenada_" in column.casefold() else None,
                "ejemplos_atipicos": " | ".join(map(str, flags.drop_duplicates().head(10).tolist())),
            }
        )
    outlier_profile = pd.DataFrame(outlier_records)
    outlier_profile.to_csv(REPORT_DIR / "atipicos_iqr.csv", index=False, sep=";", encoding="utf-8-sig")

    plotted = variable_profile[variable_profile["n_ausente_en_esquema"] > 0].sort_values("pct_ausente_en_esquema")
    left, right, top, row_height = 250, 1040, 48, 30
    height = top + row_height * len(plotted) + 50
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{right + 30}" height="{height}" viewBox="0 0 {right + 30} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text x="20" y="28" font-family="Arial,sans-serif" font-size="18" font-weight="bold">Valores ausentes dentro del esquema de cada archivo</text>',
    ]
    plot_width = right - left
    for tick in (0, 25, 50, 75, 100):
        x = left + plot_width * tick / 100
        svg.append(f'<line x1="{x}" y1="{top - 8}" x2="{x}" y2="{height - 34}" stroke="#d8dee5"/>')
        svg.append(f'<text x="{x}" y="{height - 15}" text-anchor="middle" font-family="Arial,sans-serif" font-size="12" fill="#374151">{tick}%</text>')
    for index, row in enumerate(plotted.itertuples(index=False)):
        y = top + index * row_height
        width = plot_width * row.pct_ausente_en_esquema / 100
        svg.append(f'<text x="{left - 10}" y="{y + 16}" text-anchor="end" font-family="Arial,sans-serif" font-size="12" fill="#111827">{escape(str(row.variable))}</text>')
        svg.append(f'<rect x="{left}" y="{y}" width="{width:.2f}" height="20" fill="#356f9f"/>')
        svg.append(f'<text x="{left + width + 6:.2f}" y="{y + 15}" font-family="Arial,sans-serif" font-size="11" fill="#111827">{row.pct_ausente_en_esquema:.3f}%</text>')
    svg.append(f'<text x="{left + plot_width / 2}" y="{height - 2}" text-anchor="middle" font-family="Arial,sans-serif" font-size="12" fill="#374151">Porcentaje de filas ausentes</text>')
    svg.append('</svg>')
    (REPORT_DIR / "ausencias_por_esquema.svg").write_text("\n".join(svg), encoding="utf-8")

    digest = hashlib.sha256(DATA.read_bytes()).hexdigest()
    print(f"Archivo: {DATA.relative_to(ROOT)}")
    print(f"SHA-256: {digest}")
    print(f"Dimensiones: {len(df):,} filas × {len(df.columns)} columnas")
    print(f"Esquema anterior: {sum(source_counts.get(x, 0) for x in legacy_sources):,} filas ({len(legacy_sources)} ficheros)")
    print(f"Esquema detallado: {sum(source_counts.get(x, 0) for x in detailed_sources):,} filas ({len(detailed_sources)} ficheros)")
    print("\nAusentes reales dentro del esquema (variables con al menos un nulo):")
    real_missing = variable_profile[variable_profile["n_ausente_en_esquema"] > 0]
    print(real_missing[["variable", "n_ausente_en_esquema", "pct_ausente_en_esquema"]].to_string(index=False))
    print("\nPerfil IQR preliminar (coordenadas y recuentos de víctimas):")
    print(outlier_profile.to_string(index=False))
    print(f"\nInformes guardados en: {REPORT_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
