"""Genera exposición horaria agregada para las matrices del dashboard.

Usa solo días-estación con las 12 horas completas en todos los sentidos medidos,
para mantener el denominador temporal compatible con la asignación de accidentes.
No modifica ficheros originales.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from preparar_aforos_permanentes import RAW_DIR, read_csv_flexible

ROOT = Path(__file__).resolve().parents[1]
CALENDAR_PATH = ROOT / "data" / "dashboard" / "calendario.csv"
OUT_PATH = ROOT / "data" / "dashboard" / "aforos_exposicion_horaria.csv"
META_PATH = ROOT / "data" / "dashboard" / "aforos_exposicion_horaria_metadatos.json"
HOURS = [f"HOR{i}" for i in range(1, 13)]


def build_exposure() -> tuple[pd.DataFrame, dict]:
    calendar = pd.read_csv(CALENDAR_PATH, dtype=str, encoding="utf-8-sig", usecols=["fecha", "tipo_dia"])
    calendar["fecha"] = pd.to_datetime(calendar["fecha"], errors="coerce").dt.normalize()
    calendar["tipo_dia"] = calendar["tipo_dia"].str.strip().str.lower()
    calendar = calendar.dropna(subset=["fecha", "tipo_dia"]).drop_duplicates("fecha")
    monthly_summaries: list[pd.DataFrame] = []
    source_files = sorted(RAW_DIR.glob("[0-9][0-9][0-9][0-9]/*.csv"))
    if not source_files:
        raise FileNotFoundError(f"No hay CSV mensuales en {RAW_DIR}.")

    for path in source_files:
        raw = read_csv_flexible(path)
        if not {"FDIA", "FEST", "FSEN", *HOURS}.issubset(raw.columns):
            continue  # Excluye CSV de ubicación y cualquier recurso no aforo.
        raw["fecha"] = pd.to_datetime(raw["FDIA"], format="mixed", dayfirst=True, errors="coerce").dt.normalize()
        raw["estacion_id"] = raw["FEST"].astype(str).str.strip()
        raw["FSEN"] = raw["FSEN"].astype(str).str.strip()
        raw = raw.dropna(subset=["fecha"])
        raw = raw.loc[raw["fecha"].dt.year.between(2019, 2025)].copy()
        if raw.empty:
            continue
        raw["direccion"] = raw["FSEN"].str.extract(r"^([12])", expand=False)
        raw["mitad_dia"] = raw["FSEN"].str[-1]
        if raw["direccion"].isna().any() or not raw["mitad_dia"].isin(["-", "="]).all():
            raise ValueError(f"FSEN contiene códigos de sentido no reconocidos en {path}.")
        key = ["fecha", "estacion_id", "FSEN"]
        if raw.duplicated(key).any():
            raise ValueError(f"Hay lecturas duplicadas por fecha/estación/sentido en {path}.")
        for col in HOURS:
            raw[col] = pd.to_numeric(raw[col].astype(str).str.replace(",", ".", regex=False), errors="coerce")

        raw["lecturas_validas"] = raw[HOURS].notna().sum(axis=1)
        daily = raw.groupby(["fecha", "estacion_id"], as_index=False).agg(
            medidas_validas=("lecturas_validas", "sum"),
            medidas_esperadas=("lecturas_validas", lambda x: len(x) * 12),
        )
        complete_days = daily.loc[
            daily["medidas_validas"].eq(daily["medidas_esperadas"]), ["fecha", "estacion_id"]
        ]
        if complete_days.empty:
            continue

        long = raw.melt(
            id_vars=["fecha", "estacion_id", "direccion", "mitad_dia"],
            value_vars=HOURS, var_name="col_hora", value_name="pasos",
        )
        long["hora_col"] = long["col_hora"].str.extract(r"HOR(\d+)", expand=False).astype(int)
        # La ficha del Ayuntamiento define dos bloques: 1–12 y 13–24.
        long["hora_aforo"] = long["hora_col"] + long["mitad_dia"].eq("=").astype(int) * 12
        long = long.merge(complete_days, on=["fecha", "estacion_id"], how="inner", validate="many_to_one")
        station_hour = long.groupby(["fecha", "estacion_id", "hora_aforo"], as_index=False).agg(
            pasos=("pasos", lambda x: x.sum(min_count=1)),
            sentidos_leidos=("direccion", "nunique"),
        )
        expected_directions = raw.groupby(["fecha", "estacion_id"])["direccion"].nunique()
        station_hour = station_hour.join(
            expected_directions.rename("sentidos_esperados"), on=["fecha", "estacion_id"]
        )
        if station_hour["pasos"].isna().any() or not station_hour["sentidos_leidos"].eq(station_hour["sentidos_esperados"]).all():
            raise ValueError(f"Lecturas horarias incompletas tras filtrar días completos en {path}.")
        station_hour = station_hour.merge(calendar, on="fecha", how="inner", validate="many_to_one")
        station_hour["anio"] = station_hour["fecha"].dt.year
        station_hour["dia_semana_iso"] = station_hour["fecha"].dt.dayofweek + 1
        summary = station_hour.groupby(
            ["anio", "dia_semana_iso", "tipo_dia", "hora_aforo"], as_index=False
        ).agg(
            pasos_detectados=("pasos", "sum"),
            estacion_horas_completas=("estacion_id", "size"),
            fechas_con_aforo=("fecha", "nunique"),
        )
        monthly_summaries.append(summary)

    if not monthly_summaries:
        raise ValueError("No se generó exposición horaria para 2019–2025.")
    combined = pd.concat(monthly_summaries, ignore_index=True).groupby(
        ["anio", "dia_semana_iso", "tipo_dia", "hora_aforo"], as_index=False
    ).agg(
        pasos_detectados=("pasos_detectados", "sum"),
        estacion_horas_completas=("estacion_horas_completas", "sum"),
        fechas_con_aforo=("fechas_con_aforo", "sum"),
    )
    combined = combined.sort_values(["anio", "tipo_dia", "dia_semana_iso", "hora_aforo"]).reset_index(drop=True)
    metadata = {
        "fuente": "Aforos permanentes del Ayuntamiento de Madrid",
        "periodo": ["2019-01-01", "2025-12-31"],
        "granularidad_salida": "Año, tipo de día, día de semana ISO y hora de aforo (1–24).",
        "unidad": "Pasos detectados agregados entre sentidos y estaciones; no vehículos únicos.",
        "seleccion_calidad": "Solo estación-fecha con las 12 medidas horarias completas en todos los sentidos publicados.",
        "mapeo_horas": "FSEN con sufijo '-' aporta HOR1–HOR12 a horas 1–12; sufijo '=' aporta HOR1–HOR12 a horas 13–24.",
        "mapeo_hora_accidente": "La hora 00 de accidente se alinea con la hora de aforo 24; horas 01–23 se alinean con su número.",
        "filas": int(len(combined)),
        "pasos_totales": int(combined["pasos_detectados"].sum()),
        "estacion_horas_completas": int(combined["estacion_horas_completas"].sum()),
        "fuentes_sha256": {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in source_files},
    }
    return combined, metadata


def main() -> None:
    result, metadata = build_exposure()
    result.to_csv(OUT_PATH, index=False, encoding="utf-8-sig")
    META_PATH.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    project_metadata_path = ROOT / "data" / "dashboard" / "metadatos.json"
    if project_metadata_path.exists():
        project_metadata = json.loads(project_metadata_path.read_text(encoding="utf-8"))
        project_metadata.setdefault("salidas", {})["aforos_exposicion_horaria"] = len(result)
        project_metadata.setdefault("fuentes", {})["aforos_exposicion_horaria"] = {
            "periodo": metadata["periodo"],
            "granularidad": metadata["granularidad_salida"],
            "nota": metadata["seleccion_calidad"],
        }
        project_metadata_path.write_text(json.dumps(project_metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
