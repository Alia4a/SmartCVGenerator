# SmartCV — AI-Powered Resume Builder

> **University Research Project** — Meshari Alhosseni (221431426), Fadhel Alhassan (222417188), Ali Alsamin (222445668)

A web system that creates complete, ATS-friendly resumes from scratch using an LLM pipeline inspired by the *ResumeFlow* paper. The user enters rough notes; the AI produces professional, recruiter-ready bullet points and a polished PDF.

---

## Features

- **AI-Assisted CV Creation** — Enter rough notes; Llama 3.3 70B (via Groq) generates professional bullet points and a summary
- **Anti-Hallucination Guardrails** — System-level prompt rules prevent the AI from inventing numbers or metrics not present in the user's input
- **ATS Scoring** — Hybrid scoring pipeline: format completeness is algorithmic, content quality is AI-evaluated (Groq)
- **Job Matching** — JSearch RapidAPI aggregates LinkedIn, Indeed, Glassdoor and ranks results by CV alignment score
- **Salary Estimation** — Groq/Llama estimates expected monthly SAR salary based on role, skills, and experience
- **PDF Export** — ATS-friendly PDF generated with ReportLab, named after the CV title
- **Two Account Types** — General/Professional and Student accounts; students get a dedicated internship/co-op search section
- **Dynamic Dashboard** — Real-time stats (CV count, exports, AI uses, avg ATS) computed from user data
- **In-Memory Caching** — Job, internship, and salary results cached per CV ID to conserve API quota

---

## Project Structure

```
smartcv/
├── backend/                  ← FastAPI backend (Python)
│   ├── main.py               ← App entry point + SQLite migrations
│   ├── config.py             ← Settings (reads .env)
│   ├── database.py           ← SQLAlchemy + SQLite setup
│   ├── models.py             ← User & CV ORM tables
│   ├── schemas.py            ← Pydantic request/response schemas
│   ├── auth.py               ← JWT + password hashing utilities
│   ├── requirements.txt
│   ├── .env.example          ← Copy to .env and fill in keys
│   ├── routers/
│   │   ├── auth.py           ← POST /auth/register, /auth/login
│   │   ├── users.py          ← GET/PUT /users/me, password, delete
│   │   ├── cvs.py            ← Full CV CRUD + ATS score endpoint
│   │   ├── ai.py             ← AI generation endpoints
│   │   ├── export.py         ← PDF download endpoint
│   │   └── jobs.py           ← Job matching, salary, internships endpoints
│   └── services/
│       ├── gemini.py         ← Groq/Llama LLM calls + AI-assisted ATS scoring
│       ├── jobs.py           ← JSearch API + alignment scoring + caching
│       ├── salary.py         ← Groq salary estimation for Saudi market
│       └── pdf.py            ← ReportLab PDF generation
│
└── frontend/
    └── index.html            ← Full SPA (8 pages, wired to backend)
```

---

## Tech Stack

| Layer        | Technology                                      |
|--------------|-------------------------------------------------|
| Frontend     | HTML / CSS / Vanilla JS (SPA)                   |
| Backend      | Python 3.11+, FastAPI                           |
| Database     | SQLite (via SQLAlchemy ORM)                     |
| AI / LLM     | Groq API — Llama 3.3 70B Versatile              |
| Job Search   | JSearch RapidAPI (LinkedIn, Indeed, Glassdoor)  |
| PDF          | ReportLab                                       |
| Auth         | JWT (python-jose) + bcrypt                      |

---

## Quick Start

### 1. Clone / download the project

```bash
git clone <your-repo-url>
cd smartcv
```

### 2. Set up the backend

```bash
cd backend

# Create a virtual environment
python -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
```

Open `.env` and fill in:

```env
SECRET_KEY=any-long-random-string-here
GROQ_API_KEY=your-groq-api-key
JSEARCH_API_KEY=your-rapidapi-jsearch-key
```

> **Get a Groq API key** (free — 14,400 req/day): https://console.groq.com
>
> **Get a JSearch API key** (free — 500 req/month): https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch

