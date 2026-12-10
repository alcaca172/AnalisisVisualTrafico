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
    result = query_df(
        f"SELECT DISTINCT {column} AS value FROM {table} "
        f"WHERE {column} IS NOT NULL AND CAST({column} AS VARCHAR) <> '' ORDER BY value"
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
    roads = pd.read_csv(ROAD_META_PATH, usecols=["tramo_id"])
    if len(roads) != len(geometry["offsets"]) - 1:
        raise RuntimeError("La caché de geometrías viales y los metadatos no coinciden.")
    return geometry["coords"], geometry["offsets"], roads["tramo_id"].astype(str).to_numpy()


def figure_road_heatmap(counts: pd.DataFrame) -> go.Figure:
    """Dibuja los tramos OSM con accidentes, coloreados por volumen filtrado."""
    coords, offsets, tramo_ids = load_road_geometry()
    lookup = dict(zip(counts["tramo_id"].astype(str), counts["accidentes"].astype(int)))
    values = np.fromiter((lookup.get(value, 0) for value in tramo_ids), dtype=np.int32, count=len(tramo_ids))
    fig = go.Figure()
    bins = [
        (1, 1, "#bfdbfe", 2.2),
        (2, 5, "#60a5fa", 2.6),
        (6, 20, "#2563eb", 3.2),
        (21, 35, "#1e40af", 3.6),
        (36, np.inf, "#020617", 4.2),
    ]
    for low, high, color, width in bins:
        indices = np.flatnonzero((values >= low) & (values <= high))
        if not len(indices):
            continue
        pieces, hover = [], []
        for idx in indices:
            line = coords[offsets[idx]:offsets[idx + 1]]
            pieces.append(np.vstack([line, [[np.nan, np.nan]]]))
            hover.extend([int(values[idx])] * (len(line) + 1))
        xy = np.concatenate(pieces)
        lon, lat = utm30_to_lonlat(xy[:, 0], xy[:, 1])
        label = f"{low} accidente" if high == 1 else (f">{int(high)} accidentes" if np.isfinite(high) else f">={low} accidentes")
        if low == 2:
            label = "2-5 accidentes"
        elif low == 6:
            label = "6-20 accidentes"
        elif low == 21:
            label = "21-35 accidentes"
        elif low == 36:
            label = ">35 accidentes"
        fig.add_trace(go.Scattermap(
            lon=lon, lat=lat, mode="lines", name=label,
            line={"color": color, "width": width}, customdata=hover,
            hovertemplate="Tramo vial<br>%{customdata} accidentes registrados<extra></extra>",
        ))
    if not fig.data:
        fig.add_annotation(text="No hay tramos con accidentes en los filtros elegidos.", showarrow=False)
    fig.update_layout(
        map={"style": "open-street-map", "center": {"lat": 40.4168, "lon": -3.7038}, "zoom": 10},
        height=590, margin={"l": 0, "r": 0, "t": 5, "b": 0}, legend={"orientation": "h", "y": 1.02},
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

YEARS = query_df(
    "SELECT MIN(EXTRACT(YEAR FROM TRY_CAST(fecha AS DATE))) AS min_year, "
    "MAX(EXTRACT(YEAR FROM TRY_CAST(fecha AS DATE))) AS max_year FROM accidentes"
).iloc[0]
YEAR_MIN, YEAR_MAX = int(YEARS.min_year), int(YEARS.max_year)
ACCIDENT_COORD_EXTENT = query_df(
    "SELECT MIN(TRY_CAST(a.coordenada_x_utm AS DOUBLE)) min_x, MAX(TRY_CAST(a.coordenada_x_utm AS DOUBLE)) max_x, "
    "MIN(TRY_CAST(a.coordenada_y_utm AS DOUBLE)) min_y, MAX(TRY_CAST(a.coordenada_y_utm AS DOUBLE)) max_y "
    "FROM accidentes a JOIN accidente_tramo m USING (accidente_id) "
    "WHERE a.esquema = 'desde_2019' "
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


municipal_layout = html.Div([
    html.Header([
        html.Div([
            html.Div("OBSERVATORIO DE MOVILIDAD · MADRID", className="eyebrow"),
            html.H1("Accidentes de tráfico registrados"),
            html.P("Explora dónde y cuándo se registran accidentes y qué perfiles aparecen en los datos.", className="subtitle"),
        ]),
        html.Div("VISTA MUNICIPAL · EXPLORATORIA", className="header-tag"),
    ], className="hero"),
    html.Div([
        html.Strong("Cómo leer estos datos: "),
        "son recuentos de accidentes registrados, no tasas de riesgo. La serie cambia de estructura en 2019; el mapa solo tiene coordenadas desde 2019 y llega hasta agosto de 2026.",
    ], className="notice"),
    html.Section([
        filter_control("Años", dcc.RangeSlider(
            id="years", min=YEAR_MIN, max=YEAR_MAX, step=1, value=[max(2019, YEAR_MIN), YEAR_MAX],
            marks={y: {"label": str(y), "style": {"transform": "rotate(-90deg)", "transformOrigin": "center top", "whiteSpace": "nowrap"}} for y in range(YEAR_MIN, YEAR_MAX + 1)}, allowCross=False,
            tooltip={"placement": "bottom", "always_visible": False}, className="year-slider",
        )),
        filter_control("Distrito", dcc.Dropdown(id="districts", options=DISTRICT_OPTIONS, multi=True, placeholder="Todos los distritos")),
        filter_control("Tipo de accidente", dcc.Dropdown(id="accident-types", options=ACCIDENT_TYPE_OPTIONS, multi=True, placeholder="Todos los tipos")),
        filter_control("Tipo de vehículo implicado", dcc.Dropdown(id="vehicles", options=VEHICLE_OPTIONS, multi=True, placeholder="Todos los vehículos")),
        filter_control("Tipo de día", dcc.Dropdown(id="day-types", options=DAY_TYPE_OPTIONS, multi=True, placeholder="Todos los días clasificados")),
        filter_control("Estado meteorológico · desde 2019", dcc.Dropdown(id="weather", options=WEATHER_OPTIONS, multi=True, placeholder="Todos los estados disponibles")),
    ], className="filters card"),
    html.Div(id="kpis", className="kpi-grid"),
    html.Section([
        html.Div([
                    html.Div([
                        html.H2("Concentración de accidentes en la red vial"),
                        html.P(
                            "Los tramos de calzada se colorean por accidentes registrados asociados al tramo. Tonos azules más intensos indican más registros; solo hay coordenadas utilizables desde 2019.",
                            className="chart-subtitle",
                        ),
                    ]),
                    dcc.Graph(id="map", config={"displaylogo": False, "scrollZoom": True}),
                ], className="card chart-card map-card"),
    ], className="main-grid"),
    html.Section([
        html.Div([html.H2("Evolución anual"), html.P("Un expediente agrupado cuenta como un accidente. El formato cambia en 2019; compara ambos periodos con cautela. 2026 está incompleto.", className="chart-subtitle"), dcc.Graph(id="annual")], className="card chart-card"),
        html.Div([html.H2("Accidentes por tipo"), html.P("Recuento por expediente; las etiquetas y el cursor muestran los valores.", className="chart-subtitle"), dcc.Graph(id="types")], className="card chart-card"),
    ], className="two-column"),
    html.Section([
        html.Div([html.H2("Vehículos implicados"), html.P("Accidentes distintos con al menos un registro de cada tipo; las categorías pueden solaparse. Activa Turismo para incluirlo en la escala.", className="chart-subtitle"), dcc.Checklist(id="vehicle-inclusion", options=[{"label": "Incluir Turismo", "value": "mostrar"}], value=["mostrar"], className="vehicle-toggle"), html.Div(dcc.Graph(id="vehicle-chart"), className="vehicle-chart-scroll")], className="card chart-card"),
        html.Div([html.H2("Accidentes medios por día en toda Madrid"), html.P("Media de accidentes por día clasificado, incluidos los días sin accidentes. No está ajustada por tráfico; la gráfica siguiente ofrece una tasa local solo cerca de estaciones monitorizadas.", className="chart-subtitle"), dcc.Graph(id="calendar-chart")], className="card chart-card"),
    ], className="two-column"),
    html.Section([
        html.Div([html.H2("Accidentes próximos a estaciones según el tráfico contado"), html.P("Accidentes a ≤100 m de la estación más cercana por cada 100.000 pasos detectados. Solo incluye años con coordenadas y aforos coincidentes (2019–2025); el filtro de años se aplica, los otros filtros no. Describe únicamente las ubicaciones monitorizadas, no el riesgo de toda Madrid.", className="chart-subtitle"), dcc.Graph(id="traffic-exposure-chart")], className="card chart-card"),
    ], className="single-column"),
    html.Section([
        html.Div([html.H2("Estado meteorológico registrado"), html.P("El campo está disponible desde 2019; categorías observadas, sin interpretación causal.", className="chart-subtitle"), dcc.Graph(id="weather-chart")], className="card chart-card"),
        html.Div([html.H2("Día de la semana y hora"), html.P("La hora es la franja registrada; el resultado cuenta accidentes, no exposición horaria.", className="chart-subtitle"), dcc.Graph(id="hourly-chart")], className="card chart-card"),
    ], className="two-column"),
    html.Section([
        html.Div([
            html.H2("Pregunta al dashboard"),
            html.P(
                "Consulta los datos con lenguaje natural. El asistente recupera documentación del proyecto, "
                "propone SQL y solo muestra resultados de consultas agregadas validadas. No hereda los filtros "
                "seleccionados en el resto del dashboard.",
                className="chart-subtitle",
            ),
            dcc.Textarea(
                id="assistant-question",
                placeholder="Ejemplo: ¿Cuántos accidentes registrados hubo por año?",
                maxLength=1200,
                className="assistant-question",
            ),
            html.Div([
                html.Div([
                    html.Label("Documentos de contexto", className="filter-label"),
                    dcc.Dropdown(
                        id="assistant-top-k",
                        options=[{"label": str(k), "value": k} for k in (3, 5, 8)],
                        value=5,
                        clearable=False,
                    ),
                ], className="assistant-top-k"),
                html.Button("Consultar", id="assistant-submit", n_clicks=0, className="assistant-submit"),
            ], className="assistant-controls"),
            html.Div(
                "El SQL se valida antes de ejecutarse. Solo se admiten consultas SELECT agregadas "
                "sobre tablas del dashboard, en DuckDB de solo lectura y sin acceso a ficheros externos. "
                "Los resultados son descriptivos y no representan riesgo ni causalidad.",
                className="assistant-safety-note",
            ),
            dcc.Loading(
                html.Div([
                    html.Div(
                        "Para activarlo, prepara Ollama y el índice según README_RAG.md.",
                        id="assistant-status", className="assistant-status", role="status",
                    ),
                    html.Details([
                        html.Summary("Consulta SQL generada y validada"),
                        html.Pre(id="assistant-sql", className="assistant-sql"),
                    ], className="assistant-details"),
                    html.Details([
                        html.Summary("Documentación recuperada"),
                        html.Div(id="assistant-sources"),
                    ], className="assistant-details"),
                    dash_table.DataTable(
                        id="assistant-results",
                        columns=[],
                        data=[],
                        page_action="native",
                        page_size=15,
                        sort_action="native",
                        style_table={"overflowX": "auto", "marginTop": "14px"},
                        style_cell={"padding": "8px", "textAlign": "left", "maxWidth": "360px", "whiteSpace": "normal"},
                        style_header={"fontWeight": "700", "backgroundColor": "#f3f6fa"},
                    ),
                ]),
                type="circle",
            ),
        ], className="card assistant-card")
    ], className="assistant-section"),
    html.Footer([
        "Fuente: archivos de accidentes del proyecto y calendario laboral integrado. ",
        "Los colores espaciales muestran recuentos históricos asociados por proximidad a tramos viales, no riesgo por vehículo. Hay una tasa exploratoria por pasos detectados cerca de 59 estaciones permanentes, pero solo cubre accidentes a menos de 100 m de esos sensores y no representa toda Madrid. La IMD anual 2019-2020 no tiene geometría para unirla a tramos.",
    ], className="footer-note"),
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
        html.Strong("Uso exploratorio: "),
        "los registros no miden riesgo por vehículo ni prueban que una ruta sea más segura. No hay IMD enlazada a la red vial, datos de tráfico actual ni cierres; la duración es aproximada y no sustituye un navegador.",
    ], className="notice"),
    html.Div([
        html.H2("Selecciona los puntos en el mapa"),
        html.P("Primer clic: origen. Segundo clic: destino. Un tercer clic inicia una nueva selección. El mapa muestra el área cuadrada que cubren las coordenadas válidas de los accidentes.", className="chart-subtitle"),
        dcc.Store(id="route-point-count", data=0),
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
            html.H2("Puntos de la ruta"),
            html.P("Elige origen y destino haciendo clic en el mapa. Las coordenadas aparecen aquí y se ajustan al nodo vial más cercano (hasta 300 m).", className="chart-subtitle"),
            html.Div([
                filter_control("Origen · longitud", dcc.Input(id="route-origin-lon", type="number", value=None, step=0.0001, readOnly=True)),
                filter_control("Origen · latitud", dcc.Input(id="route-origin-lat", type="number", value=None, step=0.0001, readOnly=True)),
                filter_control("Destino · longitud", dcc.Input(id="route-destination-lon", type="number", value=None, step=0.0001, readOnly=True)),
                filter_control("Destino · latitud", dcc.Input(id="route-destination-lat", type="number", value=None, step=0.0001, readOnly=True)),
                filter_control("Fecha", dcc.DatePickerSingle(id="route-date", date=date.today().isoformat(), min_date_allowed="2013-01-01", max_date_allowed="2027-12-31", display_format="DD/MM/YYYY")),
                filter_control("Hora", dcc.Dropdown(id="route-hour", options=route_day_options, value=8, clearable=False)),
                filter_control("Clima observado", dcc.Dropdown(id="route-weather", options=route_weather_options, value="", clearable=False)),
            ], className="route-controls"),
            html.Div([
                html.Button("Calcular rutas históricas", id="route-submit", n_clicks=0, className="assistant-submit"),
                html.Button("Borrar puntos", id="route-clear", n_clicks=0, className="route-clear"),
            ], className="route-actions"),
            html.P("El día de semana y la condición de festivo se determinan automáticamente con el calendario del proyecto. El clima es opcional; se compara con su categoría histórica registrada.", className="chart-subtitle route-note"),
        ], className="card route-form"),
    ]),
    html.Div(id="route-status", className="route-status", role="status"),
    dash_table.DataTable(
        id="route-results", columns=[], data=[], page_action="none",
        style_table={"overflowX": "auto", "marginTop": "14px"},
        style_cell={"padding": "9px", "textAlign": "left", "whiteSpace": "normal"},
        style_header={"fontWeight": "700", "backgroundColor": "#f3f6fa"},
    ),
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
    Output("kpis", "children"),
    Output("map", "figure"),
    Output("annual", "figure"),
    Output("types", "figure"),
    Output("vehicle-chart", "figure"),
    Output("calendar-chart", "figure"),
    Output("weather-chart", "figure"),
    Output("hourly-chart", "figure"),
    Input("years", "value"),
    Input("districts", "value"),
    Input("accident-types", "value"),
    Input("vehicles", "value"),
    Input("day-types", "value"),
    Input("weather", "value"),
    Input("vehicle-inclusion", "value"),
)
def update_dashboard(years, districts, accident_types, vehicles, day_types, weather, vehicle_inclusion):
    where, params = make_filter(years, districts, accident_types, vehicles, day_types, weather)
    base = f"FROM accidentes a WHERE {where}"
    summary = query_df(
        "SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE TRY_CAST(coordenada_x_utm AS DOUBLE) IS NOT NULL AND TRY_CAST(coordenada_y_utm AS DOUBLE) IS NOT NULL) AS mapped " + base,
        params,
    ).iloc[0]
    percent_mapped = (100 * summary.mapped / summary.total) if summary.total else 0
    kpis = [
        html.Div([html.Div(f"{int(summary.total):,}", className="kpi-value"), html.Div("accidentes registrados", className="kpi-label")], className="card kpi"),
        html.Div([html.Div(f"{percent_mapped:.1f}%", className="kpi-value"), html.Div("con coordenadas en el filtro", className="kpi-label")], className="card kpi"),
        html.Div([html.Div(f"{years[0]}–{years[1]}", className="kpi-value"), html.Div("periodo seleccionado", className="kpi-label")], className="card kpi"),
    ]

    road_counts = query_df(
        "SELECT m.tramo_id, COUNT(DISTINCT a.accidente_id) AS accidentes "
        "FROM accidentes a JOIN accidente_tramo m USING (accidente_id) WHERE " + where + " GROUP BY m.tramo_id",
        params,
    )
    map_figure = figure_road_heatmap(road_counts)

    annual = query_df(
        "SELECT EXTRACT(YEAR FROM TRY_CAST(a.fecha AS DATE))::INT AS anio, COUNT(*) AS accidentes "
        + base + " GROUP BY anio ORDER BY anio", params,
    )
    annual_fig = px.bar(annual, x="anio", y="accidentes", color_discrete_sequence=[COLORS["blue"]])
    annual_fig.update_layout(xaxis_title="Año", yaxis_title="Accidentes agrupados", margin={"l": 10, "r": 10, "t": 10, "b": 20})
    highlight_max_bar(annual_fig, annual["accidentes"], COLORS["blue"], "Año %{x}<br>Accidentes agrupados: %{y:,}<extra></extra>")

    types = query_df(
        "SELECT COALESCE(a.tipo_accidente, 'Sin dato') AS tipo, COUNT(*) AS accidentes "
        + base + " GROUP BY tipo ORDER BY accidentes DESC", params,
    )
    types["tipo"] = types["tipo"].map(_cap_primera)
    types_fig = px.bar(
        types.sort_values("accidentes"),
        x="accidentes",
        y="tipo",
        orientation="h",
        color_discrete_sequence=[COLORS["orange"]],
    )
    types_fig.update_layout(xaxis_title="Accidentes", yaxis_title="", margin={"l": 10, "r": 10, "t": 10, "b": 20})
    highlight_max_bar(types_fig, types.sort_values("accidentes")["accidentes"], COLORS["orange"], "Tipo: %{y}<br>Accidentes: %{x:,}<extra></extra>")

    vehicles_data = query_df(
        "SELECT COALESCE(p.tipo_vehiculo, 'Sin dato') AS vehiculo, COUNT(DISTINCT p.accidente_id) AS accidentes "
        "FROM personas p JOIN (SELECT a.accidente_id " + base + ") f USING (accidente_id) "
        "GROUP BY vehiculo ORDER BY accidentes DESC", params,
    )
    if "mostrar" not in (vehicle_inclusion or []):
        vehicles_data = vehicles_data.loc[vehicles_data.vehiculo.str.casefold().ne("turismo")]
    vehicles_data = vehicles_data.sort_values("accidentes")
    vehicles_fig = px.bar(vehicles_data, x="accidentes", y="vehiculo", orientation="h", color_discrete_sequence=[COLORS["cyan"]])
    vehicles_fig.update_layout(xaxis_title="Accidentes con este tipo de vehículo", yaxis_title="", height=max(340, 26 * len(vehicles_data) + 90), margin={"l": 10, "r": 35, "t": 10, "b": 20})
    highlight_max_bar(vehicles_fig, vehicles_data["accidentes"], COLORS["cyan"], "Vehículo: %{y}<br>Accidentes distintos: %{x:,}<extra></extra>")

    calendar_where, calendar_params = make_filter(years, districts, accident_types, vehicles, day_types, weather)
    calendar_extra = ""
    calendar_extra_params: list = []
    if day_types:
        calendar_extra = " AND c.tipo_dia IN (" + ", ".join("?" for _ in day_types) + ")"
        calendar_extra_params = day_types
    calendar_sql = (
        "WITH filtrados AS (SELECT a.accidente_id, CAST(a.fecha AS DATE) AS fecha FROM accidentes a WHERE " + calendar_where + "), "
        "dias AS (SELECT CAST(c.fecha AS DATE) AS fecha, c.tipo_dia FROM calendario c "
        "WHERE EXTRACT(YEAR FROM CAST(c.fecha AS DATE)) BETWEEN ? AND ? "
        "AND CAST(c.fecha AS DATE) <= (SELECT MAX(CAST(fecha AS DATE)) FROM accidentes)" + calendar_extra + ") "
        "SELECT d.tipo_dia, COUNT(DISTINCT d.fecha) AS dias, COUNT(DISTINCT f.accidente_id) AS accidentes, "
        "COUNT(DISTINCT f.accidente_id) * 1.0 / NULLIF(COUNT(DISTINCT d.fecha), 0) AS media_diaria "
        "FROM dias d LEFT JOIN filtrados f USING (fecha) GROUP BY d.tipo_dia ORDER BY media_diaria DESC"
    )
    calendar_result = query_df(calendar_sql, params + [int(years[0]), int(years[1])] + calendar_extra_params)
    calendar_result["tipo_dia"] = calendar_result["tipo_dia"].map(_cap_primera)
    calendar_fig = px.bar(
        calendar_result.sort_values("media_diaria"),
        x="media_diaria",
        y="tipo_dia",
        orientation="h",
        color_discrete_sequence=[COLORS["blue"]],
        custom_data=["dias", "accidentes"],
    )
    calendar_fig.update_layout(xaxis_title="Accidentes registrados por día", yaxis_title="Tipo de día", margin={"l": 10, "r": 10, "t": 10, "b": 20})
    highlight_max_bar(calendar_fig, calendar_result.sort_values("media_diaria")["media_diaria"], COLORS["blue"], "Tipo de día: %{y}<br>Media diaria: %{x:.2f}<br>Días del tipo: %{customdata[0]:,}<br>Accidentes: %{customdata[1]:,}<extra></extra>")

    weather_data = query_df(
        "SELECT a.estado_meteorologico AS estado, COUNT(*) AS accidentes "
        + base + " AND a.esquema = 'desde_2019' AND COALESCE(a.estado_meteorologico, '') <> '' "
        "GROUP BY estado ORDER BY accidentes DESC", params,
    )
    weather_data = weather_data.sort_values("accidentes")
    weather_fig = px.bar(weather_data, x="accidentes", y="estado", orientation="h", color_discrete_sequence=[COLORS["orange"]])
    weather_fig.update_layout(xaxis_title="Accidentes con estado registrado", yaxis_title="", margin={"l": 10, "r": 10, "t": 10, "b": 20})
    highlight_max_bar(weather_fig, weather_data["accidentes"], COLORS["orange"], "Estado: %{y}<br>Accidentes: %{x:,}<extra></extra>")

    hourly_data = query_df(
        "SELECT DAYOFWEEK(TRY_CAST(a.fecha AS DATE)) AS dow, "
        "TRY_CAST(REGEXP_EXTRACT(a.hora_o_franja, '([0-9]{1,2}):[0-9]{2}', 1) AS INTEGER) AS hora, COUNT(*) AS accidentes "
        + base + " GROUP BY dow, hora HAVING hora BETWEEN 0 AND 23",
        params,
    )
    weekday_order = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    matrix = np.zeros((7, 24), dtype=int)
    for row in hourly_data.itertuples(index=False):
        if pd.notna(row.dow) and pd.notna(row.hora):
            weekday_index = (int(row.dow) - 1) % 7
            matrix[weekday_index, int(row.hora)] = int(row.accidentes)
    hourly_fig = go.Figure(go.Heatmap(
        z=matrix, x=list(range(24)), y=weekday_order,
        colorscale=[[0, "#eff6ff"], [0.45, "#60a5fa"], [1, "#1d4ed8"]],
        colorbar={"title": "Accidentes"}, hovertemplate="%{y}, %{x}:00<br>%{z} accidentes<extra></extra>",
    ))
    hourly_fig.update_layout(xaxis_title="Hora", yaxis_title="", margin={"l": 10, "r": 10, "t": 10, "b": 20})

    for figure in [annual_fig, types_fig, vehicles_fig, calendar_fig, weather_fig, hourly_fig]:
        normalizar_capitalizacion_figura(figure)
        figure.update_layout(
            template="plotly_white",
            font={"family": "Inter, Segoe UI, sans-serif", "color": COLORS["ink"]},
            hoverlabel={"font_size": 13},
        )
    return kpis, map_figure, annual_fig, types_fig, vehicles_fig, calendar_fig, weather_fig, hourly_fig


