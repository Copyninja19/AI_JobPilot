import { BarChart3, FileSearch, Info, LayoutDashboard, MessagesSquare } from 'lucide-react';

export const navigationItems = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/analyze', label: 'Analyze', icon: FileSearch },
  { to: '/results', label: 'Results', icon: BarChart3 },
  { to: '/interview-prep', label: 'Interview prep', icon: MessagesSquare },
  { to: '/about', label: 'About', icon: Info },
];
