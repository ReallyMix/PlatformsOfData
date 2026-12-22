-- Только для координатора Cloudberry/Greenplum. На учебном кластере два сегмента.
WITH counts AS (
    SELECT gp_segment_id AS seg, COUNT(*) AS n
    FROM team24.team24_taxi GROUP BY gp_segment_id
), pair AS (
    SELECT COALESCE(SUM(n) FILTER (WHERE seg=0),0) AS seg0,
           COALESCE(SUM(n) FILTER (WHERE seg=1),0) AS seg1,
           COALESCE(SUM(n) FILTER (WHERE seg NOT IN (0,1)),0) AS other_rows
    FROM counts
)
SELECT seg0, seg1, other_rows,
       ROUND(GREATEST(seg0,seg1)::numeric / NULLIF(LEAST(seg0,seg1),0),3) AS max_to_min
FROM pair;

-- Замер по методике ДЗ №6 на сегментах, включая индексы и TOAST.
WITH sizes AS MATERIALIZED (
    SELECT relname, pg_total_relation_size(oid) AS bytes
    FROM gp_dist_random('pg_class')
    WHERE relnamespace = 'team24'::regnamespace
      AND relname IN ('team24_taxi', 'team24_districts', 'team24_daily')
)
SELECT COALESCE(relname::text, 'ИТОГО') AS relation, SUM(bytes)::bigint AS bytes
FROM sizes GROUP BY ROLLUP(relname) ORDER BY GROUPING(relname), relname;
