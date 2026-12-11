import { CheckCircle2, XCircle } from 'lucide-react';
import { IMPORTANCE_BADGES } from '../utils/importance.js';

const TONES = {
  matched: { icon: CheckCircle2, iconClass: 'text-success', chipClass: 'bg-success/10 text-success' },
  missing: { icon: XCircle, iconClass: 'text-danger', chipClass: 'bg-danger/10 text-danger' },
};

// `skills` is a list of { name, detail?, importance? }.
// Plain names are shown as chips. If any item has a detail (evidence) or an importance, they are shown as a list.
export default function SkillMatch({ tone, title, description, skills, emptyText = 'Nothing to show.' }) {
  const { icon: Icon, iconClass, chipClass } = TONES[tone];
  const showAsList = skills.some((skill) => skill.detail || skill.importance);

  return (
    <section className="panel p-5">
      <div className="flex items-center gap-2">
        <Icon size={18} className={iconClass} aria-hidden="true" />
        <h3 className="font-semibold">{title}</h3>
        <span className="ml-auto text-sm tabular-nums text-muted">{skills.length}</span>
      </div>
      <p className="mt-1 text-sm text-muted">{description}</p>

      {skills.length === 0 && <p className="mt-4 text-sm text-muted">{emptyText}</p>}

      {skills.length > 0 && showAsList && (
        <ul className="mt-4 space-y-3">
          {skills.map(({ name, detail, importance }) => (
            <li key={name} className="text-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">{name}</span>
                {importance && (
                  <span className={`chip ${IMPORTANCE_BADGES[importance].className}`}>
                    {IMPORTANCE_BADGES[importance].label}
                    <span className="sr-only"> importance</span>
                  </span>
                )}
              </div>
              {detail && <p className="mt-0.5 text-muted">{detail}</p>}
            </li>
          ))}
        </ul>
      )}

      {skills.length > 0 && !showAsList && (
        <ul className="mt-4 flex flex-wrap gap-2">
          {skills.map(({ name }) => (
            <li key={name} className={`chip ${chipClass}`}>{name}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
