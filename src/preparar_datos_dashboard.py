"""Prepara tablas delgadas para el dashboard ciudadano.

Lee los derivados existentes, conserva sus fuentes intactas y genera un esquema
normalizado: una fila por accidente, una fila por registro de persona y tablas
separadas para ubicaciones de panel y fases de mensaje.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "dashboard"
ACCIDENTS = DATA / "accidentes_combinados_calendario.csv"
PANELS = DATA / "paneles_informacion_combinados.csv"
CALENDAR = DATA / "300082-1-calendario_laboral-csv.csv"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_modern_date(values: pd.Series) -> pd.Series:
    # La columna está serializada como DD/MM/YYYY, igual que la histórica.
    return pd.to_datetime(values, errors="coerce", dayfirst=True)


def parse_legacy_date(values: pd.Series) -> pd.Series:
    # La FECHA histórica se presenta como fecha local día/mes/año.
    return pd.to_datetime(values, errors="coerce", dayfirst=True)


def normalize_accident_type(values: pd.Series) -> pd.Series:
    """Unify case variants and the two labels used for pedestrian run-over."""
    result = values.astype("string").str.strip().str.replace(r"\s+", " ", regex=True).str.lower()
    result = result.mask(result.eq(""))
    result = result.replace({"atropello": "atropello a persona"})
    return result


def make_accident_tables() -> dict:
    raw = pd.read_csv(ACCIDENTS, sep=";", encoding="utf-8-sig", dtype="string", low_memory=False)
    modern = raw["num_expediente"].notna() & raw["num_expediente"].str.strip().ne("")
    legacy = ~modern

    date = parse_modern_date(raw["fecha"])
    date.loc[legacy] = parse_legacy_date(raw.loc[legacy, "FECHA"])
    expediente = raw["num_expediente"].where(modern, raw["Nº PARTE"]).astype("string").str.strip()
    schema = pd.Series("desde_2019", index=raw.index, dtype="string").where(modern, "hasta_2018")
    year = date.dt.year.astype("Int64").astype("string")
    group_key = schema + "|" + year + "|" + expediente
    if group_key.isna().any() or expediente.isna().any() or expediente.str.strip().eq("").any():
        raise ValueError("Hay filas sin fecha parseable o clave de expediente; no se generaron tablas.")

    # ID determinista basado en esquema, año y clave fuente: estable al regenerar
    # el mismo expediente y sin exportar directamente el número de expediente.
    group_order = (
        pd.DataFrame({"_group": group_key, "_date": date, "_schema": schema, "_exp": expediente})
        .drop_duplicates("_group")
        .sort_values(["_date", "_schema", "_exp"], kind="stable")
    )
    id_map = {
        key: "acc_" + hashlib.sha256(key.encode("utf-8")).hexdigest()
        for key in group_order["_group"]
    }
    accident_id = group_key.map(id_map).astype("string")

    def choose(modern_col: str | None, legacy_col: str | None = None) -> pd.Series:
        result = pd.Series(pd.NA, index=raw.index, dtype="string")
        if modern_col and modern_col in raw.columns:
            result.loc[modern] = raw.loc[modern, modern_col]
        if legacy_col and legacy_col in raw.columns:
            result.loc[legacy] = raw.loc[legacy, legacy_col]
        return result.str.strip()

    canonical = pd.DataFrame({
        "accidente_id": accident_id,
        "esquema": schema,
        "fecha": date.dt.strftime("%Y-%m-%d"),
        "hora_o_franja": choose("hora", "RANGO HORARIO"),
        "localizacion": choose("localizacion", "LUGAR ACCIDENTE"),
        "numero_direccion": choose("numero", "Nº"),
        "distrito": choose("distrito", "DISTRITO"),
        "tipo_accidente": normalize_accident_type(choose("tipo_accidente", "TIPO ACCIDENTE")),
        "estado_meteorologico": choose("estado_meteorológico"),
        "coordenada_x_utm": choose("coordenada_x_utm"),
        "coordenada_y_utm": choose("coordenada_y_utm"),
        "es_festivo": raw["es_festivo"],
        "tipo_dia_calendario": raw["tipo_dia_calendario"],
    })

    accident_fields = [c for c in canonical.columns if c not in {"accidente_id", "esquema"}]
    grouped = canonical.groupby("accidente_id", sort=False)
    events = grouped[accident_fields].first().reset_index()
    events.insert(1, "esquema", grouped["esquema"].first().to_numpy())
    event_size = grouped.size().rename("registros_persona").reset_index()
    events = events.merge(event_size, on="accidente_id", validate="one_to_one")

    # Señala grupos con atributos de accidente inconsistentes, en vez de ocultarlos.
    conflicts = {}
    for col in accident_fields:
        n_unique = grouped[col].nunique(dropna=True)
        conflicts[col] = int(n_unique.gt(1).sum())
    events["atributos_accidente_en_conflicto"] = False
    conflict_ids = set()
    for col in accident_fields:
        ids = grouped[col].nunique(dropna=True)
        conflict_ids.update(ids[ids.gt(1)].index.tolist())
    if conflict_ids:
        events.loc[events["accidente_id"].isin(conflict_ids), "atributos_accidente_en_conflicto"] = True

    # Numéricos exportados con punto decimal, sin alterar los valores de fuente.
    for col in ["coordenada_x_utm", "coordenada_y_utm"]:
        events[col] = pd.to_numeric(events[col].astype("string").str.replace(",", ".", regex=False), errors="coerce")

    people = pd.DataFrame({
        "accidente_id": accident_id,
        "esquema": schema,
        "tipo_vehiculo": normalizar_tipo_vehiculo(choose("tipo_vehiculo", "Tipo Vehiculo")),
        "tipo_persona": choose("tipo_persona", "TIPO PERSONA"),
        "rango_edad": choose("rango_edad", "Tramo Edad"),
        "sexo": choose("sexo", "SEXO"),
        "codigo_lesividad": choose("cod_lesividad"),
        "lesividad": choose("lesividad", "LESIVIDAD"),
        "resultado_alcohol": choose("positiva_alcohol"),
        "resultado_drogas": choose("positiva_droga"),
    })
    people.insert(1, "persona_en_accidente", people.groupby("accidente_id", sort=False).cumcount() + 1)

    OUT.mkdir(parents=True, exist_ok=True)
    events.to_csv(OUT / "accidentes.csv", index=False, encoding="utf-8-sig")
    people.to_csv(OUT / "personas.csv", index=False, encoding="utf-8-sig")
    return {
        "filas_fuente": int(len(raw)),
        "accidentes": int(len(events)),
        "registros_persona": int(len(people)),
        "fechas_no_parseables": int(date.isna().sum()),
        "conflictos_por_atributo_accidente": conflicts,
        "accidentes_con_algun_conflicto": int(events["atributos_accidente_en_conflicto"].sum()),
        "columnas_fuente": int(raw.shape[1]),
        "columnas_accidentes": int(events.shape[1]),
        "columnas_personas": int(people.shape[1]),
    }


def make_panel_tables() -> dict:
    source = pd.read_csv(PANELS, encoding="utf-8-sig", dtype="string", low_memory=False)
    panel_columns = [
        "id", "nombre", "tipo_soporte", "utm_x", "utm_y", "longitud", "latitud",
        "xml_encontrado", "descripcion_panel", "simbolos_declarados", "lineas_declaradas",
        "estado_panel", "topologias_permitidas",
    ]
    phase_columns = [
        "nombre", "numero_fase", "topologia_fase", "simbolos_fase", "texto_fase", "lineas_sin_texto",
    ]
    # `nombre` es VMS_ID: la clave que comparte la tabla de fases. El `id`
    # numérico se conserva aparte y no se usa para unir fases.
    panels = source[panel_columns].drop_duplicates("nombre").copy()
    phases = source[phase_columns].dropna(subset=["numero_fase"]).drop_duplicates().copy()
    panels = panels.rename(columns={"id": "id_ubicacion", "nombre": "panel_id"})
    phases = phases.rename(columns={"nombre": "panel_id", "numero_fase": "fase"})
    panels.to_csv(OUT / "paneles.csv", index=False, encoding="utf-8-sig")
    phases.to_csv(OUT / "fases_paneles.csv", index=False, encoding="utf-8-sig")
    return {"filas_panel_fuente": int(len(source)), "paneles_unicos": int(len(panels)), "fases_mensaje": int(len(phases))}


def make_calendar_table() -> dict:
    source = pd.read_csv(CALENDAR, sep=None, engine="python", encoding="utf-8-sig", dtype="string")
    date = pd.to_datetime(source["Dia"], errors="coerce", dayfirst=True)
    calendar = pd.DataFrame({
        "fecha": date.dt.strftime("%Y-%m-%d"),
        "dia_semana": source["Dia_semana"],
        "tipo_dia": source["laborable / festivo / domingo festivo"],
        "tipo_festivo": source["Tipo de Festivo"],
        "festividad": source["Festividad"],
    })
    if date.isna().any() or calendar["fecha"].duplicated().any():
        raise ValueError("El calendario contiene fechas inválidas o duplicadas.")
    calendar.to_csv(OUT / "calendario.csv", index=False, encoding="utf-8-sig")
    return {"dias_calendario": int(len(calendar)), "huecos_esperados_cobertura": ["2016-02-29"]}

import re
import pandas as pd

# Mapeo canónico para unificar etiquetas pre-2019 y erratas de acentuación
MAPEO_TIPO_VEHICULO = {
    "NO ASIGNADO": "No asignado",
    "SIN ESPECIFICAR": "No asignado",
    "AUTO-TAXI": "Auto-taxi",
    "AUTO TAXI": "Auto-taxi",
    "TAXI": "Auto-taxi",
    "CICLOMOTOR": "Ciclomotor",
    "CAMION": "Camión",  # O "Camión rígido" si decides agruparlo así en decisions.md
    "VARIOS": "Varios",
    "AMBULANCIA": "Ambulancia",
    "AUTOBUS EMT": "Autobús EMT",
    "AUTOBUS": "Autobús",
    "AUTOBUS-AUTOCAR": "Autobús",
    "FURGONETA": "Furgoneta",
    "TURISMO": "Turismo",
    "MOTOCICLETA": "Motocicleta",
    "BICICLETA": "Bicicleta",
    "TODO TERRENO": "Todo terreno",
    "TRACTOCAMION": "Tractocamión",
    "SEMIREMOLQUE": "Semirremolque",
    "MAQUINARIA DE OBRAS": "Maquinaria de obras",
    "CARAVANA": "Caravana",
}

def capitalizar_primera(texto: str) -> str:
    """Pone solo la primera letra en mayúscula sin alterar siglas (EMT, SAMUR, VMU, L1e-B)."""
    if not texto:
        return texto
    return texto[0].upper() + texto[1:]

def normalizar_tipo_vehiculo(serie: pd.Series) -> pd.Series:
    s = serie.astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    s = s.mask(s.eq(""))
    clave_upper = s.str.upper()
    s = clave_upper.map(MAPEO_TIPO_VEHICULO).fillna(s)
    return s.map(lambda v: capitalizar_primera(v) if pd.notna(v) else pd.NA).astype("string")

def main() -> None:
    previous_metadata_path = OUT / "metadatos.json"
    previous_metadata = json.loads(previous_metadata_path.read_text(encoding="utf-8")) if previous_metadata_path.exists() else {}
    accident_stats = make_accident_tables()
    panel_stats = make_panel_tables()
    calendar_stats = make_calendar_table()
    metadata = {
        "fuentes": {
            ACCIDENTS.name: {"sha256": sha256(ACCIDENTS), "granularidad": "filas de persona en dos esquemas"},
            PANELS.name: {"sha256": sha256(PANELS), "granularidad": "una fila por panel/fase"},
            CALENDAR.name: {"sha256": sha256(CALENDAR), "granularidad": "una fila por día clasificado"},
        },
        "salidas": {**accident_stats, **panel_stats, **calendar_stats},
        "relacion": "accidentes.accidente_id 1:N personas.accidente_id; paneles.panel_id 1:N fases_paneles.panel_id; calendario.fecha se une a accidentes.fecha",
        "nota": "Los CSV de origen no se modifican. accidente_id es un SHA-256 determinista del esquema, año y expediente para relacionar las tablas derivadas; no anonimiza los datos y cambia si cambia alguna clave fuente.",
    }
    # Keep the separately prepared public traffic/ZBE sources in the manifest
    # when the core dashboard tables are regenerated.
    for key, value in previous_metadata.get("fuentes", {}).items():
        if key in {"imd_2019_2020", "geometrias_zbe", "aforos_permanentes_2018_2025"}:
            metadata["fuentes"][key] = value
    for key, value in previous_metadata.get("salidas", {}).items():
        if key in {"imd_tramos", "tramos_zbe_osm", "reglas_zbe_resumidas", "imd_por_anio", "imd_xlsx", "solape_geometrico_zbe", "aforos_estacion_dia", "accidentes_estacion_100m"}:
            metadata["salidas"][key] = value
    if "nota_trafico_y_zbe" in previous_metadata:
        metadata["nota_trafico_y_zbe"] = previous_metadata["nota_trafico_y_zbe"]
    if "nota_aforos_permanentes" in previous_metadata:
        metadata["nota_aforos_permanentes"] = previous_metadata["nota_aforos_permanentes"]
    (OUT / "metadatos.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
