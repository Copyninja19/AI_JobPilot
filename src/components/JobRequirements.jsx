const TIERS = [
  ['core_required', 'Core / required'],
  ['preferred', 'Preferred'],
  ['optional', 'Optional / secondary'],
  ['unclear', 'Unclear from the description'],
];

const KIND_LABELS = {
  skill: 'Skill',
  responsibility: 'Responsibility',
  qualification: 'Qualification',
  education: 'Education',
};

const SKILL_STATUS = {
  matched: ['Matched skill', 'bg-success/10 text-success'],
  missing: ['Missing skill', 'bg-danger/10 text-danger'],
  partial: ['Partially demonstrated', 'bg-warning/10 text-warning'],
  not_assessed: ['Not assessed as a skill', 'bg-ink/5 text-muted'],
};

function TierGroup({ tier, title, requirements }) {
  if (!requirements.length) return null;
  return (
    <section className="panel p-5">
      <div className="flex items-center justify-between gap-3">
        <h3 className="font-semibold">{title}</h3>
        <span className="text-sm tabular-nums text-muted">{requirements.length}</span>
      </div>
      <ul className="mt-4 space-y-4">
        {requirements.map((item, index) => {
          const [defaultStatus, statusClass] = SKILL_STATUS[item.skill_status] ?? SKILL_STATUS.not_assessed;
          const status = item.skill_link_mode === 'any'
            ? item.skill_status === 'matched' ? 'Alternative satisfied' : item.skill_status === 'missing' ? 'No alternative demonstrated' : defaultStatus
            : defaultStatus;
          return (
            <li key={`${item.kind}-${item.name}-${index}`} className="border-t border-line pt-3 first:border-0 first:pt-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold">{item.name}</span>
                <span className="chip bg-ink/5 text-muted">{KIND_LABELS[item.kind] ?? item.kind}</span>
                {item.kind === 'skill' && (
                  <span className={`chip ${statusClass}`}>{status}</span>
                )}
              </div>
              {item.canonical_skill_names?.length > 0 && (
                <p className="mt-1 text-xs text-muted">Assessed through: {item.canonical_skill_names.join(', ')}</p>
              )}
              <blockquote className="mt-2 border-l-2 border-line pl-3 text-sm text-muted">{item.source_text}</blockquote>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export default function JobRequirements({ requirements }) {
  if (!requirements?.length) return null;
  return (
    <section className="mt-8" aria-labelledby="job-requirements-heading">
      <div className="mb-3">
        <h2 id="job-requirements-heading" className="text-lg font-semibold">Job requirements</h2>
        <p className="mt-1 text-sm text-muted">A sourced breakdown of the job description. Explicit “or” requirements count as one group, and a group is satisfied when any listed option is demonstrated.</p>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {TIERS.map(([tier, title]) => (
          <TierGroup key={tier} tier={tier} title={title} requirements={requirements.filter((item) => item.tier === tier)} />
        ))}
      </div>
    </section>
  );
}
