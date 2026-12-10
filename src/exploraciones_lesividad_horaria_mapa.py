"""Exploraciones de lesividad, ciclo semanal/horario y contexto de paneles.

Unidad accidente: todas las filas persona con el mismo expediente y fecha.
El mapa usa solo el esquema moderno, que contiene coordenadas del accidente.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "reports" / "lesividad_horaria_mapa"
ACCIDENTS = DATA / "accidentes_combinados.csv"
PANELS = DATA / "paneles_informacion_combinados.csv"
OUT.mkdir(parents=True, exist_ok=True)
WEEKDAYS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
LES_ORDER = [
    "Sin asistencia sanitaria", "Asistencia sanitaria sólo en el lugar del accidente",
    "Asistencia sanitaria inmediata en centro de salud o mutua", "Atención en urgencias sin posterior ingreso",
    "Asistencia sanitaria ambulatoria con posterioridad", "Ingreso inferior o igual a 24 horas",
    "Ingreso superior a 24 horas", "Fallecido 24 horas", "Se desconoce", "Sin dato",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def utm30_to_lonlat(easting: np.ndarray, northing: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Inverse UTM zone 30N on WGS84; validated against panel paired coordinates."""
    a, ecc_sq, k0 = 6378137.0, 0.00669438, 0.9996
    ecc_prime_sq = ecc_sq / (1 - ecc_sq)
    x = easting - 500000.0
    m = northing / k0
    mu = m / (a * (1 - ecc_sq / 4 - 3 * ecc_sq**2 / 64 - 5 * ecc_sq**3 / 256))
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
    r1 = a * (1 - ecc_sq) / (1 - ecc_sq * sin_fp**2)**1.5
    d = x / (n1 * k0)
    lat = fp - (n1 * np.tan(fp) / r1) * (
        d**2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * ecc_prime_sq) * d**4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * ecc_prime_sq - 3 * c1**2) * d**6 / 720
    )
    lon0 = math.radians(-3.0)  # UTM zone 30 central meridian
    lon = lon0 + (
        d - (1 + 2 * t1 + c1) * d**3 / 6
        + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * ecc_prime_sq + 24 * t1**2) * d**5 / 120
    ) / cos_fp
    return np.degrees(lon), np.degrees(lat)


