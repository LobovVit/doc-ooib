\pset footer off
\pset tuples_only off
\pset format aligned
\pset border 2
\pset pager off

SELECT
    table_name,
    column_name,
    CASE
        WHEN data_type = 'ARRAY' THEN 'ARRAY'
        ELSE data_type
    END AS data_type,
    is_nullable,
    COALESCE(column_default, '') AS column_default
FROM information_schema.columns
WHERE table_schema = :'schema_name'
ORDER BY table_name, ordinal_position;