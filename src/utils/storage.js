// Keys end in .v2 because earlier versions stored sample data in a different shape.
const RECENT_KEY = 'jobpilot.recentAnalyses.v2';
const COUNT_KEY = 'jobpilot.analysisCount.v2';
const MAX_RECENT = 5;

function readJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw === null ? fallback : JSON.parse(raw);
  } catch {
    return fallback;
  }
}

function writeJson(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Storage can be full or blocked. The app still works without it.
  }
}

export function getRecentAnalyses() {
  const saved = readJson(RECENT_KEY, []);
  return Array.isArray(saved) ? saved : [];
}

export function getAnalysisCount() {
  return readJson(COUNT_KEY, 0);
}

// With no id, returns the most recent analysis.
export function getAnalysis(id) {
  const analyses = getRecentAnalyses();
  return (id ? analyses.find((entry) => entry.id === id) : analyses[0]) ?? null;
}

// Stores the full analysis result (a few KB) with a little summary data for the dashboard.
// The resume text itself is never stored.
export function saveAnalysis(result) {
  const entry = {
    id: String(Date.now()),
    role: result.target_role,
    score: result.overall_score,
    skillsFound: result.matched_skills.length + result.missing_skills.length,
    analyzedOn: new Date().toISOString().slice(0, 10),
    result,
  };

  // Keep source excerpts in the immediate result view, but do not persist the new indirect-skill
  // excerpts as additional resume text in localStorage.
  const savedResult = {
    ...result,
    missing_skills: result.missing_skills?.map((item) => ({ ...item, evidence: null })),
    ats_concepts: result.ats_concepts?.map((item) => ({ ...item, matched_phrase: null, evidence_excerpt: null })),
  };
  writeJson(RECENT_KEY, [{ ...entry, result: savedResult }, ...getRecentAnalyses()].slice(0, MAX_RECENT));
  writeJson(COUNT_KEY, getAnalysisCount() + 1);
  return entry;
}
