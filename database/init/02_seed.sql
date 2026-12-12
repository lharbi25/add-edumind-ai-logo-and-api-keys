-- EduMind AI seed data
-- Fictional data only. No real names, photos, or physical-person data.

-- -----------------------------------------------------------------------------
-- Truncate existing data (Docker init runs on a fresh volume, but keep safe)
-- -----------------------------------------------------------------------------
TRUNCATE TABLE audit_log, proctoring_incidents, proctoring_sessions,
              skill_scores, mock_attempts, mock_exams, allocations,
              exam_registrations, exams, past_exams, document_chunks,
              documents, courses, room_bookings, rooms, users
RESTART IDENTITY CASCADE;

-- -----------------------------------------------------------------------------
-- 1. Named users: 12 accounts (3 demo + 3 teachers + 6 students)
-- -----------------------------------------------------------------------------
INSERT INTO users (email, full_name, role, password_hash, group_label)
VALUES
    ('admin@edumind.demo',    'Admin Demo',       'admin',    '$2b$12$ofAh96/aQOWlOLy2XwlU6u2czEAkFPphkuxHVvAXzTnMiH5uv2i8e', NULL),
    ('teacher@edumind.demo',  'Teacher Demo',     'teacher',  '$2b$12$vdK7MgttYvpvMsvASGjXceFarOaaDBQ4CzOK1QaNGZUnHKpxWPovC', NULL),
    ('student@edumind.demo',  'Student Demo',     'student',  '$2b$12$kWpn06DSyVnRVT7PNXnX9./cf9EqGIk0BCxQALPRjXp2ydeZLiq/y', 'G1'),
    ('t.dupont@edumind.demo', 'Thomas Dupont',    'teacher',  '$2b$12$4rK1LOV4cYoquooBznc/sOJd/xo77IA2cCjEBqD0qMjRH2J6YJS8u', NULL),
    ('t.morel@edumind.demo',  'Tatiana Morel',    'teacher',  '$2b$12$4rK1LOV4cYoquooBznc/sOJd/xo77IA2cCjEBqD0qMjRH2J6YJS8u', NULL),
    ('t.nguyen@edumind.demo', 'Tuan Nguyen',      'teacher',  '$2b$12$4rK1LOV4cYoquooBznc/sOJd/xo77IA2cCjEBqD0qMjRH2J6YJS8u', NULL),
    ('s.bernard@edumind.demo','Sophie Bernard',   'student',  '$2b$12$4rK1LOV4cYoquooBznc/sOJd/xo77IA2cCjEBqD0qMjRH2J6YJS8u', 'G1'),
    ('s.petit@edumind.demo',  'Samuel Petit',     'student',  '$2b$12$4rK1LOV4cYoquooBznc/sOJd/xo77IA2cCjEBqD0qMjRH2J6YJS8u', 'G1'),
    ('s.robert@edumind.demo', 'Sara Robert',      'student',  '$2b$12$4rK1LOV4cYoquooBznc/sOJd/xo77IA2cCjEBqD0qMjRH2J6YJS8u', 'G2'),
    ('s.richard@edumind.demo','Simon Richard',    'student',  '$2b$12$4rK1LOV4cYoquooBznc/sOJd/xo77IA2cCjEBqD0qMjRH2J6YJS8u', 'G2'),
    ('s.durand@edumind.demo', 'Sylvie Durand',    'student',  '$2b$12$4rK1LOV4cYoquooBznc/sOJd/xo77IA2cCjEBqD0qMjRH2J6YJS8u', 'G3'),
    ('s.lefebvre@edumind.demo','Stéphane Lefebvre','student', '$2b$12$4rK1LOV4cYoquooBznc/sOJd/xo77IA2cCjEBqD0qMjRH2J6YJS8u', 'G3');

