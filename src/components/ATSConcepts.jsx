const MATCH_STATUS = {
  exact: { label: 'Exact', className: 'bg-success/10 text-success' },
  alias: { label: 'Alias', className: 'bg-accent/10 text-accent' },
  exposure: { label: 'Exposure', className: 'bg-warning/10 text-warning' },
  non_evidence: { label: 'Excluded context', className: 'bg-danger/10 text-danger' },
  absent: { label: 'Missing', className: 'bg-ink/5 text-muted' },
};

function ConceptPanel({ title, concepts, emptyText }) {
  return (
    <section className="panel p-5">
      <div className="flex items-center gap-2">
        <h3 className="font-semibold">{title}</h3>
        <span className="ml-auto text-sm tabular-nums text-muted">{concepts.length}</span>
      </div>
      {concepts.length === 0 ? (
        <p className="mt-4 text-sm text-muted">{emptyText}</p>
      ) : (
        <ul className="mt-4 space-y-3">
          {concepts.map((concept) => {
            const status = MATCH_STATUS[concept.display_status] ?? MATCH_STATUS.absent;
            const details = [];
            if (concept.match_type === 'alias' && concept.matched_phrase) details.push(`Alias match as ${concept.matched_phrase}`);
            if (concept.context === 'exposure') details.push('Weak exposure context');
            const source = details.join(' · ');
            return (
              <li key={concept.normalized_key} className="flex items-start justify-between gap-3 text-sm">
                <span>
                  <span className="font-semibold">{concept.display_name}</span>
                  {source && <span className="mt-0.5 block text-xs text-muted">{source}</span>}
                </span>
                <span className={`chip shrink-0 ${status.className}`}>{status.label}</span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

export default function ATSConcepts({ concepts, matchedKeywords = [], keywordGaps = [] }) {
  // Older saved analyses contain only the two string lists.
  const allConcepts = concepts ?? [
    ...matchedKeywords.map((display_name) => ({ display_name, normalized_key: display_name, display_status: 'exact' })),
    ...keywordGaps.map((display_name) => ({ display_name, normalized_key: display_name, display_status: 'absent' })),
  ];
  const matched = allConcepts.filter((item) => ['strong', 'exposure'].includes(item.context) || item.display_status === 'exact');
  const gaps = allConcepts.filter((item) => ['non_evidence', 'absent'].includes(item.context) || item.display_status === 'absent');
  const display = (item) => ({
    ...item,
    display_status: item.context ? (item.context === 'strong' ? item.match_type : item.context) : item.display_status,
  });

  return (
    <section className="mt-8" aria-labelledby="keywords-heading">
      <h2 id="keywords-heading" className="mb-3 text-lg font-semibold">ATS keyword coverage</h2>
      <p className="mb-3 text-sm text-muted">Canonical job terms are counted individually. ATS terminology coverage is separate from requirement satisfaction, so terms in an “or” group can still appear as separate keywords. Exposure mentions count as terminology presence; aspirational, negative, and job-requirement mentions do not.</p>
      <div className="grid gap-4 md:grid-cols-2">
        <ConceptPanel title="Matched concepts" concepts={matched.map(display)} emptyText="No ATS concepts were matched." />
        <ConceptPanel title="Missing or excluded concepts" concepts={gaps.map(display)} emptyText="No missing ATS concepts." />
      </div>
    </section>
  );
}
