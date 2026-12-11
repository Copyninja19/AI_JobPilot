import { Compass } from 'lucide-react';
import { Link } from 'react-router-dom';

export default function Brand() {
  return (
    <Link to="/" className="flex items-center gap-2.5 rounded-md font-bold tracking-tight">
      <span className="flex h-8 w-8 items-center justify-center rounded-md bg-accent text-accent-ink">
        <Compass size={18} aria-hidden="true" />
      </span>
      AI JobPilot
    </Link>
  );
}
