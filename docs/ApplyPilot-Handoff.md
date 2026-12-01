# ApplyPilot engineering handoff

ApplyPilot lets a signed-in user maintain a career profile, track job applications and interviews, and build a PDF resume from selected profile material. This handoff describes the executable source at commit `4a6adf0`. Paths are relative to the repository root. The runtime entry points are `backend/app/app.py` and `frontend/src/main.jsx`.

## Start the application

On a configured Windows checkout, open two Command Prompt windows in the repository root. Run `backend\run.bat` in one and `frontend\run.bat` in the other. Open the address Vite prints, normally `http://localhost:5173`. The browser calls relative `/api` URLs. The Vite development proxy forwards them to Flask on port 5000. For a quick connectivity check, open `http://localhost:5173/api/health` and look for `"status": "ok"`. That endpoint checks routing, not database or provider connectivity.

For a fresh checkout, install Python, Node.js with npm, and PostgreSQL, then run these from the repository root in CMD:

```bat
cd backend
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
cd ..\frontend
npm ci
cd ..
```

The Flask factory loads **backend/.env**. Use `backend/.env.example` as a template on a new machine. Create the PostgreSQL database named in the connection string before initializing its tables.

| Setting | Code that consumes it |
|---|---|
| `DATABASE_URL`, `JWT_SECRET_KEY` | Required by the Flask factory. The first selects the database and the second signs JWTs. |
| `FRONTEND_URL`, `FLASK_DEBUG` | The factory configures the permitted browser origin and derives the secure-cookie setting from Flask's debug state. |
| `GOOGLE_CLIENT_ID` | The browser gets the client ID from the auth config endpoint. The backend verifies the Google ID token against that audience. |
| `MODE`, `DATA_PATH` | Local storage is the default. A relative data path resolves under `backend/` and defaults to `data`. |
| `STORAGE_BUCKET_URL`, `STORAGE_ENDPOINT_URL` | Hosted mode expects an `s3://bucket` URL. The optional endpoint supports S3-compatible services. boto3 supplies credentials through its usual chain. |
| `AI_PROVIDER`, `AI_MODEL`, `OPENAI_API_KEY` | The AI repository factory supports `openai` and defaults to `gpt-6-luna`. Live use requires a model available to the configured key. |

For a new database, run `.venv\Scripts\python.exe -m flask --app app.app init-db` from `backend`. Read `create_app.init_db` before using it on an existing database. It enables `pg_trgm`, creates missing tables, and contains PostgreSQL updates for older skill proficiency and job-list columns. For an isolated local demo, the separate `seed-sample-user` command creates a sample profile and 100 applications.

## Where to make a change

| Task | Frontend entry under `frontend/src/` | Backend entry under `backend/app/` |
|---|---|---|
| Sign-in, session restoration, Google login | `App.jsx`, `api/auth.js`, `components/GoogleSignIn.jsx` | `routes/auth_routes.py`, `services/auth_service.py`, `adapters/google_adapter.py` |
| Profile forms, child rows and linked awards | `pages/Profile/ProfilePage.jsx`, `pages/Profile/sections.js`, `pages/Profile/components/` | `routes/profile_routes.py`, `schemas/profile.py`, `models/` |
| New application or document upload | `pages/Tracking/TrackingPage.jsx`, `components/AiDocumentImport.jsx` | `routes/tracking_routes.py`, `repos/storage_repository.py`, `repos/s3_storage_repository.py` |
| Application board, filters, details and interviews | `pages/Jobs/Applications.jsx`, `pages/Jobs/components/` | `routes/application_routes.py`, `schemas/job_extras.py` |
| Resume editor, selectable bullets and skill groups | `pages/Resume/ResumePage.jsx`, `draft.js`, `SectionEditor.jsx`, `SkillGroups.jsx` in the same directory | `schemas/resume.py`, `routes/resume_routes.py`, `models/resume.py` |
| PDF appearance and template layout | `pages/Resume/renderPdf.js` draws the PDF. `pages/Resume/resume.css` styles the editor. | Export receives the rendered PDF and links a document to the saved revision. |
| AI extraction, selection and provider calls | The importing page and `pages/Jobs/components/mergePosting.js` | `routes/ai_routes.py`, `services/ai_gateway.py`, `services/ai_workflows.py`, `schemas/ai.py`, `adapters/openai_adapter.py` |

Browser routes live in `App.jsx`. Shared HTTP handling lives in `api/client.js`; authenticated calls use `api/profile.js`. Theme variables live in `styles/theme.css`. On the server, import order in `create_app` matters because several route modules attach handlers to the same tracking blueprint before registration.