-- -----------------------------------------------------------------------------
-- 2. Generated students for realistic exam volumes (S001-S120)
-- -----------------------------------------------------------------------------
INSERT INTO users (email, full_name, role, password_hash, group_label)
SELECT
    's' || LPAD(n::TEXT, 3, '0') || '@edumind.demo',
    'Student ' || LPAD(n::TEXT, 3, '0'),
    'student',
    '$2b$12$4rK1LOV4cYoquooBznc/sOJd/xo77IA2cCjEBqD0qMjRH2J6YJS8u',
    CASE WHEN n % 3 = 0 THEN 'G1' WHEN n % 3 = 1 THEN 'G2' ELSE 'G3' END
FROM generate_series(1, 120) AS n;

-- -----------------------------------------------------------------------------
-- 3. Rooms: 12 rooms across two buildings
-- -----------------------------------------------------------------------------
INSERT INTO rooms (code, building, capacity, features, camera, active)
VALUES
    ('AMPHI-A',  'Bâtiment Sciences', 120, ARRAY['projector','camera','micro'], TRUE,  TRUE),
    ('S101',     'Bâtiment Sciences',  30, ARRAY['projector','camera'],        TRUE,  TRUE),
    ('S102',     'Bâtiment Sciences',  30, ARRAY['projector','camera'],        TRUE,  TRUE),
    ('S103',     'Bâtiment Sciences',  30, ARRAY['projector'],                 FALSE, TRUE),
    ('S104',     'Bâtiment Sciences',  30, ARRAY['projector','camera'],        TRUE,  TRUE),
    ('S201',     'Bâtiment Lettres',   25, ARRAY['projector'],                 FALSE, TRUE),
    ('S202',     'Bâtiment Lettres',   25, ARRAY['projector','camera'],        TRUE,  TRUE),
    ('S203',     'Bâtiment Lettres',   25, ARRAY['projector'],                 FALSE, TRUE),
    ('S204',     'Bâtiment Lettres',   25, ARRAY['projector','camera'],        TRUE,  TRUE),
    ('LAB-A',    'Bâtiment Sciences',  20, ARRAY['pc','camera'],               TRUE,  TRUE),
    ('LAB-B',    'Bâtiment Sciences',  20, ARRAY['pc'],                        FALSE, TRUE),
    ('SALLE-MR', 'Bâtiment Lettres',   15, ARRAY['projector','camera'],        TRUE,  TRUE);

-- -----------------------------------------------------------------------------
-- 4. Courses: 6 courses, each assigned to a teacher
-- -----------------------------------------------------------------------------
INSERT INTO courses (code, title, description, teacher_id)
VALUES
    ('WEB101', 'Programmation Web',     'HTML, CSS, JavaScript et frameworks modernes.',        (SELECT id FROM users WHERE email = 't.dupont@edumind.demo')),
    ('DB201',  'Bases de données',      'Modélisation, SQL, normalisation et transactions.',      (SELECT id FROM users WHERE email = 't.morel@edumind.demo')),
    ('ALG301', 'Algorithmes avancés',   'Complexité, graphes, programmation dynamique.',          (SELECT id FROM users WHERE email = 't.nguyen@edumind.demo')),
    ('NET201', 'Réseaux',               'Protocoles, adressage, routage et sécurité réseau.',     (SELECT id FROM users WHERE email = 't.dupont@edumind.demo')),
    ('ML101',  'Introduction au ML',    'Apprentissage supervisé et non supervisé.',              (SELECT id FROM users WHERE email = 't.morel@edumind.demo')),
    ('SEC301', 'Sécurité informatique', 'Cryptographie, authentification et menaces.',          (SELECT id FROM users WHERE email = 't.nguyen@edumind.demo'));

