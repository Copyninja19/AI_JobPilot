import { useId, useState } from 'react';
import { ChevronDown } from 'lucide-react';

export default function QuestionCard({ question, why, points }) {
  const [isOpen, setIsOpen] = useState(false);
  const panelId = useId();

  return (
    <div className="border-b border-line last:border-b-0">
      <h3>
        <button
          type="button"
          onClick={() => setIsOpen((open) => !open)}
          aria-expanded={isOpen}
          aria-controls={panelId}
          className="flex w-full items-start justify-between gap-4 px-5 py-4 text-left hover:bg-ink/5"
        >
          <span className="font-medium">{question}</span>
          <ChevronDown
            size={18}
            aria-hidden="true"
            className={`mt-0.5 shrink-0 text-muted transition-transform ${isOpen ? 'rotate-180' : ''}`}
          />
        </button>
      </h3>
      <div id={panelId} hidden={!isOpen} className="space-y-4 px-5 pb-5 text-sm">
        <div>
          <p className="font-semibold">Why this question matters</p>
          <p className="mt-1 text-muted">{why}</p>
        </div>
        <div>
          <p className="font-semibold">Suggested answer points</p>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-muted">
            {points.map((point) => (
              <li key={point}>{point}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
