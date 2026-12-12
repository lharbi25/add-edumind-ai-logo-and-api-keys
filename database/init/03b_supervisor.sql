-- M3 migration: supervisor role + analytics tables.
-- Extends users.role CHECK with 'supervisor' (institution-level oversight role).

ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check
    CHECK (role IN ('admin', 'teacher', 'student', 'supervisor'));

-- Supervisor demo account (password: demo-supervisor-48, bcrypt hash generated at seed time
-- in 04_supervisor.sql so it can be rotated without editing the baseline).
