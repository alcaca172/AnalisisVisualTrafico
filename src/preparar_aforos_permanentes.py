"""Prepara aforos permanentes municipales y accidentes próximos a estación.

Lee los CSV originales conservados en data/fuentes_externas/aforos_permanentes.
Genera derivados por estación/día y asigna cada accidente georreferenciado a su
estación más próxima si está a 100 m o menos. No modifica las fuentes originales.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "fuentes_externas" / "aforos_permanentes"
ACCIDENTS = ROOT / "data" / "dashboard" / "accidentes.csv"
OUT_DIR = ROOT / "data" / "dashboard"
OUT_TRAFFIC = OUT_DIR / "aforos_estacion_dia.csv"
OUT_ACCIDENTS = OUT_DIR / "accidentes_estacion_100m.csv"
OUT_META = OUT_DIR / "aforos_permanentes_metadatos.json"
ASSIGNMENT_RADIUS_M = 100.0
HOUR_COLUMNS = [f"HOR{i}" for i in range(1, 13)]


def read_csv_flexible(path: Path) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "cp1252", "latin1"):
        try:
            return pd.read_csv(path, sep=";", encoding=encoding, dtype=str)
        except UnicodeDecodeError:
            continue
    raise UnicodeError(f"No se pudo decodificar {path}.")


def station_coordinates() -> pd.DataFrame:
    """Use the 60-station coordinate list stored in the 2018 subfolder."""
    candidates = [
        RAW_DIR / "2018" / "18-noviembre.csv",
        RAW_DIR / "2018" / "18-diciembre.csv",
    ]
    frames = []
    for path in candidates:
        if not path.exists():
            continue
        raw = read_csv_flexible(path)
        normalized = {str(c).strip().casefold(): c for c in raw.columns}
        id_col = next((normalized[c] for c in ("nº", "n�", "estación", "estacion") if c in normalized), None)
        lat_col = next((normalized[c] for c in ("latitud",) if c in normalized), None)
        lon_col = next((normalized[c] for c in ("longitud",) if c in normalized), None)
        if not all([id_col, lat_col, lon_col]):
            continue
        name_col = next((normalized[c] for c in ("nombre", "estacion") if c in normalized and normalized[c] != id_col), None)
        data = pd.DataFrame({
            "estacion_numero": pd.to_numeric(raw[id_col], errors="coerce"),
            "nombre_estacion": raw[name_col].str.strip() if name_col else "",
            "latitud": pd.to_numeric(raw[lat_col].str.replace(",", ".", regex=False), errors="coerce"),
            "longitud": pd.to_numeric(raw[lon_col].str.replace(",", ".", regex=False), errors="coerce"),
        }).dropna(subset=["estacion_numero", "latitud", "longitud"])
        frames.append(data)
    if not frames:
        raise FileNotFoundError("No encontré el CSV de coordenadas (número, latitud y longitud) en data/fuentes_externas/aforos_permanentes/2018.")
    coords = pd.concat(frames, ignore_index=True).drop_duplicates("estacion_numero", keep="first")
    coords["estacion_numero"] = coords.estacion_numero.astype(int)
    coords["estacion_id"] = coords.estacion_numero.map(lambda n: f"ES{n:02d}")
    if coords.estacion_id.nunique() != len(coords):
        raise ValueError("El fichero de ubicaciones tiene identificadores de estación duplicados.")
    return coords.sort_values("estacion_id").reset_index(drop=True)


def wgs84_to_utm30(lon: np.ndarray, lat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """WGS84 -> UTM 30N (EPSG:25830), using the standard Transverse Mercator series."""
    a = 6378137.0
    ecc_sq = 0.0066943799901413165
    k0 = 0.9996
    lon_r, lat_r = np.radians(lon), np.radians(lat)
    lon0 = np.radians(-3.0)
    ecc_prime_sq = ecc_sq / (1.0 - ecc_sq)
    n = a / np.sqrt(1.0 - ecc_sq * np.sin(lat_r) ** 2)
    t = np.tan(lat_r) ** 2
    c = ecc_prime_sq * np.cos(lat_r) ** 2
    aa = np.cos(lat_r) * (lon_r - lon0)
    m = a * (
        (1 - ecc_sq / 4 - 3 * ecc_sq**2 / 64 - 5 * ecc_sq**3 / 256) * lat_r
        - (3 * ecc_sq / 8 + 3 * ecc_sq**2 / 32 + 45 * ecc_sq**3 / 1024) * np.sin(2 * lat_r)
        + (15 * ecc_sq**2 / 256 + 45 * ecc_sq**3 / 1024) * np.sin(4 * lat_r)
        - (35 * ecc_sq**3 / 3072) * np.sin(6 * lat_r)
    )
    x = k0 * n * (aa + (1 - t + c) * aa**3 / 6 + (5 - 18 * t + t**2 + 72 * c - 58 * ecc_prime_sq) * aa**5 / 120) + 500000.0
    y = k0 * (m + n * np.tan(lat_r) * (aa**2 / 2 + (5 - t + 9 * c + 4 * c**2) * aa**4 / 24 + (61 - 58 * t + t**2 + 600 * c - 330 * ecc_prime_sq) * aa**6 / 720))
    return x, y


def load_traffic() -> tuple[pd.DataFrame, dict]:
    coordinates = station_coordinates()
    station_code_to_number = {f"ES{i:02d}": i for i in coordinates.estacion_numero}
    records: list[pd.DataFrame] = []
    ignored: list[str] = []
    input_files = sorted(RAW_DIR.glob("[0-9][0-9][0-9][0-9]/*.csv"))
    if not input_files:
        raise FileNotFoundError(f"No hay CSV anuales en {RAW_DIR}.")
    for path in input_files:
        raw = read_csv_flexible(path)
        if not {"FDIA", "FEST", "FSEN"}.issubset(raw.columns):
            ignored.append(str(path.relative_to(ROOT)))
            continue
        raw = raw.loc[raw["FDIA"].notna()].copy()
        hours = [c for c in HOUR_COLUMNS if c in raw.columns]
        if not hours:
            raise ValueError(f"No hay columnas HOR1–HOR12 en {path}.")
        raw["fecha"] = pd.to_datetime(raw["FDIA"], format="mixed", dayfirst=True, errors="coerce")
        raw = raw.dropna(subset=["fecha", "FEST", "FSEN"])
        raw["estacion_id"] = raw["FEST"].map(station_code_to_number).map(lambda n: f"ES{n:02d}" if pd.notna(n) else None)
        for column in hours:
            raw[column] = pd.to_numeric(raw[column].str.replace(",", ".", regex=False), errors="coerce")
        raw["horas_con_dato"] = raw[hours].notna().sum(axis=1)
        raw["pasos_sentido"] = raw[hours].sum(axis=1, min_count=1)
        raw["archivo_origen"] = str(path.relative_to(ROOT))
        records.append(raw.loc[raw.estacion_id.notna(), ["fecha", "estacion_id", "FSEN", "pasos_sentido", "horas_con_dato", "archivo_origen"]])
    if not records:
        raise ValueError("No encontré registros diarios de aforo en los CSV.")
    raw_traffic = pd.concat(records, ignore_index=True)
    duplicate_key = raw_traffic.duplicated(["fecha", "estacion_id", "FSEN"], keep=False)
    if duplicate_key.any():
        examples = raw_traffic.loc[duplicate_key, ["fecha", "estacion_id", "FSEN", "archivo_origen"]].head(6).to_dict("records")
        raise ValueError(f"Hay lecturas duplicadas por fecha/estación/sentido; no las sumaré sin resolver revisiones: {examples}")
    station_day = raw_traffic.groupby(["fecha", "estacion_id"], as_index=False).agg(
        aforo_pasajes=("pasos_sentido", "sum"),
        sentidos_con_dato=("pasos_sentido", "count"),
        medidas_horarias_validas=("horas_con_dato", "sum"),
        medidas_horarias_esperadas=("horas_con_dato", lambda s: int(len(s) * 12)),
        archivos_fuente=("archivo_origen", lambda s: ";".join(sorted(set(s)))),
    )
    station_day["completo_12h_por_sentido"] = station_day.medidas_horarias_validas.eq(station_day.medidas_horarias_esperadas)
    station_day["fecha"] = station_day.fecha.dt.strftime("%Y-%m-%d")
    station_day = station_day.merge(coordinates[["estacion_id", "nombre_estacion", "latitud", "longitud"]], on="estacion_id", how="left", validate="many_to_one")
    if station_day.latitud.isna().any():
        missing = sorted(station_day.loc[station_day.latitud.isna(), "estacion_id"].unique())
        raise ValueError(f"Faltan coordenadas para estaciones con lecturas: {missing}")
    observed_station_ids = set(station_day.estacion_id.unique())
    return station_day, {
        "estaciones_con_coordenadas": int(len(coordinates)),
        "estacion_sin_lecturas": sorted(set(coordinates.estacion_id) - observed_station_ids),
        "archivos_ubicacion_ignorados_como_aforo": ignored,
    }


def link_accidents_to_stations(station_day: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    coords = station_coordinates()
    # Do not assign events to a coordinate-only station that has no detector series.
    coords = coords.loc[coords.estacion_id.isin(station_day.estacion_id.unique())].reset_index(drop=True)
    sx, sy = wgs84_to_utm30(coords.longitud.to_numpy(), coords.latitud.to_numpy())
    tree = cKDTree(np.column_stack([sx, sy]))
    events = pd.read_csv(ACCIDENTS, usecols=["accidente_id", "esquema", "fecha", "coordenada_x_utm", "coordenada_y_utm"], dtype=str, encoding="utf-8-sig")
    events = events.loc[events.esquema.eq("desde_2019")].copy()
    events["fecha"] = pd.to_datetime(events.fecha, errors="coerce")
    events["x"] = pd.to_numeric(events.coordenada_x_utm, errors="coerce")
    events["y"] = pd.to_numeric(events.coordenada_y_utm, errors="coerce")
    events = events.dropna(subset=["fecha", "x", "y"])
    events = events.loc[events.fecha.dt.year.between(2019, 2025) & events.x.between(400_000, 500_000) & events.y.between(4_400_000, 4_550_000)].reset_index(drop=True)
    distance, nearest = tree.query(events[["x", "y"]].to_numpy(), k=1)
    keep = distance <= ASSIGNMENT_RADIUS_M
    mapping = pd.DataFrame({
        "accidente_id": events.loc[keep, "accidente_id"].to_numpy(),
        "fecha": events.loc[keep, "fecha"].dt.strftime("%Y-%m-%d").to_numpy(),
        "estacion_id": coords.iloc[nearest[keep]].estacion_id.to_numpy(),
        "distancia_estacion_m": np.round(distance[keep], 2),
    })
    if mapping.accidente_id.duplicated().any():
        raise ValueError("La tabla resultante asigna más de una estación al mismo accidente.")
    available = station_day.loc[
        station_day.fecha.between("2019-01-01", "2025-12-31") & station_day.completo_12h_por_sentido,
        ["fecha", "estacion_id"],
    ].drop_duplicates()
    mapping = mapping.merge(available, on=["fecha", "estacion_id"], how="inner", validate="many_to_one")
    return mapping, {
        "accidentes_geocodificados_2019_2025": int(len(events)),
        "accidentes_asignados_a_estacion_hasta_100m": int(len(mapping)),
        "porcentaje_asignado_de_geocodificados": round(len(mapping) / len(events) * 100, 2) if len(events) else None,
        "radio_asignacion_m": ASSIGNMENT_RADIUS_M,
        "distancia_mediana_m": round(float(mapping.distancia_estacion_m.median()), 2) if len(mapping) else None,
        "dias_con_aforo_2019_2025": int(station_day.loc[station_day.fecha.between("2019-01-01", "2025-12-31"), "fecha"].nunique()),
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    traffic, traffic_meta = load_traffic()
    mapping, map_meta = link_accidents_to_stations(traffic)
    traffic.to_csv(OUT_TRAFFIC, index=False, encoding="utf-8-sig")
    mapping.to_csv(OUT_ACCIDENTS, index=False, encoding="utf-8-sig")
    manifest = {
        "fuente": "Aforos de tráfico en la ciudad de Madrid permanentes",
        "url": "https://datos.madrid.es/dataset/300233-0-aforo-trafico-permanentes/information",
        "licencia": "Creative Commons Attribution 4.0 International (CC BY 4.0)",
        "fecha_procesado_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "periodo_con_aforo": [str(traffic.fecha.min()), str(traffic.fecha.max())],
        "filas_estacion_dia": int(len(traffic)),
        "estaciones_con_dato": int(traffic.estacion_id.nunique()),
        "dias_con_aforo": int(traffic.fecha.nunique()),
        "estacion_dia_completo": int(traffic.completo_12h_por_sentido.sum()),
        "estacion_dia_incompleto": int((~traffic.completo_12h_por_sentido).sum()),
        "lecturas_horarias": "HOR1–HOR12 agregadas por estación/día tras sumar los sentidos publicados; equivalen a pasos detectados, no a vehículos únicos.",
        "metodo_asignacion": "Cada accidente 2019–2025 con coordenadas UTM válidas se asigna a la estación de aforo más próxima si dista como máximo 100 m; cada accidente se asigna como máximo una vez.",
        "aviso_indicador": "La tasa solo describe accidentes registrados cerca de estaciones monitorizadas por cada 100.000 pasos contados en esas estaciones. No representa riesgo en el conjunto de Madrid ni prueba causalidad.",
        "salidas": {"aforos_estacion_dia": str(OUT_TRAFFIC.relative_to(ROOT)), "accidentes_estacion_100m": str(OUT_ACCIDENTS.relative_to(ROOT))},
        **traffic_meta,
        **map_meta,
        "sha256_fuentes": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(RAW_DIR.rglob("*.csv"))},
    }
    OUT_META.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    project_metadata_path = OUT_DIR / "metadatos.json"
    if project_metadata_path.exists():
        project_metadata = json.loads(project_metadata_path.read_text(encoding="utf-8"))
        project_metadata.setdefault("fuentes", {})["aforos_permanentes_2018_2025"] = {
            "fuente": manifest["fuente"], "url": manifest["url"], "licencia": manifest["licencia"],
            "periodo": manifest["periodo_con_aforo"], "sha256": manifest["sha256_fuentes"],
        }
        project_metadata.setdefault("salidas", {}).update({
            "aforos_estacion_dia": manifest["filas_estacion_dia"],
            "accidentes_estacion_100m": manifest["accidentes_asignados_a_estacion_hasta_100m"],
        })
        project_metadata["nota_aforos_permanentes"] = manifest["aviso_indicador"]
        project_metadata_path.write_text(json.dumps(project_metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
