import { Loader2 } from 'lucide-react'
import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from './AuthContext'

function FullScreenLoader() {
  return (
    <div
      role="status"
      aria-label="Loading"
      className="flex h-full items-center justify-center bg-ink-950 text-cyan-accent"
    >
      <Loader2 className="h-6 w-6 animate-spin" aria-hidden="true" />
    </div>
  )
}

/** Pages inside this guard need a signed-in user. */
export function ProtectedRoute() {
  const { status } = useAuth()
  if (status === 'loading') return <FullScreenLoader />
  if (status === 'anonymous') return <Navigate to="/login" replace />
  return <Outlet />
}

/** The login page: signed-in users are sent on to the dashboard. */
export function PublicOnlyRoute() {
  const { status } = useAuth()
  if (status === 'loading') return <FullScreenLoader />
  if (status === 'authenticated') return <Navigate to="/" replace />
  return <Outlet />
}