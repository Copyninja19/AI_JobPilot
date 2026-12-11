const API_BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';

// The Gemini API key lives only on the backend. The browser never sees it and only talks to our own API.

// A request that never answers must end in a visible error instead of leaving the page waiting forever.
const EXTRACT_TIMEOUT_MS = 30_000;
// The backend may retry a busy AI service and try a fallback model. Its own worst case is about 135 seconds,
// so wait a little longer than that before giving up.
const ANALYZE_TIMEOUT_MS = 150_000;

const RESUME_MESSAGES = {
  unavailable: `Unable to process resume. Please make sure the JobPilot backend is running at ${API_BASE_URL}. If it is running, open the browser console (F12) for details.`,
  timeout: 'Reading your resume took too long. Please try again.',
  generic: 'Something went wrong while reading your resume. Please try again.',
};

const ANALYSIS_MESSAGES = {
  unavailable: `Unable to analyze this job. Please make sure the JobPilot backend is running at ${API_BASE_URL}. If it is running, open the browser console (F12) for details.`,
  timeout: 'The analysis took too long. Please try again.',
  generic: 'Something went wrong while analyzing your resume. Please try again.',
};

// Our backend sends short, user-friendly messages in `detail` (empty file, rate limit, AI not configured...).
// Anything else, such as a plain-text server error, gets a generic message so technical details never reach the user.
async function getErrorMessage(response, genericMessage) {
  try {
    const body = await response.json();
    if (typeof body.detail === 'string') return body.detail;
  } catch {
    // Not JSON. Fall through.
  }
  return genericMessage;
}

async function postToBackend(path, { body, headers, signal, messages, timeoutMs }) {
  const url = `${API_BASE_URL}${path}`;

  // Our own controller lets us cancel on timeout as well as when the caller cancels.
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const abortWithCaller = () => controller.abort();
  if (signal?.aborted) controller.abort();
  signal?.addEventListener('abort', abortWithCaller);

  try {
    let response;
    try {
      response = await fetch(url, { method: 'POST', headers, body, signal: controller.signal });
    } catch (error) {
      if (timedOut) throw new Error(messages.timeout);
      if (error.name === 'AbortError') throw error; // the caller cancelled on purpose
      // "Failed to fetch" covers both "backend is down" and "the browser blocked the response" (CORS).
      // The console is the only place the browser reports which one it was, so point the developer there.
      console.error(
        `[JobPilot] No response from ${url} (this page is ${window.location.origin}). ` +
          'If the backend is running, its CORS settings probably do not allow this page address. See backend/README.md.',
        error,
      );
      throw new Error(messages.unavailable);
    }

    if (!response.ok) throw new Error(await getErrorMessage(response, messages.generic));

    try {
      return await response.json();
    } catch (error) {
      if (timedOut) throw new Error(messages.timeout);
      if (error.name === 'AbortError') throw error;
      throw new Error(messages.generic);
    }
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', abortWithCaller);
  }
}

// Sends the PDF to the backend and returns { filename, pageCount, text }.
// Throws an Error whose message is safe to show in the UI.
export async function extractResume(file, { signal } = {}) {
  const formData = new FormData();
  formData.append('file', file);

  const data = await postToBackend('/api/resume/extract', {
    body: formData,
    signal,
    messages: RESUME_MESSAGES,
    timeoutMs: EXTRACT_TIMEOUT_MS,
  });
  return { filename: data.filename, pageCount: data.page_count, text: data.text };
}

// Sends the resume text and job description to the backend for AI analysis.
// Returns the analysis exactly as the backend sends it (snake_case), including overall_score.
export async function analyzeJob(resumeText, jobDescription, { signal } = {}) {
  return postToBackend('/api/analyze', {
    body: JSON.stringify({ resume_text: resumeText, job_description: jobDescription }),
    headers: { 'Content-Type': 'application/json' },
    signal,
    messages: ANALYSIS_MESSAGES,
    timeoutMs: ANALYZE_TIMEOUT_MS,
  });
}
