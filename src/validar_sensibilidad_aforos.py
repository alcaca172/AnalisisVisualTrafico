"""Evalúa la sensibilidad de las métricas locales al radio de asignación.

Lee derivados existentes y accidentes geocodificados; no escribe en data/dashboard.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import scipy
from scipy.spatial import cKDTree
from scipy.stats import spearmanr

from preparar_aforos_permanentes import wgs84_to_utm30


ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = ROOT / "data" / "dashboard"
ACCIDENTS_PATH = DASHBOARD / "accidentes.csv"
TRAFFIC_PATH = DASHBOARD / "aforos_estacion_dia.csv"
EXPOSURE_PATH = DASHBOARD / "aforos_exposicion_horaria.csv"
PRODUCTION_MAPPING_PATH = DASHBOARD / "accidentes_estacion_100m.csv"
REPORT_DIR = ROOT / "reports" / "validacion_sensibilidad_aforos"
SUMMARY_PATH = REPORT_DIR / "sensibilidad_radio_aforos.csv"
METADATA_PATH = REPORT_DIR / "metadatos_sensibilidad.json"

RADII_M = (50.0, 75.0, 100.0, 150.0, 200.0)
BASE_RADIUS_M = 100.0
EXPECTED_GEOCODED_ACCIDENTS = 137_295
EXPECTED_ACTIVE_STATIONS = 59
WEEKDAYS = {
    1: "Lunes",
    2: "Martes",
    3: "Miércoles",
    4: "Jueves",
    5: "Viernes",
    6: "Sábado",
    7: "Domingo",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_events() -> pd.DataFrame:
    events = pd.read_csv(
        ACCIDENTS_PATH,
        usecols=[
            "accidente_id",
            "esquema",
            "fecha",
            "hora_o_franja",
            "tipo_dia_calendario",
            "coordenada_x_utm",
            "coordenada_y_utm",
        ],
        dtype=str,
        encoding="utf-8-sig",
    )
    events = events.loc[events["esquema"].eq("desde_2019")].copy()
    events["fecha"] = pd.to_datetime(events["fecha"], errors="coerce")
    events["x"] = pd.to_numeric(events["coordenada_x_utm"], errors="coerce")
    events["y"] = pd.to_numeric(events["coordenada_y_utm"], errors="coerce")
    events = events.dropna(subset=["fecha", "x", "y"])
    events = events.loc[
        events["fecha"].dt.year.between(2019, 2025)
        & events["x"].between(400_000, 500_000)
        & events["y"].between(4_400_000, 4_550_000)
    ].copy()
    if events["accidente_id"].duplicated().any():
        raise ValueError("La población geocodificada contiene accidente_id duplicados.")
    if len(events) != EXPECTED_GEOCODED_ACCIDENTS:
        raise ValueError(
            "La población geocodificada no coincide con la referencia documentada: "
            f"{len(events)} != {EXPECTED_GEOCODED_ACCIDENTS}."
        )
    events["fecha_clave"] = events["fecha"].dt.strftime("%Y-%m-%d")
    return events.reset_index(drop=True)


def load_stations_and_availability() -> tuple[pd.DataFrame, pd.DataFrame]:
    traffic = pd.read_csv(TRAFFIC_PATH, dtype=str, encoding="utf-8-sig")
    traffic = traffic.loc[traffic["fecha"].str[:4].between("2019", "2025")].copy()
    station_ids = sorted(traffic["estacion_id"].dropna().unique())
    if len(station_ids) != EXPECTED_ACTIVE_STATIONS:
        raise ValueError(
            f"Se esperaban {EXPECTED_ACTIVE_STATIONS} estaciones activas; "
            f"se encontraron {len(station_ids)}."
        )

    coordinates = traffic[["estacion_id", "latitud", "longitud"]].copy()
    coordinates["latitud"] = pd.to_numeric(coordinates["latitud"], errors="coerce")
    coordinates["longitud"] = pd.to_numeric(coordinates["longitud"], errors="coerce")
    if coordinates[["latitud", "longitud"]].isna().any().any():
        raise ValueError("Hay estaciones activas sin coordenadas.")
    coordinate_counts = coordinates.groupby("estacion_id")[["latitud", "longitud"]].nunique()
    if not coordinate_counts.eq(1).all().all():
        raise ValueError("Las coordenadas de una estación varían entre filas.")
    coordinates = (
        coordinates.drop_duplicates("estacion_id")
        .sort_values("estacion_id")
        .reset_index(drop=True)
    )

    complete = traffic.loc[
        traffic["completo_12h_por_sentido"].str.lower().eq("true"),
        ["fecha", "estacion_id"],
    ].drop_duplicates()
    return coordinates, complete


def assign_for_radius(
    events: pd.DataFrame,
    coordinates: pd.DataFrame,
    complete_days: pd.DataFrame,
    tree: cKDTree,
    radius_m: float,
) -> pd.DataFrame:
    points = events[["x", "y"]].to_numpy(dtype=float)
    distances, nearest = tree.query(points, k=1)
    within_radius = distances <= radius_m
    assignments = pd.DataFrame(
        {
            "accidente_id": events.loc[within_radius, "accidente_id"].to_numpy(),
            "fecha_clave": events.loc[within_radius, "fecha_clave"].to_numpy(),
            "estacion_id": coordinates.iloc[nearest[within_radius]][
                "estacion_id"
            ].to_numpy(),
            "distancia_estacion_m": distances[within_radius],
        }
    )
    assignments = assignments.merge(
        complete_days.rename(columns={"fecha": "fecha_clave"}),
        on=["fecha_clave", "estacion_id"],
        how="inner",
        validate="many_to_one",
    )
    if assignments["accidente_id"].duplicated().any():
        raise ValueError(
            f"La asignación de {radius_m:g} m duplica accidentes."
        )
    return assignments


def overlap_counts(
    events: pd.DataFrame,
    tree: cKDTree,
    station_x: np.ndarray,
    station_y: np.ndarray,
) -> dict[float, int]:
    points = events[["x", "y"]].to_numpy(dtype=float)
    candidates = tree.query_ball_point(points, r=max(RADII_M))
    counts = {radius: 0 for radius in RADII_M}
    for point, station_indices in zip(points, candidates):
        if not station_indices:
            continue
        nearby = np.column_stack([station_x[station_indices], station_y[station_indices]])
        distances = np.sqrt(np.square(nearby - point).sum(axis=1))
        within_each_radius = (distances[:, None] <= np.asarray(RADII_M)[None, :]).sum(axis=0)
        for radius, number_of_stations in zip(RADII_M, within_each_radius):
            if number_of_stations >= 2:
                counts[radius] += 1
    return counts


def load_exposure_cells() -> pd.DataFrame:
    exposure = pd.read_csv(EXPOSURE_PATH, encoding="utf-8-sig")
    exposure = exposure.loc[exposure["anio"].between(2019, 2025)].copy()
    exposure["dia_semana_iso"] = pd.to_numeric(
        exposure["dia_semana_iso"], errors="coerce"
    )
    exposure["hora_aforo"] = pd.to_numeric(exposure["hora_aforo"], errors="coerce")
    exposure["pasos_detectados"] = pd.to_numeric(
        exposure["pasos_detectados"], errors="coerce"
    )
    exposure["tipo_dia"] = exposure["tipo_dia"].str.strip().str.lower()
    exposure["hora_grafica"] = exposure["hora_aforo"] % 24
    traffic_cells = exposure.groupby(
        ["dia_semana_iso", "tipo_dia", "hora_grafica"], as_index=False
    )["pasos_detectados"].sum()
    denominators = traffic_cells.groupby(
        ["dia_semana_iso", "hora_grafica"], as_index=False
    )["pasos_detectados"].sum()
    grid = pd.MultiIndex.from_product(
        [range(1, 8), range(24)],
        names=["dia_semana_iso", "hora_grafica"],
    ).to_frame(index=False)
    matrix = grid.merge(
        denominators,
        on=["dia_semana_iso", "hora_grafica"],
        how="left",
        validate="one_to_one",
    )
    if matrix["pasos_detectados"].isna().any() or matrix["pasos_detectados"].le(0).any():
        missing = matrix.loc[
            matrix["pasos_detectados"].isna() | matrix["pasos_detectados"].le(0),
            ["dia_semana_iso", "hora_grafica"],
        ].to_dict("records")
        raise ValueError(f"No hay denominador positivo para las 168 celdas: {missing}")
    return traffic_cells


def matrix_for_assignments(
    assignments: pd.DataFrame,
    events: pd.DataFrame,
    traffic_cells: pd.DataFrame,
) -> np.ndarray:
    numerator_events = assignments[["accidente_id"]].merge(
        events[
            [
                "accidente_id",
                "fecha",
                "hora_o_franja",
                "tipo_dia_calendario",
            ]
        ],
        on="accidente_id",
        how="inner",
        validate="one_to_one",
    )
    hour = numerator_events["hora_o_franja"].str.extract(
        r"([0-9]{1,2}):[0-9]{2}", expand=False
    )
    numerator_events["hora_accidente"] = pd.to_numeric(hour, errors="coerce")
    numerator_events = numerator_events.loc[
        numerator_events["hora_accidente"].between(0, 23)
        & numerator_events["tipo_dia_calendario"].fillna("").str.strip().ne("")
    ].copy()
    numerator_events["dia_semana_iso"] = (
        numerator_events["fecha"].dt.dayofweek + 1
    )
    numerator_events["tipo_dia"] = (
        numerator_events["tipo_dia_calendario"].str.strip().str.lower()
    )
    numerator_events["hora_grafica"] = numerator_events["hora_accidente"]
    numerator = numerator_events.groupby(
        ["dia_semana_iso", "tipo_dia", "hora_grafica"], as_index=False
    )["accidente_id"].nunique().rename(columns={"accidente_id": "accidentes"})
    joined = traffic_cells.merge(
        numerator,
        on=["dia_semana_iso", "tipo_dia", "hora_grafica"],
        how="left",
    )
    joined["accidentes"] = joined["accidentes"].fillna(0)
    matrix = joined.groupby(
        ["dia_semana_iso", "hora_grafica"], as_index=False
    ).agg(
        accidentes=("accidentes", "sum"),
        pasos_detectados=("pasos_detectados", "sum"),
    )
    grid = pd.MultiIndex.from_product(
        [range(1, 8), range(24)],
        names=["dia_semana_iso", "hora_grafica"],
    ).to_frame(index=False)
    matrix = grid.merge(
        matrix,
        on=["dia_semana_iso", "hora_grafica"],
        how="left",
        validate="one_to_one",
    )
    matrix["porcentaje"] = matrix["accidentes"] * 100.0 / matrix["pasos_detectados"]
    if len(matrix) != 168 or matrix["porcentaje"].isna().any():
        raise ValueError("La matriz descriptiva no contiene 168 celdas válidas.")
    return matrix["porcentaje"].to_numpy(dtype=float)


def verify_production_baseline(assignments: pd.DataFrame) -> dict:
    production = pd.read_csv(
        PRODUCTION_MAPPING_PATH,
        dtype={"accidente_id": str, "estacion_id": str},
        encoding="utf-8-sig",
    )
    computed = assignments[
        ["accidente_id", "estacion_id", "distancia_estacion_m"]
    ].copy()
    computed["distancia_estacion_m"] = computed["distancia_estacion_m"].round(2)
    production["distancia_estacion_m"] = pd.to_numeric(
        production["distancia_estacion_m"], errors="raise"
    ).round(2)
    columns = ["accidente_id", "estacion_id", "distancia_estacion_m"]
    computed = computed[columns].sort_values("accidente_id").reset_index(drop=True)
    production = production[columns].sort_values("accidente_id").reset_index(drop=True)
    if not computed.equals(production):
        raise ValueError(
            "La asignación recalculada a 100 m no coincide con "
            "data/dashboard/accidentes_estacion_100m.csv."
        )
    return {
        "coincide_con_csv_produccion": True,
        "accidentes": int(len(computed)),
        "estaciones": int(computed["estacion_id"].nunique()),
    }


def main() -> None:
    events = load_events()
    coordinates, complete_days = load_stations_and_availability()
    station_x, station_y = wgs84_to_utm30(
        coordinates["longitud"].to_numpy(dtype=float),
        coordinates["latitud"].to_numpy(dtype=float),
    )
    tree = cKDTree(np.column_stack([station_x, station_y]))
    traffic_cells = load_exposure_cells()
    overlapping = overlap_counts(events, tree, station_x, station_y)

    results: list[dict] = []
    matrices: dict[float, np.ndarray] = {}
    baseline_check: dict | None = None
    for radius_m in RADII_M:
        assignments = assign_for_radius(
            events,
            coordinates,
            complete_days,
            tree,
            radius_m,
        )
        if radius_m == BASE_RADIUS_M:
            baseline_check = verify_production_baseline(assignments)
        matrix = matrix_for_assignments(assignments, events, traffic_cells)
        matrices[radius_m] = matrix
        maximum_index = int(np.argmax(matrix))
        median_distance = float(assignments["distancia_estacion_m"].round(2).median())
        p90_distance = float(
            assignments["distancia_estacion_m"].round(2).quantile(0.90)
        )
        assigned_stations = int(assignments["estacion_id"].nunique())
        overlap_percent = overlapping[radius_m] / len(events) * 100.0
        results.append(
            {
                "radio_m": radius_m,
                "accidentes_asignados": int(len(assignments)),
                "porcentaje_geocodificados": round(
                    len(assignments) / len(events) * 100.0, 4
                ),
                "distancia_mediana_m": round(median_distance, 2),
                "distancia_percentil_90_m": round(p90_distance, 2),
                "estaciones_activas_con_accidentes": assigned_stations,
                "estaciones_activas_total": len(coordinates),
                "porcentaje_estaciones_activas_con_accidentes": round(
                    assigned_stations / len(coordinates) * 100.0, 4
                ),
                "accidentes_en_dos_o_mas_radios": overlapping[radius_m],
                "porcentaje_geocodificados_en_solapamiento": round(
                    overlap_percent, 4
                ),
                "dia_semana_celda_maxima": list(WEEKDAYS.values())[
                    maximum_index // 24
                ],
                "hora_celda_maxima": maximum_index % 24,
                "porcentaje_maximo_dia_hora": float(matrix[maximum_index]),
                "spearman_vs_100m": None,
                "celdas_correlacion": None,
            }
        )

    if baseline_check is None:
        raise AssertionError("No se calculó la referencia de 100 m.")
    base_matrix = matrices[BASE_RADIUS_M]
    for row in results:
        row["spearman_vs_100m"] = round(
            float(spearmanr(matrices[row["radio_m"]], base_matrix).statistic), 6
        )
        row["celdas_correlacion"] = 168

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    summary = pd.DataFrame(results)
    summary.to_csv(SUMMARY_PATH, index=False, encoding="utf-8-sig")
    input_paths = [ACCIDENTS_PATH, TRAFFIC_PATH, EXPOSURE_PATH, PRODUCTION_MAPPING_PATH]
    metadata = {
        "fecha_ejecucion_utc": datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat(),
        "periodo": ["2019-01-01", "2025-12-31"],
        "radios_evaluados_m": list(RADII_M),
        "radio_referencia_m": BASE_RADIUS_M,
        "accidentes_geocodificados_periodo": len(events),
        "estaciones_activas": len(coordinates),
        "metodo_asignacion": (
            "Distancia euclídea UTM 30N al sensor activo más cercano; asignación "
            "única si distancia <= radio. Igual que producción, se conserva la "
            "asignación solo cuando ese sensor tiene aforo de 12 horas completo "
            "en la fecha del accidente; no se reasigna a la segunda estación."
        ),
        "metodo_solapamiento": (
            "Porcentaje sobre los accidentes geocodificados del periodo que están "
            "a <= radio de dos o más de las 59 estaciones activas, sin condición "
            "de disponibilidad de aforo para esa fecha."
        ),
        "metodo_matriz": (
            "Suma de accidentes cercanos distintos y pasos detectados de 2019–2025 "
            "por día ISO de semana y hora, agregando los tipos de día; "
            "porcentaje = accidentes / pasos * 100. La hora de accidente 00 se "
            "alinea con la hora de aforo 24. Las 168 celdas se correlacionan "
            "mediante Spearman."
        ),
        "validacion_referencia_produccion": baseline_check,
        "metodo_percentiles_distancia": (
            "Percentiles calculados sobre distancias de asignaciones válidas "
            "redondeadas a 2 decimales, como la tabla de asignación de producción."
        ),
        "fuentes_sha256": {
            str(path.relative_to(ROOT)): sha256(path) for path in input_paths
        },
        "script_sha256": sha256(Path(__file__)),
        "salida_csv_sha256": sha256(SUMMARY_PATH),
        "versiones": {
            "python": sys.version.split()[0],
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "scipy": scipy.__version__,
        },
    }
    METADATA_PATH.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(summary.to_string(index=False))
    print(f"\nResultados: {SUMMARY_PATH.relative_to(ROOT)}")
    print(f"Metadatos: {METADATA_PATH.relative_to(ROOT)}")
    print(f"Comprobación de referencia: {json.dumps(baseline_check)}")


if __name__ == "__main__":
    main()