@app.callback(
    Output("traffic-exposure-chart", "figure"),
    Input("years", "value"),
)
def update_traffic_exposure(years):
    start, end = (years or [2019, 2026])
    start, end = max(int(start), 2019), min(int(end), 2025)
    if start > end:
        fig = go.Figure()
        fig.add_annotation(text="No hay años comunes entre el rango seleccionado y la cobertura de aforos con coordenadas (2019–2025).", showarrow=False)
        fig.update_layout(template="plotly_white", xaxis={"visible": False}, yaxis={"visible": False})
        return fig
    result = query_df(
        "WITH trafico AS ("
        " SELECT CAST(t.fecha AS DATE) AS fecha, t.estacion_id, CAST(t.aforo_pasajes AS DOUBLE) AS pasos, c.tipo_dia "
        " FROM aforos_estacion_dia t JOIN calendario c ON CAST(c.fecha AS DATE)=CAST(t.fecha AS DATE) "
        " WHERE EXTRACT(YEAR FROM CAST(t.fecha AS DATE)) BETWEEN ? AND ? "
        " AND CAST(t.completo_12h_por_sentido AS BOOLEAN) IS TRUE), "
        "acc_cerca AS ("
        " SELECT m.estacion_id, CAST(m.fecha AS DATE) AS fecha, COUNT(DISTINCT a.accidente_id) AS accidentes "
        " FROM accidentes a JOIN accidentes_estacion_100m m USING (accidente_id) "
        " WHERE EXTRACT(YEAR FROM CAST(a.fecha AS DATE)) BETWEEN ? AND ? "
        " GROUP BY m.estacion_id, CAST(m.fecha AS DATE)) "
        "SELECT t.tipo_dia, SUM(COALESCE(a.accidentes,0)) AS accidentes, SUM(t.pasos) AS pasos, "
        "COUNT(*) AS estacion_dias, SUM(COALESCE(a.accidentes,0))*100000.0/NULLIF(SUM(t.pasos),0) AS accidentes_por_100k_pasos "
        "FROM trafico t LEFT JOIN acc_cerca a USING (estacion_id,fecha) "
        "GROUP BY t.tipo_dia ORDER BY accidentes_por_100k_pasos", [start, end, start, end],
    )
    if result.empty:
        fig = go.Figure()
        fig.add_annotation(text="No hay aforos completos coincidentes con el periodo seleccionado.", showarrow=False)
        fig.update_layout(template="plotly_white", xaxis={"visible": False}, yaxis={"visible": False})
        return fig
    result["tipo_dia"] = result["tipo_dia"].map(_cap_primera)
    ordered = result.sort_values("accidentes_por_100k_pasos")
    fig = px.bar(
        ordered, x="accidentes_por_100k_pasos", y="tipo_dia", orientation="h",
        color_discrete_sequence=[COLORS["blue"]],
        custom_data=["accidentes", "pasos", "estacion_dias"],
    )
    fig.update_layout(
        xaxis_title="Accidentes cercanos por 100.000 pasos detectados",
        yaxis_title="Tipo de día",
        margin={"l": 10, "r": 20, "t": 10, "b": 20},
    )
    highlight_max_bar(
        fig, ordered["accidentes_por_100k_pasos"], COLORS["blue"],
        "Tipo de día: %{y}<br>Accidentes cercanos: %{customdata[0]:,}<br>Pasos detectados: %{customdata[1]:,.0f}<br>Días-estación: %{customdata[2]:,}<br>Accidentes/100.000 pasos: %{x:.3f}<extra></extra>",
    )
    normalizar_capitalizacion_figura(fig)
    fig.update_layout(template="plotly_white", font={"family": "Inter, Segoe UI, sans-serif", "color": COLORS["ink"]}, hoverlabel={"font_size": 13})
    return fig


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
    _, _, _, lines, _, _, _, _, _ = load_network()
    layers = []
    for route in route_data["routes"]:
        positions=[]
        for idx in route["segments"]:
            line=lines[idx]
            lon,lat=utm30_to_lonlat(line[:,0],line[:,1])
            segment_positions=[[float(y),float(x)] for x,y in zip(lon,lat)]
            if positions and segment_positions and positions[-1] == segment_positions[0]:
                positions.extend(segment_positions[1:])
            else:
                positions.extend(segment_positions)
        if not positions:
            continue
        is_base=route["kind"]=="base"
        color="#14532d" if is_base else ("#7c3aed" if len(layers)%2 else "#0891b2")
        layers.append(dl.Polyline(
            positions=positions,color=color,weight=7 if is_base else 5,opacity=0.95,
            children=dl.Tooltip(route["label"]),
        ))
    return layers


