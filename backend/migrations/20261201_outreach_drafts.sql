CREATE TABLE IF NOT EXISTS outreach_drafts (
    application_id BIGINT NOT NULL REFERENCES job_applications(id) ON DELETE CASCADE,
    kind VARCHAR(20) NOT NULL,
    recipient VARCHAR(120) NOT NULL,
    subject VARCHAR(49) NOT NULL,
    body TEXT NOT NULL,
    PRIMARY KEY (application_id, kind)
);
