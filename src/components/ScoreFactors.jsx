import { AlertTriangle, CheckCircle2 } from 'lucide-react';

const TONES = {
  positive: { icon: CheckCircle2, iconClass: 'text-success', srLabel: 'Positive: ' },
  negative: { icon: AlertTriangle, iconClass: 'text-warning', srLabel: 'Needs attention: ' },
};

// `factors` is a list of { tone, title, detail } written by the backend from the actual analysis.
export default function ScoreFactors({ score, factors }) {
  if (!factors || factors.length === 0) return null;

  return (
    <section className="panel mt-6 p-5" aria-labelledby="why-heading">
      <h2 id="why-heading" className="font-semibold">Why you scored {score}</h2>
      <ul className="mt-4 space-y-3">
        {factors.map((factor) => {
          const { icon: Icon, iconClass, srLabel } = TONES[factor.tone];
          return (
            <li key={factor.title} className="flex gap-3">
              <Icon size={18} className={`mt-0.5 shrink-0 ${iconClass}`} aria-hidden="true" />
              <div className="text-sm">
                <p className="font-semibold">
                  <span className="sr-only">{srLabel}</span>
                  {factor.title}
                </p>
                <p className="mt-0.5 text-muted">{factor.detail}</p>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
