import { NavLink } from 'react-router-dom'
import {
  ClipboardCheck,
  Clock,
  Database,
  FileText,
  FolderOpen,
  LayoutDashboard,
  Network,
  ScrollText,
  Settings,
  ShieldCheck,
  Users,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

interface NavItem {
  to: string
  label: string
  icon: LucideIcon
}

const navItems: NavItem[] = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/cases', label: 'Cases', icon: FolderOpen },
  { to: '/evidence', label: 'Evidence', icon: FileText },
  { to: '/entities', label: 'Entities', icon: Users },
  { to: '/graph', label: 'Graph', icon: Network },
  { to: '/review', label: 'Review Center', icon: ClipboardCheck },
  { to: '/timeline', label: 'Timeline', icon: Clock },
  { to: '/audit', label: 'Audit Log', icon: ScrollText },
  { to: '/datasets', label: 'Datasets', icon: Database },
  { to: '/settings', label: 'Settings', icon: Settings },
]

interface SidebarProps {
  onNavigate?: () => void
}

export default function Sidebar({ onNavigate }: SidebarProps) {
  return (
    <nav
      aria-label="Main navigation"
      className="flex h-full w-64 flex-col border-r border-line bg-ink-900 p-4"
    >
      <div className="flex items-center gap-3 px-2 py-3">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-accent/20 text-cyan-accent">
          <ShieldCheck className="h-5 w-5" aria-hidden="true" />
        </span>
        <span className="text-xs font-semibold uppercase tracking-[0.25em] text-cyan-accent">
          Operation Shadow
        </span>
      </div>

      <ul className="mt-6 flex-1 space-y-1 overflow-y-auto">
        {navItems.map(({ to, label, icon: Icon }) => (
          <li key={to}>
            <NavLink
              to={to}
              end={to === '/'}
              onClick={onNavigate}
              className={({ isActive }) =>
                'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ' +
                'focus-visible:outline-2 focus-visible:outline-cyan-accent ' +
                (isActive
                  ? 'bg-indigo-accent/15 text-fg'
                  : 'text-fg-muted hover:bg-ink-800 hover:text-fg')
              }
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              {label}
            </NavLink>
          </li>
        ))}
      </ul>

      <p className="mt-4 border-t border-line px-2 pt-4 text-xs text-fg-muted">
        Human-in-the-loop decision support
      </p>
    </nav>
  )
}