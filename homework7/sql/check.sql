-- Проверки источников в idp. Все запросы только читают данные.
SELECT current_database() AS database_name, current_user AS connected_as;

SELECT COUNT(*) AS raw_rows, COUNT(DISTINCT trip_id) AS unique_ids,
       COUNT(*) FILTER (WHERE is_valid) AS valid_rows,
       COUNT(*) FILTER (WHERE NOT is_valid) AS rejected_rows
FROM team24.team24_taxi;

-- Если справочник содержит дубли, JOIN может умножить число строк и выручку.
SELECT COUNT(*) AS joined_rows, COUNT(DISTINCT t.trip_id) AS unique_ids,
       COUNT(*) FILTER (WHERE d.name_ru IS NULL) AS missing_districts,
       COUNT(DISTINCT d.name_ru) AS districts, COUNT(DISTINCT t.pickup_time::date) AS days,
       SUM(t.fare) AS revenue, ROUND(AVG(t.fare), 2) AS avg_fare,
       ROUND(AVG(t.distance_km), 2) AS avg_km,
       ROUND(100.0 * AVG(CASE WHEN t.payment_type='card' THEN 1 ELSE 0 END), 1) AS card_pct
FROM team24.team24_taxi t
LEFT JOIN team24.team24_districts d ON t.district = d.district
WHERE t.is_valid;

SELECT pickup_time::date AS trip_date, COUNT(*) AS trips, SUM(fare) AS revenue,
       ROUND(AVG(fare), 2) AS avg_fare, ROUND(AVG(distance_km), 2) AS avg_km
FROM team24.team24_taxi WHERE is_valid
GROUP BY pickup_time::date ORDER BY trip_date;

SELECT d.name_ru AS district, COUNT(*) AS trips, SUM(t.fare) AS revenue,
       ROUND(100.0 * AVG(CASE WHEN t.payment_type='card' THEN 1 ELSE 0 END), 1) AS card_pct
FROM team24.team24_taxi t
LEFT JOIN team24.team24_districts d ON d.district = t.district
WHERE t.is_valid GROUP BY d.name_ru ORDER BY revenue DESC;

SELECT payment_type, COUNT(*) AS trips, SUM(fare) AS revenue,
       ROUND(AVG(distance_km), 2) AS avg_km
FROM team24.team24_taxi WHERE is_valid
GROUP BY payment_type ORDER BY trips DESC;

-- Норма — пустая выдача. Сравнение по дням с сохранённой витриной ДЗ №6.
WITH actual AS (
    SELECT pickup_time::date AS trip_date, COUNT(*) AS trips, SUM(fare) AS total_fare,
           ROUND(AVG(distance_km), 2) AS avg_distance_km
    FROM team24.team24_taxi WHERE is_valid GROUP BY pickup_time::date
)
SELECT COALESCE(a.trip_date, b.trip_date) AS day_with_difference,
       a.trips AS new_trips, b.trips AS hw6_trips,
       a.total_fare AS new_fare, b.total_fare AS hw6_fare,
       a.avg_distance_km AS new_km, b.avg_distance_km AS hw6_km
FROM actual a FULL JOIN team24.team24_daily b ON a.trip_date = b.trip_date
WHERE a.trips IS DISTINCT FROM b.trips
   OR a.total_fare IS DISTINCT FROM b.total_fare
   OR a.avg_distance_km IS DISTINCT FROM b.avg_distance_km
ORDER BY day_with_difference;
