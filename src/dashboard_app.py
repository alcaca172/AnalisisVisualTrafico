"""Dashboard exploratorio inicial de accidentes registrados en Madrid.

Ejecutar desde cualquier carpeta con el Python del entorno del proyecto:
    python src/dashboard_app.py
"""

from __future__ import annotations

import math
import json
import os
from pathlib import Path
from functools import lru_cache
from datetime import date

import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, ctx, dcc, html, dash_table
import dash_leaflet as dl

try:
    from .assistant_text2sql import AssistantError, answer_question
    from .rutas_historicas import find_routes, load_network
except ImportError:
    from assistant_text2sql import AssistantError, answer_question
    from rutas_historicas import find_routes, load_network


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "dashboard"
DB_PATH = DATA / "dashboard.duckdb"
META_PATH = DATA / "metadatos.json"
CSV_TABLES = {
    "accidentes": DATA / "accidentes.csv",
    "personas": DATA / "personas.csv",
    "paneles": DATA / "paneles.csv",
    "fases_paneles": DATA / "fases_paneles.csv",
    "calendario": DATA / "calendario.csv",
    "imd_tramos": DATA / "imd_tramos.csv",
    "aforos_estacion_dia": DATA / "aforos_estacion_dia.csv",
    "aforos_exposicion_horaria": DATA / "aforos_exposicion_horaria.csv",
    "accidentes_estacion_100m": DATA / "accidentes_estacion_100m.csv",
    "tramos_zbe": DATA / "tramos_zbe.csv",
    "restricciones_zbe": DATA / "restricciones_zbe.csv",
    "accidente_tramo": DATA / "accidentes_tramos_osm.csv",
}

ROAD_GEOMETRY_PATH = ROOT / "reports" / "lesividad_horaria_mapa" / "tramos_osm_geometry.npz"
ROAD_META_PATH = DATA / "tramos_zbe.csv"

COLORS = {
    "ink": "#172033",
    "muted": "#64748b",
    "blue": "#2563eb",
    "cyan": "#06b6d4",
    "red": "#dc2626",
    "orange": "#f97316",
    "yellow": "#facc15",
    "paper": "#f3f6fa",
    "white": "#ffffff",
}

ASSISTANT_DEMO_QUESTIONS = (
    {
        "label": "¿Cuántos accidentes hubo por mes en 2025?",
        "question": (
            "¿Cuántos accidentes hubo en cada mes de 2025? "
            "Muestra los meses en orden cronológico."
        ),
    },
    {
        "label": "¿Qué vehículos y roles aparecen más en 2025?",
        "question": (
            "Entre los accidentes con fecha en 2025, agrupa las filas de personas por "
            "personas.tipo_vehiculo y personas.tipo_persona: ¿qué cinco combinaciones son más "
            "frecuentes? Cuenta filas, no accidentes."
        ),
    },
    {
        "label": "¿Cuál fue el promedio diario por tipo de día en 2025?",
        "question": (
            "Para cada tipo de día del calendario durante 2025, ¿cuál fue el promedio diario de "
            "accidentes, incluyendo las fechas sin accidentes?"
        ),
    },
    {
        "label": "¿Cuántos accidentes se asocian a vías ZBEDEP?",
        "question": (
            "Entre 2019 y 2025, une accidente_tramo con tramos_zbe por tramo_id y con accidentes "
            "por accidente_id para filtrar accidentes.fecha. En una sola fila, devuelve dos "
            "columnas: cuenta accidente_tramo.accidente_id distintos con tramos_zbe."
            "centro_vias_intersecta='True' y, separadamente, con "
            "tramos_zbe.eliptica_vias_intersecta='True'. Evalúa cada zona por separado, no "
            "exijas ambas banderas a la vez; son cruces geométricos, no reglas de acceso."
        ),
    },
    {
        "label": "¿Cuál es la distancia media dentro del umbral de 100 m?",
        "question": (
            "En accidentes_estacion_100m, entre 2019 y 2025, ¿cuántos accidente_id distintos "
            "aparecen asignados a una estación dentro del umbral de asociación de 100 m y cuál "
            "es la media de distancia_estacion_m convertida a número, en metros? Es una muestra "
            "local, no una tasa de riesgo."
        ),
    },
)
ASSISTANT_DEMO_QUESTION_BY_ID = {
    f"assistant-example-{index}": example["question"]
    for index, example in enumerate(ASSISTANT_DEMO_QUESTIONS, start=1)
}


def ensure_database() -> None:
    """Create/update a local DuckDB file when the prepared data has changed."""
    if not META_PATH.exists():
        raise FileNotFoundError(f"Falta {META_PATH}. Ejecuta primero src/preparar_datos_dashboard.py")
    rebuild = not DB_PATH.exists() or META_PATH.stat().st_mtime > DB_PATH.stat().st_mtime
    connection = duckdb.connect(str(DB_PATH))
    try:
        existing_tables = {row[0] for row in connection.execute("SHOW TABLES").fetchall()}
        rebuild = rebuild or not set(CSV_TABLES).issubset(existing_tables)
        if rebuild:
            for table, csv_path in CSV_TABLES.items():
                if not csv_path.exists():
                    raise FileNotFoundError(f"Falta la tabla preparada: {csv_path}")
                path_sql = csv_path.as_posix().replace("'", "''")
                connection.execute(
                    f"CREATE OR REPLACE TABLE {table} AS "
                    f"SELECT * FROM read_csv('{path_sql}', header = true, all_varchar = true)"
                )
    finally:
        connection.close()


def query_df(sql: str, params: list | None = None) -> pd.DataFrame:
    with duckdb.connect(str(DB_PATH), read_only=True) as connection:
        return connection.execute(sql, params or []).df()

def _cap_primera(valor):
    if isinstance(valor, str) and len(valor) > 0:
        return valor[0].upper() + valor[1:]
    return valor

def normalizar_capitalizacion_figura(fig):
    # 1. Títulos de los ejes X e Y (y colorbar si existe)
    if fig.layout.xaxis and fig.layout.xaxis.title and fig.layout.xaxis.title.text:
        fig.layout.xaxis.title.text = _cap_primera(fig.layout.xaxis.title.text.strip())
    if fig.layout.yaxis and fig.layout.yaxis.title and fig.layout.yaxis.title.text:
        fig.layout.yaxis.title.text = _cap_primera(fig.layout.yaxis.title.text.strip())
    if (
        fig.layout.coloraxis
        and fig.layout.coloraxis.colorbar
        and fig.layout.coloraxis.colorbar.title
        and fig.layout.coloraxis.colorbar.title.text
    ):
        fig.layout.coloraxis.colorbar.title.text = _cap_primera(
            fig.layout.coloraxis.colorbar.title.text.strip()
        )

    # 2. Categoryarray de ejes (usado por px.bar horizontal/vertical)
    for axis in (fig.layout.xaxis, fig.layout.yaxis):
        if axis and axis.categoryarray:
            axis.categoryarray = [
                _cap_primera(v.strip()) if isinstance(v, str) else v
                for v in axis.categoryarray
            ]

    # 3. Etiquetas categóricas de datos en ejes X e Y
    for trace in fig.data:
        if hasattr(trace, "x") and trace.x is not None:
            if any(isinstance(v, str) for v in trace.x):
                trace.x = [_cap_primera(v.strip()) if isinstance(v, str) else v for v in trace.x]
        if hasattr(trace, "y") and trace.y is not None:
            if any(isinstance(v, str) for v in trace.y):
                trace.y = [_cap_primera(v.strip()) if isinstance(v, str) else v for v in trace.y]

    return fig

def options_for(column: str, table: str = "accidentes") -> list[dict]:
    if table == "accidentes":
        source = "accidentes"
        temporal = " AND EXTRACT(YEAR FROM TRY_CAST(fecha AS DATE)) BETWEEN 2019 AND 2026"
    elif table == "personas":
        source = "personas p"
        temporal = " AND EXISTS (SELECT 1 FROM accidentes a WHERE a.accidente_id=p.accidente_id AND EXTRACT(YEAR FROM TRY_CAST(a.fecha AS DATE)) BETWEEN 2019 AND 2026)"
    else:
        source, temporal = table, ""
    result = query_df(
        f"SELECT DISTINCT {column} AS value FROM {source} "
        f"WHERE {column} IS NOT NULL AND CAST({column} AS VARCHAR) <> ''{temporal} ORDER BY value"
    )
    return [{"label": _cap_primera(str(value)), "value": str(value)} for value in result["value"].tolist()]


