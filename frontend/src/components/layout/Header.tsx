import { LogOut, Menu } from 'lucide-react'
import { useAuth } from '../../features/auth/AuthContext'

interface HeaderProps {
  onMenuClick: () => void
}

function initials(fullName: string): string {
  return fullName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join('')
}

export default function Header({ onMenuClick }: HeaderProps) {
  const { user, logout } = useAuth()

  return (
    <header className="flex h-16 items-center justify-between border-b border-line bg-ink-900/80 px-4 backdrop-blur sm:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onMenuClick}
          aria-label="Open navigation menu"
          className="rounded-lg p-2 text-fg-muted hover:bg-ink-800 hover:text-fg lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>
        <p className="text-sm text-fg-muted">Analyst workspace</p>
      </div>

      <div className="flex items-center gap-3">
        {user && (
          <div className="hidden text-right sm:block">
            <p className="text-sm font-medium text-fg">{user.full_name}</p>
            <p className="text-xs capitalize text-fg-muted">{user.role}</p>
          </div>
        )}
        <span
          className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-accent/20 text-xs font-semibold text-cyan-accent"
          aria-hidden="true"
        >
          {user ? initials(user.full_name) : ''}
        </span>
        <button
          type="button"
          aria-label="Sign out"
          onClick={() => {
            // The session is cleared on this device even if the request fails.
            logout().catch(() => undefined)
          }}
          className="rounded-lg p-2 text-fg-muted hover:bg-ink-800 hover:text-fg"
        >
          <LogOut className="h-4 w-4" />
        </button>
      </div>
    </header>
  )
}