"""Integra aforos IMD y geometrías/reglas públicas de Madrid ZBE.

Las fuentes originales se conservan en data/fuentes_externas. Las tablas de
dashboard son derivados reproducibles; las geometrías de calle se refieren al
extracto OSM local y las capas ZBE conservan por separado su fecha de origen.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import LineString, MultiLineString, Point, shape


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "data" / "fuentes_externas"
IMD_SOURCE = SOURCES / "imd"
ZBE_SOURCE = SOURCES / "zbe"
OUT = ROOT / "data" / "dashboard"
ROAD_DIR = ROOT / "reports" / "lesividad_horaria_mapa"
ROAD_GEOMETRIES = ROAD_DIR / "tramos_osm_geometry.npz"
ROAD_METADATA = ROAD_DIR / "tramos_osm_metadata.csv"
ROAD_VOLUMES = ROAD_DIR / "volumen_accidentes_por_tramo_osm.csv"

MADRID_ZBE_2024 = "https://sigma.madrid.es/hosted/rest/services/GEOPORTAL/MADRID_ZBE/MapServer"
CENTRO = "https://sigma.madrid.es/hosted/rest/services/GEOPORTAL/ZBEDEP_DISTRITO_CENTRO/MapServer"
ELIPTICA = "https://sigma.madrid.es/hosted/rest/services/GEOPORTAL/ZBEDEP_PLAZA_ELIPTICA/MapServer"
FAQ_ZBE = "https://www.madrid.es/portales/munimadrid/es/Inicio/Medio-ambiente/Preguntas-frecuentes-sobre-la-Ordenanza-de-Movilidad-Sostenible/?vgnextchannel=3edd31d3b28fe410VgnVCM1000000b205a0aRCRD&vgnextfmt=default&vgnextoid=2fd2d92d46d0c710VgnVCM2000001f4a900aRCRD"
CENTRO_INFO = "https://datos.madrid.es/dataset/300229-0-trafico-madrid-central/information"
ELIPTICA_INFO = "https://datos.madrid.es/dataset/300530-0-zona-bajas-emisiones-eliptica"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dbf_rows(data: bytes) -> tuple[list[dict], list[str]]:
    count = struct.unpack_from("<I", data, 4)[0]
    header_len, record_len = struct.unpack_from("<HH", data, 8)
    fields = []
    offset = 32
    while offset < header_len and data[offset] != 0x0D:
        descriptor = data[offset:offset + 32]
        name = descriptor[:11].split(b"\0", 1)[0].decode("latin-1").strip()
        field_type = chr(descriptor[11])
        width, decimals = descriptor[16], descriptor[17]
        fields.append((name, field_type, width, decimals))
        offset += 32
    rows = []
    for index in range(count):
        start = header_len + index * record_len
        raw = data[start:start + record_len]
        if not raw or raw[0:1] == b"*":
            continue
        cursor = 1
        row = {}
        for name, field_type, width, decimals in fields:
            value = raw[cursor:cursor + width].decode("cp1252", errors="replace").strip()
            cursor += width
            if not value:
                parsed = None
            elif field_type in {"N", "F"}:
                try:
                    parsed = float(value) if decimals else int(value)
                except ValueError:
                    parsed = value
            elif field_type == "L":
                parsed = value.upper() in {"Y", "T"}
            else:
                parsed = value
            row[name] = parsed
        rows.append(row)
    field_meta = [{"nombre": name, "tipo": kind, "ancho": width, "decimales": decimals} for name, kind, width, decimals in fields]
    return rows, field_meta


def shp_geometries(data: bytes) -> list:
    """Read Point/PolyLine shapefile records without changing coordinates."""
    if struct.unpack_from(">i", data, 0)[0] != 9994:
        raise ValueError("Cabecera SHP no reconocida")
    offset = 100
    geometries = []
    while offset + 8 <= len(data):
        _, words = struct.unpack_from(">ii", data, offset)
        content = data[offset + 8:offset + 8 + words * 2]
        offset += 8 + words * 2
        if len(content) < 4:
            continue
        kind = struct.unpack_from("<i", content, 0)[0]
        if kind == 0:
            geometries.append(None)
            continue
        if kind in {1, 11, 21}:
            x, y = struct.unpack_from("<dd", content, 4)
            geometries.append(Point(x, y))
            continue
        if kind not in {3, 13, 23}:
            raise ValueError(f"Tipo de geometría IMD no soportado ({kind})")
        part_count, point_count = struct.unpack_from("<ii", content, 36)
        parts = list(struct.unpack_from(f"<{part_count}i", content, 44))
        point_start = 44 + 4 * part_count
        points = np.frombuffer(content, dtype="<f8", count=2 * point_count, offset=point_start).reshape(-1, 2)
        parts.append(point_count)
        lines = [LineString(points[parts[i]:parts[i + 1]]) for i in range(part_count) if parts[i + 1] - parts[i] >= 2]
        geometries.append(lines[0] if len(lines) == 1 else MultiLineString(lines) if lines else None)
    return geometries


def imd_rows(archive_path: Path, year: int) -> tuple[pd.DataFrame, dict]:
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        shp_name = next(name for name in names if name.lower().endswith(".shp"))
        dbf_name = next(name for name in names if name.lower().endswith(".dbf"))
        prj_name = next((name for name in names if name.lower().endswith(".prj")), None)
        attrs, fields = dbf_rows(archive.read(dbf_name))
        geoms = shp_geometries(archive.read(shp_name))
        prj = archive.read(prj_name).decode("utf-8", errors="replace") if prj_name else ""
    if len(attrs) != len(geoms):
        raise ValueError(f"Descuadre DBF/SHP {year}: {len(attrs)} vs {len(geoms)}")
    rows = []
    for idx, (record, geom) in enumerate(zip(attrs, geoms, strict=True), start=1):
        normalized = {str(k).casefold(): v for k, v in record.items()}
        imd_fields = [k for k in record if str(k).casefold().startswith("imd")]
        imd_field = next((k for k in imd_fields if "anual" in str(k).casefold()), None)
        imd_field = imd_field or next((k for k in imd_fields if str(k).casefold() == "imd"), None)
        imd_field = imd_field or next((k for k in imd_fields if "0-23" in str(k).casefold()), None)
        street_field = next((k for k in record if str(k).casefold() in {"nombre", "nombre cru", "nom_calle", "calle"}), None)
        tramo_field = next((k for k in record if str(k).casefold() == "tramo"), None)
        from_field = next((k for k in record if str(k).casefold() in {"entre", "desde", "calle1"}), None)
        to_field = next((k for k in record if str(k).casefold() in {"y", "hasta", "calle2"}), None)
        direction_field = next((k for k in record if "sentido" in str(k).casefold()), None)
        imd_value = record.get(imd_field) if imd_field else None
        if isinstance(imd_value, str):
            if "," in imd_value and "." not in imd_value:
                imd_value = imd_value.replace(",", ".")
            elif year == 2020 and "." in imd_value and len(imd_value.rsplit(".", 1)[-1]) == 3:
                imd_value = imd_value.replace(".", "")
        rows.append({
            "imd_id": f"imd{year}_{idx:05d}", "anio": year,
            "nombre_via": record.get(street_field) if street_field else None,
            "tramo_descripcion": record.get(tramo_field) if tramo_field else None,
            "entre": record.get(from_field) if from_field else None,
            "y_hasta": record.get(to_field) if to_field else None,
            "sentido": record.get(direction_field) if direction_field else None,
            "imd_vehiculos_dia": imd_value,
            "geometria_wkt_wgs84": geom.wkt if geom is not None else None,
            "atributos_fuente_json": json.dumps(record, ensure_ascii=False, default=str),
        })
    frame = pd.DataFrame(rows)
    frame["imd_vehiculos_dia"] = pd.to_numeric(frame["imd_vehiculos_dia"], errors="coerce")
    if frame["imd_vehiculos_dia"].isna().all():
        raise ValueError(f"No se localizó un campo IMD numérico en {year}; campos: {fields}")
    meta = {"anio": year, "filas": len(frame), "campos_dbf": fields, "epsg": "EPSG:4326 verificado por coordenadas lon/lat" if frame.geometria_wkt_wgs84.str.startswith("POINT (-").any() else "revisar coordenadas", "prj": prj[:240]}
    return frame, meta


def xlsx_imd_rows(path: Path, year: int) -> tuple[pd.DataFrame, dict]:
    """Read the official annual IMD workbook with only Python's standard library."""
    namespace = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    with zipfile.ZipFile(path) as book:
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        sheet = workbook.find("m:sheets/m:sheet", namespace)
        rel_id = sheet.attrib[f"{{{namespace['r']}}}id"]
        relationships = ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))
        rel_ns = {"p": "http://schemas.openxmlformats.org/package/2006/relationships"}
        target = next(rel.attrib["Target"] for rel in relationships.findall("p:Relationship", rel_ns) if rel.attrib["Id"] == rel_id)
        sheet_path = "xl/" + target.lstrip("/") if not target.startswith("/") else target.lstrip("/")
        shared = []
        if "xl/sharedStrings.xml" in book.namelist():
            strings = ET.fromstring(book.read("xl/sharedStrings.xml"))
            shared = ["".join(node.itertext()).strip() for node in strings.findall("m:si", namespace)]
        sheet_xml = ET.fromstring(book.read(sheet_path))

    def col_name(cell_ref: str) -> str:
        return re.match(r"[A-Z]+", cell_ref).group(0)

    def cell_value(cell) -> str:
        raw = cell.findtext("m:v", default="", namespaces=namespace).strip()
        if cell.attrib.get("t") == "s" and raw:
            return shared[int(raw)]
        if cell.attrib.get("t") == "inlineStr":
            return "".join(cell.find("m:is", namespace).itertext()).strip()
        return raw

    source_rows = sheet_xml.findall(".//m:sheetData/m:row", namespace)
    if not source_rows:
        raise ValueError(f"El Excel IMD está vacío: {path.name}")
    header_cells = {col_name(cell.attrib["r"]): cell_value(cell) for cell in source_rows[0].findall("m:c", namespace)}
    headers = {column: name.strip().casefold() for column, name in header_cells.items()}
    def column_for(*candidates):
        return next((column for column, name in headers.items() if name in candidates), None)
    name_col, from_col, to_col = column_for("nombre"), column_for("entre"), column_for("y")
    direction_col, imd_col = column_for("sentido"), column_for("imd")
    if not all([name_col, from_col, to_col, direction_col, imd_col]):
        raise ValueError(f"No se reconocieron columnas IMD esperadas en {path.name}: {headers}")
    records = []
    for row_index, row in enumerate(source_rows[1:], start=1):
        values = {col_name(cell.attrib["r"]): cell_value(cell) for cell in row.findall("m:c", namespace)}
        raw_imd = values.get(imd_col, "").replace(",", ".")
        if not raw_imd:
            imd = np.nan
        else:
            imd = float(raw_imd)
        name = values.get(name_col, "").replace("\n", " ").strip()
        street_from = values.get(from_col, "").replace("\n", " ").strip()
        street_to = values.get(to_col, "").replace("\n", " ").strip()
        direction = values.get(direction_col, "").replace("\n", " ").strip()
        records.append({
            "imd_id": f"imd{year}_{row_index:05d}", "anio": year,
            "nombre_via": name, "tramo_descripcion": f"{street_from} — {street_to}",
            "entre": street_from, "y_hasta": street_to, "sentido": direction,
            "imd_vehiculos_dia": imd, "geometria_wkt_wgs84": None,
            "atributos_fuente_json": json.dumps({"NOMBRE": name, "ENTRE": street_from, "Y": street_to, "SENTIDO": direction, "IMD": imd}, ensure_ascii=False),
        })
    frame = pd.DataFrame(records)
    meta = {"anio": year, "filas": len(frame), "campos": list(header_cells.values()), "fuente_xlsx": path.name, "epsg": "No incluido; la unión requiere calle y tramo"}
    return frame, meta


