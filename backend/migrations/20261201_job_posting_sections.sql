-- Run on PostgreSQL after the jobs table exists, or use Flask init-db.
-- One atomic statement. Old arrays are retained under legacy_* names.
-- A repeat run leaves migrated text, including later manual edits, untouched.
DO $migration$
DECLARE
    mapping record;
BEGIN
    ALTER TABLE jobs ADD COLUMN IF NOT EXISTS responsibilities text,
                     ADD COLUMN IF NOT EXISTS requirements_text text,
                     ADD COLUMN IF NOT EXISTS preferred_qualifications text,
                     ADD COLUMN IF NOT EXISTS benefits text;

    FOR mapping IN SELECT * FROM (VALUES
        ('required_skills', 'requirements_text'),
        ('preferred_skills', 'preferred_qualifications'),
        ('perks', 'benefits')
    ) AS pairs(old_name, new_name)
    LOOP
        IF EXISTS (SELECT 1 FROM pg_attribute
                   WHERE attrelid = 'jobs'::regclass AND attname = mapping.old_name
                   AND NOT attisdropped) THEN
            EXECUTE format($sql$
                UPDATE jobs AS j
                SET %1$I = concat_ws(E'\n\n', nullif(j.%1$I, ''), (
                    SELECT string_agg('- ' || item, E'\n' ORDER BY ordinal)
                    FROM jsonb_array_elements_text(j.%2$I::jsonb) WITH ORDINALITY AS entries(item, ordinal)
                    WHERE btrim(item) <> ''
                ))
                WHERE EXISTS (SELECT 1 FROM jsonb_array_elements_text(j.%2$I::jsonb) item
                              WHERE btrim(item) <> '')
            $sql$, mapping.new_name, mapping.old_name);
            EXECUTE format('ALTER TABLE jobs RENAME COLUMN %I TO %I',
                           mapping.old_name, 'legacy_' || mapping.old_name);
        END IF;
    END LOOP;
END
$migration$;
