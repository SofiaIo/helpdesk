SELECT set_config('search_path', current_database(), false) AS "Схема";

SELECT 'users' AS "Таблица", md5(string_agg(t::text, ',' ORDER BY id)) AS "Контрольная сумма" FROM users t
UNION ALL SELECT 'categories', md5(string_agg(t::text, ',' ORDER BY id)) FROM categories t
UNION ALL SELECT 'tickets', md5(string_agg(t::text, ',' ORDER BY id)) FROM tickets t
UNION ALL SELECT 'comments', md5(string_agg(t::text, ',' ORDER BY id)) FROM comments t;
