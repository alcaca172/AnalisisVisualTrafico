# Guía rápida: manipular tablas y cargarlas en DuckDB

Ejecuta los comandos desde la carpeta raíz del proyecto. El script conserva las tablas canónicas y escribe cualquier cambio en `data/dashboard/ediciones/`.

## Ver opciones

```powershell
python src/manipular_csv_dashboard.py --help
```

Tablas disponibles: `accidentes`, `personas`, `paneles`, `fases_paneles`, `calendario`.

## Eliminar columnas

```powershell
python src/manipular_csv_dashboard.py --tabla accidentes --quitar-columnas numero_direccion,coordenada_x_utm,coordenada_y_utm --salida data/dashboard/ediciones/accidentes_sin_direccion_ni_coordenadas.csv
```

## Conservar solo algunas columnas

```powershell
python src/manipular_csv_dashboard.py --tabla accidentes --conservar-columnas accidente_id,fecha,distrito,tipo_accidente,es_festivo --salida data/dashboard/ediciones/accidentes_resumen.csv
```

## Filtrar filas (equivale a eliminar las que no cumplen)

Solo registros del esquema moderno y de conductores; los filtros repetidos se aplican conjuntamente:

```powershell
python src/manipular_csv_dashboard.py --tabla personas --donde esquema=desde_2019 --donde tipo_persona=Conductor --salida data/dashboard/ediciones/conductores_desde_2019.csv
```

## Excluir filas por valor

Quitar los registros marcados como testigo del esquema histórico:

```powershell
python src/manipular_csv_dashboard.py --tabla personas --excluir tipo_persona=TESTIGO --salida data/dashboard/ediciones/personas_sin_testigos.csv
```

Los filtros comparan el texto exacto de la columna. Se pueden combinar `--donde` y `--excluir`. Si el archivo de salida ya existe, el script se detiene; añade `--sobrescribir` solo si quieres reemplazar esa salida.

## Importar las tablas en DuckDB

La carpeta `data/dashboard/` es la capa curada para la aplicación. Importa los cuatro CSV, no el `README.md`, la guía ni `metadatos.json`. Desde la raíz del proyecto, abre un archivo DuckDB:

```powershell
duckdb data/accidentes_dashboard.duckdb
```

En la consola SQL de DuckDB:

```sql
CREATE TABLE accidentes AS
SELECT * FROM read_csv('data/dashboard/accidentes.csv', header = true, all_varchar = true);

CREATE TABLE personas AS
SELECT * FROM read_csv('data/dashboard/personas.csv', header = true, all_varchar = true);

CREATE TABLE paneles AS
SELECT * FROM read_csv('data/dashboard/paneles.csv', header = true, all_varchar = true);

CREATE TABLE fases_paneles AS
SELECT * FROM read_csv('data/dashboard/fases_paneles.csv', header = true, all_varchar = true);

CREATE TABLE calendario AS
SELECT * FROM read_csv('data/dashboard/calendario.csv', header = true, all_varchar = true);
```

Comprobación rápida y ejemplo de unión:

```sql
SELECT count(*) AS accidentes FROM accidentes;
SELECT count(*) AS registros_persona FROM personas;

SELECT a.fecha, a.distrito, p.tipo_persona, count(*) AS registros
FROM accidentes AS a
JOIN personas AS p USING (accidente_id)
GROUP BY a.fecha, a.distrito, p.tipo_persona
ORDER BY a.fecha, a.distrito, p.tipo_persona;
```

`personas.accidente_id` es una clave foránea lógica a `accidentes.accidente_id`: muchas filas de persona pueden apuntar al mismo accidente. `persona_en_accidente` es solo un ordinal de fila, no un identificador de una persona física. El ID del accidente es un hash determinista para este esquema/año/expediente; permite unir tablas, pero **no anonimiza** el resto de campos.

`calendario.fecha` se relaciona con `accidentes.fecha`. Para calcular promedios diarios por tipo de día, usa `calendario` como tabla base y un `LEFT JOIN` a los accidentes; así los días sin accidentes cuentan como cero.

La opción `all_varchar = true` evita que la inferencia automática confunda franjas antiguas como `DE 00:00 A 00:59` con horas simples. Convierte fechas, coordenadas y valores booleanos en SQL solo cuando vayas a operar con ellos.

DuckDB puede crear tablas persistentes directamente desde CSV mediante `CREATE TABLE ... AS SELECT FROM read_csv(...)`. Véase la [documentación oficial de importación CSV de DuckDB](https://duckdb.org/docs/stable/data/csv/overview).