@app.callback(
    Output("route-origin-lon", "value"),
    Output("route-origin-lat", "value"),
    Output("route-destination-lon", "value"),
    Output("route-destination-lat", "value"),
    Output("route-selection-status", "children"),
    Output("route-selection-markers", "children"),
    Output("route-point-count", "data"),
    Input("route-map", "clickData"),
    Input("route-clear", "n_clicks"),
    State("route-origin-lon", "value"),
    State("route-origin-lat", "value"),
    State("route-destination-lon", "value"),
    State("route-destination-lat", "value"),
    State("route-point-count", "data"),
    prevent_initial_call=True,
)
def select_route_points(click_data, clear_clicks, origin_lon, origin_lat, destination_lon, destination_lat, point_count):
    if ctx.triggered_id == "route-clear":
        return None,None,None,None,"Haz clic una vez para el origen y otra para el destino.",[],0
    latlng=(click_data or {}).get("latlng")
    if not latlng:
        return origin_lon,origin_lat,destination_lon,destination_lat,"No se pudo leer el punto. Vuelve a hacer clic en el mapa.",[],point_count or 0
    if isinstance(latlng, dict):
        lat,lon=float(latlng["lat"]),float(latlng["lng"])
    else:
        lat,lon=map(float,latlng[:2])
    if not (-3.95 <= lon <= -3.35 and 40.15 <= lat <= 40.8):
        return origin_lon,origin_lat,destination_lon,destination_lat,"Elige un punto dentro de la cobertura vial de Madrid.",[],point_count or 0

    origin_marker=lambda: dl.CircleMarker(center=[origin_lat,origin_lon],radius=8,color="#166534",fillColor="#166534",fillOpacity=1,children=dl.Tooltip("Origen"))
    destination_marker=lambda: dl.CircleMarker(center=[destination_lat,destination_lon],radius=8,color="#b91c1c",fillColor="#b91c1c",fillOpacity=1,children=dl.Tooltip("Destino"))
    if origin_lon is None or origin_lat is None or (destination_lon is not None and destination_lat is not None):
        markers=[dl.CircleMarker(center=[lat,lon],radius=8,color="#166534",fillColor="#166534",fillOpacity=1,children=dl.Tooltip("Origen"))]
        return lon,lat,None,None,"Origen marcado. Haz clic de nuevo para elegir el destino.",markers,1
    markers=[origin_marker(),dl.CircleMarker(center=[lat,lon],radius=8,color="#b91c1c",fillColor="#b91c1c",fillOpacity=1,children=dl.Tooltip("Destino"))]
    return origin_lon,origin_lat,lon,lat,"Origen y destino marcados. Ya puedes calcular la ruta.",markers,2


