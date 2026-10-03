import { LogOut, Menu } from 'lucide-react'

interface HeaderProps {
  onMenuClick: () => void
}

export default function Header({ onMenuClick }: HeaderProps) {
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
        <span
          className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-accent/20 text-xs font-semibold text-cyan-accent"
          aria-hidden="true"
        >
          AN
        </span>
        <button
          type="button"
          aria-label="Sign out"
          className="rounded-lg p-2 text-fg-muted hover:bg-ink-800 hover:text-fg"
        >
          <LogOut className="h-4 w-4" />
        </button>
      </div>
    </header>
  )
}