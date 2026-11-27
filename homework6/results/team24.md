# ДЗ №6 · отчёт team24

Дата запуска: 2026-11-27 15:52:34 UTC

~~~text
SSH: ssh team24@171.22.73.82
CSV: ./trips.csv (27488 байт, 564 записей)
LOCATION: gpfdist://team-05-en:8081/team24/team24_hw6_SOdfN99y.csv
Null display is "(NULL)".
BEGIN
 current_user | current_database 
--------------+------------------
 team24       | idp
(1 row)

psql:sql/homework6.sql:22: NOTICE:  HEADER means that each one of the data files has a header row
CREATE EXTERNAL TABLE
psql:sql/homework6.sql:24: NOTICE:  HEADER means that each one of the data files has a header row
Строк в CSV: 564 | во внешней таблице: 564
psql:sql/homework6.sql:28: NOTICE:  table "team24_daily" does not exist, skipping
DROP TABLE
psql:sql/homework6.sql:29: NOTICE:  table "team24_districts" does not exist, skipping
DROP TABLE
psql:sql/homework6.sql:30: NOTICE:  table "team24_taxi" does not exist, skipping
DROP TABLE
CREATE TABLE
psql:sql/homework6.sql:47: NOTICE:  HEADER means that each one of the data files has a header row
INSERT 0 564
Строк во внутренней таблице: 564 | уникальных trip_id: 564
По правилам ДЗ №5 пригодны: 547 | исключены из аналитики: 17
Распределение по первичным сегментам
 segment_0_rows | segment_1_rows | skew_ratio 
----------------+----------------+------------
            289 |            275 |      1.051
(1 row)

CREATE TABLE
INSERT 0 5
ANALYZE
ANALYZE
1. Число поездок и выручка по способу оплаты
 payment_type | trips | total_fare | avg_distance_km 
--------------+-------+------------+-----------------
 card         |   368 |  222696.83 |           12.47
 cash         |   179 |  117780.28 |           13.75
(2 rows)

2. Районы по выручке и доля оплат картой
 name_ru | trips | total_fare | card_share_pct 
---------+-------+------------+----------------
 Юг      |   119 |   74907.70 |           67.2
 Запад   |   115 |   71679.86 |           61.7
 Восток  |   107 |   66350.76 |           66.4
 Север   |   102 |   65424.33 |           71.6
 Центр   |   104 |   62114.46 |           70.2
(5 rows)

SELECT 5
ANALYZE
Дневная витрина
 trip_date  | trips | total_fare | avg_distance_km 
------------+-------+------------+-----------------
 2026-11-03 |   101 |   62862.15 |           12.90
 2026-11-04 |   108 |   67537.00 |           13.06
 2026-11-05 |   123 |   76506.85 |           12.89
 2026-11-06 |   112 |   68299.93 |           12.63
 2026-11-07 |   103 |   65271.18 |           13.00
(5 rows)

Всего дней: 5 | поездок: 547 | выручка: 340477.11
DROP FOREIGN TABLE
 external_table_removed 
------------------------
 t
(1 row)

Размер на диске: таблица поездок, справочник, витрина и сумма (байт)
     relation     | bytes  
------------------+--------
 team24_daily     | 131072
 team24_districts | 131072
 team24_taxi      | 131072
 ИТОГО            | 393216
(4 rows)

COMMIT
Временный CSV удалён: /srv/gpfdist/team24/team24_hw6_SOdfN99y.csv
~~~
