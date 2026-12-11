# AI JobPilot backend

FastAPI service with two jobs:

1. Extract text from an uploaded resume PDF (PyMuPDF).
2. Analyze a resume against a job description with Google Gemini, then calculate the match score in code.

There is no database or authentication. Uploaded PDFs are processed in memory and never saved.

## Setup

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
```

Open `.env` and set your key (get one at https://aistudio.google.com/apikey):

```
GEMINI_API_KEY=your_key_here
```

`.env` is git-ignored. Then start the server:

```bash
uvicorn main:app --reload        # http://localhost:8000
```

Interactive docs: http://localhost:8000/docs

`GET /` shows `"ai_configured": true` when a key is set. The key itself is never returned.

Models are chosen in `.env` (see `.env.example`):

```
GEMINI_MODEL=gemini-3.8-flash
GEMINI_FALLBACK_MODEL=gemini-3.5-flash-lite
```

`GEMINI_MODEL` is the primary model (if unset, the code falls back to `gemini-2.5-flash`). `GEMINI_FALLBACK_MODEL` is optional; leave it blank to turn the fallback off. Make sure both names exist for your API key. The fallback is only used when the primary is temporarily unavailable, so a wrong fallback name will not show up until then (the log says so).

## Endpoints

### `GET /`
Health check: `{"status": "ok", "service": "ai-jobpilot-backend", "ai_configured": true}`

### `POST /api/resume/extract`
`multipart/form-data` with a `file` field containing a PDF.
Returns `{"success": true, "filename": "...", "page_count": 2, "text": "..."}`.

| Status | Meaning |
|--------|---------|
| 400 | No file provided |
| 413 | File larger than 5 MB |
| 415 | Not a PDF |
| 422 | Empty, damaged, password protected, over 30 pages, or no extractable text |

### `POST /api/analyze`
JSON body: `{"resume_text": "...", "job_description": "..."}`

Returns the analysis plus a score:

```json
{
  "overall_score": 78,
  "candidate_summary": "...",
  "target_role": "...",
  "matched_skills": [{"skill": "React", "evidence": "..."}],
  "missing_skills": [{"skill": "Docker", "importance": "high"}],
  "relevant_experience": ["..."],
  "resume_strengths": ["..."],
  "resume_weaknesses": ["..."],
  "ats_keywords": ["..."],
  "keyword_gaps": ["..."],
  "recommendations": ["..."],
  "score_breakdown": [{"label": "...", "value": 85, "detail": "..."}]
}
```

`ats_keywords` are important job-description terms found on the resume. `keyword_gaps` are the ones that are missing.

| Status | Meaning |
|--------|---------|
| 413 | Resume over 30,000 characters or job description over 15,000 |
| 422 | Resume or job description is empty |
| 429 | Gemini rate limit still reached after retries |
| 500 | AI configuration is invalid (bad request settings, unexpected SDK error) |
| 502 | Gemini returned an empty or unusable response |
| 503 | Gemini stayed temporarily unavailable after retries and fallback, or `GEMINI_API_KEY` is missing/rejected, or the model name is wrong |

Errors look like `{"detail": "message for the user"}`. Stack traces and the API key never appear in responses.

## Reliability: retries and fallback

Gemini is sometimes overloaded. The backend (`ai/analyzer.py`) handles that without changing the analysis or the score:

1. It tries the primary model up to **3 times**, waiting about **2s, then 4s** between attempts (plus up to 25% random jitter).
2. If the primary is still unavailable, it makes **one attempt** with `GEMINI_FALLBACK_MODEL`, using the identical prompt, schema, and settings. Nothing is waited before the fallback.
3. If that fails too (or no fallback is set), the user gets "AI service is temporarily busy. Please try again in a moment." (503).

**Retried (temporary):** HTTP 429, 500, 502, 503, 504, request timeouts, and connection failures.

**Never retried, and never sent to the fallback (permanent):** 400 bad request, 401 invalid key, 403 permission, 404 model not found, any other unexpected error. These fail immediately with a clear message, since retrying cannot fix them.

A malformed or empty answer from Gemini is not an outage, so it is not retried either. It returns the usual "unexpected response" error.

Time is bounded: one request may take up to 60s, each model has a time budget (90s primary, 45s fallback), and no attempt starts with under 5s left. The worst case is about 135s, and the frontend waits 150s.

Logs say what happened ("primary model attempt 1/3 failed with 503; retrying in 2.0s...", "trying fallback model...", "fallback model succeeded."). They never contain the API key, resume text, job description, or Gemini's error details.

## Tests

```bash
python -m unittest discover -s tests -t .
```

No real Gemini calls and no real waiting, so they pass even when Gemini is down or you are offline. `test_gemini_resilience.py` uses scripted fakes. `test_sdk_integration.py` runs the real installed SDK against a local fake server on `127.0.0.1`, to prove that real SDK errors are classified correctly. `test_scoring.py` pins the score formula.

## How the score works

Gemini returns structured findings and is never asked for a score. `ai/scoring.py` then calculates it:

| Component | Points | Based on |
|-----------|-------:|----------|
| Skills matched | 45 | matched / (matched + missing) |
| Required-skills coverage | 25 | how well the required skills are covered, with missing skills weighted by importance (high 1.0, medium 0.6, low 0.3). Higher is better |
| ATS keyword coverage | 20 | keywords found / (found + gaps) |
| Relevant experience | 10 | up to 4 relevant items for full credit |

The score is an estimate of resume-to-job alignment, not a hiring probability.

Terms are normalized before comparing ("Node.js" = "nodejs", "APIs" = "API", "K8s" = "Kubernetes"). The result is rounded and clamped to 0-100. The same analysis always gives the same score. The full explanation is at the top of `ai/scoring.py`.

## Explaining the score

The response also carries what the frontend needs to explain the score. All of it is calculated from the analysis with the same formula, in `ai/explain.py`. There is no extra Gemini request.

- `score_breakdown`: for each of the four components, `key`, `earned` points, `max_points`, and `value` (the percentage earned). The `earned` values (shown to 1 decimal) add up to the overall score before rounding.
- `score_factors`: the main reasons for the score (`positive` or `negative`), written from the real counts and names, with the biggest first.
- `improvements`: up to 6 suggestions, high priority first. A missing skill and the keyword gaps about the same topic are combined into one suggestion. Each has an estimated effect on the score (`impact_min`, `impact_max`, `impact_label`), found by re-running the formula with that skill or keyword treated as present.

The estimates are not promises. They assume the change is genuinely true for the candidate and would be recognized by the analysis, they are made one at a time so they do not add up exactly, and the skill part depends on Gemini's judgement of the edited resume. Every suggestion says to add something only if the candidate genuinely has the experience.

`tests/data/golden_scores.json` records what the original scoring code produced for 300 sample analyses. The tests require the current code to reproduce every score exactly.

## Double-checks on the AI's output

Gemini decides which skills and keywords matter and whether a skill is demonstrated, including by equivalent wording. Two deterministic checks then correct clear mistakes:

- A skill marked missing is moved to matched if the resume literally contains it (or an example in parentheses, like "Jira" in "Issue Tracking (e.g., Jira)"). The evidence is the resume's own line. Meaning-based matches remain the AI's job.
- ATS keywords are sorted into found and missing by scanning the resume text (case-insensitive, with variants like "ReactJS" = "React"). Generic one-word terms such as "experience" or "development" and duplicates are removed. Keyword coverage therefore reflects the wording actually on the resume.

## Privacy

Resume and job description text are sent to Google's Gemini API for analysis. Review Google's terms before using real personal data.

## CORS

In local development the backend accepts requests from any port on `http://localhost` and `http://127.0.0.1`, so it still works when Vite moves to port 5174 or higher because 5173 is busy. Other addresses (for example `http://192.168.1.20:5173` or a deployed site) are blocked by the browser.

To allow specific origins instead (this turns the localhost rule off):

```bash
CORS_ORIGINS="http://192.168.1.20:5173,https://myapp.example" uvicorn main:app --reload
```

Symptom of a CORS problem: the backend terminal shows `POST /api/resume/extract ... 200 OK`, but the page says the backend is not running. The browser console (F12) then shows a message mentioning CORS.
