-- Только новая локальная база DuckDB. Имена таблиц и правила очистки из ДЗ №6.
CREATE SCHEMA team24;
CREATE TABLE team24.team24_taxi AS
WITH normalized AS (
    SELECT CAST(trip_id AS integer) AS trip_id,
           CAST(pickup_time AS timestamp) AS pickup_time,
           upper(left(trim(district), 1)) || lower(substr(trim(district), 2)) AS district,
           CAST(replace(trim(distance_km), ',', '.') AS decimal(10,2)) AS distance_km,
           CAST(nullif(nullif(lower(trim(fare)), 'n/a'), '') AS decimal(10,2)) AS fare,
           lower(trim(payment_type)) AS payment_type,
           CAST(rating AS smallint) AS rating
    FROM journal
)
SELECT *, pickup_time IS NOT NULL AND fare IS NOT NULL
          AND coalesce(distance_km > 0, false) AS is_valid
FROM normalized;

CREATE TABLE team24.team24_districts AS
SELECT * FROM (VALUES
    ('Center', 'Центр'), ('East', 'Восток'), ('North', 'Север'),
    ('South', 'Юг'), ('West', 'Запад')
) AS districts(district, name_ru);
