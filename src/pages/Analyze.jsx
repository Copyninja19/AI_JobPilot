import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import JobDescriptionInput from '../components/JobDescriptionInput.jsx';
import LoadingState from '../components/LoadingState.jsx';
import PageHeader from '../components/PageHeader.jsx';
import ResumeSummary from '../components/ResumeSummary.jsx';
import ResumeUpload from '../components/ResumeUpload.jsx';
import { analyzeJob, extractResume } from '../utils/api.js';
import { saveAnalysis } from '../utils/storage.js';

const NO_EXTRACTION = { status: 'idle', resume: null, error: '' };
const NO_ANALYSIS = { status: 'idle', error: '' };
const SLOW_ANALYSIS_MS = 15_000; // after this long, tell the user the AI service may be busy

// Page states:
//   idle        - nothing uploaded yet
//   processing  - extraction.status === 'processing' (the PDF is being read)
//   ready       - resume extracted and a job description entered
//   analyzing   - analysis.status === 'analyzing' (waiting for the AI)
//   error       - extraction.status === 'error' or analysis.status === 'error'
export default function Analyze() {
  const navigate = useNavigate();
  const [resumeFile, setResumeFile] = useState(null);
  const [extraction, setExtraction] = useState(NO_EXTRACTION); // status: idle | processing | success | error
  const [jobDescription, setJobDescription] = useState('');
  const [analysis, setAnalysis] = useState(NO_ANALYSIS); // status: idle | analyzing | error
  const extractionRequestRef = useRef(null);
  const analysisRequestRef = useRef(null);
  const slowTimerRef = useRef(null);
  const [isSlow, setIsSlow] = useState(false);

  useEffect(
    () => () => {
      extractionRequestRef.current?.abort();
      analysisRequestRef.current?.abort();
      clearTimeout(slowTimerRef.current);
    },
    [],
  );

  const processResume = async (file) => {
    extractionRequestRef.current?.abort(); // ignore any earlier, slower request
    const controller = new AbortController();
    extractionRequestRef.current = controller;
    setExtraction({ status: 'processing', resume: null, error: '' });

    try {
      const resume = await extractResume(file, { signal: controller.signal });
      if (controller.signal.aborted) return; // the file was removed or replaced while we waited
      setExtraction({ status: 'success', resume, error: '' });
    } catch (error) {
      if (controller.signal.aborted || error.name === 'AbortError') return;
      setExtraction({ status: 'error', resume: null, error: error.message });
    }
  };

  const handleFileChange = (file) => {
    setResumeFile(file);
    setAnalysis(NO_ANALYSIS);
    if (file) {
      processResume(file);
    } else {
      extractionRequestRef.current?.abort();
      setExtraction(NO_EXTRACTION);
    }
  };

  const handleJobDescriptionChange = (value) => {
    setJobDescription(value);
    if (analysis.status === 'error') setAnalysis(NO_ANALYSIS); // an old error may no longer apply
  };

  const canAnalyze = extraction.status === 'success' && jobDescription.trim().length > 0;

  // Sends the extracted resume text and the job description to the backend, saves the result, opens /results.
  const handleAnalyze = async () => {
    const controller = new AbortController();
    analysisRequestRef.current = controller;
    setAnalysis({ status: 'analyzing', error: '' });
    setIsSlow(false);
    slowTimerRef.current = setTimeout(() => setIsSlow(true), SLOW_ANALYSIS_MS);

    try {
      const result = await analyzeJob(extraction.resume.text, jobDescription, { signal: controller.signal });
      if (controller.signal.aborted) return; // the page was left while we waited
      const entry = saveAnalysis(result);
      navigate('/results', { state: { entry } });
    } catch (error) {
      if (controller.signal.aborted || error.name === 'AbortError') return;
      setAnalysis({ status: 'error', error: error.message });
    } finally {
      clearTimeout(slowTimerRef.current);
    }
  };

  const getHint = () => {
    if (extraction.status === 'processing') return 'Reading your resume…';
    if (canAnalyze) return "Your resume text and job description are sent to Google's Gemini API for analysis.";
    if (extraction.status === 'error') return 'Fix the resume problem above to continue.';
    return 'Add a resume and a job description to continue.';
  };

  if (analysis.status === 'analyzing') {
    return (
      <LoadingState
        message="Analyzing your resume against the job description..."
        hint={
          isSlow
            ? 'The AI service may be busy, so the server may be retrying. Please keep this page open.'
            : 'Please keep this page open.'
        }
      />
    );
  }

  return (
    <>
      <PageHeader
        title="Analyze a job"
        description="Add your resume and the job description you want to compare it with."
      />

      <div className="grid gap-8 lg:grid-cols-2">
        <div className="space-y-4">
          <ResumeUpload
            file={resumeFile}
            onFileChange={handleFileChange}
            isProcessing={extraction.status === 'processing'}
            errorMessage={extraction.error}
            onRetry={() => processResume(resumeFile)}
          />
          {extraction.status === 'success' && <ResumeSummary resume={extraction.resume} />}
        </div>
        <JobDescriptionInput value={jobDescription} onChange={handleJobDescriptionChange} />
      </div>

      {analysis.status === 'error' && (
        <p role="alert" className="mt-6 rounded-md border border-danger/30 bg-danger/10 px-3 py-2.5 text-sm text-danger">
          {analysis.error}
        </p>
      )}

      <div className="mt-8 flex flex-col gap-3 border-t border-line pt-6 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-muted">{getHint()}</p>
        <button type="button" onClick={handleAnalyze} disabled={!canAnalyze} className="btn-primary">
          {analysis.status === 'error' ? 'Try again' : 'Analyze Job'}
        </button>
      </div>
    </>
  );
}
