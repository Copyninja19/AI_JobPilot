import { NavLink } from 'react-router-dom';
import { navigationItems } from '../data/navigation.js';
import Brand from './Brand.jsx';

export default function Sidebar({ onNavigate }) {
  return (
    <div className="flex h-full flex-col gap-8 p-4">
      <div className="px-2 pt-1">
        <Brand />
      </div>
      <nav aria-label="Main" className="flex flex-col gap-1">
        {navigationItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            onClick={onNavigate}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                isActive ? 'bg-accent/10 text-accent' : 'text-muted hover:bg-ink/5 hover:text-ink'
              }`
            }
          >
            <Icon size={18} aria-hidden="true" />
            {label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
