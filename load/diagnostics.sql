SET search_path TO sofia_iovashvili;
SELECT current_schema();
SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = current_schema() ORDER BY tablename, indexname;

EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM tickets ORDER BY created_at DESC, id DESC LIMIT 20;

EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM tickets WHERE status = 'in_progress' AND category_id = 2;

EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM tickets WHERE status = 'in_progress' AND category_id = 2
ORDER BY created_at DESC, id DESC LIMIT 20;

EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM comments WHERE ticket_id = 150 ORDER BY created_at;

EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM comments WHERE ticket_id = 80001 ORDER BY created_at;