@app.callback(
    Output("route-status", "children"),
    Output("route-route-layer", "children"),
    Output("route-results", "columns"),
    Output("route-results", "data"),
    Input("route-submit", "n_clicks"),
    State("route-origin-lon", "value"),
    State("route-origin-lat", "value"),
    State("route-destination-lon", "value"),
    State("route-destination-lat", "value"),
    State("route-date", "date"),
    State("route-hour", "value"),
    State("route-weather", "value"),
    prevent_initial_call=True,
)
def calculate_citizen_routes(n_clicks, origin_lon, origin_lat, destination_lon, destination_lat, selected_date, selected_hour, selected_weather):
    if not n_clicks:
        return "", [], [], []
    try:
        values=[origin_lon,origin_lat,destination_lon,destination_lat]
        if any(value is None for value in values) or not selected_date or selected_hour is None:
            raise ValueError("Completa ambos puntos, la fecha y la hora.")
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
        status=(f"Muestra: {sample_size:,} accidentes históricos coincidentes con la fecha elegida ({tipo_dia}), "
                f"las {int(selected_hour):02d}:00-{int(selected_hour):02d}:59{weather_text}. "
                f"Ajuste al tramo más cercano: origen {route_data['origin_snap_m']:.0f} m, destino {route_data['destination_snap_m']:.0f} m. "
                "Las alternativas con menos recuentos no equivalen a rutas más seguras: no hay denominador de tráfico ni cálculo de riesgo.")
        if len(route_data["routes"])==1:
            status += " No se encontró una alternativa que fuera más larga y tuviera menos registros en la muestra seleccionada."
        return status,layers,[{"name":key,"id":key} for key in rows[0]],rows
    except Exception as exc:
        return f"No se pudieron calcular las rutas: {exc}",[],[],[]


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
        status = f"Consulta ejecutada de forma segura: {len(rows)} filas devueltas (máximo {200})."
        return status, answer["sql"], sources, columns, rows
    except AssistantError as exc:
        return str(exc), "", "", [], []
    except Exception:
        return "No se pudo completar la consulta. Revisa la configuración local del asistente.", "", "", [], []


if __name__ == "__main__":
    app.run(debug=False, host="127.0.0.1", port=int(os.environ.get("DASHBOARD_PORT", "8050")))
