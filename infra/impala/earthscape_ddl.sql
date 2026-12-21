-- EarthScape Climate Agency — Impala external tables over the HDFS data lake.
--
-- STATUS: Impala is NOT installed in the development environment (System Monitoring reports it as
-- "not installed"). This DDL was written against the real HDFS layout and file formats produced by the
-- platform (checked with WebHDFS), but it has not been executed against an Impala daemon. Run it with
--   impala-shell -i <impalad-host>:21000 -f infra/impala/earthscape_ddl.sql
-- on a cluster where Impala (4.x, which provides get_json_object) can read the same HDFS namespace.
-- After new uploads or job runs:  ALTER TABLE ... RECOVER PARTITIONS;  REFRESH <table>;

CREATE DATABASE IF NOT EXISTS earthscape COMMENT 'EarthScape climate data lake';
USE earthscape;

-- 1. Normalised station observations written by the ingestion pipeline:
--    /earthscape/raw/weather/source=<slug>/region=<region>/year=<yyyy>/part-<dataset_id>.csv (CSV with header row)
CREATE EXTERNAL TABLE IF NOT EXISTS weather_observations (
  station_id   STRING,
  station_name STRING,
  country      STRING,
  region_name  STRING,
  latitude     DOUBLE,
  longitude    DOUBLE,
  elevation_m  DOUBLE,
  obs_date     STRING,
  tmax_c       DOUBLE,
  tmin_c       DOUBLE,
  tavg_c       DOUBLE,
  prcp_mm      DOUBLE
)
PARTITIONED BY (source STRING, region STRING, year INT)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/earthscape/raw/weather'
TBLPROPERTIES ('skip.header.line.count'='1');
ALTER TABLE weather_observations RECOVER PARTITIONS;

-- 2. Simulated stream batches (JSON lines). Kept separate and named "simulated" on purpose.
CREATE EXTERNAL TABLE IF NOT EXISTS sensor_events_simulated_raw (line STRING)
PARTITIONED BY (`date` STRING)
STORED AS TEXTFILE
LOCATION '/earthscape/raw/sensors/simulated';
ALTER TABLE sensor_events_simulated_raw RECOVER PARTITIONS;

CREATE VIEW IF NOT EXISTS sensor_events_simulated AS
SELECT get_json_object(line, '$.sensor_id')                        AS sensor_id,
       get_json_object(line, '$.station_id')                       AS station_id,
       CAST(get_json_object(line, '$.latitude') AS DOUBLE)         AS latitude,
       CAST(get_json_object(line, '$.longitude') AS DOUBLE)        AS longitude,
       get_json_object(line, '$.observed_at')                      AS observed_at,
       CAST(get_json_object(line, '$.tavg_c') AS DOUBLE)           AS tavg_c,
       CAST(get_json_object(line, '$.humidity_pct') AS DOUBLE)     AS humidity_pct,
       CAST(get_json_object(line, '$.wind_ms') AS DOUBLE)          AS wind_ms,
       CAST(get_json_object(line, '$.pressure_hpa') AS DOUBLE)     AS pressure_hpa,
       TRUE                                                        AS simulated
FROM sensor_events_simulated_raw;

-- 3. MapReduce outputs. Every reducer writes "record_type<TAB>key<TAB>json" lines into
--    /earthscape/<area>/<job_type>-<job_id>/part-NNNNN. Each run is a sub-directory, so the tables below
--    read all runs; filter on INPUT__FILE__NAME or use the views over the newest run you need.
CREATE EXTERNAL TABLE IF NOT EXISTS mr_temperature (record_type STRING, record_key STRING, payload STRING)
ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
LOCATION '/earthscape/processed/temperature'
TBLPROPERTIES ('recursive.directories'='true');

CREATE EXTERNAL TABLE IF NOT EXISTS mr_precipitation (record_type STRING, record_key STRING, payload STRING)
ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
LOCATION '/earthscape/processed/precipitation'
TBLPROPERTIES ('recursive.directories'='true');

CREATE EXTERNAL TABLE IF NOT EXISTS mr_emissions (record_type STRING, record_key STRING, payload STRING)
ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
LOCATION '/earthscape/processed/emissions'
TBLPROPERTIES ('recursive.directories'='true');

CREATE EXTERNAL TABLE IF NOT EXISTS mr_trends (record_type STRING, record_key STRING, payload STRING)
ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
LOCATION '/earthscape/analytics/trends'
TBLPROPERTIES ('recursive.directories'='true');

CREATE EXTERNAL TABLE IF NOT EXISTS mr_quality (record_type STRING, record_key STRING, payload STRING)
ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
LOCATION '/earthscape/analytics/quality'
TBLPROPERTIES ('recursive.directories'='true');

-- Typed views used by Tableau (field names match the platform's Tableau CSV exports).
CREATE VIEW IF NOT EXISTS station_year_temperature AS
SELECT split_part(record_key, '|', 1)                               AS station_id,
       CAST(split_part(record_key, '|', 2) AS INT)                  AS year,
       CAST(get_json_object(payload, '$.count') AS BIGINT)          AS days,
       CAST(get_json_object(payload, '$.avg_c') AS DOUBLE)          AS avg_c,
       CAST(get_json_object(payload, '$.min_c') AS DOUBLE)          AS min_c,
       CAST(get_json_object(payload, '$.max_c') AS DOUBLE)          AS max_c,
       INPUT__FILE__NAME                                            AS source_file
FROM mr_temperature WHERE record_type = 'station_year';

CREATE VIEW IF NOT EXISTS station_trends AS
SELECT record_key                                                     AS station_id,
       CAST(get_json_object(payload, '$.slope_c_per_decade') AS DOUBLE) AS slope_c_per_decade,
       CAST(get_json_object(payload, '$.r2') AS DOUBLE)                 AS r2,
       INPUT__FILE__NAME                                                AS source_file
FROM mr_trends WHERE record_type = 'trend';

CREATE VIEW IF NOT EXISTS station_year_precipitation AS
SELECT split_part(record_key, '|', 1)                               AS station_id,
       CAST(split_part(record_key, '|', 2) AS INT)                  AS year,
       CAST(get_json_object(payload, '$.total_mm') AS DOUBLE)       AS total_mm,
       CAST(get_json_object(payload, '$.wet_days') AS INT)          AS wet_days,
       CAST(get_json_object(payload, '$.max_daily_mm') AS DOUBLE)   AS max_daily_mm
FROM mr_precipitation WHERE record_type = 'station_year';

-- Example analytical queries
-- Warmest station-years:
--   SELECT station_id, year, avg_c FROM station_year_temperature ORDER BY avg_c DESC LIMIT 10;
-- Regional annual mean from the normalised observations:
--   SELECT region, year, AVG(tavg_c) FROM weather_observations GROUP BY region, year ORDER BY region, year;
COMPUTE STATS weather_observations;
