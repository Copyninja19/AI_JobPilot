# AI JobPilot

AI JobPilot compares a resume with a job description and explains where they align. It extracts text from a PDF resume, uses Google Gemini to structure the analysis, then applies deterministic rules to verify evidence, normalize job terms, and calculate the score.

## What it shows

- **Match score:** a 0–100 estimate with a breakdown of the four scoring components.
- **Skills and evidence:** skills demonstrated by the resume, skills that are missing, and whether related but weaker evidence was found.
- **Job requirements:** sourced requirements grouped by core/required, preferred, optional, and unclear. Explicit OR choices count as one requirement; AND lists require each linked skill.
- **ATS terminology:** canonical job-description terms found on the resume, kept separate from proof of capability.
- **Score explanation:** factors and individual improvement estimates based on the same scoring formula.
- **Saved results:** the latest five analyses are kept in browser storage. Resume text is not saved there.

## Scoring

Gemini does not choose the score. The backend uses the same fixed weights for every analysis:

| Component | Weight |
| --- | ---: |
| Skills matched | 45% |
| Required-skills coverage | 25% |
| ATS keyword coverage | 20% |
| Relevant experience | 10% |

The score estimates terminology and experience alignment with one job description. It is not a prediction of hiring probability. Suggested score impacts are individual estimates and do not add up exactly.

## Run locally

You need Python 3.10 or newer, Node.js with npm, and a Gemini API key.

### 1. Start the backend

In PowerShell:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `backend/.env`, set `GEMINI_API_KEY`, then start the API:

```powershell
uvicorn main:app --reload
```

The API runs at <http://localhost:8000>. Interactive API documentation is at <http://localhost:8000/docs>.

### 2. Start the frontend

Open another terminal at the project root:

```powershell
npm install
npm run dev
```

Open the local address printed by Vite, usually <http://localhost:5173>. The frontend uses `http://localhost:8000` for the backend by default. To change it, set `VITE_API_URL` in a frontend `.env` file.

## Run checks

From the project root, build the production frontend:

```powershell
npm run build
```

Run the backend tests:

```powershell
cd backend
python -m pytest -q
```

The test suite includes deterministic Gemini fakes and 300 fixed score fixtures. It does not need a live Gemini request.

## How the analysis flows

```text
PDF resume → extracted text → Gemini structured analysis → schema validation
           → skill/evidence and ATS normalization → deterministic scoring
           → explanations and recommendations → saved result and Results page
```

The backend processes uploaded PDFs in memory. Resume text and the job description are sent to Google Gemini for analysis. The Gemini API key stays on the backend; it must never be placed in a frontend environment variable. Review Google's terms before using personal data.

## Project layout

```text
backend/       FastAPI API, PDF extraction, Gemini analysis, scoring, and tests
src/           React frontend, pages, and components
```

For backend configuration and API details, see [backend/README.md](backend/README.md).

