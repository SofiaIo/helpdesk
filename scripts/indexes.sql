SELECT tablename AS "Таблица", indexname AS "Индекс", indexdef AS "Определение"
FROM pg_indexes
WHERE schemaname = current_database()
ORDER BY tablename, indexname;
