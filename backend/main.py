"""AI JobPilot backend, Phase 2: extract text from an uploaded resume PDF.

Uploaded files are read into memory, parsed, and discarded. Nothing is written to disk.
"""

import os
import re
from pathlib import Path

import pymupdf  # PyMuPDF (formerly imported as "fitz")
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Load backend/.env (GEMINI_API_KEY etc.) before the AI package reads the environment.
load_dotenv(Path(__file__).parent / ".env")

from ai.analyzer import AnalysisError, analyze_resume, is_api_key_configured  # noqa: E402
from ai.schemas import AnalyzeRequest, AnalyzeResponse  # noqa: E402
from ai.explain import explain_score  # noqa: E402
from ai.scoring import calculate_match_score  # noqa: E402

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_PAGES = 30
MAX_RESUME_CHARS = 30_000
MAX_JOB_DESCRIPTION_CHARS = 15_000
READ_CHUNK_BYTES = 64 * 1024

# Explicit list of allowed frontends. Override with CORS_ORIGINS="https://a.com,https://b.com".
DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()]

# Local development only: any port on localhost / 127.0.0.1. Vite quietly moves to 5174, 5175...
# when port 5173 is busy, and a browser then silently discards the backend's response.
# This is switched off as soon as CORS_ORIGINS is set explicitly.
LOCAL_DEV_ORIGIN_REGEX = None if os.getenv("CORS_ORIGINS") else r"^http://(localhost|127\.0\.0\.1)(:\d+)?$"

app = FastAPI(title="AI JobPilot API", version="0.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=LOCAL_DEV_ORIGIN_REGEX,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/")
def health_check():
    return {"status": "ok", "service": "ai-jobpilot-backend", "ai_configured": is_api_key_configured()}


async def read_upload_with_limit(file: UploadFile) -> bytes:
    """Read the upload in chunks and stop as soon as it exceeds the size limit."""
    chunks = []
    total = 0
    while chunk := await file.read(READ_CHUNK_BYTES):
        total += len(chunk)
        if total > MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"This file is larger than {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB. Please upload a smaller PDF.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def clean_text(raw_text: str) -> str:
    text = raw_text.replace("\x00", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf_text(data: bytes) -> tuple[int, str]:
    """Return (page_count, text). Raises HTTPException with a user-facing message on failure."""
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            if document.needs_pass:
                raise HTTPException(status_code=422, detail="This PDF is password protected. Please upload an unlocked copy.")
            if document.page_count > MAX_PAGES:
                raise HTTPException(status_code=422, detail=f"This PDF has more than {MAX_PAGES} pages. Please upload your resume only.")
            page_count = document.page_count
            text = clean_text("\n\n".join(page.get_text("text") for page in document))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=422, detail="This file could not be read as a PDF. It may be damaged.")

    if not text:
        raise HTTPException(
            status_code=422,
            detail="No text was found in this PDF. It may be a scanned image, which is not supported yet.",
        )
    return page_count, text


@app.post("/api/resume/extract")
async def extract_resume(file: UploadFile | None = File(default=None)):
    if file is None or not file.filename:
        raise HTTPException(status_code=400, detail="No file was provided. Please choose a PDF.")

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Only PDF files are supported.")

    data = await read_upload_with_limit(file)

    if not data:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")

    # The extension and content type come from the client, so also check the file signature.
    if not data[:1024].lstrip().startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="This file is not a valid PDF.")

    # PyMuPDF is synchronous, so run it off the event loop.
    page_count, text = await run_in_threadpool(extract_pdf_text, data)

    return {
        "success": True,
        "filename": os.path.basename(file.filename),
        "page_count": page_count,
        "text": text,
    }


@app.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze(payload: AnalyzeRequest):
    resume_text = payload.resume_text.strip()
    job_description = payload.job_description.strip()

    if not resume_text:
        raise HTTPException(status_code=422, detail="The resume text is empty. Please upload your resume again.")
    if not job_description:
        raise HTTPException(status_code=422, detail="The job description is empty. Please paste a job description.")
    if len(resume_text) > MAX_RESUME_CHARS:
        raise HTTPException(status_code=413, detail=f"The resume text is too long (limit {MAX_RESUME_CHARS:,} characters).")
    if len(job_description) > MAX_JOB_DESCRIPTION_CHARS:
        raise HTTPException(status_code=413, detail=f"The job description is too long (limit {MAX_JOB_DESCRIPTION_CHARS:,} characters).")

    try:
        # 1. Gemini does the semantic analysis (blocking SDK call, so run it off the event loop).
        analysis = await run_in_threadpool(analyze_resume, resume_text, job_description)
    except AnalysisError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message)

    # 2. The application, not the AI, calculates the score.
    overall_score, score_breakdown = calculate_match_score(analysis)

    # 3. The explanation and improvement suggestions come from the same data and formula. No extra Gemini request.
    score_factors, improvements = explain_score(analysis)

    return AnalyzeResponse(
        **analysis.model_dump(),
        overall_score=overall_score,
        score_breakdown=score_breakdown,
        score_factors=score_factors,
        improvements=improvements,
    )
