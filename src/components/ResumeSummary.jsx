import { CheckCircle2 } from 'lucide-react';

export default function ResumeSummary({ resume }) {
  const pageLabel = `${resume.pageCount} ${resume.pageCount === 1 ? 'page' : 'pages'}`;

  return (
    <div className="panel p-4" role="status">
      <p className="flex items-center gap-2 text-sm font-semibold text-success">
        <CheckCircle2 size={18} aria-hidden="true" />
        Resume processed
      </p>
      <p className="mt-1 text-sm text-muted">
        {pageLabel}
        <br />
        {resume.text.length.toLocaleString()} characters extracted
      </p>

      <details className="group mt-3 border-t border-line pt-3">
        <summary className="cursor-pointer rounded text-sm font-medium text-accent">Preview extracted text</summary>
        <pre className="mt-3 max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-md bg-ink/5 p-3 font-sans text-xs leading-relaxed">
          {resume.text}
        </pre>
      </details>
    </div>
  );
}