### 3. Run the backend

```bash
uvicorn main:app --reload
```

The API is now running at **http://localhost:8000**

- Swagger docs: http://localhost:8000/docs
- ReDoc:        http://localhost:8000/redoc

> On first run, `main.py` automatically creates the SQLite database and applies any pending column migrations.

### 4. Run the frontend

Simply open `frontend/index.html` in a browser:

```bash
# Option A — open directly
open frontend/index.html

# Option B — serve with Python (avoids any CORS issues with local files)
cd frontend
python -m http.server 5500
# then open http://localhost:5500
```

> Make sure the backend is running before using the frontend.

---

## API Endpoints Reference

### Authentication
| Method | Endpoint           | Auth | Description                                      |
|--------|--------------------|------|--------------------------------------------------|
| POST   | `/auth/register`   | No   | Create account (`account_type`: general/student) |
| POST   | `/auth/login`      | No   | Get access token                                 |

### Users
| Method | Endpoint              | Auth | Description              |
|--------|-----------------------|------|--------------------------|
| GET    | `/users/me`           | Yes  | Get own profile          |
| PUT    | `/users/me`           | Yes  | Update profile           |
| PUT    | `/users/me/password`  | Yes  | Change password          |
| DELETE | `/users/me`           | Yes  | Delete account           |

### CVs
| Method | Endpoint           | Auth | Description                    |
|--------|--------------------|------|--------------------------------|
| GET    | `/cvs/`            | Yes  | List all user's CVs            |
| POST   | `/cvs/`            | Yes  | Create a new CV                |
| GET    | `/cvs/{id}`        | Yes  | Get full CV data               |
| PUT    | `/cvs/{id}`        | Yes  | Update CV sections             |
| DELETE | `/cvs/{id}`        | Yes  | Delete CV                      |
| GET    | `/cvs/{id}/score`  | Yes  | Get AI-assisted ATS scores     |

### AI Generation
| Method | Endpoint                  | Auth | Description                           |
|--------|---------------------------|------|---------------------------------------|
| POST   | `/ai/enhance-bullets`     | Yes  | Enhance raw notes → ATS bullet points |
| POST   | `/ai/generate-summary`    | Yes  | Generate professional summary         |
| POST   | `/ai/generate`            | Yes  | Full CV generation pipeline           |

### Export
| Method | Endpoint                  | Auth | Description         |
|--------|---------------------------|------|---------------------|
| GET    | `/export/cv/{id}/pdf`     | Yes  | Download CV as PDF  |

### Jobs & Salary
| Method | Endpoint                       | Auth | Description                                     |
|--------|--------------------------------|------|-------------------------------------------------|
| GET    | `/jobs/match/{cv_id}`          | Yes  | Matched job listings (cached 30 min per CV ID)  |
| GET    | `/jobs/salary/{cv_id}`         | Yes  | Monthly salary estimate in SAR (cached 24 hr)   |
| GET    | `/jobs/internships/{cv_id}`    | Yes  | Internship/co-op listings (student accounts)    |

---

## AI Pipeline (How It Works)

Inspired by the *ResumeFlow* paper (Zinjad et al., 2024 — DOI: 10.1145/3626772.3657680):

```
User Input (rough notes)
        │
        ▼
1. Save CV to database (POST /cvs/)
        │
        ▼
2. AI Generation (POST /ai/generate)   [Groq — Llama 3.3 70B]
   ├── For each experience entry:
   │     raw_notes → LLM → 3-5 ATS bullet points
   │     (action verb + quantified impact, NO invented numbers)
   └── Summary section:
         expertise + roles → LLM → 2-3 sentence paragraph
        │
        ▼
3. ATS Scoring (GET /cvs/{id}/score)
   ├── Format score      (algorithmic — section completeness)
   ├── Content clarity   (AI-evaluated — action verb usage)
   ├── Keyword density   (AI-evaluated — ATS keyword overlap)
   └── Preservation      (AI-evaluated — content fidelity)
        │
        ▼
4. Job Matching (GET /jobs/match/{cv_id})
   ├── JSearch queries built from CV title + top skill
   ├── Results deduplicated and scored by keyword alignment
   └── Cached per CV ID for 30 minutes
        │
        ▼
5. Salary Estimation (GET /jobs/salary/{cv_id})
   └── Groq → Saudi Arabia monthly salary range in SAR
        │
        ▼
6. Export (GET /export/cv/{id}/pdf)
   └── ReportLab → ATS-friendly PDF (named after CV title)
```