-- -----------------------------------------------------------------------------
-- 5. Documents and chunks: 9 documents, ~240 chunks total
-- -----------------------------------------------------------------------------
WITH inserted_docs AS (
    INSERT INTO documents (course_id, title, file_path, content, status)
    VALUES
        ((SELECT id FROM courses WHERE code = 'WEB101'), 'Cours HTML/CSS',            'docs/web_html.pdf',   'Introduction à HTML et CSS.', 'active'),
        ((SELECT id FROM courses WHERE code = 'WEB101'), 'JavaScript moderne',        'docs/web_js.pdf',     'ES6+, modules, async/await.', 'active'),
        ((SELECT id FROM courses WHERE code = 'WEB101'), 'Frameworks frontend',     'docs/web_fw.pdf',     'Vue, React et Angular.',      'active'),
        ((SELECT id FROM courses WHERE code = 'DB201'),  'Modélisation relationnelle','docs/db_model.pdf',   'Entités, associations, normalisation.', 'active'),
        ((SELECT id FROM courses WHERE code = 'DB201'),  'SQL avancé',                'docs/db_sql.pdf',     'Jointures, sous-requêtes, index.',    'active'),
        ((SELECT id FROM courses WHERE code = 'ALG301'), 'Complexité',                'docs/alg_complex.pdf','Notations O, Omega, Theta.',            'active'),
        ((SELECT id FROM courses WHERE code = 'ALG301'), 'Graphes',                   'docs/alg_graph.pdf',  'Parcours, plus courts chemins, flux.',  'active'),
        ((SELECT id FROM courses WHERE code = 'NET201'), 'Protocoles IP',             'docs/net_ip.pdf',     'Adressage IPv4/IPv6, TCP/UDP.',         'active'),
        ((SELECT id FROM courses WHERE code = 'SEC301'), 'Cryptographie',             'docs/sec_crypto.pdf', 'Chiffrement symétrique et asymétrique.','active')
    RETURNING id, title
)
INSERT INTO document_chunks (document_id, chunk_index, content, payload)
SELECT d.id, g.n, 'Chunk ' || g.n || ' du document ' || d.title || '. Contenu pédagogique factice généré pour le prototype EduMind AI.', '{}'::jsonb
FROM inserted_docs d
CROSS JOIN generate_series(1, 27) AS g(n);

-- -----------------------------------------------------------------------------
-- 6. Past exams: 4 items
-- -----------------------------------------------------------------------------
INSERT INTO past_exams (course_id, title, year, content, questions_json)
VALUES
    ((SELECT id FROM courses WHERE code = 'WEB101'), 'Examen WEB 2024', 2024, 'QCM et exercices.', '[{"type":"qcm","question":"Quelle balise crée un lien ?","options":["a","link","href","url"],"answer":"a"}]'::jsonb),
    ((SELECT id FROM courses WHERE code = 'DB201'),  'Examen DB 2024',  2024, 'SQL et modélisation.', '[{"type":"open","question":"Définissez la troisième forme normale.","answer":"..."}]'::jsonb),
    ((SELECT id FROM courses WHERE code = 'ALG301'), 'Examen ALG 2023', 2023, 'Complexité et graphes.', '[{"type":"code","question":"Implémentez Dijkstra.","answer":"..."}]'::jsonb),
    ((SELECT id FROM courses WHERE code = 'DB201'),  'Examen DB 2023',  2023, 'Transactions et index.', '[{"type":"qcm","question":"Quel isollement évite les lectures fantômes ?","options":["READ UNCOMMITTED","READ COMMITTED","REPEATABLE READ","SERIALIZABLE"],"answer":"SERIALIZABLE"}]'::jsonb);

-- -----------------------------------------------------------------------------
-- 7. Exams: 3 exams (120 + 30 + 30 registrations = 180 total)
-- -----------------------------------------------------------------------------
INSERT INTO exams (course_id, title, starts_at, duration_min, status, created_by)
VALUES
    ((SELECT id FROM courses WHERE code = 'WEB101'), 'Examen Programmation Web', '2027-01-15T09:00:00+01:00', 120, 'published', (SELECT id FROM users WHERE email = 'admin@edumind.demo')),
    ((SELECT id FROM courses WHERE code = 'DB201'),  'Examen Bases de données',  '2027-01-22T14:00:00+01:00',  90, 'published', (SELECT id FROM users WHERE email = 'admin@edumind.demo')),
    ((SELECT id FROM courses WHERE code = 'ALG301'), 'Examen Algorithmes',       '2027-02-05T09:00:00+01:00', 120, 'draft',     (SELECT id FROM users WHERE email = 'admin@edumind.demo'));

