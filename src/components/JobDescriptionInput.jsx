const MAX_LENGTH = 8000;

export default function JobDescriptionInput({ value, onChange }) {
  return (
    <section aria-labelledby="job-description-heading">
      <h2 id="job-description-heading" className="mb-1 font-semibold">Job description</h2>
      <p className="mb-3 text-sm text-muted">Paste the full posting, including responsibilities and requirements.</p>

      <textarea
        value={value}
        onChange={(event) => onChange(event.target.value)}
        maxLength={MAX_LENGTH}
        rows={12}
        aria-labelledby="job-description-heading"
        aria-describedby="job-description-count"
        placeholder="Paste the job description here"
        className="w-full resize-y rounded-lg border border-line bg-surface p-4 text-sm leading-relaxed placeholder:text-muted focus-visible:outline-offset-0"
      />

      <div className="mt-2 flex items-center justify-between text-sm">
        <span id="job-description-count" className="text-muted">
          {value.length.toLocaleString()} / {MAX_LENGTH.toLocaleString()} characters
        </span>
        <button
          type="button"
          onClick={() => onChange('')}
          disabled={!value}
          className="rounded-md px-2 py-1 font-medium text-muted hover:text-ink disabled:opacity-40"
        >
          Clear
        </button>
      </div>
    </section>
  );
}
