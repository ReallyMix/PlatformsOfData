\set ON_ERROR_STOP on
\pset null '(NULL)'
\set ext :prefix '_ext'
\set taxi :prefix '_taxi'
\set districts :prefix '_districts'
\set daily :prefix '_daily'

BEGIN;
SELECT current_user, current_database();
SELECT current_user = 'team24' AND current_database() = 'idp' AS identity_ok \gset
\if :identity_ok
\else
    DO $$ BEGIN RAISE EXCEPTION 'Требуется team24/idp'; END $$;
\endif

CREATE EXTERNAL TABLE team24.:"ext" (
    trip_id integer, pickup_time timestamp, district text,
    distance_km text, fare text, payment_type text, rating smallint
)
LOCATION (:'uri')
FORMAT 'CSV' (HEADER DELIMITER ',' QUOTE '"')
ENCODING 'UTF8';

SELECT count(*) AS external_rows FROM team24.:"ext" \gset
\echo Строк в CSV: :file_rows | во внешней таблице: :external_rows

-- При ошибке транзакция восстановит предыдущие результаты.
DROP TABLE IF EXISTS team24.:"daily";
DROP TABLE IF EXISTS team24.:"districts";
DROP TABLE IF EXISTS team24.:"taxi";
CREATE TABLE team24.:"taxi" (
    trip_id integer NOT NULL, pickup_time timestamp, district text,
    distance_km numeric, fare numeric, payment_type text, rating smallint,
    is_valid boolean NOT NULL
) DISTRIBUTED BY (trip_id);

INSERT INTO team24.:"taxi"
WITH normalized AS (
    SELECT trip_id, pickup_time, initcap(trim(district)) AS district,
           replace(trim(distance_km), ',', '.')::numeric AS distance_km,
           nullif(nullif(lower(trim(fare)), 'n/a'), '')::numeric AS fare,
           lower(trim(payment_type)) AS payment_type, rating
    FROM team24.:"ext"
)
SELECT trip_id, pickup_time, district, distance_km, fare, payment_type, rating,
       pickup_time IS NOT NULL AND fare IS NOT NULL AND coalesce(distance_km > 0, false)
FROM normalized;

SELECT count(*) AS internal_rows, count(DISTINCT trip_id) AS distinct_ids,
       count(*) FILTER (WHERE is_valid) AS valid_rows,
       count(*) FILTER (WHERE NOT is_valid) AS invalid_rows
FROM team24.:"taxi" \gset
\echo Строк во внутренней таблице: :internal_rows | уникальных trip_id: :distinct_ids
\echo По правилам ДЗ №5 пригодны: :valid_rows | исключены из аналитики: :invalid_rows

\echo Распределение по первичным сегментам
WITH per_segment AS (
    SELECT gp_segment_id AS seg, count(*) AS n
    FROM team24.:"taxi" GROUP BY gp_segment_id
)
SELECT coalesce(sum(n) FILTER (WHERE seg = 0), 0)::bigint AS seg0,
       coalesce(sum(n) FILTER (WHERE seg = 1), 0)::bigint AS seg1
FROM per_segment \gset
SELECT :seg0 AS segment_0_rows, :seg1 AS segment_1_rows,
       round(greatest(:seg0, :seg1)::numeric / nullif(least(:seg0, :seg1), 0), 3) AS skew_ratio;

SELECT :file_rows = :external_rows AND :external_rows = :internal_rows
       AND :internal_rows = 564 AND :distinct_ids = :internal_rows AND :valid_rows = 547
       AND :seg0 + :seg1 = :internal_rows AND least(:seg0, :seg1) > 0
       AND greatest(:seg0, :seg1) <= 2 * least(:seg0, :seg1) AS load_ok \gset
\if :load_ok
\else
    DO $$ BEGIN RAISE EXCEPTION 'Проверьте версию CSV, число строк и перекос сегментов'; END $$;
\endif

CREATE TABLE team24.:"districts" (district text NOT NULL, name_ru text NOT NULL)
DISTRIBUTED REPLICATED;
INSERT INTO team24.:"districts" VALUES
    ('Center', 'Центр'), ('East', 'Восток'), ('North', 'Север'),
    ('South', 'Юг'), ('West', 'Запад');

ANALYZE team24.:"taxi";
ANALYZE team24.:"districts";

\echo 1. Число поездок и выручка по способу оплаты
SELECT payment_type, count(*) AS trips, sum(fare) AS total_fare,
       round(avg(distance_km), 2) AS avg_distance_km
FROM team24.:"taxi"
WHERE is_valid
GROUP BY payment_type
ORDER BY trips DESC, payment_type;

\echo 2. Районы по выручке и доля оплат картой
SELECT d.name_ru, count(*) AS trips, sum(t.fare) AS total_fare,
       round(100 * avg(CASE WHEN t.payment_type = 'card' THEN 1 ELSE 0 END), 1) AS card_share_pct
FROM team24.:"taxi" AS t
JOIN team24.:"districts" AS d ON d.district = t.district
WHERE t.is_valid
GROUP BY d.name_ru
ORDER BY total_fare DESC, d.name_ru;

SELECT count(*) = :valid_rows AS join_ok
FROM team24.:"taxi" t JOIN team24.:"districts" d USING (district)
WHERE t.is_valid \gset

CREATE TABLE team24.:"daily" AS
SELECT pickup_time::date AS trip_date, count(*) AS trips, sum(fare) AS total_fare,
       round(avg(distance_km), 2) AS avg_distance_km
FROM team24.:"taxi" WHERE is_valid
GROUP BY pickup_time::date
DISTRIBUTED BY (trip_date);
ANALYZE team24.:"daily";
\echo Дневная витрина
SELECT * FROM team24.:"daily" ORDER BY trip_date;
SELECT count(*) AS days, sum(trips) AS trips, sum(total_fare) AS revenue
FROM team24.:"daily" \gset result_
\echo Всего дней: :result_days | поездок: :result_trips | выручка: :result_revenue
SELECT :'join_ok'::boolean AND :result_days = 5 AND :result_trips = :valid_rows
       AND :result_revenue = 340477.11 AS analytics_ok \gset
\if :analytics_ok
\else
    DO $$ BEGIN RAISE EXCEPTION 'Проверьте справочник, дневные итоги и выручку'; END $$;
\endif

DROP EXTERNAL TABLE team24.:"ext";
SELECT to_regclass(format('%I.%I', 'team24', :'ext')) IS NULL AS external_table_removed;

\echo Размер на диске: таблица поездок, справочник, витрина и сумма (байт)
WITH sizes AS MATERIALIZED (
    SELECT relname, pg_total_relation_size(oid) AS bytes
    FROM gp_dist_random('pg_class')
    WHERE relnamespace = 'team24'::regnamespace AND relname IN (:'taxi', :'districts', :'daily')
)
SELECT coalesce(relname::text, 'ИТОГО') AS relation, sum(bytes)::bigint AS bytes
FROM sizes GROUP BY ROLLUP(relname) ORDER BY grouping(relname), relname;
COMMIT;
