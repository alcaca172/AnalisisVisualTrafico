"""Snap grouped accident locations to OSM road segments and map road volumes.

Input road network is the public Geofabrik/OpenStreetMap Madrid GeoPackage.
Accident points are never sent to external services. Counts are descriptive.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import struct
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from matplotlib.collections import LineCollection
from shapely import from_wkb, get_coordinates, points
from shapely.geometry import LineString, MultiLineString, box
from shapely.ops import substring, transform as geom_transform
from shapely.strtree import STRtree

from exploraciones_lesividad_horaria_mapa import utm30_to_lonlat

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "reports" / "lesividad_horaria_mapa"
OSM = OUT / "fuente_osm" / "madrid-261031-free.gpkg"
ROAD_CACHE = OUT / "tramos_osm_geometry.npz"
ROAD_META_CACHE = OUT / "tramos_osm_metadata.csv"
ACCIDENTS = DATA / "accidentes_combinados.csv"
PANELS = DATA / "paneles_informacion_combinados.csv"
ROAD_LAYER = "gis_osm_roads_free"
ROAD_CLASSES = {
    "motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
    "secondary", "secondary_link", "tertiary", "tertiary_link", "residential",
    "living_street", "unclassified", "service", "busway", "road",
}
SEGMENT_METERS = 100.0
SNAP_TOLERANCE_METERS = 30.0


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def lonlat_to_utm30(lon, lat):
    lon = np.asarray(lon, dtype=float)
    lat = np.asarray(lat, dtype=float)
    a, ecc_sq, k0 = 6378137.0, 0.00669438, 0.9996
    ecc_prime_sq = ecc_sq / (1 - ecc_sq)
    phi, lam = np.radians(lat), np.radians(lon)
    lam0 = math.radians(-3.0)
    n = a / np.sqrt(1 - ecc_sq * np.sin(phi)**2)
    t = np.tan(phi)**2
    c = ecc_prime_sq * np.cos(phi)**2
    aa = np.cos(phi) * (lam - lam0)
    m = a * ((1 - ecc_sq / 4 - 3 * ecc_sq**2 / 64 - 5 * ecc_sq**3 / 256) * phi
             - (3 * ecc_sq / 8 + 3 * ecc_sq**2 / 32 + 45 * ecc_sq**3 / 1024) * np.sin(2 * phi)
             + (15 * ecc_sq**2 / 256 + 45 * ecc_sq**3 / 1024) * np.sin(4 * phi)
             - (35 * ecc_sq**3 / 3072) * np.sin(6 * phi))
    east = 500000 + k0 * n * (aa + (1 - t + c) * aa**3 / 6 + (5 - 18*t + t**2 + 72*c - 58*ecc_prime_sq) * aa**5 / 120)
    north = k0 * (m + n * np.tan(phi) * (aa**2 / 2 + (5 - t + 9*c + 4*c**2) * aa**4 / 24
                 + (61 - 58*t + t**2 + 600*c - 330*ecc_prime_sq) * aa**6 / 720))
    return east, north


def project_geom(geom):
    def convert(x, y, z=None):
        xx, yy = lonlat_to_utm30(x, y)
        return (xx, yy) if z is None else (xx, yy, z)
    return geom_transform(convert, geom)


def unproject_line(line: LineString) -> np.ndarray:
    coords = np.asarray(line.coords, dtype=float)
    lon, lat = utm30_to_lonlat(coords[:, 0], coords[:, 1])
    return np.column_stack([lon, lat])


def accident_cases() -> tuple[pd.DataFrame, dict]:
    cols = ["fecha", "FECHA", "num_expediente", "Nº PARTE", "coordenada_x_utm", "coordenada_y_utm"]
    df = pd.read_csv(ACCIDENTS, sep=";", encoding="utf-8-sig", dtype=str, usecols=cols, low_memory=False)
    old = df.FECHA.fillna("").str.strip().ne("")
    dates = pd.to_datetime(df.FECHA.where(old, df.fecha), dayfirst=True, errors="coerce")
    df["anio"] = dates.dt.year
    df["esquema_moderno"] = ~old
    df["expediente"] = df["Nº PARTE"].where(old, df.num_expediente).fillna("").str.strip()
    df["x"] = pd.to_numeric(df.coordenada_x_utm.str.replace(",", ".", regex=False), errors="coerce")
    df["y"] = pd.to_numeric(df.coordenada_y_utm.str.replace(",", ".", regex=False), errors="coerce")
    modern = df[df.esquema_moderno].copy()
    grouped = modern.groupby(["anio", "expediente"], as_index=False, sort=False).agg(x=("x", "median"), y=("y", "median"), filas_persona=("expediente", "size"))
    good = grouped.x.between(400000, 500000) & grouped.y.between(4400000, 4550000)
    invalid_groups = int((~good).sum())
    grouped = grouped.loc[good].reset_index(drop=True)
    grouped["lon"], grouped["lat"] = utm30_to_lonlat(grouped.x.to_numpy(), grouped.y.to_numpy())
    meta = {
        "expedientes_modernos": int(len(modern.groupby(["anio", "expediente"]))),
        "accidentes_modernos_con_coordenada_valida": int(len(grouped)),
        "accidentes_modernos_sin_coordenada_valida": invalid_groups,
        "filas_modernas": int(len(modern)),
        "periodo": [int(grouped.anio.min()), int(grouped.anio.max())],
        "hash_accidentes": sha256(ACCIDENTS),
    }
    return grouped, meta


def panel_points() -> pd.DataFrame:
    p = pd.read_csv(PANELS, dtype=str, encoding="utf-8-sig")
    for c in ["utm_x", "utm_y", "longitud", "latitud"]:
        p[c] = pd.to_numeric(p[c], errors="coerce")
    p = p.dropna(subset=["id", "utm_x", "utm_y", "longitud", "latitud"])
    records = []
    for panel_id, g in p.groupby("id", sort=False):
        r = g.iloc[0]
        messages = []
        for _, row in g.iterrows():
            parts = [f"Fase {row.get('numero_fase') or '?'}"]
            for col, label in [("topologia_fase", "topología"), ("simbolos_fase", "símbolos"), ("texto_fase", "texto")]:
                val = str(row.get(col) or "").strip()
                if val and val.lower() != "nan":
                    parts.append(f"{label}: {val}")
            messages.append(" · ".join(parts))
        records.append({"id": panel_id, "nombre": r.get("nombre"), "lon": r.longitud, "lat": r.latitud,
                        "x": r.utm_x, "y": r.utm_y, "descripcion": r.get("descripcion_panel") or "Sin descripción",
                        "mensajes": "\n".join(dict.fromkeys(messages)) or "Sin mensajes documentados"})
    return pd.DataFrame(records)


def gpkg_wkb(blob: bytes) -> bytes:
    if blob[:2] != b"GP":
        raise ValueError("Geometría sin cabecera GeoPackage")
    flags = blob[3]
    endian = "<" if flags & 1 else ">"
    envelope_code = (flags >> 1) & 0b111
    envelope_bytes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}.get(envelope_code)
    if envelope_bytes is None:
        raise ValueError(f"Indicador de envelope GeoPackage desconocido: {envelope_code}")
    empty = bool(flags & 0b10000000)
    return b"" if empty else blob[8 + envelope_bytes:]


def read_roads(accidents: pd.DataFrame) -> tuple[list[LineString], pd.DataFrame, dict]:
    if not OSM.exists():
        raise FileNotFoundError(f"No se encuentra el GeoPackage OSM: {OSM}")
    c = sqlite3.connect(OSM)
    lon_pad, lat_pad = .025, .02
    bounds = (accidents.lon.min() - lon_pad, accidents.lat.min() - lat_pad,
              accidents.lon.max() + lon_pad, accidents.lat.max() + lat_pad)
    rtree_name = f"rtree_{ROAD_LAYER}_geom"
    rtree_exists = c.execute("select count(*) from sqlite_master where type='table' and name=?", (rtree_name,)).fetchone()[0] > 0
    if rtree_exists:
        query = (f"select r.fid,r.geom,r.fclass,r.name,r.ref from {ROAD_LAYER} r "
                 f"join {rtree_name} q on q.id=r.fid where q.minx<=? and q.maxx>=? and q.miny<=? and q.maxy>=? and r.fclass in ({','.join('?' for _ in ROAD_CLASSES)})")
        rows = c.execute(query, (bounds[2], bounds[0], bounds[3], bounds[1], *sorted(ROAD_CLASSES)))
    else:
        query = f"select fid,geom,fclass,name,ref from {ROAD_LAYER} where fclass in ({','.join('?' for _ in ROAD_CLASSES)})"
        rows = c.execute(query, tuple(sorted(ROAD_CLASSES)))
    xbounds, ybounds = lonlat_to_utm30(np.array([bounds[0], bounds[2]]), np.array([bounds[1], bounds[3]]))
    clip = box(float(xbounds.min()), float(ybounds.min()), float(xbounds.max()), float(ybounds.max()))
    lines: list[LineString] = []
    meta_rows = []
    road_rows = 0
    for fid, blob, fclass, name, ref in rows:
        road_rows += 1
        if road_rows % 10000 == 0:
            print(f"Inspeccionadas {road_rows:,} vías del extracto…", flush=True)
        raw = gpkg_wkb(blob)
        if not raw:
            continue
        geom = project_geom(from_wkb(raw))
        if not geom.intersects(clip):
            continue
        geom = geom.intersection(clip)
        parts = list(geom.geoms) if isinstance(geom, MultiLineString) else ([geom] if isinstance(geom, LineString) else [])
        for part in parts:
            length = float(part.length)
            if length < 3:
                continue
            n = max(1, math.ceil(length / SEGMENT_METERS))
            for i in range(n):
                seg = substring(part, i * SEGMENT_METERS, min((i + 1) * SEGMENT_METERS, length))
                if not isinstance(seg, LineString) or seg.length < 1:
                    continue
                lines.append(seg)
                meta_rows.append({"fid_osm": int(fid), "clase_vial": str(fclass), "nombre_via": str(name or ""),
                                  "referencia": str(ref or ""), "longitud_segmento_m": float(seg.length)})
    c.close()
    return lines, pd.DataFrame(meta_rows), {"filas_viales_leidas_en_ventana": road_rows, "segmentos_osm_100m": len(lines),
                                            "ventana_lonlat": [float(x) for x in bounds], "filtro_clases": sorted(ROAD_CLASSES),
                                            "bbox_rtree_usado": rtree_exists}


def snap_cases(accidents: pd.DataFrame, roads: list[LineString], road_meta: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    if not roads:
        raise ValueError("El extracto no contiene tramos viales en la ventana de análisis")
    tree = STRtree(roads)
    event_x, event_y = accidents.x.to_numpy(), accidents.y.to_numpy()
    nearest_road = np.empty(len(accidents), dtype=np.int64)
    nearest_distance = np.empty(len(accidents), dtype=float)
    for start in range(0, len(accidents), 15000):
        end = min(start + 15000, len(accidents))
        pts = points(event_x[start:end], event_y[start:end])
        idx, dist = tree.query_nearest(pts, all_matches=False, return_distance=True)
        nearest_road[idx[0] + start] = idx[1]
        nearest_distance[idx[0] + start] = dist
    out = accidents[["anio", "expediente", "x", "y", "lon", "lat"]].copy()
    out["osm_segment_index"] = nearest_road
    out["distancia_road_m"] = nearest_distance
    for col in road_meta.columns:
        out[col] = road_meta.iloc[nearest_road][col].to_numpy()
    out["asignado_a_carretera"] = out.distancia_road_m.le(SNAP_TOLERANCE_METERS)
    counts = np.bincount(nearest_road[out.asignado_a_carretera.to_numpy()], minlength=len(roads))
    road_meta = road_meta.copy()
    road_meta["accidentes"] = counts
    road_meta["accidentes_por_100m"] = road_meta.accidentes / (road_meta.longitud_segmento_m / 100)
    road_meta["lonlat"] = [unproject_line(line) for line in roads]
    matched = int(out.asignado_a_carretera.sum())
    snap = {
        "accidentes_mapeados": int(len(out)), "accidentes_asignados_con_tolerancia_30m": matched,
        "porcentaje_asignado_30m": float(100 * out.asignado_a_carretera.mean()),
        "porcentaje_asignado_15m": float(100 * out.distancia_road_m.le(15).mean()),
        "porcentaje_asignado_50m": float(100 * out.distancia_road_m.le(50).mean()),
        "distancia_snap_mediana_m": float(out.distancia_road_m.median()),
        "distancia_snap_p90_m": float(out.distancia_road_m.quantile(.9)),
        "accidentes_sobre_tolerancia_30m": int((~out.asignado_a_carretera).sum()),
        "segmentos_viales_con_al_menos_un_accidente": int((road_meta.accidentes > 0).sum()),
        "asignacion_metodo": "tramo UTM de 100m más cercano; umbral de ajuste espacial 30m; conteos, no tasas de riesgo",
    }
    # Export an aggregate-only audit; never persist expedition identifiers or exact accident coordinates.
    audit = out.groupby(["anio", "asignado_a_carretera"], observed=True).agg(
        accidentes=("distancia_road_m", "size"),
        distancia_mediana_m=("distancia_road_m", "median"),
        distancia_p90_m=("distancia_road_m", lambda s: s.quantile(.9)),
    ).reset_index()
    audit.to_csv(OUT / "accidentes_asignados_a_tramos_osm.csv", index=False, encoding="utf-8-sig")
    road_meta.drop(columns="lonlat").to_csv(OUT / "volumen_accidentes_por_tramo_osm.csv", index=False, encoding="utf-8-sig")
    return out, road_meta, snap


def make_map(roads: list[LineString], road_meta: pd.DataFrame, panels: pd.DataFrame, meta: dict) -> None:
    # Accident volume is shown with a sequential blue scale; panels use green triangles.
    bins = [("1", 1, 1), ("2–5", 2, 5), ("6–20", 6, 20), (">20", 21, np.inf)]
    palette = {"1": "#bfdbfe", "2–5": "#60a5fa", "6–20": "#2563eb", ">20": "#172554"}
    major = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link", "tertiary", "tertiary_link"}
    display_mask = road_meta.accidentes.gt(0) | road_meta.clase_vial.isin(major)
    display_ids = np.flatnonzero(display_mask.to_numpy())
    meta["segmentos_viales_mostrados"] = int(len(display_ids))
    meta["segmentos_cero_volumen_contexto"] = int(road_meta.loc[display_mask & road_meta.accidentes.eq(0)].shape[0])
    base_x, base_y = [], []
    base_ids = np.flatnonzero(road_meta.clase_vial.isin(major).to_numpy())
    for idx in base_ids:
        line = roads[idx]
        xy = unproject_line(line)
        base_x.extend(xy[:, 0].tolist() + [None])
        base_y.extend(xy[:, 1].tolist() + [None])
    fig = go.Figure()
    fig.add_trace(go.Scattergl(x=base_x, y=base_y, mode="lines", line={"color": "#c5cbd0", "width": .55},
        name="Red vial (sin accidentes asignados)", hoverinfo="skip", showlegend=False))
    for label, lower, upper in bins:
        ids = np.flatnonzero((road_meta.accidentes.ge(lower) & road_meta.accidentes.le(upper)).to_numpy())
        xs, ys = [], []
        for idx in ids:
            xy = road_meta.iloc[idx].lonlat
            xs.extend(xy[:, 0].tolist() + [None])
            ys.extend(xy[:, 1].tolist() + [None])
        fig.add_trace(go.Scattergl(x=xs, y=ys, mode="lines", line={"color": palette[label], "width": 2.4},
            name=f"Accidentes por tramo de 100 m: {label}", hoverinfo="skip"))
    panel_data = np.column_stack([panels.id, panels.descripcion, panels.mensajes])
    fig.add_trace(go.Scatter(x=panels.lon, y=panels.lat, mode="markers", name="Panel informativo",
        marker={"symbol": "triangle-up", "size": 12, "color": "#16a34a", "line": {"color": "#14532d", "width": 1.5}},
        customdata=panel_data,
        hovertemplate="Panel %{customdata[0]}<br>%{customdata[1]}<br>%{customdata[2]}<extra></extra>"))
    fig.update_layout(title="Volumen de accidentes por tramo vial y paneles informativos · Madrid",
        xaxis={"title": "Longitud", "showgrid": False, "zeroline": False, "scaleanchor": "y", "scaleratio": float(np.cos(np.radians(panels.lat.mean())))},
        yaxis={"title": "Latitud", "showgrid": False, "zeroline": False},
        plot_bgcolor="#f4f6f5", paper_bgcolor="white", template="plotly_white", height=850,
        legend={"orientation": "h", "y": 1.02}, margin={"l": 30, "r": 20, "t": 90, "b": 40},
        annotations=[{"text": f"Años {meta['periodo'][0]}–{meta['periodo'][1]} (2026 hasta agosto). Ajuste a tramo más cercano ≤30 m. Conteos descriptivos; sin exposición de tráfico.", "xref": "paper", "yref": "paper", "x": 0, "y": -0.08, "showarrow": False}])
    html = pio.to_html(fig, full_html=True, include_plotlyjs=True, config={"responsive": True})
    (OUT / "mapa_volumen_vial_paneles.html").write_text(html, encoding="utf-8")

    # Standalone PNG with the same road-centered view, no tiles, browser libraries or API key.
    road_lc = []
    colors = []
    widths = []
    for i in display_ids:
        line = roads[i]
        xy = unproject_line(line)
        n = int(road_meta.iloc[i].accidentes)
        if n == 0:
            color, width = "#c8ced3", .35
        elif n == 1:
            color, width = palette["1"], 1.25
        elif n <= 5:
            color, width = palette["2–5"], 1.6
        elif n <= 20:
            color, width = palette["6–20"], 2.0
        else:
            color, width = palette[">20"], 2.5
        road_lc.append(xy)
        colors.append(color)
        widths.append(width)
    fig, ax = plt.subplots(figsize=(12, 12), constrained_layout=True)
    ax.add_collection(LineCollection(road_lc, colors=colors, linewidths=widths, alpha=.9, zorder=1))
    ax.scatter(panels.lon, panels.lat, marker="^", s=48, c="#16a34a", edgecolors="#14532d", linewidths=.8, label="Panel informativo", zorder=5)
    all_coords = np.concatenate(road_lc, axis=0)
    ax.set_xlim(float(all_coords[:, 0].min()), float(all_coords[:, 0].max()))
    ax.set_ylim(float(all_coords[:, 1].min()), float(all_coords[:, 1].max()))
    ax.set_aspect(1 / np.cos(np.radians(float(panels.lat.mean()))))
    ax.set_facecolor("#f4f6f5")
    ax.set_title("Accidentes asignados a carreteras y paneles informativos\nOpenStreetMap · 2019–agosto 2026", fontsize=14)
    ax.set_xlabel("Longitud")
    ax.set_ylabel("Latitud")
    ax.legend(loc="upper left")
    ax.text(.01, -.05, "Tramos de 100 m: azul claro 1 · azul medio 2–5 · azul intenso 6–20 · azul marino >20 accidentes. Gris = sin accidentes asignados.", transform=ax.transAxes, fontsize=9)
    fig.savefig(OUT / "mapa_volumen_vial_paneles.png", dpi=180)
    plt.close(fig)


def cached_roads(accidents: pd.DataFrame) -> tuple[list[LineString], pd.DataFrame, dict]:
    if ROAD_CACHE.exists() and ROAD_META_CACHE.exists():
        payload = np.load(ROAD_CACHE)
        coords, offsets = payload["coords"], payload["offsets"]
        roads = [LineString(coords[offsets[i]:offsets[i + 1]]) for i in range(len(offsets) - 1)]
        road_meta = pd.read_csv(ROAD_META_CACHE, dtype={"clase_vial": str, "nombre_via": str, "referencia": str})
        return roads, road_meta, {"filas_viales_leidas_en_ventana": None, "segmentos_osm_100m": len(roads),
                                  "ventana_lonlat": "cache de geometrías previamente extraídas", "filtro_clases": sorted(ROAD_CLASSES),
                                  "bbox_rtree_usado": None, "geometrias_cache": ROAD_CACHE.name}
    roads, road_meta, source_meta = read_roads(accidents)
    arrays = [np.asarray(line.coords, dtype=np.float64) for line in roads]
    offsets = np.concatenate([[0], np.cumsum([len(a) for a in arrays])]).astype(np.int64)
    np.savez_compressed(ROAD_CACHE, coords=np.concatenate(arrays), offsets=offsets)
    road_meta.to_csv(ROAD_META_CACHE, index=False, encoding="utf-8-sig")
    return roads, road_meta, source_meta


def main() -> None:
    print("Agrupando accidentes con coordenadas modernas…", flush=True)
    accidents, meta = accident_cases()
    print(f"Accidentes con coordenadas: {len(accidents):,}", flush=True)
    panels = panel_points()
    print(f"Paneles: {len(panels)}", flush=True)
    roads, road_meta, road_source_meta = cached_roads(accidents)
    print(f"Tramos OSM en la ventana: {len(roads):,}", flush=True)
    assigned, road_meta, snap_meta = snap_cases(accidents, roads, road_meta)
    print(f"Distancias mínimas calculadas para {len(assigned):,} accidentes", flush=True)
    meta.update(road_source_meta)
    meta.update(snap_meta)
    meta.update({"hash_osm_gpkg": sha256(OSM), "fecha_extracto_osm": "2026-11-01",
                 "fuente_osm": "Geofabrik Madrid extract / OpenStreetMap contributors (ODbL)",
                 "paneles_unicos": int(len(panels)), "hash_paneles": sha256(PANELS),
                 "colores_tramos": {"1": "azul claro", "2-5": "azul medio", "6-20": "azul intenso", ">20": "azul marino", "0": "gris"},
                 "limitacion": "Accidente asignado al tramo OSM más próximo hasta 30m; no es map matching de trayectoria ni tasa por tráfico. Mensajes panel sin vigencia temporal.",
                 "google_maps": "No se utilizaron teselas de Google Maps ni se requirió API key; se creó un mapa vial autónomo con datos OSM.",
                 "attribucion": "© OpenStreetMap contributors, ODbL 1.0; extracto Geofabrik Madrid 2026-11-01"})
    print("Generando mapa autónomo y vista PNG…", flush=True)
    make_map(roads, road_meta, panels, meta)
    (OUT / "metadatos_mapa_vial.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=2), flush=True)
    print("ROAD_VOLUME", road_meta.groupby(pd.cut(road_meta.accidentes, [-1, 0, 1, 5, 20, np.inf]), observed=False).agg(tramos=("fid_osm", "size"), longitud_km=("longitud_segmento_m", "sum"), accidentes=("accidentes", "sum")).to_string(), flush=True)


if __name__ == "__main__":
    main()
