-- Supervisor demo account (fictional). Idempotent: re-running keeps one row.
INSERT INTO users (email, full_name, role, password_hash, group_label)
VALUES (
    'supervisor@edumind.demo',
    'Supervisor Demo',
    'supervisor',
    '$2b$12$YW1OSxv/neJU3I8o.cjNkuOPMes43KN06DWq8Xx7sbIVSLUw1N.tq',
    NULL
)
ON CONFLICT (email) DO NOTHING;
