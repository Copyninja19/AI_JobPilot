import { Loader2 } from 'lucide-react';

export default function LoadingState({ message, hint = 'This takes a moment.' }) {
  return (
    <div role="status" className="panel flex flex-col items-center gap-3 px-6 py-16 text-center">
      <Loader2 size={28} className="animate-spin text-accent" aria-hidden="true" />
      <p className="font-semibold">{message}</p>
      <p className="text-sm text-muted">{hint}</p>
    </div>
  );
}
