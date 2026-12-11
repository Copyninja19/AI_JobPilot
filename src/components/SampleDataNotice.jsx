import { FlaskConical } from 'lucide-react';

export default function SampleDataNotice({ children }) {
  return (
    <p className="mb-6 flex items-start gap-2 rounded-md border border-line bg-ink/5 px-3 py-2.5 text-sm text-muted">
      <FlaskConical size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
      {children}
    </p>
  );
}
