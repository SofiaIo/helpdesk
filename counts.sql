SELECT set_config('search_path', current_database(), false) AS "Схема";

SELECT 'users' AS "Таблица", count(*) AS "Записей" FROM users
UNION ALL SELECT 'categories', count(*) FROM categories
UNION ALL SELECT 'tickets', count(*) FROM tickets
UNION ALL SELECT 'comments', count(*) FROM comments;