-- -----------------------------------------------------------------------------
-- 8. Exam registrations: 180 total
-- -----------------------------------------------------------------------------
-- Exam 1: generated students S001-S120 (120 registrations)
INSERT INTO exam_registrations (exam_id, user_id, group_label)
SELECT
    (SELECT id FROM exams WHERE title = 'Examen Programmation Web'),
    u.id,
    u.group_label
FROM users u
WHERE u.email ~ '^s[0-9]{3}@edumind\.demo$'
  AND CAST(SUBSTRING(u.email FROM 2 FOR 3) AS INTEGER) BETWEEN 1 AND 120;

-- Exam 2: S001-S030 (30 registrations)
INSERT INTO exam_registrations (exam_id, user_id, group_label)
SELECT
    (SELECT id FROM exams WHERE title = 'Examen Bases de données'),
    u.id,
    u.group_label
FROM users u
WHERE u.email ~ '^s[0-9]{3}@edumind\.demo$'
  AND CAST(SUBSTRING(u.email FROM 2 FOR 3) AS INTEGER) BETWEEN 1 AND 30;

-- Exam 3: S031-S060 (30 registrations)
INSERT INTO exam_registrations (exam_id, user_id, group_label)
SELECT
    (SELECT id FROM exams WHERE title = 'Examen Algorithmes'),
    u.id,
    u.group_label
FROM users u
WHERE u.email ~ '^s[0-9]{3}@edumind\.demo$'
  AND CAST(SUBSTRING(u.email FROM 2 FOR 3) AS INTEGER) BETWEEN 31 AND 60;

-- -----------------------------------------------------------------------------
-- 9. Mock exam sample (for the student learning demo)
-- -----------------------------------------------------------------------------
INSERT INTO mock_exams (course_id, title, blueprint, questions_json, created_by)
VALUES
    ((SELECT id FROM courses WHERE code = 'DB201'),
     'Mock exam — Bases de données',
     '{"mcq":5,"open":3,"total":8}'::jsonb,
     '[
        {"id":"q1","type":"mcq","text":"Quelle clause filtre les lignes ?","options":["WHERE","HAVING","GROUP BY","ORDER BY"],"correct":0,"weight":1},
        {"id":"q2","type":"mcq","text":"Quel type de jointure conserve toutes les lignes de la table gauche ?","options":["INNER","LEFT","RIGHT","FULL"],"correct":1,"weight":1},
        {"id":"q3","type":"mcq","text":"Quelle normalisation élimine les dépendances transitives ?","options":["1NF","2NF","3NF","BCNF"],"correct":2,"weight":1},
        {"id":"q4","type":"mcq","text":"Quel isollement est le plus strict ?","options":["READ UNCOMMITTED","READ COMMITTED","REPEATABLE READ","SERIALIZABLE"],"correct":3,"weight":1},
        {"id":"q5","type":"mcq","text":"Quel index accélère les recherches par égalité ?","options":["B-tree","Hash","GiST","GIN"],"correct":0,"weight":1},
        {"id":"q6","type":"open","text":"Définissez une clé étrangère.","keywords":["référence","intégrité","relation"],"weight":2},
        {"id":"q7","type":"open","text":"Expliquez la différence entre DELETE et TRUNCATE.","keywords":["log","rollback","where"],"weight":2},
        {"id":"q8","type":"open","text":"Citez deux avantages de la normalisation.","keywords":["redondance","anomalies","cohérence"],"weight":2}
     ]'::jsonb,
     (SELECT id FROM users WHERE email = 't.morel@edumind.demo'));

