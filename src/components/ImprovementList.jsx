import { IMPORTANCE_BADGES } from '../utils/importance.js';

// `improvements` is a list of { priority, title, detail, impact_label } from the backend, already ranked.
export default function ImprovementList({ improvements }) {
  if (!improvements || improvements.length === 0) return null;

  return (
    <section className="panel mt-6 p-5" aria-labelledby="improve-heading">
      <h2 id="improve-heading" className="font-semibold">How to improve your score</h2>
      <p className="mt-1 text-sm text-muted">
        Only add something to your resume if you genuinely have that experience. Impact figures are rough estimates: they assume the
        change is true for you and would be recognized, and they don&apos;t add up exactly.
      </p>

      <ol className="mt-4 divide-y divide-line">
        {improvements.map((item, index) => {
          const badge = IMPORTANCE_BADGES[item.priority];
          const impact = item.impact_label.startsWith('less') ? item.impact_label : `about ${item.impact_label}`;
          return (
            <li key={item.title} className="flex gap-3 py-4 first:pt-0 last:pb-0">
              <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-ink/5 text-xs font-semibold tabular-nums" aria-hidden="true">
                {index + 1}
              </span>
              <div className="min-w-0 text-sm">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <p className="font-semibold">{item.title}</p>
                  <span className={`chip ${badge.className}`}>{badge.label} priority</span>
                </div>
                <p className="mt-1 text-muted">{item.detail}</p>
                <p className="mt-1 text-xs text-muted">
                  Potential impact if genuinely supported by your experience:{' '}
                  <span className="font-semibold text-ink">{impact}</span> (estimate)
                </p>
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
