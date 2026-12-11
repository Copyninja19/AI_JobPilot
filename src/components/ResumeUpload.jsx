import { useRef, useState } from 'react';
import { FileText, Loader2, UploadCloud, X } from 'lucide-react';
import { formatFileSize } from '../utils/format.js';

const MAX_SIZE_MB = 5;

function getFileError(file) {
  const isPdf = file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf');
  if (!isPdf) return 'Please choose a PDF file.';
  if (file.size > MAX_SIZE_MB * 1024 * 1024) return `This file is larger than ${MAX_SIZE_MB} MB.`;
  return '';
}

// Picks and validates the file, then hands it to the parent. The parent runs the extraction
// and passes back `isProcessing` and `errorMessage` so this component only deals with display.
export default function ResumeUpload({ file, onFileChange, isProcessing, errorMessage, onRetry }) {
  const inputRef = useRef(null);
  const [isDragging, setIsDragging] = useState(false);
  const [localError, setLocalError] = useState('');

  const selectFile = (newFile) => {
    if (!newFile) return;
    const message = getFileError(newFile);
    setLocalError(message);
    if (!message) onFileChange(newFile);
  };

  const removeFile = () => {
    onFileChange(null);
    setLocalError('');
    if (inputRef.current) inputRef.current.value = '';
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    selectFile(event.dataTransfer.files[0]);
  };

  const error = localError || errorMessage;

  return (
    <section aria-labelledby="resume-heading">
      <h2 id="resume-heading" className="mb-1 font-semibold">Resume</h2>
      <p className="mb-3 text-sm text-muted">Upload your resume as a PDF, up to {MAX_SIZE_MB} MB.</p>

      {file ? (
        <div className="panel flex items-center gap-3 p-4">
          {isProcessing ? (
            <Loader2 size={22} className="shrink-0 animate-spin text-accent" aria-hidden="true" />
          ) : (
            <FileText size={22} className="shrink-0 text-accent" aria-hidden="true" />
          )}
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold">{file.name}</p>
            <p className="text-xs text-muted">
              {isProcessing ? 'Reading your resume…' : `PDF, ${formatFileSize(file.size)}`}
            </p>
          </div>
          <button
            type="button"
            onClick={removeFile}
            aria-label={`Remove ${file.name}`}
            className="rounded-md p-2 text-muted hover:bg-ink/5 hover:text-ink"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>
      ) : (
        <label
          onDragOver={(event) => {
            event.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`flex cursor-pointer flex-col items-center gap-2 rounded-lg border-2 border-dashed px-6 py-10 text-center transition-colors focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent ${
            isDragging ? 'border-accent bg-accent/5' : 'border-line hover:border-muted'
          }`}
        >
          <UploadCloud size={28} className="text-muted" aria-hidden="true" />
          <span className="text-sm font-semibold">Drag a PDF here, or browse</span>
          <span className="text-xs text-muted">PDF only</span>
          <input
            ref={inputRef}
            type="file"
            accept=".pdf,application/pdf"
            className="sr-only"
            onChange={(event) => selectFile(event.target.files[0])}
          />
        </label>
      )}

      {error && (
        <div role="alert" className="mt-2 text-sm text-danger">
          <p>{error}</p>
          {errorMessage && file && (
            <button type="button" onClick={onRetry} className="mt-1 font-semibold underline underline-offset-2">
              Try again
            </button>
          )}
        </div>
      )}
    </section>
  );
}