def load_layer(filename: str):
    path = ZBE_SOURCE / filename
    payload = json.loads(path.read_text(encoding="utf-8"))
    crs_name = payload.get("crs", {}).get("properties", {}).get("name", "EPSG:4326")
    geometries = [shape(feature["geometry"]) for feature in payload.get("features", []) if feature.get("geometry")]
    if not geometries:
        return None, len(payload.get("features", [])), 0
    valid = [shapely.make_valid(geometry) for geometry in geometries]
    if crs_name in {"EPSG:4326", "urn:ogc:def:crs:OGC:1.3:CRS84"}:
        valid = [shapely.transform(geometry, lonlat_coords_to_utm30, include_z=False) for geometry in valid]
    elif crs_name not in {"EPSG:25830", "urn:ogc:def:crs:EPSG::25830"}:
        raise ValueError(f"CRS inesperado en {path.name}: {crs_name}")
    return shapely.union_all(valid), len(payload.get("features", [])), len(valid)


def lonlat_coords_to_utm30(coords: np.ndarray) -> np.ndarray:
    lon, lat = np.radians(coords[:, 0]), np.radians(coords[:, 1])
    a, ecc_sq, k0 = 6378137.0, 0.00669438, 0.9996
    ecc_prime_sq = ecc_sq / (1 - ecc_sq)
    n = a / np.sqrt(1 - ecc_sq * np.sin(lat)**2)
    t, c = np.tan(lat)**2, ecc_prime_sq * np.cos(lat)**2
    aa = np.cos(lat) * (lon - math.radians(-3.0))
    m = a * ((1 - ecc_sq/4 - 3*ecc_sq**2/64 - 5*ecc_sq**3/256)*lat
             - (3*ecc_sq/8 + 3*ecc_sq**2/32 + 45*ecc_sq**3/1024)*np.sin(2*lat)
             + (15*ecc_sq**2/256 + 45*ecc_sq**3/1024)*np.sin(4*lat)
             - (35*ecc_sq**3/3072)*np.sin(6*lat))
    east = 500000 + k0*n*(aa + (1-t+c)*aa**3/6 + (5-18*t+t**2+72*c-58*ecc_prime_sq)*aa**5/120)
    north = k0*(m + n*np.tan(lat)*(aa**2/2 + (5-t+9*c+4*c**2)*aa**4/24
                                  + (61-58*t+t**2+600*c-330*ecc_prime_sq)*aa**6/720))
    return np.column_stack([east, north])


