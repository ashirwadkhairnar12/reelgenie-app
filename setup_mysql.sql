-- ══════════════════════════════════════════════════════════════
-- setup_mysql.sql
-- Run ONCE as MySQL root to set up the database and app user.
--
-- HOW TO RUN:
--   mysql -u root -p < setup_mysql.sql
--
-- Then run Python migrations:
--   python -m database.models
-- ══════════════════════════════════════════════════════════════


-- ── Step 1: Create the database ───────────────────────────────
CREATE DATABASE IF NOT EXISTS reelgenie
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;


-- ── Step 2: Create the app user ───────────────────────────────
-- IMPORTANT: Change 'your_strong_mysql_password_here' to a real password
-- Use the same password in your .env file as DB_PASSWORD
CREATE USER IF NOT EXISTS 'reelgenie_user'@'localhost'
    IDENTIFIED BY '12345';


-- ── Step 3: Grant only what the app needs ─────────────────────
-- No SUPER, no FILE, no GRANT — principle of least privilege
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX, ALTER
    ON reelgenie.*
    TO 'reelgenie_user'@'localhost';


-- ── Step 4: Apply changes ─────────────────────────────────────
FLUSH PRIVILEGES;


-- ── Step 5: Verify ────────────────────────────────────────────
SHOW DATABASES LIKE 'reelgenie';
SELECT user, host FROM mysql.user WHERE user = 'reelgenie_user';


-- ── Future: When migrating to RDS ────────────────────────────
-- On RDS you won't run this file.
-- Just:
--   1. Create RDS MySQL instance in AWS Console
--   2. Connect as admin and run:
--        CREATE DATABASE reelgenie CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
--   3. Update DB_HOST in your .env to the RDS endpoint
--   4. Update DB_USER and DB_PASSWORD to your RDS credentials
--   5. Run: python -m database.models
-- That's it — zero code changes needed.

