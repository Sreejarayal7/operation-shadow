import { useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import Input from '../../components/ui/Input'
import { useToast } from '../../components/ui/Toast'
import {
  changePassword,
  fetchSessions,
  revokeOtherSessions,
  updateProfile,
} from '../../lib/account'
import type { SessionItem } from '../../lib/account'
import { errorMessage } from '../../lib/api'
import { formatDateTime } from '../../lib/format'
import { useAuth } from '../auth/AuthContext'

function ProfileCard() {
  const { user, updateUser } = useAuth()
  const { notify } = useToast()
  const [name, setName] = useState(user?.full_name ?? '')
  const [error, setError] = useState<string | undefined>()

  const mutation = useMutation({
    mutationFn: () => updateProfile(name.trim()),
    onSuccess: (updated) => {
      updateUser(updated)
      notify('success', 'Profile updated.')
    },
    onError: (err) => notify('error', errorMessage(err, 'Could not update the profile.')),
  })

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (name.trim().length < 2) {
      setError('Name must be at least 2 characters.')
      return
    }
    setError(undefined)
    mutation.mutate()
  }

  return (
    <Card>
      <h2 className="text-base font-semibold">Profile</h2>
      <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-fg-muted">Email</dt>
          <dd className="mt-0.5 text-fg">{user?.email}</dd>
        </div>
        <div>
          <dt className="text-fg-muted">Account role</dt>
          <dd className="mt-0.5 capitalize text-fg">{user?.role}</dd>
        </div>
      </dl>
      <form onSubmit={handleSubmit} noValidate className="mt-4 max-w-md space-y-4">
        <Input
          label="Full name"
          value={name}
          maxLength={200}
          onChange={(event) => setName(event.target.value)}
          error={error}
        />
        <Button
          type="submit"
          disabled={name.trim() === user?.full_name}
          loading={mutation.isPending}
        >
          Save name
        </Button>
      </form>
    </Card>
  )
}

function PasswordCard() {
  const { notify } = useToast()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState<string | undefined>()

  const mutation = useMutation({
    mutationFn: () => changePassword(current, next),
    onSuccess: () => {
      setCurrent('')
      setNext('')
      setConfirm('')
      notify('success', 'Password changed. Your other devices were signed out.')
    },
    onError: (err) => notify('error', errorMessage(err, 'Could not change the password.')),
  })

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (current === '') {
      setError('Enter your current password.')
      return
    }
    if (next.length < 8) {
      setError('The new password must be at least 8 characters.')
      return
    }
    if (next === current) {
      setError('The new password must be different from the current one.')
      return
    }
    if (next !== confirm) {
      setError('The new password and its confirmation do not match.')
      return
    }
    setError(undefined)
    mutation.mutate()
  }

  return (
    <Card>
      <h2 className="text-base font-semibold">Change password</h2>
      <p className="mt-1 text-sm text-fg-muted">
        Changing your password signs out all your other devices.
      </p>
      <form onSubmit={handleSubmit} noValidate className="mt-4 max-w-md space-y-4">
        <Input
          label="Current password"
          type="password"
          autoComplete="current-password"
          value={current}
          onChange={(event) => setCurrent(event.target.value)}
        />
        <Input
          label="New password"
          type="password"
          autoComplete="new-password"
          value={next}
          onChange={(event) => setNext(event.target.value)}
        />
        <Input
          label="Confirm new password"
          type="password"
          autoComplete="new-password"
          value={confirm}
          onChange={(event) => setConfirm(event.target.value)}
          error={error}
        />
        <Button type="submit" loading={mutation.isPending}>
          Change password
        </Button>
      </form>
    </Card>
  )
}

const sessionColumns: Column<SessionItem>[] = [
  { header: 'Signed in', render: (row) => formatDateTime(row.created_at) },
  { header: 'Expires', render: (row) => formatDateTime(row.expires_at) },
  {
    header: 'Device',
    render: (row) =>
      row.current ? (
        <span className="rounded-full bg-ok/15 px-2.5 py-0.5 text-xs font-medium text-ok">
          This device
        </span>
      ) : (
        <span className="text-fg-muted">Another device</span>
      ),
  },
]

function SessionsCard() {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const query = useQuery({ queryKey: ['sessions'], queryFn: fetchSessions })

  const mutation = useMutation({
    mutationFn: revokeOtherSessions,
    onSuccess: (count) => {
      void queryClient.invalidateQueries({ queryKey: ['sessions'] })
      notify('success', count === 0 ? 'No other devices were signed in.' : `Signed out ${count} other session(s).`)
    },
    onError: (err) => notify('error', errorMessage(err, 'Could not sign out other devices.')),
  })

  const others = (query.data ?? []).filter((item) => !item.current).length

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold">Active sessions</h2>
          <p className="mt-1 text-sm text-fg-muted">
            Browsers and devices that are currently signed in to your account.
          </p>
        </div>
        <Button
          variant="secondary"
          disabled={others === 0}
          loading={mutation.isPending}
          onClick={() => mutation.mutate()}
        >
          Sign out other devices
        </Button>
      </div>
      <div className="mt-4">
        {query.isError ? (
          <p role="alert" className="text-sm text-bad">
            {errorMessage(query.error, 'Could not load your sessions.')}
          </p>
        ) : (
          <DataTable
            caption="Active sessions"
            columns={sessionColumns}
            rows={query.data ?? []}
            rowKey={(row) => row.id}
            loading={query.isPending}
            emptyTitle="No active sessions"
            emptyDescription="Signed-in devices will appear here."
          />
        )}
      </div>
    </Card>
  )
}

export default function SettingsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Settings</h1>
        <p className="mt-1 text-sm text-fg-muted">Manage your profile, password and sessions.</p>
      </div>
      <ProfileCard />
      <PasswordCard />
      <SessionsCard />
    </div>
  )
}