def add_overlap(lines, lengths, layer_name, filename) -> tuple[np.ndarray, np.ndarray, int, int]:
    union, count, nonempty = load_layer(filename)
    fractions = np.zeros(len(lines), dtype=np.float32)
    if union is None:
        fractions[:] = np.nan
        flags = pd.Series(pd.array([pd.NA] * len(lines), dtype="boolean"))
        return fractions, flags, count, nonempty
    mask = np.asarray(shapely.intersects(lines, union), dtype=bool)
    if mask.any():
        intersection = shapely.intersection(lines[mask], union)
        fractions[mask] = np.clip(shapely.length(intersection) / lengths[mask], 0, 1)
    return fractions, fractions >= 0.10, count, nonempty


def utm30_to_lonlat(easting, northing):
    a, ecc_sq, k0 = 6378137.0, 0.00669438, 0.9996
    ecc_prime_sq = ecc_sq / (1 - ecc_sq)
    x = np.asarray(easting, dtype=float) - 500000.0
    mu = np.asarray(northing, dtype=float) / (k0 * a * (1 - ecc_sq / 4 - 3 * ecc_sq**2 / 64 - 5 * ecc_sq**3 / 256))
    e1 = (1 - math.sqrt(1 - ecc_sq)) / (1 + math.sqrt(1 - ecc_sq))
    j1, j2 = 3 * e1 / 2 - 27 * e1**3 / 32, 21 * e1**2 / 16 - 55 * e1**4 / 32
    j3, j4 = 151 * e1**3 / 96, 1097 * e1**4 / 512
    fp = mu + j1 * np.sin(2 * mu) + j2 * np.sin(4 * mu) + j3 * np.sin(6 * mu) + j4 * np.sin(8 * mu)
    sin_fp, cos_fp = np.sin(fp), np.cos(fp)
    c1, t1 = ecc_prime_sq * cos_fp**2, np.tan(fp)**2
    n1 = a / np.sqrt(1 - ecc_sq * sin_fp**2)
    r1 = a * (1 - ecc_sq) / (1 - ecc_sq * sin_fp**2) ** 1.5
    d = x / (n1 * k0)
    lat = fp - (n1 * np.tan(fp) / r1) * (d**2 / 2 - (5 + 3*t1 + 10*c1 - 4*c1**2 - 9*ecc_prime_sq)*d**4/24 + (61 + 90*t1 + 298*c1 + 45*t1**2 - 252*ecc_prime_sq - 3*c1**2)*d**6/720)
    lon = math.radians(-3.0) + (d - (1 + 2*t1 + c1)*d**3/6 + (5 - 2*c1 + 28*t1 - 3*c1**2 + 8*ecc_prime_sq + 24*t1**2)*d**5/120) / cos_fp
    return np.degrees(lon), np.degrees(lat)