def clean_category(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.strip().replace("", "Sin dato")


def panel_table() -> tuple[pd.DataFrame, dict]:
    p = pd.read_csv(PANELS, dtype=str, encoding="utf-8-sig")
    for c in ["utm_x", "utm_y", "longitud", "latitud"]:
        p[c] = pd.to_numeric(p[c], errors="coerce")
    p = p.dropna(subset=["id", "utm_x", "utm_y", "longitud", "latitud"])
    check_lon, check_lat = utm30_to_lonlat(p.utm_x.to_numpy(), p.utm_y.to_numpy())
    err_m = np.sqrt(((check_lon - p.longitud.to_numpy()) * 84000)**2 + ((check_lat - p.latitud.to_numpy()) * 111000)**2)
    max_err = float(np.nanmax(err_m))
    median_err = float(np.nanmedian(err_m))
    if max_err > 20:
        raise ValueError(f"La transformación UTM zona 30 no concuerda con coordenadas de panel; error máximo {max_err:.1f} m")
    # The integrated file has one row per panel phase. Collapse phases for the map hover.
    records = []
    for panel_id, g in p.groupby("id", sort=False):
        first = g.iloc[0]
        messages = []
        for _, row in g.iterrows():
            pieces = [f"Fase {row.get('numero_fase') or '?'}"]
            for field, label in [("topologia_fase", "topología"), ("simbolos_fase", "símbolos"), ("texto_fase", "texto")]:
                v = str(row.get(field) or "").strip()
                if v and v.lower() != "nan":
                    pieces.append(f"{label}: {v}")
            messages.append(" · ".join(pieces))
        records.append({
            "id": panel_id, "nombre": first.get("nombre"), "utm_x": first.utm_x, "utm_y": first.utm_y,
            "lon": first.longitud, "lat": first.latitud,
            "descripcion": first.get("descripcion_panel") or "Sin descripción",
            "tipo_soporte": first.get("tipo_soporte") or "Sin dato",
            "mensajes": "\n".join(dict.fromkeys(messages)) or "No hay mensajes/fases documentados",
            "n_fases": int(g.numero_fase.nunique()),
        })
    return pd.DataFrame(records), {"paneles_unicos_con_coordenadas": len(records), "validacion_crs": "UTM zona 30N/WGS84 frente a longitud/latitud del fichero de paneles", "error_mediano_m": median_err, "error_maximo_m": max_err}


def load_accidents() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    columns = ["fecha", "FECHA", "hora", "RANGO HORARIO", "DIA SEMANA", "num_expediente", "Nº PARTE", "lesividad", "tipo_persona", "tipo_vehiculo", "coordenada_x_utm", "coordenada_y_utm"]
    df = pd.read_csv(ACCIDENTS, sep=";", encoding="utf-8-sig", dtype=str, usecols=columns, low_memory=False)
    old = df.FECHA.fillna("").str.strip().ne("")
    date_text = df.FECHA.where(old, df.fecha)
    df["fecha_dt"] = pd.to_datetime(date_text, dayfirst=True, errors="coerce")
    df["anio"] = df.fecha_dt.dt.year
    df["esquema"] = np.where(old, "2010–2018", "2019–2026 (parcial)")
    df["expediente"] = df["Nº PARTE"].where(old, df.num_expediente).fillna("").str.strip()
    df["lesividad_cat"] = clean_category(df.lesividad)
    df["persona_cat"] = clean_category(df.tipo_persona)
    df["vehiculo_cat"] = clean_category(df.tipo_vehiculo)
    df["dia_semana"] = df.fecha_dt.dt.dayofweek
    # Time-of-day is harmonized as an hour bin: modern exact time; historical source range.
    modern_h = pd.to_numeric(df.hora.fillna("").str.extract(r"^\s*(\d{1,2})")[0], errors="coerce")
    historical_h = pd.to_numeric(df["RANGO HORARIO"].fillna("").str.extract(r"(?i)(?:DE\s*)?(\d{1,2})\s*:")[0], errors="coerce")
    df["hora_num"] = modern_h.where(~old, historical_h)
    x = pd.to_numeric(df.coordenada_x_utm.str.replace(",", ".", regex=False), errors="coerce")
    y = pd.to_numeric(df.coordenada_y_utm.str.replace(",", ".", regex=False), errors="coerce")
    df["x"], df["y"] = x, y
    # Only modern schema includes coordinates; retain valid Madrid UTM points and exclude null-island placeholders.
    coord_valid = (~old) & x.between(400000, 500000) & y.between(4400000, 4550000) & ~((x == 0) & (y == 0))
    df["coord_valid"] = coord_valid
    info = {
        "filas": len(df), "filas_esquema_historico": int(old.sum()), "filas_esquema_moderno": int((~old).sum()),
        "coordenadas_modernas_validas": int(coord_valid.sum()),
        "filas_modernas_sin_coordenadas_validas": int((~old & ~coord_valid).sum()),
        "fechas_invalidas": int(df.fecha_dt.isna().sum()),
        "claves_expediente_vacias": int(df.expediente.eq("").sum()),
    }
    # Group by year + case key. For hourly profile, retain one hour per event if consistent.
    group_cols = ["anio", "expediente"]
    grouped = df.groupby(group_cols, sort=False, dropna=False).agg(
        fecha_dt=("fecha_dt", "first"), esquema=("esquema", "first"), dia_semana=("dia_semana", "first"),
        hora_num=("hora_num", "first"), n_horas=("hora_num", "nunique"),
        filas_persona=("expediente", "size"),
        x=("x", "median"), y=("y", "median"),
        n_coord_valid=("coord_valid", "sum"),
    ).reset_index()
    info["accidentes_expediente_año"] = len(grouped)
    info["expedientes_con_varias_horas"] = int((grouped.n_horas > 1).sum())
    info["accidentes_sin_hora"] = int(grouped.hora_num.isna().sum())
    info["accidentes_con_coordenadas"] = int(grouped.x.notna().sum())
    return df, grouped, info


def make_lesivity(df: pd.DataFrame, g: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, go.Figure, go.Figure]:
    old = df.FECHA.fillna("").str.strip().ne("")
    modern_person = df.loc[~old, ["anio", "expediente", "lesividad_cat", "persona_cat"]].copy()
    counts = modern_person.groupby("lesividad_cat").size().reindex(LES_ORDER, fill_value=0).rename("filas_persona").reset_index()
    counts["porcentaje"] = 100 * counts.filas_persona / len(modern_person)
    counts.to_csv(OUT / "lesividad_por_categoria_persona.csv", index=False, encoding="utf-8-sig")

    cross = modern_person.groupby(["persona_cat", "lesividad_cat"], observed=True).size().rename("filas_persona").reset_index()
    cross["porcentaje_dentro_rol"] = 100 * cross.filas_persona / cross.groupby("persona_cat").filas_persona.transform("sum")
    cross.to_csv(OUT / "lesividad_por_rol.csv", index=False, encoding="utf-8-sig")

    # At the case-role grain, count whether at least one person of that role has no lesion value.
    # Person-level records within an accident are not independent; this is a descriptive cross-check.
    case_role = modern_person[["anio", "expediente", "persona_cat", "lesividad_cat"]].drop_duplicates()
    case_role["tiene_lesividad_ausente"] = case_role.lesividad_cat.eq("Sin dato")
    case_role = case_role.groupby(["anio", "expediente", "persona_cat"], observed=True).agg(
        alguna_ausencia_en_rol=("tiene_lesividad_ausente", "max")
    ).reset_index()
    role_incident = case_role.groupby("persona_cat", observed=True).agg(
        accidentes_con_rol=("expediente", "size"),
        accidentes_con_ausencia_en_rol=("alguna_ausencia_en_rol", "sum"),
    ).reset_index()
    role_incident["porcentaje_accidentes_con_ausencia_en_rol"] = 100 * role_incident.accidentes_con_ausencia_en_rol / role_incident.accidentes_con_rol
    role_incident.to_csv(OUT / "ausencia_lesividad_por_rol_accidente.csv", index=False, encoding="utf-8-sig")

    # Categories are non-exclusive at accident level: one accident can have several outcomes.
    case_cats = modern_person[["anio", "expediente", "lesividad_cat"]].drop_duplicates()
    case_den = g.loc[g.esquema.str.startswith("2019"), ["anio", "expediente"]].drop_duplicates()
    inc_counts = case_cats.groupby("lesividad_cat").size().reindex(LES_ORDER, fill_value=0).rename("accidentes_con_al_menos_una_persona").reset_index()
    inc_counts = inc_counts.rename(columns={"lesividad_cat": "categoria_lesividad"})
    inc_counts["porcentaje_accidentes_modernos"] = 100 * inc_counts.accidentes_con_al_menos_una_persona / len(case_den)
    inc_counts.to_csv(OUT / "accidentes_con_personas_por_lesividad.csv", index=False, encoding="utf-8-sig")

    fig1 = go.Figure(go.Bar(x=counts.lesividad_cat, y=counts.porcentaje, marker_color="#507da1",
        customdata=counts.filas_persona, hovertemplate="%{x}<br>%{y:.2f}% de filas persona<br>Filas: %{customdata:,}<extra></extra>"))
    fig1.update_layout(title="Lesividad registrada por persona (esquema 2019–2026)", xaxis_title="Categoría registrada (incluye Sin dato)", yaxis_title="Porcentaje de filas persona", template="plotly_white")

    role_sizes = modern_person.persona_cat.value_counts()
    roles = [x for x, n in role_sizes.items() if n >= 500 and x != "Sin dato"]
    matrix = cross.pivot(index="persona_cat", columns="lesividad_cat", values="porcentaje_dentro_rol").reindex(index=roles, columns=LES_ORDER).fillna(0)
    n_matrix = cross.pivot(index="persona_cat", columns="lesividad_cat", values="filas_persona").reindex(index=roles, columns=LES_ORDER).fillna(0)
    fig2 = go.Figure(go.Heatmap(z=matrix.to_numpy(), x=matrix.columns, y=matrix.index, customdata=n_matrix.to_numpy(), colorscale="Blues", zmin=0,
        colorbar_title="% dentro rol", hovertemplate="Rol %{y}<br>Lesividad: %{x}<br>% dentro del rol: %{z:.2f}<br>Filas persona: %{customdata:,.0f}<extra></extra>"))
    fig2.update_layout(title="Composición de lesividad dentro de cada tipo de persona", xaxis_title="Lesividad", yaxis_title="Tipo de persona", template="plotly_white")
    return counts, cross, inc_counts, fig1, fig2


def make_hourly(g: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, go.Figure]:
    x = g[g.hora_num.between(0, 23) & g.dia_semana.between(0, 6)].copy()
    x["hora_num"] = x.hora_num.astype(int)
    outputs = []
    fig = make_subplots(rows=1, cols=2, subplot_titles=("2010–2018 · rango horario del fichero", "2019–2026 parcial · hora del expediente"))
    for col, (label, mask) in enumerate([
        ("2010–2018", x.esquema.eq("2010–2018")),
        ("2019–2026 parcial", x.esquema.ne("2010–2018")),
    ], start=1):
        part = x[mask].copy()
        date_min, date_max = part.fecha_dt.min().normalize(), part.fecha_dt.max().normalize()
        day_den = pd.Series(pd.date_range(date_min, date_max, freq="D").dayofweek).value_counts().reindex(range(7), fill_value=0)
        counts = part.groupby(["dia_semana", "hora_num"]).size().rename("accidentes").reset_index()
        counts["dias_disponibles"] = counts.dia_semana.map(day_den)
        counts["media_accidentes_por_dia_semana_hora"] = counts.accidentes / counts.dias_disponibles
        counts["periodo"] = label
        outputs.append(counts)
        mat = counts.pivot(index="dia_semana", columns="hora_num", values="media_accidentes_por_dia_semana_hora").reindex(index=range(7), columns=range(24)).fillna(0)
        fig.add_trace(go.Heatmap(z=mat.to_numpy(), x=list(range(24)), y=WEEKDAYS, colorscale="YlOrRd", colorbar_title="Accidentes/día", showscale=(col == 2),
            hovertemplate="%{y}, hora %{x}:00<br>Media accidentes/día de ese día de semana: %{z:.2f}<extra></extra>"), row=1, col=col)
    fig.update_xaxes(title_text="Hora de inicio de franja", dtick=2)
    fig.update_yaxes(title_text="Día de la semana")
    fig.update_layout(title="Perfil horario semanal: media descriptiva por día calendario disponible", template="plotly_white", height=600)
    hourly = pd.concat(outputs, ignore_index=True)
    hourly.to_csv(OUT / "accidentes_por_dia_semana_hora.csv", index=False, encoding="utf-8-sig")
    return x, hourly, fig


def make_map(g: pd.DataFrame, p: pd.DataFrame, crs_validation: dict) -> tuple[go.Figure, go.Figure, pd.DataFrame, dict]:
    geo = g[g.x.between(400000, 500000) & g.y.between(4400000, 4550000)].copy()
    # Remove any remaining coordinate placeholders / obvious invalid values; retain only supported modern coordinates.
    geo = geo[geo.esquema.str.startswith("2019") & ~((geo.x == 0) & (geo.y == 0))].copy()
    geo["cell_x"] = (geo.x // 300).astype(int)
    geo["cell_y"] = (geo.y // 300).astype(int)
    cells = geo.groupby(["cell_x", "cell_y"], as_index=False).agg(accidentes=("expediente", "size"), x=("x", "mean"), y=("y", "mean"))
    cells["lon"], cells["lat"] = utm30_to_lonlat(cells.x.to_numpy(), cells.y.to_numpy())
    cells.to_csv(OUT / "densidad_espacial_celdas_300m.csv", index=False, encoding="utf-8-sig")
    panel_xy = p[["utm_x", "utm_y"]].to_numpy(dtype=float)
    event_xy = geo[["x", "y"]].to_numpy(dtype=float)
    nearest = np.empty(len(event_xy), dtype=float)
    for start in range(0, len(event_xy), 15000):
        block = event_xy[start:start + 15000]
        delta = block[:, None, :] - panel_xy[None, :, :]
        nearest[start:start + len(block)] = np.sqrt(np.sum(delta * delta, axis=2)).min(axis=1)
    geo["distancia_panel_mas_cercano_m"] = nearest
    geo[["anio", "distancia_panel_mas_cercano_m"]].to_csv(OUT / "distancia_panel_mas_cercano_por_accidente.csv", index=False, encoding="utf-8-sig")
    edges = [0, 100, 250, 500, 1000, np.inf]
    labels = ["0–<100 m", "100–<250 m", "250–<500 m", "500–<1.000 m", "≥1.000 m"]
    geo["banda_distancia_panel"] = pd.cut(geo.distancia_panel_mas_cercano_m, bins=edges, labels=labels, right=False, include_lowest=True)
    distance_summary = geo.groupby("banda_distancia_panel", observed=False).size().reindex(labels, fill_value=0).rename("accidentes").reset_index()
    distance_summary["porcentaje"] = 100 * distance_summary.accidentes / len(geo)
    distance_summary.to_csv(OUT / "accidentes_por_distancia_a_panel.csv", index=False, encoding="utf-8-sig")
    panel_custom = np.column_stack([p.nombre, p.descripcion, p.mensajes, p.n_fases.astype(str)])
    fig = go.Figure()
    fig.add_trace(go.Scattermapbox(lon=cells.lon, lat=cells.lat, mode="markers", name="Accidentes (celdas 300 m)",
        marker={"size": 8, "color": cells.accidentes, "colorscale": "Viridis", "opacity": 0.72, "showscale": True, "colorbar": {"title": "Accidentes"}},
        customdata=np.column_stack([cells.accidentes, cells.cell_x, cells.cell_y]),
        hovertemplate="Celda UTM 300×300 m<br>Accidentes agrupados por expediente: %{customdata[0]}<extra></extra>"))
    fig.add_trace(go.Scattermapbox(lon=p.lon, lat=p.lat, mode="markers", name="Paneles informativos",
        marker={"size": 13, "color": "#d62728", "symbol": "diamond", "opacity": 0.95}, customdata=panel_custom,
        hovertemplate="Panel %{customdata[0]}<br>%{customdata[1]}<br>Fases registradas: %{customdata[3]}<br>%{customdata[2]}<extra></extra>"))
    fig.update_layout(title="Accidentes registrados y paneles informativos · solo coordenadas disponibles (2019–2026)",
        mapbox={"style": "open-street-map", "center": {"lat": float(cells.lat.median()), "lon": float(cells.lon.median())}, "zoom": 10},
        template="plotly_white", height=750, legend={"orientation": "h", "y": 1.02},
        margin={"l": 0, "r": 0, "t": 80, "b": 0},
        annotations=[{"text": "Celdas agregadas de 300 m; puntos rojos = paneles. Los mensajes son configuración estática, no necesariamente vigente en la fecha de cada accidente.", "xref": "paper", "yref": "paper", "x": 0, "y": -0.04, "showarrow": False, "align": "left"}])
    fig_distance = go.Figure(go.Histogram(x=geo.distancia_panel_mas_cercano_m, nbinsx=60, marker_color="#507da1",
        hovertemplate="Distancia al panel más cercano: %{x:.0f} m<br>Accidentes: %{y}<extra></extra>"))
    fig_distance.update_layout(title="Distancia de cada accidente mapeado al panel más cercano", xaxis_title="Distancia en UTM (m)", yaxis_title="Accidentes agrupados por expediente", template="plotly_white")
    meta = {**crs_validation, "accidentes_modernos_con_coordenada_y_expediente": len(geo), "celdas_300m_con_registros": len(cells),
            "accidentes_en_celdas": int(cells.accidentes.sum()), "tamaño_celda_m": 300,
            "años_mapa": [int(geo.anio.min()), int(geo.anio.max())],
            "distancia_panel_mas_cercano_mediana_m": float(geo.distancia_panel_mas_cercano_m.median()),
            "distancia_panel_mas_cercano_p90_m": float(geo.distancia_panel_mas_cercano_m.quantile(.9)),
            "accidentes_hasta_250m_panel": int((geo.distancia_panel_mas_cercano_m < 250).sum()),
            "accidentes_hasta_250m_panel_pct": float(100 * (geo.distancia_panel_mas_cercano_m < 250).mean()),
            "coordenadas_antiguas_disponibles": False,
            "limitacion": "Mapa y distancias son descriptivos; bandas de distancia son referencias exploratorias, no radios de influencia ni evidencia de ayuda/distracción."}
    return fig, fig_distance, cells, meta


def write_html(path: Path, title: str, note: str, figures: list[tuple[str, go.Figure]]) -> None:
    parts = [f"<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'><title>{title}</title><style>body{{font-family:Arial,sans-serif;max-width:1600px;margin:28px auto;padding:0 20px;color:#203448}}.note{{background:#f1f5f8;padding:14px;border-left:4px solid #507da1}}</style></head><body>", f"<h1>{title}</h1><p class='note'>{note}</p>"]
    for i, (heading, fig) in enumerate(figures):
        parts += [f"<h2>{heading}</h2>", pio.to_html(fig, full_html=False, include_plotlyjs="cdn" if i == 0 else False, config={"responsive": True})]
    parts.append("</body></html>")
    path.write_text("\n".join(parts), encoding="utf-8")


def save_static_images(counts: pd.DataFrame, cross: pd.DataFrame, hourly: pd.DataFrame,
                       cells: pd.DataFrame, panels: pd.DataFrame, geo: pd.DataFrame) -> None:
    """PNG fallbacks open without Plotly/CDN or map-tile access."""
    short = {
        "Sin asistencia sanitaria": "Sin asistencia",
        "Asistencia sanitaria sólo en el lugar del accidente": "Asistencia en el lugar",
        "Asistencia sanitaria inmediata en centro de salud o mutua": "Centro de salud/mutua",
        "Atención en urgencias sin posterior ingreso": "Urgencias, sin ingreso",
        "Asistencia sanitaria ambulatoria con posterioridad": "Ambulatoria posterior",
        "Ingreso inferior o igual a 24 horas": "Ingreso ≤24 h",
        "Ingreso superior a 24 horas": "Ingreso >24 h",
        "Fallecido 24 horas": "Fallecido 24 h",
        "Se desconoce": "Se desconoce", "Sin dato": "Sin dato",
    }
    ordered = counts.sort_values("porcentaje")
    fig, ax = plt.subplots(figsize=(11, 6.5), constrained_layout=True)
    bars = ax.barh([short.get(x, x) for x in ordered.lesividad_cat], ordered.porcentaje, color="#477b9e")
    ax.bar_label(bars, fmt="%.1f%%", padding=3, fontsize=9)
    ax.set_title("Lesividad registrada por persona · esquema moderno")
    ax.set_xlabel("Porcentaje de filas persona")
    ax.set_ylabel("Categoría; ‘Sin dato’ se conserva")
    ax.set_xlim(0, float(ordered.porcentaje.max()) * 1.15)
    ax.grid(axis="x", alpha=.2)
    fig.savefig(OUT / "lesividad_por_categoria.png", dpi=160)
    plt.close(fig)

    role_sizes = cross.groupby("persona_cat").filas_persona.sum()
    roles = [r for r in role_sizes[role_sizes >= 500].index if r != "Sin dato"]
    matrix = cross[cross.persona_cat.isin(roles)].pivot(index="persona_cat", columns="lesividad_cat", values="porcentaje_dentro_rol").reindex(index=roles, columns=LES_ORDER).fillna(0)
    fig, ax = plt.subplots(figsize=(15, 5), constrained_layout=True)
    im = ax.imshow(matrix.to_numpy(), aspect="auto", cmap="Blues", vmin=0)
    ax.set_xticks(range(len(LES_ORDER)), [short.get(x, x) for x in LES_ORDER], rotation=40, ha="right")
    ax.set_yticks(range(len(roles)), roles)
    ax.set_title("Composición porcentual de lesividad dentro del tipo de persona")
    ax.set_xlabel("Categoría registrada")
    ax.set_ylabel("Tipo de persona (grupos con n ≥ 500)")
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            ax.text(j, i, f"{matrix.iat[i, j]:.1f}", ha="center", va="center", fontsize=7,
                    color="white" if matrix.iat[i, j] > matrix.to_numpy().max() * .55 else "#172b3a")
    fig.colorbar(im, ax=ax, label="Porcentaje dentro del rol")
    fig.savefig(OUT / "lesividad_por_rol.png", dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(15, 5.6), constrained_layout=True)
    for ax, period in zip(axes, ["2010–2018", "2019–2026 parcial"]):
        part = hourly[hourly.periodo.eq(period)]
        mat = part.pivot(index="dia_semana", columns="hora_num", values="media_accidentes_por_dia_semana_hora").reindex(index=range(7), columns=range(24)).fillna(0)
        im = ax.imshow(mat.to_numpy(), aspect="auto", cmap="YlOrRd")
        ax.set_title(period)
        ax.set_xticks(range(0, 24, 2), [f"{h:02d}:00" for h in range(0, 24, 2)], rotation=45, ha="right")
        ax.set_yticks(range(7), WEEKDAYS)
        ax.set_xlabel("Hora (inicio de franja)")
        ax.set_ylabel("Día de semana")
    fig.suptitle("Media de accidentes expediente-año por día calendario y hora")
    fig.colorbar(im, ax=axes, label="Accidentes por día de semana")
    fig.savefig(OUT / "patron_horario_semanal.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 9), constrained_layout=True)
    dots = ax.scatter(cells.lon, cells.lat, c=cells.accidentes, cmap="viridis", s=18, alpha=.76, linewidths=0)
    ax.scatter(panels.lon, panels.lat, marker="^", s=38, c="#d62728", edgecolors="white", linewidths=.5, label="Panel informativo (83)", zorder=4)
    fig.colorbar(dots, ax=ax, label="Accidentes agrupados · celda 300 m")
    ax.set_title("Accidentes y paneles informativos · coordenadas geográficas")
    ax.set_xlabel("Longitud")
    ax.set_ylabel("Latitud")
    ax.legend(loc="upper left")
    ax.grid(alpha=.15)
    ax.set_aspect(1 / np.cos(np.radians(float(cells.lat.mean()))))
    ax.text(.01, -.09, "2019–agosto 2026. Vista estática sin mapa base; colores muestran concentración, no riesgo ni efecto del panel.", transform=ax.transAxes, fontsize=9)
    fig.savefig(OUT / "mapa_accidentes_paneles.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 5), constrained_layout=True)
    ax.hist(geo.distancia_panel_mas_cercano_m, bins=60, color="#477b9e", edgecolor="white")
    ax.axvline(float(geo.distancia_panel_mas_cercano_m.median()), color="#d62728", linestyle="--", label=f"Mediana: {geo.distancia_panel_mas_cercano_m.median():.0f} m")
    ax.set_title("Distancia del accidente al panel más cercano")
    ax.set_xlabel("Distancia (m)")
    ax.set_ylabel("Accidentes agrupados")
    ax.legend()
    ax.grid(axis="y", alpha=.2)
    fig.savefig(OUT / "distancia_panel_mas_cercano.png", dpi=160)
    plt.close(fig)


def main() -> None:
    print("Cargando y agrupando expedientes…", flush=True)
    df, g, data_meta = load_accidents()
    print(f"Expedientes agrupados: {len(g):,}", flush=True)
    panels, crs_meta = panel_table()
    print(f"Validación de coordenadas de paneles: {crs_meta}", flush=True)
    counts, cross, inc_counts, fig_les, fig_role = make_lesivity(df, g)
    print("Lesividad resumida", flush=True)
    hourly_rows, hourly, fig_hour = make_hourly(g)
    print("Perfil horario resumido", flush=True)
    fig_map, fig_distance, cells, map_meta = make_map(g, panels, crs_meta)
    geo = pd.read_csv(OUT / "distancia_panel_mas_cercano_por_accidente.csv")
    # Reattach distance to aggregated accidents by row order: make_map writes the same filtered order.
    # Coordinates are projected only for display, and the image is a no-tile fallback.
    map_acc = g[g.x.between(400000, 500000) & g.y.between(4400000, 4550000)].copy()
    map_acc = map_acc[map_acc.esquema.str.startswith("2019") & ~((map_acc.x == 0) & (map_acc.y == 0))].copy()
    geo["x"], geo["y"] = map_acc.x.to_numpy(), map_acc.y.to_numpy()
    geo["distancia_panel_mas_cercano_m"] = pd.read_csv(OUT / "distancia_panel_mas_cercano_por_accidente.csv").distancia_panel_mas_cercano_m.to_numpy()
    save_static_images(counts, cross, hourly, cells, panels, geo)
    print("Mapa agregado", flush=True)
    write_html(OUT / "lesividad_plotly.html", "Exploración de lesividad registrada",
        "Se muestran categorías tal como aparecen en el esquema 2019–2026. ‘Sin dato’ se conserva explícitamente. La gravedad no se recodifica porque el proyecto no ha definido qué categorías deben considerarse graves.",
        [("Distribución por personas", fig_les), ("Comparación porcentual dentro de tipo de persona", fig_role)])
    write_html(OUT / "patron_horario_semanal_plotly.html", "Accidentes por día de la semana y hora",
        "Cada expediente-año cuenta una vez. En 2010–2018 se usa la hora de inicio de RANGO HORARIO; desde 2019 se usa la hora de ‘hora’. Los periodos se presentan separados por el cambio de esquema.", [("Media por día calendario y día de semana", fig_hour)])
    write_html(OUT / "mapa_accidentes_paneles_plotly.html", "Mapa descriptivo de accidentes y paneles informativos",
        "La capa de accidentes usa solo el esquema moderno con coordenadas disponibles (2019–2026). Los paneles muestran ubicación y texto/fases configuradas. La coincidencia espacial no prueba que los paneles ayuden o distraigan.", [("Concentración de accidentes y ubicación de paneles", fig_map), ("Distancia al panel más cercano", fig_distance)])
    summary = {
        "sha256_accidentes": sha256(ACCIDENTS), "sha256_paneles": sha256(PANELS), **data_meta,
        **{f"mapa_{k}": v for k, v in map_meta.items()},
        "filas_persona_esquema_moderno_lesividad": int(counts.filas_persona.sum()),
        "lesividad_ausente_filas_persona": int(counts.loc[counts.lesividad_cat.eq("Sin dato"), "filas_persona"].sum()),
        "lesividad_ausente_pct": float(counts.loc[counts.lesividad_cat.eq("Sin dato"), "porcentaje"].iloc[0]),
        "accidentes_hora_dia": int(len(hourly_rows)), "accidentes_con_hora": int(hourly_rows.shape[0]),
        "discrepancias_hora_por_expediente": int(data_meta["expedientes_con_varias_horas"]),
    }
    (OUT / "metadatos_exploraciones.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("LESIVITY\n", counts.to_string(index=False))
    print("LESIVITY BY ROLE\n", cross.to_string(index=False))
    print("ACCIDENTS BY LESIVITY\n", inc_counts.to_string(index=False))
    print("HOURLY\n", hourly.groupby("periodo").agg(accidentes=("accidentes", "sum"), celdas=("hora_num", "size")).to_string())


if __name__ == "__main__":
    main()
