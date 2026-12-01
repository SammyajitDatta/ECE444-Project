-- Preserve any previously entered interview types before retiring the column.
DO $migration$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'interviews'::regclass
               AND attname = 'interview_type' AND NOT attisdropped) THEN
        IF EXISTS (SELECT 1 FROM interviews WHERE interview_type IS NOT NULL) THEN
            CREATE TABLE IF NOT EXISTS legacy_interview_types (
                interview_id bigint PRIMARY KEY REFERENCES interviews(id) ON DELETE CASCADE,
                interview_type text NOT NULL
            );
            INSERT INTO legacy_interview_types
            SELECT id, interview_type FROM interviews WHERE interview_type IS NOT NULL;
        END IF;
        ALTER TABLE interviews DROP COLUMN interview_type;
    END IF;
END
$migration$;

UPDATE interviews SET location = 'Online'
WHERE lower(btrim(location)) = 'online' AND location <> 'Online';

WITH normalized AS (
    SELECT i.id, COALESCE((
        SELECT jsonb_agg(cleaned ORDER BY ordinal) FILTER (WHERE cleaned <> '')
        FROM jsonb_array_elements_text(i.questions) WITH ORDINALITY AS q(question, ordinal)
        CROSS JOIN LATERAL (SELECT regexp_replace(question, '^[[:space:]]+|[[:space:]?？]+$', '', 'g') AS cleaned) AS normalized_question
    ), '[]'::jsonb) AS questions
    FROM interviews i
)
UPDATE interviews i SET questions = n.questions
FROM normalized n WHERE i.id = n.id AND i.questions IS DISTINCT FROM n.questions;
