\pset footer off
\pset tuples_only on
\pset format unaligned
\pset pager off

SELECT
    tc.table_name || E'\t' ||
    kcu.column_name || E'\t' ||
    ccu.table_name || E'\t' ||
    ccu.column_name
FROM information_schema.table_constraints tc
         JOIN information_schema.key_column_usage kcu
              ON tc.constraint_name = kcu.constraint_name
                  AND tc.table_schema = kcu.table_schema
         JOIN information_schema.constraint_column_usage ccu
              ON ccu.constraint_name = tc.constraint_name
                  AND ccu.table_schema = tc.table_schema
WHERE tc.constraint_type = 'FOREIGN KEY'
  AND tc.table_schema = :'schema_name'
  AND ccu.table_schema = :'schema_name'
ORDER BY tc.table_name, kcu.column_name;