def make_segment_table() -> tuple[pd.DataFrame, dict]:
    if not all(path.exists() for path in [ROAD_GEOMETRIES, ROAD_METADATA, ROAD_VOLUMES]):
        raise FileNotFoundError("Faltan la geometría o los recuentos OSM previos; ejecuta antes src/mapa_volumen_vial_osm.py")
    payload = np.load(ROAD_GEOMETRIES)
    coords, offsets = payload["coords"], payload["offsets"]
    lines = np.asarray([LineString(coords[offsets[i]:offsets[i + 1]]) for i in range(len(offsets) - 1)], dtype=object)
    metadata = pd.read_csv(ROAD_METADATA, dtype={"clase_vial": str, "nombre_via": str, "referencia": str})
    volume = pd.read_csv(ROAD_VOLUMES)
    if not (len(lines) == len(metadata) == len(volume)):
        raise ValueError(f"Longitudes incompatibles en red OSM: geom={len(lines)}, meta={len(metadata)}, volumen={len(volume)}")
    if not metadata["fid_osm"].equals(volume["fid_osm"]):
        raise ValueError("El orden de la tabla de recuentos no coincide con el de las geometrías OSM")
    lengths = np.asarray([line.length for line in lines], dtype=float)
    centroids = shapely.centroid(lines)
    x = shapely.get_x(centroids)
    y = shapely.get_y(centroids)
    lon, lat = utm30_to_lonlat(x, y)
    roads = metadata.copy()
    roads.insert(0, "tramo_id", roads.groupby("fid_osm", sort=False).cumcount().add(1).astype(str).radd(roads["fid_osm"].astype(str) + ":"))
    roads["centroide_x_utm25830"] = x
    roads["centroide_y_utm25830"] = y
    roads["longitud"] = lon
    roads["latitud"] = lat
    roads["longitud_segmento_m"] = lengths
    roads["accidentes_asignados_2019_2026"] = volume["accidentes"].fillna(0).astype(int)

    layers = {
        "madrid_a_restringida": "madrid_zbe_vias_con_limitacion_A_2024.geojson",
        "madrid_a_libre": "madrid_zbe_vias_sin_limitacion_A_2024.geojson",
        "centro_vias": "zbedep_centro_viarios_restringidos.geojson",
        "centro_limite": "zbedep_centro_limite.geojson",
        "eliptica_vias": "zbedep_eliptica_viarios_restringidos.geojson",
        "eliptica_ordenacion": "zbedep_eliptica_trafico_restringido.geojson",
        "eliptica_limite": "zbedep_eliptica_limite.geojson",
    }
    stats = {}
    for key, filename in layers.items():
        fractions, flags, feature_count, nonempty_count = add_overlap(lines, lengths, key, filename)
        roads[f"{key}_fraccion_tramo"] = fractions
        roads[f"{key}_intersecta"] = flags
        stats[key] = {"features_fuente": feature_count, "features_con_geometria": nonempty_count, "tramos_osm_que_intersectan": int(flags.sum()) if nonempty_count else None, "umbral": "al menos 10% de la longitud del tramo OSM de 100m"}
    roads["regla_actual_etiqueta_A"] = "Madrid ZBE: prohibición general salvo excepciones; algunos vehículos A pueden circular temporalmente y bajo condiciones fuera de ZBEDEP desde 2026-04-07; revisar si el tramo cae en ZBEDEP"
    roads["regla_actual_etiquetas_B_C"] = "Sin restricción general Madrid ZBE; Distrito Centro prohíbe atravesar salvo supuestos permitidos"
    roads["regla_actual_ECO_CERO"] = "Sin restricción general por Madrid ZBE; siguen aplicando otras reglas de tráfico"
    return roads, stats


