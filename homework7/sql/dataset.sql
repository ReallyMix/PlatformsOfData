SELECT
    t.trip_id,
    t.pickup_time,
    CAST(t.pickup_time AS date) AS trip_date,
    CAST(CAST(t.pickup_time AS date) AS varchar(10)) AS "Дата",
    COALESCE(d.name_ru, t.district, 'Не указан') AS district_ru,
    CASE t.payment_type
        WHEN 'card' THEN 'Карта'
        WHEN 'cash' THEN 'Наличные'
        ELSE 'Другое'
    END AS payment_ru,
    t.distance_km,
    t.fare,
    t.rating,
    CASE WHEN t.payment_type = 'card' THEN 1 ELSE 0 END AS paid_by_card
FROM team24.team24_taxi AS t
LEFT JOIN team24.team24_districts AS d ON d.district = t.district
WHERE t.is_valid