---

## Account Types

| Feature                      | General / Professional | Student |
|------------------------------|------------------------|---------|
| CV creation                  | ✓                      | ✓ (co-op/internship labels) |
| AI bullet enhancement        | ✓                      | ✓       |
| Find Jobs                    | ✓                      | ✓       |
| Salary estimate              | ✓                      | ✓       |
| Find Internships             | —                      | ✓       |
| University field             | Optional               | Shown prominently |

---

## Example API Usage (curl)

```bash
# Register as a student
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"first_name":"Meshari","last_name":"Alhosseni","email":"m@kfupm.edu.sa","password":"password123","account_type":"student","university":"KFUPM"}'

# Login → get token
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"m@kfupm.edu.sa","password":"password123"}' | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Create a CV
curl -X POST http://localhost:8000/cvs/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Software Engineer CV",
    "experience": [{"title":"Intern","company":"Aramco","raw_notes":"built dashboard, improved reporting speed"}],
    "skills": {"technical": ["Python","React"]}
  }'

# Generate with AI (replace 1 with your CV id)
curl -X POST http://localhost:8000/ai/generate \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cv_id": 1}'

# Find matching jobs
curl http://localhost:8000/jobs/match/1 \
  -H "Authorization: Bearer $TOKEN"

# Get salary estimate
curl http://localhost:8000/jobs/salary/1 \
  -H "Authorization: Bearer $TOKEN"

# Download PDF
curl -O -J -L http://localhost:8000/export/cv/1/pdf \
  -H "Authorization: Bearer $TOKEN"
```

---

## Environment Variables

| Variable                        | Description                                    | Default                        |
|---------------------------------|------------------------------------------------|--------------------------------|
| `SECRET_KEY`                    | JWT signing key (change in prod!)              | `change-me-in-production`      |
| `ALGORITHM`                     | JWT algorithm                                  | `HS256`                        |
| `ACCESS_TOKEN_EXPIRE_MINUTES`   | Token lifetime in minutes                      | `60`                           |
| `GROQ_API_KEY`                  | Groq API key (LLM + ATS scoring + salary)      | (required)                     |
| `JSEARCH_API_KEY`               | RapidAPI key for JSearch job search            | (optional — jobs disabled if blank) |
| `DATABASE_URL`                  | SQLAlchemy connection string                   | `sqlite:///./smartcv.db`       |
| `ALLOWED_ORIGINS`               | Comma-separated CORS origins                   | `http://localhost:3000,...`    |
| `DEBUG`                         | Enable debug mode                              | `True`                         |

---

## Development Notes

- The SQLite database is created automatically on first run (`smartcv.db`).
- Schema migrations (new columns) run automatically on startup in `main.py` via `ALTER TABLE ... ADD COLUMN` wrapped in try/except — no Alembic required.
- Job and salary results are cached **in memory** per CV ID. Cache is automatically invalidated when a CV is regenerated via `/ai/generate`.
- JSearch free tier is 500 requests/month. Each CV match call runs up to 2 queries. Results are cached for 30 minutes per CV.
- Groq free tier is 14,400 requests/day — sufficient for development and demo use.
- For production, swap SQLite for PostgreSQL by updating `DATABASE_URL`.

---

## References

Zinjad, S., Bhattacharjee, S., Bhilegaonkar, A., & Liu, Y. (2024).
*Resume Flow: LLM-facilitated Pipeline for Personalized Resume Generation.*
ACM SIGIR 2024. DOI: [10.1145/3626772.3657680](https://doi.org/10.1145/3626772.3657680)