def make_policy_table() -> pd.DataFrame:
    common = {
        "fecha_revision": "2026-11-24",
        "fuente_regla_general": FAQ_ZBE,
        "aviso": "Resumen informativo; no determina autorizaciones individuales ni sustituye señalización/consulta municipal vigente.",
    }
    records = [
        {**common, "id_regla": "MAD-ZBE-A", "zona": "Madrid ZBE (municipio)", "etiqueta_ambiental": "A / sin distintivo", "estado": "prohibido_salvo_excepcion", "fecha_inicio_regla_general": "2022-01-01", "fecha_inicio_regimen_transitorio": "2026-04-07", "condiciones_y_excepciones": "Desde 2026-04-07, régimen transitorio temporal y condicionado para determinados vehículos A fuera de las ZBEDEP: entre otros requisitos, vehículos elegibles por categoría y/o residencia/IVTM municipal; sujeto a valores límite de NO2 en todas las estaciones y a restricciones por episodios de contaminación. No se aplica dentro de Distrito Centro ni Plaza Elíptica."},
        {**common, "id_regla": "MAD-ZBE-NO-A", "zona": "Madrid ZBE (municipio)", "etiqueta_ambiental": "B / C / ECO / CERO", "estado": "sin_restriccion_por_regla_general_zbe", "condiciones_y_excepciones": "Esta regla se refiere solo a Madrid ZBE y contaminación; pueden aplicar restricciones de ZBEDEP, señalización, ordenación del tráfico u otras normas."},
        {**common, "id_regla": "CENTRO-A", "zona": "ZBEDEP Distrito Centro", "etiqueta_ambiental": "A / sin distintivo", "estado": "prohibido_salvo_excepcion", "condiciones_y_excepciones": "Aplican las excepciones y requisitos municipales vigentes. La capa espacial oficial identifica perímetro y viarios restringidos; comprobar señalización y permisos." , "fuente_regla_especial": CENTRO_INFO},
        {**common, "id_regla": "CENTRO-BC", "zona": "ZBEDEP Distrito Centro", "etiqueta_ambiental": "B / C", "estado": "no_permitido_como_travesia", "condiciones_y_excepciones": "El acceso puede permitirse para estacionar en aparcamiento/reserva dentro de la zona y en supuestos de excepción; no equivale a permiso de atravesarla.", "fuente_regla_especial": CENTRO_INFO},
        {**common, "id_regla": "CENTRO-ECO-CERO", "zona": "ZBEDEP Distrito Centro", "etiqueta_ambiental": "ECO / CERO", "estado": "sin_restriccion_por_esta_regla_ambiental", "condiciones_y_excepciones": "Sujeto a otras normas y señalización de tráfico.", "fuente_regla_especial": CENTRO_INFO},
        {**common, "id_regla": "ELIPTICA-A", "zona": "ZBEDEP Plaza Elíptica", "etiqueta_ambiental": "A / sin distintivo", "estado": "prohibido_salvo_excepcion", "condiciones_y_excepciones": "La cartografía oficial delimita viarios restringidos y un tramo de A-42 condicionado por la ordenación del tráfico; comprobar excepciones y señalización vigentes.", "fuente_regla_especial": ELIPTICA_INFO},
        {**common, "id_regla": "ELIPTICA-NO-A", "zona": "ZBEDEP Plaza Elíptica", "etiqueta_ambiental": "B / C / ECO / CERO", "estado": "sin_restriccion_por_esta_regla_ambiental", "condiciones_y_excepciones": "Las calles del perímetro son de libre circulación; pueden aplicar otras normas de tráfico.", "fuente_regla_especial": ELIPTICA_INFO},
    ]
    return pd.DataFrame(records)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    imd_frames, imd_stats = [], []
    for year in [2019, 2020]:
        frame, meta = xlsx_imd_rows(IMD_SOURCE / f"imd_{year}.xlsx", year)
        imd_frames.append(frame)
        imd_stats.append(meta)
    imd = pd.concat(imd_frames, ignore_index=True)
    imd.to_csv(OUT / "imd_tramos.csv", index=False, encoding="utf-8-sig")

    segments, spatial_stats = make_segment_table()
    segments.to_csv(OUT / "tramos_zbe.csv", index=False, encoding="utf-8-sig")
    policies = make_policy_table()
    policies.to_csv(OUT / "restricciones_zbe.csv", index=False, encoding="utf-8-sig")

    meta_path = OUT / "metadatos.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    meta.setdefault("fuentes", {})
    meta["fuentes"].update({
        "imd_2019_2020": {"archivos": [f"data/fuentes_externas/imd/imd_{y}.xlsx" for y in [2019, 2020]], "licencia": "CC BY 4.0", "cobertura_disponible": "2019–2020", "granularidad": "tramo entre cruces y sentido; IMD vehículos/día", "sha256": {f"imd_{y}.xlsx": sha256(IMD_SOURCE / f"imd_{y}.xlsx") for y in [2019, 2020]}},
        "geometrias_zbe": {"directorio": "data/fuentes_externas/zbe", "fuente": "Geoportal Ayuntamiento de Madrid, servicios ESRI REST", "crs_geometrias_especiales": "EPSG:25830", "licencia": "Condiciones de reutilización municipal; atribuir fuente", "fecha_capa_madrid_zbe": "2026-03-13 según ficha Geoportal; el endpoint consultado no devolvió geometrías para las vías generales", "fecha_capa_centro": "2025-05-30 según ficha Geoportal", "fecha_reglas_resumidas": "2026-11-24; FAQ municipal vigente consultada", "geometrias": {p.name: sha256(p) for p in sorted(ZBE_SOURCE.glob("*.geojson"))}},
    })
    meta.setdefault("salidas", {})
    meta["salidas"].update({"imd_tramos": len(imd), "tramos_zbe_osm": len(segments), "reglas_zbe_resumidas": len(policies), "imd_por_anio": {str(y): int((imd.anio == y).sum()) for y in [2019, 2020]}, "imd_xlsx": imd_stats, "solape_geometrico_zbe": spatial_stats})
    meta["nota_trafico_y_zbe"] = "IMD y accidentes se guardan como tablas separadas. La IMD tabular cubre solo 2019–2020 y no incluye geometría; no se calcula tasa ni se afirma correspondencia de tramos. tramos_zbe cruza segmentos OSM de 100m con polígonos municipales de las dos ZBEDEP (intersección >=10%). La capa general de Madrid ZBE devolvió 44+3 registros sin geometría en el endpoint consultado; sus tramos quedan desconocidos, no libres/restringidos. Reglas por etiqueta son resúmenes informativos actuales, con excepciones y condiciones; no son autorización legal individual."
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({"imd": {"filas": len(imd), "por_anio": {str(y): int((imd.anio == y).sum()) for y in [2019, 2020]}, "campos": imd.columns.tolist(), "resumen": imd_stats}, "tramos_zbe": len(segments), "conteos_geometricos": spatial_stats, "reglas": len(policies), "nulos_imd": int(imd.imd_vehiculos_dia.isna().sum()), "rango_imd": [float(imd.imd_vehiculos_dia.min()), float(imd.imd_vehiculos_dia.max())]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