def make_filter(years, districts, accident_types, vehicles, day_types, weather) -> tuple[str, list]:
    start, end = (years or [2019, 2026])
    clauses = ["EXTRACT(YEAR FROM TRY_CAST(a.fecha AS DATE)) BETWEEN ? AND ?"]
    params: list = [int(start), int(end)]

    def add_in(column_sql: str, values: list | None) -> None:
        nonlocal clauses, params
        if values:
            clauses.append(f"{column_sql} IN ({', '.join(['?'] * len(values))})")
            params.extend(values)

    add_in("a.distrito", districts)
    add_in("a.tipo_accidente", accident_types)
    add_in("a.tipo_dia_calendario", day_types)
    add_in("a.estado_meteorologico", weather)
    if vehicles:
        placeholders = ", ".join("?" for _ in vehicles)
        clauses.append(
            "a.accidente_id IN (SELECT DISTINCT p.accidente_id FROM personas p "
            f"WHERE p.tipo_vehiculo IN ({placeholders}))"
        )
        params.extend(vehicles)
    return " AND ".join(clauses), params


def utm30_to_lonlat(easting: np.ndarray, northing: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Conversión UTM30N/WGS84 usada y contrastada en la exploración espacial."""
    a, ecc_sq, k0 = 6378137.0, 0.00669438, 0.9996
    ecc_prime_sq = ecc_sq / (1 - ecc_sq)
    x = np.asarray(easting, dtype=float) - 500000.0
    mu = np.asarray(northing, dtype=float) / (k0 * a * (1 - ecc_sq / 4 - 3 * ecc_sq**2 / 64 - 5 * ecc_sq**3 / 256))
    e1 = (1 - math.sqrt(1 - ecc_sq)) / (1 + math.sqrt(1 - ecc_sq))
    j1 = 3 * e1 / 2 - 27 * e1**3 / 32
    j2 = 21 * e1**2 / 16 - 55 * e1**4 / 32
    j3 = 151 * e1**3 / 96
    j4 = 1097 * e1**4 / 512
    fp = mu + j1 * np.sin(2 * mu) + j2 * np.sin(4 * mu) + j3 * np.sin(6 * mu) + j4 * np.sin(8 * mu)
    sin_fp, cos_fp = np.sin(fp), np.cos(fp)
    c1 = ecc_prime_sq * cos_fp**2
    t1 = np.tan(fp)**2
    n1 = a / np.sqrt(1 - ecc_sq * sin_fp**2)
    r1 = a * (1 - ecc_sq) / (1 - ecc_sq * sin_fp**2) ** 1.5
    d = x / (n1 * k0)
    lat = fp - (n1 * np.tan(fp) / r1) * (
        d**2 / 2
        - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * ecc_prime_sq) * d**4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * ecc_prime_sq - 3 * c1**2) * d**6 / 720
    )
    lon = math.radians(-3.0) + (
        d - (1 + 2 * t1 + c1) * d**3 / 6
        + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * ecc_prime_sq + 24 * t1**2) * d**5 / 120
    ) / cos_fp
    return np.degrees(lon), np.degrees(lat)

@lru_cache(maxsize=1)
def load_road_geometry():
    geometry = np.load(ROAD_GEOMETRY_PATH)
    roads = pd.read_csv(ROAD_META_PATH, usecols=["tramo_id", "nombre_via"])
    if len(roads) != len(geometry["offsets"]) - 1:
        raise RuntimeError("La caché de geometrías viales y los metadatos no coinciden.")
    return geometry["coords"], geometry["offsets"], roads["tramo_id"].astype(str).to_numpy(), roads["nombre_via"].fillna("Nombre no disponible").astype(str).to_numpy()


def _cluster_partitions(values, max_k: int):
    raw = np.asarray(values, dtype=np.int64)
    raw = raw[raw > 0]
    if not raw.size:
        return {}, np.array([], dtype=int), np.array([], dtype=int)
    unique, weights = np.unique(raw, return_counts=True)
    n_groups = min(max_k, len(unique))
    prefix_w = np.concatenate(([0.0], np.cumsum(weights, dtype=float)))
    prefix_x = np.concatenate(([0.0], np.cumsum(unique * weights, dtype=float)))
    prefix_x2 = np.concatenate(([0.0], np.cumsum(unique.astype(float) ** 2 * weights, dtype=float)))

    def sse(left: int, right: int) -> float:
        w = prefix_w[right + 1] - prefix_w[left]
        x = prefix_x[right + 1] - prefix_x[left]
        x2 = prefix_x2[right + 1] - prefix_x2[left]
        return max(0.0, x2 - x * x / w)

    dp = np.full((n_groups + 1, len(unique) + 1), np.inf)
    parent = np.full((n_groups + 1, len(unique) + 1), -1, dtype=int)
    dp[0, 0] = 0.0
    for groups in range(1, n_groups + 1):
        for stop in range(groups, len(unique) + 1):
            for cut in range(groups - 1, stop):
                candidate = dp[groups - 1, cut] + sse(cut, stop - 1)
                if candidate < dp[groups, stop]:
                    dp[groups, stop] = candidate
                    parent[groups, stop] = cut
    partitions = {}
    for k in range(1, n_groups + 1):
        ranges = []
        stop = len(unique)
        for groups in range(k, 0, -1):
            cut = int(parent[groups, stop])
            ranges.append((int(unique[cut]), int(unique[stop - 1])))
            stop = cut
        partitions[k] = list(reversed(ranges))
    return partitions, unique, weights


def cluster_count_ranges(values, k: int = 5) -> list[tuple[int, int]]:
    """Particiona los recuentos positivos en k grupos óptimos de k-means 1D ponderado."""
    partitions, _, _ = _cluster_partitions(values, k)
    return partitions[max(partitions)] if partitions else []


def optimal_cluster_count(values, max_k: int = 8) -> int:
    """Elige K maximizando silhouette ponderado sobre log1p(recuento), en particiones 1D contiguas."""
    partitions, unique, weights = _cluster_partitions(values, max_k)
    if len(unique) == 0:
        return 0
    if len(unique) < 3:
        return len(unique)
    transformed = np.log1p(unique.astype(float))
    best_k, best_score = 1, -1.0
    best_ranges = partitions.get(1, [])
    for k, ranges in partitions.items():
        if k == 1:
            continue
        labels = np.zeros(len(unique), dtype=int)
        for label, (low, high) in enumerate(ranges):
            labels[(unique >= low) & (unique <= high)] = label
        score_sum = 0.0
        weight_sum = 0.0
        for i, value in enumerate(transformed):
            own = labels[i]
            own_mask = labels == own
            own_weight = int(weights[own_mask].sum())
            if own_weight <= 1:
                within = 0.0
            else:
                within = float(np.sum(weights[own_mask] * np.abs(transformed[own_mask] - value)) / (own_weight - 1))
            between = min(
                float(np.sum(weights[labels == other] * np.abs(transformed[labels == other] - value)) / weights[labels == other].sum())
                for other in range(k) if other != own
            )
            silhouette = (between - within) / max(within, between) if max(within, between) > 0 else 0.0
            score_sum += silhouette * int(weights[i])
            weight_sum += int(weights[i])
        score = score_sum / weight_sum if weight_sum else -1.0
        if score > best_score:
            best_k, best_score, best_ranges = k, score, ranges
    return best_k if best_score > 0 else 1


def figure_road_heatmap(counts: pd.DataFrame, show_station_zones: bool = False) -> go.Figure:
    """Dibuja tramos OSM con K-means 1D y K elegido por silhouette ponderado."""
    coords, offsets, tramo_ids, street_names = load_road_geometry()
    lookup = dict(zip(counts["tramo_id"].astype(str), counts["accidentes"].astype(int)))
    values = np.fromiter((lookup.get(value, 0) for value in tramo_ids), dtype=np.int32, count=len(tramo_ids))
    fig = go.Figure()
    optimal_k = optimal_cluster_count(values)
    ranges = cluster_count_ranges(values, optimal_k)
    palette = ["#dbeafe", "#bfdbfe", "#93c5fd", "#60a5fa", "#3b82f6", "#2563eb", "#1d4ed8", "#172554"]
    widths = np.linspace(2.2, 4.2, len(ranges)).tolist()
    for index, (low, high) in enumerate(ranges):
        is_last = (index == len(ranges) - 1) and (len(ranges) > 1)
        color = "#000000" if is_last else palette[index]
        indices = np.flatnonzero((values >= low) & (values <= high))
        pieces, hover = [], []
        for idx in indices:
            line = coords[offsets[idx]:offsets[idx + 1]]
            pieces.append(np.vstack([line, [[np.nan, np.nan]]]))
            street = street_names[idx].strip() or "Nombre no disponible"
            hover.extend([[street, int(values[idx])] for _ in range(len(line) + 1)])
        if pieces:
            xy = np.concatenate(pieces)
            lon, lat = utm30_to_lonlat(xy[:, 0], xy[:, 1])
        else:
            lon, lat, hover = [], [], []
        unit = "accidente" if high == 1 else "accidentes"
        label = f"{low} {unit}" if low == high else f"{low}–{high} accidentes"
        fig.add_trace(go.Scattermap(
            lon=lon, lat=lat, mode="lines", name=label, showlegend=True,
            line={"color": color, "width": widths[index]}, customdata=hover,
            hovertemplate="Calle: %{customdata[0]}<br>%{customdata[1]} accidentes registrados<extra></extra>",
        ))
    if show_station_zones:
        stations = query_df(
            "SELECT estacion_id, AVG(TRY_CAST(latitud AS DOUBLE)) AS latitud, "
            "AVG(TRY_CAST(longitud AS DOUBLE)) AS longitud "
            "FROM aforos_estacion_dia "
            "WHERE TRY_CAST(completo_12h_por_sentido AS BOOLEAN) IS TRUE "
            "AND EXTRACT(YEAR FROM TRY_CAST(fecha AS DATE)) BETWEEN 2019 AND 2025 "
            "AND TRY_CAST(latitud AS DOUBLE) IS NOT NULL AND TRY_CAST(longitud AS DOUBLE) IS NOT NULL "
            "GROUP BY estacion_id ORDER BY estacion_id"
        )
        if not stations.empty:
            ring_lat, ring_lon = [], []
            bearings = np.linspace(0, 2 * np.pi, 49)
            for station in stations.itertuples(index=False):
                lat0, lon0 = float(station.latitud), float(station.longitud)
                latitudes = lat0 + (100.0 / 111_320.0) * np.cos(bearings)
                longitudes = lon0 + (100.0 / (111_320.0 * np.cos(np.radians(lat0)))) * np.sin(bearings)
                ring_lat.extend(latitudes.tolist() + [None])
                ring_lon.extend(longitudes.tolist() + [None])
            fig.add_trace(go.Scattermap(
                lon=ring_lon, lat=ring_lat, mode="lines", fill="toself",
                fillcolor="rgba(220, 38, 38, 0.10)",
                line={"color": "rgba(220, 38, 38, 0.65)", "width": 1.4},
                name="Radio analítico de 100 m", showlegend=False, hoverinfo="skip",
            ))
            fig.add_trace(go.Scattermap(
                lon=stations["longitud"], lat=stations["latitud"], mode="markers",
                name="Estaciones de aforo", showlegend=False,
                marker={"size": 9, "color": "#dc2626", "opacity": 0.98},
                customdata=stations["estacion_id"],
                hovertemplate="Estación de aforo %{customdata}<br>Área de análisis: radio 100 m<extra></extra>",
            ))
    if not np.any(values > 0):
        fig.add_annotation(text="No hay tramos con accidentes en los filtros elegidos.", showarrow=False)
    fig.update_layout(
        map={"style": "open-street-map", "center": {"lat": 40.4168, "lon": -3.7038}, "zoom": 10},
        height=590, margin={"l": 0, "r": 0, "t": 5, "b": 0},
        legend={"orientation": "h", "y": 1.02, "itemclick": "toggleothers", "itemdoubleclick": "toggle"},
        uirevision="madrid-road-heat",
    )
    return fig


def highlight_max_bar(fig: go.Figure, values, base_color: str, hovertemplate: str) -> go.Figure:
    vals = [float(v) for v in values]
    maximum = max(vals, default=0)
    labels = [f"{int(value):,}" if value.is_integer() else f"{value:,.2f}" for value in vals]
    fig.update_traces(
        marker_color=["#0f766e" if value == maximum and maximum > 0 else base_color for value in vals],
        text=labels,
        textposition="outside", cliponaxis=False, hovertemplate=hovertemplate,
        textfont={"size": 9},
    )
    fig.update_layout(uniformtext={"minsize": 8, "mode": "hide"})
    if fig.data and getattr(fig.data[0], "orientation", "v") == "h":
        fig.update_xaxes(range=[0, maximum * 1.14 if maximum > 0 else 1])
    else:
        fig.update_yaxes(range=[0, maximum * 1.14 if maximum > 0 else 1])
    return fig

ensure_database()

# This dashboard intentionally focuses on years with coordinate and traffic coverage.
YEAR_MIN, YEAR_MAX = 2019, 2026
ANNUAL_MIN, ANNUAL_MAX = 2010, 2025
ACCIDENT_COORD_EXTENT = query_df(
    "SELECT MIN(TRY_CAST(a.coordenada_x_utm AS DOUBLE)) min_x, MAX(TRY_CAST(a.coordenada_x_utm AS DOUBLE)) max_x, "
    "MIN(TRY_CAST(a.coordenada_y_utm AS DOUBLE)) min_y, MAX(TRY_CAST(a.coordenada_y_utm AS DOUBLE)) max_y "
    "FROM accidentes a JOIN accidente_tramo m USING (accidente_id) "
    "WHERE a.esquema = 'desde_2019' "
    "AND EXTRACT(YEAR FROM TRY_CAST(a.fecha AS DATE)) BETWEEN 2019 AND 2026 "
    "AND TRY_CAST(a.coordenada_x_utm AS DOUBLE) BETWEEN 350000 AND 550000 "
    "AND TRY_CAST(a.coordenada_y_utm AS DOUBLE) BETWEEN 4400000 AND 4550000"
).iloc[0]
extent_side = max(ACCIDENT_COORD_EXTENT.max_x - ACCIDENT_COORD_EXTENT.min_x,
                  ACCIDENT_COORD_EXTENT.max_y - ACCIDENT_COORD_EXTENT.min_y) * 1.06
extent_cx = (ACCIDENT_COORD_EXTENT.min_x + ACCIDENT_COORD_EXTENT.max_x) / 2
extent_cy = (ACCIDENT_COORD_EXTENT.min_y + ACCIDENT_COORD_EXTENT.max_y) / 2
extent_half = extent_side / 2
extent_lons, extent_lats = utm30_to_lonlat(
    np.array([extent_cx - extent_half, extent_cx + extent_half]),
    np.array([extent_cy - extent_half, extent_cy + extent_half]),
)
ROUTE_MAP_BOUNDS = [[float(extent_lats[0]), float(extent_lons[0])],
                    [float(extent_lats[1]), float(extent_lons[1])]]
DISTRICT_OPTIONS = options_for("distrito")
ACCIDENT_TYPE_OPTIONS = options_for("tipo_accidente")
VEHICLE_OPTIONS = options_for("tipo_vehiculo", "personas")
DAY_TYPE_OPTIONS = options_for("tipo_dia_calendario")
WEATHER_OPTIONS = options_for("estado_meteorologico")

app = Dash(
    __name__,
    title="Accidentes registrados en Madrid",
    assets_folder=str(ROOT / "assets" / "dashboard"),
)
server = app.server


def filter_control(label: str, component):
    return html.Div([html.Label(label, className="filter-label"), component], className="filter-control")


def methodology_disclosure():
    return html.Details([
        html.Summary("Metodología y alcance"),
        html.Div([
            html.P(
                "La evolución anual (2010–2025) es fija y cuenta accidentes agrupados por expediente. "
                "El esquema de registro cambia en 2019, por lo que la comparación entre periodos requiere cautela. "
                "El descenso coincide con el contexto de restricciones por COVID-19, pero el dataset no incluye series de tráfico de 2020 "
                "para cuantificar el peso exacto de cada factor.",
            ),
            html.P(
                "El mapa muestra recuentos de accidentes asociados por proximidad a tramos viales OSM; "
                "el nombre de calle procede del tramo más cercano y las clases de la leyenda se recalculan con los filtros. "
                "Los círculos de 100 m visualizan un umbral analítico de asociación a estaciones, no el alcance del sensor.",
            ),
            html.P(
                "La matriz horaria compara accidentes registrados a ≤100 m de estaciones con pasos detectados agregados "
                "por día y hora (cobertura 2019–2025); sigue el rango de años elegido, pero no los demás filtros categóricos. "
                "No identifica qué vehículos sufrieron accidentes ni estima riesgo individual; solo cubre el entorno de las estaciones disponibles.",
            ),
            html.P(
                "Las rutas usan condiciones históricas y el valor maxspeed de OSM cuando existe, con una velocidad de referencia por clase vial en otro caso; "
                "la red local puede ajustar hasta 300 m. No incorporan tráfico actual, cierres ni todas las restricciones de giro: "
                "son exploratorias, no navegación ni una medida de seguridad. "
                "Fuentes: archivos del proyecto, calendario integrado, aforos municipales y red vial OSM.",
            ),
        ], className="methodology-content"),
    ], className="methodology-details")


municipal_layout = html.Div([
    html.Header([
        html.Div([
            html.Div("OBSERVATORIO DE MOVILIDAD · MADRID", className="eyebrow"),
            html.H1("Accidentes de tráfico registrados"),
            html.P("Explora dónde y cuándo se registran accidentes y qué perfiles aparecen en los datos.", className="subtitle"),
        ]),
        html.Div("VISTA MUNICIPAL · EXPLORATORIA", className="header-tag"),
    ], className="hero"),
    html.Section([
        filter_control("Años", dcc.RangeSlider(
            id="years", min=YEAR_MIN, max=YEAR_MAX, step=1, value=[YEAR_MIN, YEAR_MAX],
            marks={y: {"label": str(y), "style": {"fontSize": "9px", "whiteSpace": "nowrap"}} for y in range(YEAR_MIN, YEAR_MAX + 1)}, allowCross=False,
            tooltip={"placement": "bottom", "always_visible": False}, className="year-slider",
        )),
        filter_control("Distrito", dcc.Dropdown(id="districts", options=DISTRICT_OPTIONS, multi=True, placeholder="Todos los distritos")),
        filter_control("Tipo de accidente", dcc.Dropdown(id="accident-types", options=ACCIDENT_TYPE_OPTIONS, multi=True, placeholder="Todos los tipos")),
        filter_control("Tipo de vehículo implicado", dcc.Dropdown(id="vehicles", options=VEHICLE_OPTIONS, multi=True, placeholder="Todos los vehículos")),
        filter_control("Tipo de día", dcc.Dropdown(id="day-types", options=DAY_TYPE_OPTIONS, multi=True, placeholder="Todos los días clasificados")),
        filter_control("Estado meteorológico · desde 2019", dcc.Dropdown(id="weather", options=WEATHER_OPTIONS, multi=True, placeholder="Todos los estados disponibles")),
        html.Div([
            html.Div([html.Span("Accidentes registrados en la selección"), html.Strong(id="filtered-accident-count", children="—")], className="filter-metric"),
            html.Div([html.Span("Tipo de accidente más frecuente"), html.Strong(id="filtered-top-type", children="—")], className="filter-metric"),
            html.Div([html.Span("Vehículo más implicado"), html.Strong(id="filtered-top-vehicle", children="—")], className="filter-metric"),
        ], className="filter-metrics"),
    ], className="filters card"),
    html.Section([
        html.Div([
            html.H2("Evolución anual"),
            html.P("¿Cómo cambia el volumen de accidentes registrados entre 2010 y 2025?", className="chart-subtitle"),
            dcc.Graph(id="annual", style={"height": "270px"}),
        ], className="card chart-card annual-card"),
    ], className="single-column annual-section"),
    html.Section([
        html.Div([
            html.Div([
                html.H2("¿Dónde se concentran los registros?"),
                dcc.Checklist(
                    id="show-station-zones",
                    options=[{"label": "Ver estaciones y radios de análisis (100 m)", "value": "visible"}],
                    value=[], className="map-layer-toggle",
                ),
            ], className="map-card-header"),
            html.P("El color agrupa los recuentos por tramo; activa la capa opcional para situar las estaciones.", className="chart-subtitle"),
            dcc.Graph(id="map", config={"displaylogo": False, "scrollZoom": True}),
        ], className="card chart-card map-card"),
    ], className="main-grid"),
    html.Section([
        html.Div([
            html.H2("¿En qué día y hora es mayor la relación accidentes/pasos?"),
            html.P(id="hourly-summary", className="chart-subtitle"),
            dcc.Graph(id="hourly-chart", style={"height": "560px"}),
        ], className="card chart-card"),
    ], className="single-column"),
    html.Section([
        html.Div([
            html.H2("Pregunta al dashboard"),
            html.P(
                "Consulta los datos en lenguaje natural o elige una pregunta de ejemplo (consulta toda la base sin filtros).",
                className="chart-subtitle",
            ),
            html.Div([
                html.Button(
                    q,
                    id=f"demo-q-{idx}",
                    n_clicks=0,
                    className="assistant-chip",
                    style={
                        "border": "1px solid #cbd5e1",
                        "backgroundColor": "#f8fafc",
                        "color": "#1e293b",
                        "borderRadius": "999px",
                        "padding": "6px 14px",
                        "fontSize": "12.5px",
                        "cursor": "pointer",
                        "textAlign": "left",
                        "lineHeight": "1.35",
                    },
                )
                for idx, q in enumerate([
                    "¿Cuántos accidentes registrados hubo por año desde 2019?",
                    "¿Cuál es el reparto de personas implicadas por tipo de vehículo y lesividad desde 2019?",
                    "¿Cuáles son los 10 distritos con más accidentes registrados desde 2019?",
                    "¿Cómo se reparten los accidentes según el estado meteorológico y si el día es laborable o festivo?",
                    "¿Cuáles son los tipos de accidente más frecuentes desde 2019?",
                ], 1)
            ], className="assistant-chips", style={"display": "flex", "flexWrap": "wrap", "gap": "8px", "margin": "10px 0 14px 0"}),
            html.Div([
                dcc.Textarea(
                    id="assistant-question",
                    placeholder="Escribe una pregunta sobre accidentes, vehículos, distritos, clima o estaciones...",
                    maxLength=1200,
                    rows=2,
                    className="assistant-question",
                    style={
                        "flex": "1 1 420px",
                        "minHeight": "54px",
                        "height": "54px",
                        "resize": "vertical",
                        "borderRadius": "10px",
                        "border": "1px solid #cbd5e1",
                        "padding": "10px 12px",
                        "fontSize": "14px",
                    },
                ),
                html.Button(
                    "Consultar",
                    id="assistant-submit",
                    n_clicks=0,
                    className="assistant-submit",
                    style={"height": "54px", "padding": "0 22px", "borderRadius": "10px", "flex": "0 0 auto"},
                ),
            ], className="assistant-search-bar", style={"display": "flex", "gap": "10px", "alignItems": "stretch", "flexWrap": "wrap"}),
            dcc.Loading(
                html.Div([
                    html.Div(
                        "",
                        id="assistant-status",
                        className="assistant-status",
                        role="status",
                        style={"marginTop": "10px", "fontSize": "13px", "color": "#475569"},
                    ),
                    dash_table.DataTable(
                        id="assistant-results",
                        columns=[],
                        data=[],
                        page_action="native",
                        page_size=15,
                        sort_action="native",
                        style_table={"overflowX": "auto", "marginTop": "12px", "borderRadius": "8px", "border": "1px solid #e2e8f0"},
                        style_cell={"padding": "9px 12px", "textAlign": "left", "maxWidth": "360px", "whiteSpace": "normal", "fontSize": "13px"},
                        style_header={"fontWeight": "700", "backgroundColor": "#f8fafc", "borderBottom": "1px solid #cbd5e1"},
                    ),
                ]),
                type="circle",
            ),
            html.Div([
                html.Details([
                    html.Summary("¿Qué tablas y datos puedes consultar?"),
                    html.Ul([
                        html.Li([html.Strong("accidentes: "), "fecha, hora, distrito, calle, tipo de accidente, clima y coordenadas."]),
                        html.Li([html.Strong("personas: "), "tipo de vehículo implicado, rol (conductor, pasajero, peatón), sexo, edad y lesividad."]),
                        html.Li([html.Strong("calendario: "), "clasificación de cada fecha en laborable, festivo o víspera y día de la semana."]),
                        html.Li([html.Strong("accidente_tramo y tramos_zbe: "), "tramos viales OSM, nombre de vía y relación con zonas ZBE."]),
                        html.Li([html.Strong("aforos_estacion_dia y accidentes_estacion_100m: "), "intensidad de tráfico en 59 estaciones y accidentes a ≤100 m."]),
                        html.Li([html.Strong("paneles y fases_paneles: "), "paneles informativos municipales y sus periodos de actividad."]),
                    ], style={"margin": "8px 0 4px 18px", "lineHeight": "1.55"}),
                ], className="assistant-details", style={"marginTop": "14px", "color": "#64748b", "fontSize": "13px"}),
                html.Details([
                    html.Summary("Detalles técnicos (SQL, contexto y validación)"),
                    html.Div([
                        html.Div([
                            html.Label("Documentos de contexto RAG", className="filter-label"),
                            dcc.Dropdown(
                                id="assistant-top-k",
                                options=[{"label": str(k), "value": k} for k in (3, 5, 8)],
                                value=5,
                                clearable=False,
                            ),
                        ], style={"maxWidth": "220px", "margin": "8px 0"}),
                        html.P(
                            "Solo se ejecutan consultas SELECT agregadas sobre DuckDB en modo lectura; los resultados son descriptivos.",
                            style={"margin": "6px 0", "fontSize": "12.5px"},
                        ),
                        html.Div("Consulta SQL generada:", style={"fontWeight": "600", "marginTop": "8px"}),
                        html.Pre(id="assistant-sql", className="assistant-sql"),
                        html.Div("Documentación recuperada:", style={"fontWeight": "600", "marginTop": "8px"}),
                        html.Div(id="assistant-sources"),
                    ], style={"paddingTop": "6px"}),
                ], className="assistant-details", style={"marginTop": "8px", "color": "#64748b", "fontSize": "13px"}),
            ]),
        ], className="card assistant-card")
    ], className="assistant-section"),
    methodology_disclosure(),
], className="page")

route_weather_options = [{"label": "Cualquier estado meteorológico", "value": ""}] + WEATHER_OPTIONS
route_day_options = [
    {"label": f"{hour:02d}:00-{hour:02d}:59", "value": hour}
    for hour in range(24)
]
route_layout = html.Div([
    html.Header([
        html.Div([
            html.Div("VISTA CIUDADANA · EXPLORACIÓN HISTÓRICA", className="eyebrow"),
            html.H1("Explora una ruta"),
            html.P("Compara los registros de accidentes asociados a los tramos de una ruta con observaciones históricas de condiciones parecidas.", className="subtitle"),
        ]),
    ], className="hero"),
    html.Div([
        html.Strong("Comparación histórica exploratoria: "),
        "no mide riesgo individual ni sustituye un navegador.",
    ], className="notice"),
    html.Div([
        html.H2("Selecciona los puntos en el mapa"),
        html.P("Haz clic una vez para el origen y otra para el destino; un tercer clic inicia una nueva selección.", className="chart-subtitle"),
        dcc.Store(id="route-point-count", data=0),
        dcc.Store(id="route-coordinates", data={"origin": None, "destination": None}),
        dl.Map(
            id="route-map",
            bounds=ROUTE_MAP_BOUNDS,
            children=[
                dl.TileLayer(
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
                    attribution="© OpenStreetMap contributors",
                ),
                dl.LayerGroup(id="route-selection-markers"),
                dl.LayerGroup(id="route-route-layer"),
            ],
            style={"height": "580px", "width": "100%"},
            scrollWheelZoom=True,
        ),
        html.Div(id="route-selection-status", className="route-selection-status", role="status"),
    ], className="card route-map-card"),
    html.Section([
        html.Div([
            html.H2("Condiciones históricas"),
            html.Div([
                filter_control("Origen · longitud", dcc.Input(id="route-origin-lon", type="text", value="", readOnly=True)),
                filter_control("Origen · latitud", dcc.Input(id="route-origin-lat", type="text", value="", readOnly=True)),
                filter_control("Destino · longitud", dcc.Input(id="route-destination-lon", type="text", value="", readOnly=True)),
                filter_control("Destino · latitud", dcc.Input(id="route-destination-lat", type="text", value="", readOnly=True)),
                filter_control("Fecha", dcc.DatePickerSingle(id="route-date", date="2025-12-31", min_date_allowed="2019-01-01", max_date_allowed="2025-12-31", display_format="DD/MM/YYYY")),
                filter_control("Hora", dcc.Dropdown(id="route-hour", options=route_day_options, value=8, clearable=False)),
                filter_control("Clima observado", dcc.Dropdown(id="route-weather", options=route_weather_options, value="", clearable=False)),
            ], className="route-controls"),
            html.Div([
                html.Button("Calcular rutas históricas", id="route-submit", n_clicks=0, className="assistant-submit"),
                html.Button("Borrar puntos", id="route-clear", n_clicks=0, className="route-clear"),
            ], className="route-actions"),
        ], className="card route-form"),
    ]),
    html.Div(id="route-status", className="route-status", role="status"),
    dash_table.DataTable(
        id="route-results", columns=[], data=[], page_action="none",
        style_table={"overflowX": "auto", "marginTop": "14px"},
        style_cell={"padding": "9px", "textAlign": "left", "whiteSpace": "normal"},
        style_header={"fontWeight": "700", "backgroundColor": "#f3f6fa"},
    ),
    methodology_disclosure(),
], className="page route-page")

app.layout = dcc.Tabs(
    id="dashboard-views",
    className="dashboard-tabs",
    children=[
        dcc.Tab(label="Ayuntamiento", children=municipal_layout),
        dcc.Tab(label="Ciudadanía · rutas", children=route_layout),
    ],
)


@app.callback(
    Output("filtered-accident-count", "children"),
    Output("filtered-top-type", "children"),
    Output("filtered-top-vehicle", "children"),
    Output("map", "figure"),
    Output("annual", "figure"),
    Output("hourly-summary", "children"),
    Output("hourly-chart", "figure"),
    Input("years", "value"),
    Input("districts", "value"),
    Input("accident-types", "value"),
    Input("vehicles", "value"),
    Input("day-types", "value"),
    Input("weather", "value"),
    Input("show-station-zones", "value"),
)
def update_dashboard(years, districts, accident_types, vehicles, day_types, weather, show_station_zones=None):
    years = years or [YEAR_MIN, YEAR_MAX]
    where, params = make_filter(years, districts, accident_types, vehicles, day_types, weather)
    base = f"FROM accidentes a WHERE {where}"
    summary = query_df(
        "SELECT COUNT(DISTINCT a.accidente_id) AS total " + base,
        params,
    ).iloc[0]
    filtered_accident_count = f"{int(summary.total):,}"

    filtered_type = query_df(
        "SELECT COALESCE(NULLIF(TRIM(a.tipo_accidente),''),'Sin dato') AS categoria, "
        "COUNT(DISTINCT a.accidente_id) AS n " + base +
        " GROUP BY categoria ORDER BY n DESC, categoria LIMIT 1",
        params,
    )
    filtered_vehicle = query_df(
        "SELECT COALESCE(NULLIF(TRIM(p.tipo_vehiculo),''),'Sin dato') AS categoria, "
        "COUNT(DISTINCT a.accidente_id) AS n FROM accidentes a JOIN personas p USING(accidente_id) "
        "WHERE " + where + " GROUP BY categoria ORDER BY n DESC, categoria LIMIT 1",
        params,
    )

    def format_top(data: pd.DataFrame):
        if data.empty:
            return "Sin resultados"
        row = data.iloc[0]
        return [
            f"{_cap_primera(str(row.categoria))} · ",
            html.Span(f"{int(row.n):,}", className="kpi-number"),
            " accidentes",
        ]

    filtered_top_type = format_top(filtered_type)
    filtered_top_vehicle = format_top(filtered_vehicle)

    road_counts = query_df(
        "SELECT m.tramo_id, COUNT(DISTINCT a.accidente_id) AS accidentes "
        "FROM accidentes a JOIN accidente_tramo m USING (accidente_id) WHERE " + where + " GROUP BY m.tramo_id",
        params,
    )
    map_figure = figure_road_heatmap(road_counts, show_station_zones="visible" in (show_station_zones or []))

    # La serie anual es el contexto fijo completo y no se altera con los filtros.
    annual_observed = query_df(
        "SELECT EXTRACT(YEAR FROM TRY_CAST(a.fecha AS DATE))::INT AS anio, COUNT(DISTINCT a.accidente_id) AS accidentes "
        "FROM accidentes a WHERE EXTRACT(YEAR FROM TRY_CAST(a.fecha AS DATE)) BETWEEN ? AND ? "
        "GROUP BY anio ORDER BY anio", [ANNUAL_MIN, ANNUAL_MAX],
    )
    annual = pd.DataFrame({"anio": list(range(ANNUAL_MIN, ANNUAL_MAX + 1))}).merge(annual_observed, on="anio", how="left").fillna({"accidentes": 0})
    annual["accidentes"] = annual["accidentes"].astype(int)
    annual_fig = go.Figure(go.Scatter(
        x=annual.anio, y=annual.accidentes, mode="lines+markers",
        line={"color": COLORS["blue"], "width": 3}, marker={"size": 8},
        hovertemplate="Año %{x}<br>Accidentes: %{y:,}<extra></extra>",
    ))
    annual_fig.update_layout(
        xaxis={"title": "Año", "tickmode": "array", "tickvals": list(range(ANNUAL_MIN, ANNUAL_MAX + 1, 2)) + [ANNUAL_MAX], "range": [ANNUAL_MIN - .2, ANNUAL_MAX + .2], "automargin": True},
        yaxis={"title": "Accidentes agrupados", "range": [0, max(annual.accidentes.max() * 1.16, 1)]},
        height=270,
        margin={"l": 56, "r": 12, "t": 46, "b": 38},
    )
    annual_fig.add_shape(
        type="line", x0=2019, x1=2019, y0=0, y1=1,
        xref="x", yref="paper", line={"color": "#64748b", "width": 1.5, "dash": "dash"},
    )
    annual_fig.add_annotation(
        x=2019, y=1.08, xref="x", yref="paper",
        text="2019 · cambio de esquema", showarrow=False,
        xanchor="left", yanchor="bottom",
        font={"size": 10, "color": "#475569"},
        bgcolor="rgba(255,255,255,0.9)",
    )
    count_2020 = int(annual.loc[annual.anio.eq(2020), "accidentes"].iloc[0])
    annual_fig.add_annotation(
        x=2020, y=count_2020, xref="x", yref="y",
        text="Descenso en 2020 (COVID-19)",
        showarrow=True, arrowhead=2, ax=0, ay=36,
        xanchor="center", align="center",
        font={"size": 10, "color": "#475569"},
        bgcolor="rgba(255,255,255,0.9)",
        bordercolor="#cbd5e1", borderwidth=1,
    )

    traffic_years = [max(2019, int(years[0])), min(2025, int(years[1]))]
    weekday_order = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    hours = list(range(24))

    if traffic_years[0] > traffic_years[1]:
        hourly_fig = go.Figure()
        empty_note = "No hay años comunes entre la selección y la cobertura de aforos (2019–2025)."
        hourly_fig.add_annotation(text=empty_note, showarrow=False)
        hourly_fig.update_layout(template="plotly_white", xaxis={"visible": False}, yaxis={"visible": False})
        hourly_summary = empty_note
    else:
        start_hourly, end_hourly = traffic_years
        traffic_cells = query_df(
            "SELECT TRY_CAST(dia_semana_iso AS INTEGER) AS dia_semana_iso, LOWER(tipo_dia) AS tipo_dia, "
            "TRY_CAST(hora_aforo AS INTEGER) AS hora_aforo, SUM(TRY_CAST(pasos_detectados AS DOUBLE)) AS pasos, "
            "SUM(TRY_CAST(estacion_horas_completas AS BIGINT)) AS estaciones_hora "
            "FROM aforos_exposicion_horaria WHERE TRY_CAST(anio AS INTEGER) BETWEEN ? AND ? "
            "GROUP BY 1, 2, 3",
            [start_hourly, end_hourly],
        )
        accident_cells = query_df(
            "WITH local AS ("
            " SELECT EXTRACT(YEAR FROM TRY_CAST(a.fecha AS DATE))::INT AS anio, "
            " CASE WHEN DAYOFWEEK(TRY_CAST(a.fecha AS DATE))=0 THEN 7 ELSE DAYOFWEEK(TRY_CAST(a.fecha AS DATE)) END AS dia_semana_iso, "
            " LOWER(TRIM(a.tipo_dia_calendario)) AS tipo_dia, "
            " TRY_CAST(REGEXP_EXTRACT(a.hora_o_franja, '([0-9]{1,2}):[0-9]{2}', 1) AS INTEGER) AS hora_accidente, "
            " a.accidente_id FROM accidentes a JOIN accidentes_estacion_100m m USING(accidente_id) "
            " WHERE EXTRACT(YEAR FROM TRY_CAST(a.fecha AS DATE)) BETWEEN ? AND ? "
            " AND COALESCE(TRIM(a.tipo_dia_calendario),'') <> '') "
            "SELECT anio, dia_semana_iso, tipo_dia, "
            "CASE WHEN hora_accidente=0 THEN 24 ELSE hora_accidente END AS hora_aforo, "
            "COUNT(DISTINCT accidente_id) AS accidentes "
            "FROM local WHERE hora_accidente BETWEEN 0 AND 23 "
            "GROUP BY anio, dia_semana_iso, tipo_dia, hora_aforo",
            [start_hourly, end_hourly],
        )
        exposure = traffic_cells.merge(
            accident_cells.groupby(["dia_semana_iso", "tipo_dia", "hora_aforo"], as_index=False)["accidentes"].sum(),
            on=["dia_semana_iso", "tipo_dia", "hora_aforo"], how="left",
        )
        exposure["accidentes"] = exposure["accidentes"].fillna(0)
        exposure["hora_grafica"] = exposure["hora_aforo"] % 24
        exposure["porcentaje"] = np.where(exposure["pasos"] > 0, exposure["accidentes"] * 100.0 / exposure["pasos"], np.nan)
        common_zmax = float(exposure["porcentaje"].max()) if exposure["porcentaje"].notna().any() else 1.0
        total_hourly_accidents = int(accident_cells["accidentes"].sum())
        total_hourly_steps = int(traffic_cells["pasos"].sum())
        hourly_summary = (
            f"Periodo {start_hourly}–{end_hourly}: {total_hourly_accidents:,} accidentes registrados a ≤100 m de estaciones "
            f"frente a {total_hourly_steps:,} pasos detectados."
        )

        def rate_matrix(group_column: str, categories: list, labels: list) -> tuple[np.ndarray, np.ndarray]:
            values = np.full((len(categories), 24), np.nan, dtype=float)
            hover = np.zeros((len(categories), 24, 3), dtype=float)
            grouped = exposure.groupby([group_column, "hora_grafica"], as_index=False).agg(
                accidentes=("accidentes", "sum"), pasos=("pasos", "sum"), estaciones_hora=("estaciones_hora", "sum"),
            )
            for idx, category in enumerate(categories):
                for hour in hours:
                    match = grouped.loc[(grouped[group_column] == category) & (grouped.hora_grafica == hour)]
                    if match.empty:
                        continue
                    row = match.iloc[0]
                    if row.pasos > 0:
                        values[idx, hour] = float(row.accidentes) * 100.0 / float(row.pasos)
                    hover[idx, hour] = [float(row.accidentes), float(row.pasos), float(row.estaciones_hora)]
            return values, hover

        weekday_values, weekday_hover = rate_matrix("dia_semana_iso", list(range(1, 8)), weekday_order)
        has_peak = np.isfinite(weekday_values).any()
        if has_peak:
            peak_day_index, peak_hour = np.unravel_index(np.nanargmax(weekday_values), weekday_values.shape)
            peak_day = weekday_order[peak_day_index]
        colorscale = [[0, "#eff6ff"], [0.45, "#60a5fa"], [1, "#1d4ed8"]]
        hovertemplate = (
            "%{y}, %{x}:00<br>Accidentes cercanos: %{customdata[0]:,.0f}"
            "<br>Pasos detectados: %{customdata[1]:,.0f}"
            "<br>Estación-horas completas: %{customdata[2]:,.0f}"
            "<br>Accidentes/pasos detectados: %{z:.7f}%<extra></extra>"
        )
        hourly_fig = go.Figure(go.Heatmap(
            z=weekday_values, x=hours, y=weekday_order, customdata=weekday_hover,
            zmin=0, zmax=common_zmax, colorscale=colorscale,
            colorbar={"title": "Accidentes / pasos (%)", "tickformat": ".5f"},
            hovertemplate=hovertemplate,
        ))
        if has_peak:
            hourly_fig.add_trace(go.Scatter(
                x=[int(peak_hour)], y=[peak_day], mode="markers",
                marker={
                    "symbol": "circle-open", "size": 18, "color": "#f97316",
                    "line": {"width": 3},
                },
                hoverinfo="skip", showlegend=False,
            ))
            hourly_fig.add_annotation(
                x=int(peak_hour), y=peak_day,
                text=f"Máximo · {peak_day} {int(peak_hour):02d}:00",
                showarrow=True, arrowhead=2, ax=54, ay=-30,
                xanchor="left", font={"size": 10, "color": "#7c2d12"},
                bgcolor="rgba(255,255,255,0.92)",
                bordercolor="#fed7aa", borderwidth=1,
            )
        hourly_fig.update_layout(xaxis_title="Hora del accidente", yaxis_title="Día de la semana", margin={"l": 10, "r": 10, "t": 10, "b": 20})
    for figure in [annual_fig, hourly_fig]:
        normalizar_capitalizacion_figura(figure)
        figure.update_layout(
            template="plotly_white",
            font={"family": "Inter, Segoe UI, sans-serif", "color": COLORS["ink"]},
            hoverlabel={"font_size": 13},
        )
    return filtered_accident_count, filtered_top_type, filtered_top_vehicle, map_figure, annual_fig, hourly_summary, hourly_fig



def route_condition_sample(selected_date: str, selected_hour: int, selected_weather: str | None):
    day_row = query_df("SELECT dia_semana, tipo_dia FROM calendario WHERE CAST(fecha AS DATE) = CAST(? AS DATE)", [selected_date])
    if day_row.empty:
        raise ValueError("El calendario del proyecto no contiene la fecha elegida, así que no se puede clasificar como festivo o no festivo.")
    tipo_dia = str(day_row.iloc[0].tipo_dia).strip().lower()
    dia_semana = str(day_row.iloc[0].dia_semana).strip().lower()
    weekday_number = (date.fromisoformat(str(selected_date)).weekday() + 1) % 7
    clauses = [
        "a.esquema = 'desde_2019'",
        "a.tipo_dia_calendario = ?",
        "EXTRACT(DOW FROM TRY_CAST(a.fecha AS DATE)) = ?",
        "TRY_CAST(REGEXP_EXTRACT(a.hora_o_franja, '([0-9]{1,2}):[0-9]{2}', 1) AS INTEGER) = ?",
    ]
    params: list = [tipo_dia, weekday_number, int(selected_hour)]
    if selected_weather:
        clauses.append("a.estado_meteorologico = ?")
        params.append(selected_weather)
    where = " AND ".join(clauses)
    sample = query_df("SELECT COUNT(*) AS n FROM accidentes a WHERE " + where, params).iloc[0].n
    counts = query_df(
        "SELECT m.tramo_id, COUNT(DISTINCT a.accidente_id) AS accidentes "
        "FROM accidentes a JOIN accidente_tramo m USING (accidente_id) WHERE " + where + " GROUP BY m.tramo_id",
        params,
    )
    return tipo_dia, dia_semana, int(sample), counts


def route_layers(route_data: dict) -> list:
    lines = route_data.get("lines")
    if lines is None and any(not route.get("path_coordinates") for route in route_data["routes"]):
        _, _, _, lines, _, _, _, _, _ = load_network()
    layers = []
    ordered_routes = list(reversed(list(enumerate(route_data["routes"]))))
    for orig_idx, route in ordered_routes:
        positions = []
        if route.get("path_coordinates"):
            positions = [[float(point[1]), float(point[0])] for point in route["path_coordinates"]]
        else:
            for idx in route["segments"]:
                line = lines[idx]
                lon, lat = utm30_to_lonlat(line[:, 0], line[:, 1])
                segment_positions = [[float(y), float(x)] for x, y in zip(lon, lat)]
                if positions and segment_positions and positions[-1] == segment_positions[0]:
                    positions.extend(segment_positions[1:])
                else:
                    positions.extend(segment_positions)
        if not positions:
            continue
        is_base = route["kind"] == "base"
        color = "#15803d" if is_base else ("#7c3aed" if orig_idx % 2 == 1 else "#0284c7")
        layers.append(dl.Polyline(
            positions=positions, color="#ffffff", weight=11 if is_base else 9, opacity=0.92,
        ))
        poly_kwargs = {
            "positions": positions,
            "color": color,
            "weight": 6 if is_base else 5,
            "opacity": 0.96,
            "children": dl.Tooltip(f"{route['label']} ({route['distance_km']:.2f} km ? {route['minutes']:.1f} min)"),
        }
        if not is_base:
            poly_kwargs["dashArray"] = "10, 8"
        layers.append(dl.Polyline(**poly_kwargs))
    return layers


@app.callback(
    Output("route-origin-lon", "value"),
    Output("route-origin-lat", "value"),
    Output("route-destination-lon", "value"),
    Output("route-destination-lat", "value"),
    Output("route-selection-status", "children"),
    Output("route-selection-markers", "children"),
    Output("route-point-count", "data"),
    Output("route-coordinates", "data"),
    Input("route-map", "clickData"),
    Input("route-clear", "n_clicks"),
    State("route-coordinates", "data"),
    State("route-point-count", "data"),
    prevent_initial_call=True,
)
def select_route_points(click_data, clear_clicks, route_coordinates, point_count):
    if ctx.triggered_id == "route-clear":
        empty_coordinates = {"origin": None, "destination": None}
        return "","","","","Haz clic una vez para el origen y otra para el destino.",[],0,empty_coordinates
    route_coordinates = route_coordinates or {"origin": None, "destination": None}
    origin = route_coordinates.get("origin")
    destination = route_coordinates.get("destination")
    latlng=(click_data or {}).get("latlng")
    if not latlng:
        return (
            f"{origin[0]:.5f}" if origin else "",
            f"{origin[1]:.5f}" if origin else "",
            f"{destination[0]:.5f}" if destination else "",
            f"{destination[1]:.5f}" if destination else "",
            "No se pudo leer el punto. Vuelve a hacer clic en el mapa.",
            [], point_count or 0, route_coordinates,
        )
    if isinstance(latlng, dict):
        lat,lon=float(latlng["lat"]),float(latlng["lng"])
    else:
        lat,lon=map(float,latlng[:2])
    if not (-3.95 <= lon <= -3.35 and 40.15 <= lat <= 40.8):
        return (
            f"{origin[0]:.5f}" if origin else "",
            f"{origin[1]:.5f}" if origin else "",
            f"{destination[0]:.5f}" if destination else "",
            f"{destination[1]:.5f}" if destination else "",
            "Elige un punto dentro de la cobertura vial de Madrid.",
            [], point_count or 0, route_coordinates,
        )

    def make_pin(lat_val: float, lon_val: float, fill: str, label: str):
        return dl.CircleMarker(
            center=[lat_val, lon_val],
            radius=9,
            color="#ffffff",
            weight=3,
            fillColor=fill,
            fillOpacity=1,
            children=dl.Tooltip(label, permanent=True, direction="top", offset=[0, -8]),
        )

    if origin is None or destination is not None:
        markers = [make_pin(lat, lon, "#16a34a", "Origen")]
        next_coordinates = {"origin": [lon, lat], "destination": None}
        return f"{lon:.5f}", f"{lat:.5f}", "", "", "Origen marcado. Haz clic de nuevo para elegir el destino.", markers, 1, next_coordinates
    markers = [make_pin(origin[1], origin[0], "#16a34a", "Origen"), make_pin(lat, lon, "#dc2626", "Destino")]
    next_coordinates = {"origin": origin, "destination": [lon, lat]}
    return f"{origin[0]:.5f}", f"{origin[1]:.5f}", f"{lon:.5f}", f"{lat:.5f}", "Origen y destino marcados. Ya puedes calcular la ruta.", markers, 2, next_coordinates


@app.callback(
    Output("route-status", "children"),
    Output("route-route-layer", "children"),
    Output("route-results", "columns"),
    Output("route-results", "data"),
    Input("route-submit", "n_clicks"),
    State("route-coordinates", "data"),
    State("route-date", "date"),
    State("route-hour", "value"),
    State("route-weather", "value"),
    prevent_initial_call=True,
)
def calculate_citizen_routes(n_clicks, route_coordinates, selected_date, selected_hour, selected_weather):
    if not n_clicks:
        return "", [], [], []
    try:
        route_coordinates = route_coordinates or {}
        origin = route_coordinates.get("origin")
        destination = route_coordinates.get("destination")
        if (
            not isinstance(origin, (list, tuple)) or len(origin) != 2
            or not isinstance(destination, (list, tuple)) or len(destination) != 2
            or not selected_date or selected_hour is None
        ):
            raise ValueError("Completa ambos puntos, la fecha y la hora.")
        try:
            origin_lon, origin_lat = map(float, origin)
            destination_lon, destination_lat = map(float, destination)
        except (TypeError, ValueError) as exc:
            raise ValueError("Selecciona de nuevo el origen y el destino en el mapa.") from exc
        for lon,lat in [(origin_lon,origin_lat),(destination_lon,destination_lat)]:
            if not (-3.95 <= float(lon) <= -3.35 and 40.15 <= float(lat) <= 40.8):
                raise ValueError("Las coordenadas deben quedar dentro de la cobertura vial disponible en Madrid.")
        tipo_dia, dia_semana, sample_size, counts=route_condition_sample(selected_date,int(selected_hour),selected_weather)
        count_lookup=dict(zip(counts.tramo_id.astype(str),counts.accidentes.astype(int)))
        route_data=find_routes(float(origin_lon),float(origin_lat),float(destination_lon),float(destination_lat),count_lookup)
        layers=route_layers(route_data)
        rows=[]
        base_minutes=route_data["routes"][0]["minutes"]
        for route in route_data["routes"]:
            rows.append({
                "Ruta":route["label"],
                "Distancia estimada (km)":round(route["distance_km"],2),
                "Tiempo estimado (min)":round(route["minutes"],1),
                "Diferencia frente a la más rápida (min)":round(route["minutes"]-base_minutes,1),
                "Accidentes históricos en tramos":int(route["counts"]),
            })
        weather_text=f", clima {selected_weather}" if selected_weather else ", cualquier clima registrado"
        status=(f"{sample_size:,} accidentes históricos coincidentes con {dia_semana} {selected_date}, "
                f"{int(selected_hour):02d}:00–{int(selected_hour):02d}:59{weather_text}.")
        if route_data.get("provider_notice"):
            status += " " + route_data["provider_notice"]
        else:
            status += f" Motor: {route_data.get('provider','Red local OSM')}."
        if len(route_data["routes"])==1:
            status += " No se encontró una alternativa con menos registros en la muestra seleccionada."
        return status,layers,[{"name":key,"id":key} for key in rows[0]],rows
    except Exception as exc:
        return f"No se pudieron calcular las rutas: {exc}",[],[],[]


@app.callback(
    Output("assistant-question", "value"),
    Input("assistant-example-1", "n_clicks"),
    Input("assistant-example-2", "n_clicks"),
    Input("assistant-example-3", "n_clicks"),
    Input("assistant-example-4", "n_clicks"),
    Input("assistant-example-5", "n_clicks"),
    prevent_initial_call=True,
)
def select_assistant_example(*_clicks):
    return ASSISTANT_DEMO_QUESTION_BY_ID.get(ctx.triggered_id)


@app.callback(
    Output("assistant-status", "children"),
    Output("assistant-sql", "children"),
    Output("assistant-sources", "children"),
    Output("assistant-results", "columns"),
    Output("assistant-results", "data"),
    Input("assistant-submit", "n_clicks"),
    State("assistant-question", "value"),
    State("assistant-top-k", "value"),
    prevent_initial_call=True,
)
def ask_dashboard(n_clicks, question, top_k):
    if not n_clicks:
        return "", "", "", [], []
    try:
        answer = answer_question(question or "", k=top_k or 5)
        frame = answer["result"]
        rows = json.loads(frame.to_json(orient="records", date_format="iso"))
        columns = [{"name": str(column), "id": str(column)} for column in frame.columns]
        sources = html.Ul([
            html.Li(f"{doc['id']} · similitud {doc['score']:.3f}")
            for doc in answer["sources"]
        ])
        summary_parts = [f"{len(rows)} filas devueltas"]
        num_cols = [c for c in frame.columns if pd.api.types.is_numeric_dtype(frame[c]) and not str(c).lower().startswith(("anio", "año", "year", "id", "estacion"))]
        cat_cols = [c for c in frame.columns if c not in num_cols]
        if len(rows) == 1:
            pair_text = " · ".join(
                f"{col}: {val:,}" if isinstance(val, (int, float)) and not isinstance(val, bool) else f"{col}: {val}"
                for col, val in rows[0].items()
            )
            summary_parts = [f"Respuesta directa: {pair_text}"]
        elif num_cols:
            metric = num_cols[-1]
            series = pd.to_numeric(frame[metric], errors="coerce").dropna()
            if not series.empty:
                total_val = series.sum()
                total_fmt = f"{int(total_val):,}" if float(total_val).is_integer() else f"{total_val:,.2f}"
                summary_parts.append(f"Suma ({metric}): {total_fmt}")
                max_idx = series.idxmax()
                max_val = series.loc[max_idx]
                max_fmt = f"{int(max_val):,}" if float(max_val).is_integer() else f"{max_val:,.2f}"
                if cat_cols:
                    label_val = frame.loc[max_idx, cat_cols[0]]
                    summary_parts.append(f"Máximo: {label_val} ({max_fmt})")
        status = "Consulta verificada: " + " | ".join(summary_parts)
        return status, answer["sql"], sources, columns, rows
    except AssistantError as exc:
        return str(exc), "", "", [], []
    except Exception:
        return "No se pudo completar la consulta. Revisa la configuración local del asistente.", "", "", [], []


DEMO_QUESTIONS_MAP = {
    "demo-q-1": "¿Cuántos accidentes registrados hubo por año desde 2019?",
    "demo-q-2": "¿Cuál es el reparto de personas implicadas por tipo de vehículo y lesividad desde 2019?",
    "demo-q-3": "¿Cuáles son los 10 distritos con más accidentes registrados desde 2019?",
    "demo-q-4": "¿Cómo se reparten los accidentes según el estado meteorológico y si el día es laborable o festivo?",
    "demo-q-5": "¿Cuáles son los tipos de accidente más frecuentes desde 2019?",
}


@app.callback(
    Output("assistant-question", "value"),
    [Input(btn_id, "n_clicks") for btn_id in DEMO_QUESTIONS_MAP],
    prevent_initial_call=True,
)
def fill_demo_question(*_):
    triggered = ctx.triggered_id
    return DEMO_QUESTIONS_MAP.get(triggered, "")


if __name__ == "__main__":
    app.run(debug=False, host="127.0.0.1", port=int(os.environ.get("DASHBOARD_PORT", "8050")))
