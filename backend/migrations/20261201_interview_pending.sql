-- Expand the existing status constraint and classify interviews awaiting scheduling.
ALTER TABLE interviews DROP CONSTRAINT IF EXISTS ck_interview_status;
ALTER TABLE interviews ADD CONSTRAINT ck_interview_status
    CHECK (status IN ('pending','scheduled','completed','cancelled','rescheduled','no_show'));
UPDATE interviews SET status = 'pending'
WHERE start_at IS NULL AND status IN ('scheduled','rescheduled');
