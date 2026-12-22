SELECT current_database() AS db,
       COUNT(*) AS all_trips,
       COUNT(*) FILTER (WHERE t.is_valid) AS valid_trips,
       SUM(t.fare) FILTER (WHERE t.is_valid) AS revenue,
       COUNT(*) FILTER (WHERE d.name_ru IS NULL) AS missing_districts
FROM team24.team24_taxi t
LEFT JOIN team24.team24_districts d ON d.district = t.district;
