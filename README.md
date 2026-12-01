# ApplyPilot

ApplyPilot is a Flask and React application for managing job applications, maintaining a career profile, and building PDF resumes. PostgreSQL stores the records. PDF documents can use a local folder or an S3-compatible bucket.

## Run on Windows

From the project root, open two Command Prompt windows. In the first, run `backend\run.bat`. In the second, run `frontend\run.bat`. Open the local URL printed by Vite. The default is `http://localhost:5173`, with API calls proxied to Flask on port 5000.

## Set up a fresh checkout

1. Install Python, Node.js with npm, and PostgreSQL. The recovered project was verified with Python 3.15.
2. In `backend`, run `py -m venv .venv` and `.venv\Scripts\python.exe -m pip install -r requirements.txt`.
3. Copy `.env.example` to `.env`. Set `DATABASE_URL` to your PostgreSQL database and provide a random `JWT_SECRET_KEY`. You can generate one with `py -c "import secrets; print(secrets.token_urlsafe(48))"`.
4. For a fresh database, run `.venv\Scripts\python.exe -m flask --app app.app init-db` from `backend`. The database role needs permission to create tables and enable the pg_trgm extension.
5. In `frontend`, run `npm ci`.

Google sign-in uses `GOOGLE_CLIENT_ID`. Set the development site's origin in the Google OAuth client settings. The three AI workflows use `OPENAI_API_KEY` and `AI_MODEL`. Configure a Responses API model available to your OpenAI project. Local document storage uses `DATA_PATH`. Hosted mode uses `MODE=hosted`, an `s3://` bucket in `STORAGE_BUCKET_URL`, and the AWS SDK credential chain.

## Features

Profile headshots use the same local or hosted bucket as documents. To support iPhone HEIC/HEIF uploads, install libheif with an HEVC decoder on the backend host. Put `heif-convert` or `heif-dec` on PATH, or set `HEIF_CONVERTER` to its full executable path. Existing databases can apply `backend/migrations/20261201_profile_headshot.sql`.

- Register, sign in with a password or Google, refresh a JWT session, and sign out.
- Maintain personal details, education, courses, work experience, projects, skill ratings, awards, and additional profile sections.
- Upload, rename, and download PDFs. Attach resumes, cover letters, and transcripts when creating applications.
- Track pending and submitted applications, search the board, filter by status or date, and record interviews and preparation notes.
- Build named resumes using the Academic, Portrait, and Engineering templates. Select profile entries and individual bullets, group skills, reorder sections, preview, save revisions, and export PDFs.
- Import profile details from a resume, prefill a job from a document or public posting URL, and select profile material for a job-specific resume.

## Verification

From `backend`, run `.venv\Scripts\python.exe -m pytest`. The tests use temporary document storage and an isolated SQLite database. From `frontend`, run `npm run build` for a production build.

On a local development database, `.venv\Scripts\python.exe -m flask --app app.app seed-sample-user` creates a sample profile and 100 applications. The command skips creation when the sample account already exists. The sample login is `sampleuser` with password `SampleUser123`.