-- -----------------------------------------------------------------------------
-- 10. Proctoring sessions and incidents: 6 sessions, 12 incidents
-- -----------------------------------------------------------------------------
WITH sessions AS (
    INSERT INTO proctoring_sessions (exam_id, room_id, source, retention_until, started_at)
    VALUES
        ((SELECT id FROM exams WHERE title = 'Examen Programmation Web'), (SELECT id FROM rooms WHERE code = 'AMPHI-A'), 'sample-clip-amphi-a.mp4',  NOW() + INTERVAL '7 days', NOW() - INTERVAL '2 hours'),
        ((SELECT id FROM exams WHERE title = 'Examen Programmation Web'), (SELECT id FROM rooms WHERE code = 'S101'),      'sample-clip-s101.mp4',     NOW() + INTERVAL '7 days', NOW() - INTERVAL '2 hours'),
        ((SELECT id FROM exams WHERE title = 'Examen Programmation Web'), (SELECT id FROM rooms WHERE code = 'S102'),      'sample-clip-s102.mp4',     NOW() + INTERVAL '7 days', NOW() - INTERVAL '2 hours'),
        ((SELECT id FROM exams WHERE title = 'Examen Bases de données'),  (SELECT id FROM rooms WHERE code = 'S201'),      'sample-clip-s201.mp4',     NOW() + INTERVAL '7 days', NOW() - INTERVAL '1 hour'),
        ((SELECT id FROM exams WHERE title = 'Examen Bases de données'),  (SELECT id FROM rooms WHERE code = 'S202'),      'sample-clip-s202.mp4',     NOW() + INTERVAL '7 days', NOW() - INTERVAL '1 hour'),
        ((SELECT id FROM exams WHERE title = 'Examen Algorithmes'),       (SELECT id FROM rooms WHERE code = 'LAB-A'),      'sample-clip-laba.mp4',     NOW() + INTERVAL '7 days', NOW() - INTERVAL '30 minutes')
    RETURNING id, source
)
INSERT INTO proctoring_incidents (session_id, type, severity, confidence, clip_ref, seat_label, status)
SELECT s.id,
       t.type,
       t.severity,
       t.confidence,
       'clip-' || t.seat || '-' || t.type || '.mp4',
       t.seat,
       'pending'
FROM sessions s
JOIN (
    VALUES
        ('sample-clip-amphi-a.mp4', 'second_presence',   'high',   0.85, 'AMPHI-A-05'),
        ('sample-clip-amphi-a.mp4', 'prolonged_inactivity','medium', 0.72, 'AMPHI-A-12'),
        ('sample-clip-s101.mp4',    'silhouette_absent', 'high',   0.91, 'S101-03'),
        ('sample-clip-s101.mp4',    'place_occlusion',   'low',    0.55, 'S101-07'),
        ('sample-clip-s102.mp4',    'second_presence',   'high',   0.88, 'S102-02'),
        ('sample-clip-s102.mp4',    'prolonged_inactivity','low',  0.48, 'S102-09'),
        ('sample-clip-s201.mp4',    'silhouette_absent', 'medium', 0.66, 'S201-04'),
        ('sample-clip-s201.mp4',    'place_occlusion',   'medium', 0.74, 'S201-10'),
        ('sample-clip-s202.mp4',    'second_presence',   'high',   0.83, 'S202-06'),
        ('sample-clip-s202.mp4',    'prolonged_inactivity','medium',0.71, 'S202-10'),
        ('sample-clip-laba.mp4',    'second_presence',   'high',   0.79, 'LAB-A-01'),
        ('sample-clip-laba.mp4',    'place_occlusion',   'low',    0.52, 'LAB-A-03')
) AS t(source, type, severity, confidence, seat) ON s.source = t.source;

-- -----------------------------------------------------------------------------
-- 11. Sample audit log entries
-- -----------------------------------------------------------------------------
INSERT INTO audit_log (actor_id, action, entity, entity_id, payload)
SELECT
    (SELECT id FROM users WHERE email = 'admin@edumind.demo'),
    'SEED_LOAD',
    'database',
    NULL,
    jsonb_build_object(
        'users', (SELECT COUNT(*) FROM users),
        'rooms', (SELECT COUNT(*) FROM rooms),
        'courses', (SELECT COUNT(*) FROM courses),
        'documents', (SELECT COUNT(*) FROM documents),
        'chunks', (SELECT COUNT(*) FROM document_chunks),
        'exams', (SELECT COUNT(*) FROM exams),
        'registrations', (SELECT COUNT(*) FROM exam_registrations),
        'incidents', (SELECT COUNT(*) FROM proctoring_incidents)
    );