## Contracts to preserve

**Authentication and ownership.** Passwords use Argon2. Protected profile and tracking routes accept a bearer access JWT. Refresh and logout use a refresh cookie with CSRF protection. The service records sessions, rotates refresh tokens, and checks revocation. User-owned queries derive the owner from the authenticated request. Follow that pattern when accepting application, document, profile-entry, or resume IDs.

**Profiles.** The `SECTIONS` mapping in `profile_routes.py` ties each section to an ORM model and its input and response schemas. It includes skills, experiences, educations, certifications, awards, projects, publications, extracurriculars, competitions, languages, links and custom sections. An ordinary edit can replace a submitted child collection. Resume import has different semantics: it fills missing values, merges distinct courses and bullets, and preserves existing populated values. It checks that the profile still matches its pre-AI snapshot before applying the batch. A new profile field may affect the UI descriptor, schema, ORM model, AI import, and resume draft conversion.

**Jobs and interviews.** A posting lives in `Job`, while application status, dates and notes live in `JobApplication`. Entering a company name resolves a normalized company row and stores the display name on the job. Experience entries use their own organization text. Required skills, preferred skills and perks are lists on the job. The board's `q` parameter searches title and company, with status and date filters and nine results per page. New applications default to `pending`. The model maps this to the stored value `draft`. The UI labels `rejected` as employer-declined and `withdrawn` as user-declined or withdrawn. Interview creation and editing require `interviewing` status.

**Documents.** The document API accepts a readable PDF up to 20 MiB. The database stores metadata and a path such as `/resume/123`. The storage repository holds the bytes under `resume/123`. The upload transaction removes newly written files if the database operation fails. Moving an installation with existing user data requires both the database and the matching storage contents.

**Resume editing.** Academic, Portrait and Engineering layouts share a structured draft. Entries can reference source profile IDs, while the saved draft contains the selected text. The editor accepts `/resumes/new?applicationId=<id>`. Auto-fill requests a proposed draft. Save or Ctrl+S persists the draft with its current revision. A conflicting edit can return HTTP 409. Export sends the PDF with its saved revision; repeating export for that revision reuses the linked document.

## Trace the AI workflows

| User action | Request and result |
|---|---|
| Fill a job form from a posting | `POST /api/ai/job` accepts a multipart PDF, HTML or TXT file, or JSON with a public URL. `services/public_posting.py` validates public addresses, pins each connection to the checked address and checks redirects. The form applies populated output fields. Missing output preserves what the user already entered. |
| Import a resume into a profile | `POST /api/profile/import` accepts a multipart file. The model proposes changes using the current profile. The server validates ownership, merges the changes and returns the applied operations and updated profile. |
| Tailor a resume | The editor calls `POST /api/ai/resume` with the style and optional application ID. The server validates selected profile, line and course IDs and returns a preview. A separate endpoint, `POST /api/applications/<id>/generate-resume`, immediately creates a saved draft. Choose the endpoint according to when the UI should persist the result. |

The OpenAI adapter calls the Responses API and requests strict JSON using the contract in `schemas/ai.py`. The gateway validates the response again with Pydantic. For provider changes, start at `repos/ai_repository.py`. For changes to what the model selects or how facts merge, start at `services/ai_workflows.py`.

## Verify the next change

From the repository root in CMD:

```bat
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
backend\.venv\Scripts\ruff.exe check backend\app backend\tests
npm --prefix frontend run build
```

All six checked-in workflow tests passed during handoff verification. The default Windows pytest temporary directory was inaccessible in the verification environment. If that happens, rerun with a fresh directory, for example `--basetemp "%TEMP%\applypilot-test-%RANDOM%-%RANDOM%"`. The production frontend build also completed, with a size warning for the resume chunk.

The tests in `backend/tests/test_ai_workflows.py` use SQLite, temporary storage and mocked external calls. They cover job extraction through resume export, education enrichment, rollback on an invalid import, ownership, public posting redirects and adapter input handling. Live OpenAI, Google sign-in and hosted storage require separate integration checks. For database changes, also exercise the affected operation against a development PostgreSQL database.

To see the exact registered API surface after edits, run `.venv\Scripts\python.exe -m flask --app app.app routes` from `backend`. For a manual cross-stack check, create a pending application, open its resume builder, select a profile bullet, save, export and download the PDF from Documents. This exercises ownership, draft revisions, rendering and storage through the same UI a user sees.
