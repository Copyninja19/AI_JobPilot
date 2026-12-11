import { Menu } from 'lucide-react';
import Brand from './Brand.jsx';
import ThemeToggle from './ThemeToggle.jsx';

export default function Navbar({ onMenuClick }) {
  return (
    <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-line bg-canvas/90 px-4 backdrop-blur sm:px-6 lg:justify-end lg:px-8">
      <div className="flex items-center gap-2 lg:hidden">
        <button
          type="button"
          onClick={onMenuClick}
          aria-label="Open navigation menu"
          className="-ml-2 rounded-md p-2 text-muted hover:bg-ink/5 hover:text-ink"
        >
          <Menu size={20} aria-hidden="true" />
        </button>
        <Brand />
      </div>
      <div className="flex items-center gap-3">
        <ThemeToggle />
      </div>
    </header>
  );
}
