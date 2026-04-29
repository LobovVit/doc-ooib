\pset footer off
\pset tuples_only on
\pset format unaligned
\pset pager off

SELECT
    c.table_name || E'\t' ||
    c.column_name || E'\t' ||
    CASE WHEN c.data_type = 'ARRAY' THEN 'ARRAY' ELSE c.data_type END || E'\t' ||
    c.is_nullable || E'\t' ||
    COALESCE(c.column_default, '') || E'\t' ||
    CASE WHEN tc.constraint_type = 'PRIMARY KEY' THEN 'YES' ELSE 'NO' END
FROM information_schema.columns c
         LEFT JOIN (
    SELECT
        kcu.table_schema,
        kcu.table_name,
        kcu.column_name,
        tc.constraint_type
    FROM information_schema.table_constraints tc
             JOIN information_schema.key_column_usage kcu
                  ON tc.constraint_name = kcu.constraint_name
                      AND tc.table_schema = kcu.table_schema
    WHERE tc.constraint_type = 'PRIMARY KEY'
) tc
                   ON tc.table_schema = c.table_schema
                       AND tc.table_name = c.table_name
                       AND tc.column_name = c.column_name
WHERE c.table_schema = :'schema_name'
ORDER BY c.table_name, c.ordinal_position;