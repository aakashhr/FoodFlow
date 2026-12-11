-- Build the whole database with the sqlite3 command-line tool.
-- Run from the project folder:   sqlite3 data/foodflow.db < sql/build_all.sql
.read sql/01_schema.sql
.read sql/02_seed_data.sql
.read sql/03_indexes.sql
.read sql/04_views.sql
.read sql/05_triggers.sql
ANALYZE;
SELECT 'orders loaded: ' || COUNT(*) FROM orders;
