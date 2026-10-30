import { useState } from 'react'
import type { FormEvent } from 'react'
import axios from 'axios'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import {
  Archive,
  ArchiveRestore,
  ArrowLeft,
  FileText,
  ClipboardCheck,
  FolderX,
  Clock,
  Network,
  Trash2,
  UserPlus,
  Users,
} from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import Dialog from '../../components/ui/Dialog'
import { EmptyState, Skeleton } from '../../components/ui/Feedback'
import Input from '../../components/ui/Input'
import { useToast } from '../../components/ui/Toast'
import { errorMessage } from '../../lib/api'
import { addMember, fetchCase, fetchMembers, removeMember, updateCase } from '../../lib/cases'
import type { CaseItem, Member } from '../../lib/cases'
import { formatDate } from '../../lib/format'
import { StatusBadge } from './CasesPage'

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function ArchiveControl({ item }: { item: CaseItem }) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [open, setOpen] = useState(false)
  const archiving = item.status === 'active'

  const mutation = useMutation({
    mutationFn: () => updateCase(item.id, { status: archiving ? 'archived' : 'active' }),
    onSuccess: (updated) => {
      queryClient.setQueryData(['case', item.id], updated)
      void queryClient.invalidateQueries({ queryKey: ['cases'] })
      notify('success', archiving ? 'Case archived.' : 'Case restored.')
      setOpen(false)
    },
    onError: (error) => notify('error', errorMessage(error, 'Could not change the case status.')),
  })

  return (
    <>
      <Button variant="secondary" onClick={() => setOpen(true)}>
        {archiving ? (
          <Archive className="h-4 w-4" aria-hidden="true" />
        ) : (
          <ArchiveRestore className="h-4 w-4" aria-hidden="true" />
        )}
        {archiving ? 'Archive case' : 'Restore case'}
      </Button>
      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        title={archiving ? 'Archive this case?' : 'Restore this case?'}
        description={
          archiving
            ? 'An archived case becomes read-only. Nothing is deleted and you can restore it later.'
            : 'The case becomes editable again.'
        }
        footer={
          <>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button loading={mutation.isPending} onClick={() => mutation.mutate()}>
              {archiving ? 'Archive' : 'Restore'}
            </Button>
          </>
        }
      >
        <p className="text-sm text-fg-muted">
          {item.case_code}: {item.title}
        </p>
      </Dialog>
    </>
  )
}

function OverviewCard({ item }: { item: CaseItem }) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [title, setTitle] = useState(item.title)
  const [description, setDescription] = useState(item.description ?? '')
  const [titleError, setTitleError] = useState<string | undefined>()

  const canEdit = item.my_role !== 'viewer' && item.status === 'active'
  const changed = title.trim() !== item.title || description.trim() !== (item.description ?? '')

  const mutation = useMutation({
    mutationFn: () =>
      updateCase(item.id, { title: title.trim(), description: description.trim() || null }),
    onSuccess: (updated) => {
      queryClient.setQueryData(['case', item.id], updated)
      void queryClient.invalidateQueries({ queryKey: ['cases'] })
      notify('success', 'Case updated.')
    },
    onError: (error) => notify('error', errorMessage(error, 'Could not save changes.')),
  })

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (title.trim().length < 3) {
      setTitleError('Title must be at least 3 characters.')
      return
    }
    setTitleError(undefined)
    mutation.mutate()
  }

  if (!canEdit) {
    return (
      <Card>
        <h2 className="text-base font-semibold">Overview</h2>
        {item.status === 'archived' && (
          <p role="status" className="mt-3 rounded-lg bg-ink-900 p-3 text-sm text-warn">
            This case is archived and read-only.
          </p>
        )}
        {item.my_role === 'viewer' && (
          <p className="mt-3 text-xs text-fg-muted">You have view-only access to this case.</p>
        )}
        <dl className="mt-4 space-y-3 text-sm">
          <div>
            <dt className="text-fg-muted">Title</dt>
            <dd className="mt-0.5 text-fg">{item.title}</dd>
          </div>
          <div>
            <dt className="text-fg-muted">Description</dt>
            <dd className="mt-0.5 whitespace-pre-wrap text-fg">
              {item.description || 'No description.'}
            </dd>
          </div>
        </dl>
      </Card>
    )
  }

  return (
    <Card>
      <h2 className="text-base font-semibold">Overview</h2>
      <form onSubmit={handleSubmit} noValidate className="mt-4 space-y-4">
        <Input
          label="Title"
          value={title}
          maxLength={300}
          onChange={(event) => setTitle(event.target.value)}
          error={titleError}
        />
        <div className="space-y-1.5">
          <label htmlFor="detail-description" className="block text-sm font-medium text-fg">
            Description
          </label>
          <textarea
            id="detail-description"
            rows={5}
            maxLength={5000}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            className="w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg transition focus:outline-2 focus:outline-offset-0 focus:outline-cyan-accent"
          />
        </div>
        <Button type="submit" disabled={!changed} loading={mutation.isPending}>
          Save changes
        </Button>
      </form>
    </Card>
  )
}

function MembersCard({ item }: { item: CaseItem }) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const isOwner = item.my_role === 'owner'
  const membersKey = ['case', item.id, 'members']

  const [email, setEmail] = useState('')
  const [role, setRole] = useState<'analyst' | 'viewer'>('analyst')
  const [emailError, setEmailError] = useState<string | undefined>()
  const [removing, setRemoving] = useState<Member | null>(null)

  const membersQuery = useQuery({
    queryKey: membersKey,
    queryFn: () => fetchMembers(item.id),
  })

  const addMutation = useMutation({
    mutationFn: () => addMember(item.id, email.trim().toLowerCase(), role),
    onSuccess: (member) => {
      void queryClient.invalidateQueries({ queryKey: membersKey })
      notify('success', `${member.full_name} added as ${member.case_role}.`)
      setEmail('')
    },
    onError: (error) => notify('error', errorMessage(error, 'Could not add the member.')),
  })

  const removeMutation = useMutation({
    mutationFn: (member: Member) => removeMember(item.id, member.user_id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: membersKey })
      notify('success', 'Member removed.')
      setRemoving(null)
    },
    onError: (error) => notify('error', errorMessage(error, 'Could not remove the member.')),
  })

  function handleAdd(event: FormEvent) {
    event.preventDefault()
    if (!EMAIL_PATTERN.test(email.trim())) {
      setEmailError('Enter a valid email address.')
      return
    }
    setEmailError(undefined)
    addMutation.mutate()
  }

  const columns: Column<Member>[] = [
    {
      header: 'Member',
      render: (member) => (
        <div>
          <p className="font-medium text-fg">{member.full_name}</p>
          <p className="text-xs text-fg-muted">{member.email}</p>
        </div>
      ),
    },
    { header: 'Role', render: (member) => <span className="capitalize">{member.case_role}</span> },
    { header: 'Added', render: (member) => formatDate(member.added_at) },
    ...(isOwner
      ? [
          {
            header: 'Actions',
            render: (member: Member) =>
              member.case_role === 'owner' ? (
                <span className="text-xs text-fg-muted">Case owner</span>
              ) : (
                <Button
                  variant="ghost"
                  aria-label={`Remove ${member.full_name}`}
                  onClick={() => setRemoving(member)}
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </Button>
              ),
          },
        ]
      : []),
  ]

  return (
    <Card>
      <h2 className="text-base font-semibold">Members</h2>
      <p className="mt-1 text-sm text-fg-muted">Only members can see this case.</p>

      <div className="mt-4">
        {membersQuery.isError ? (
          <p role="alert" className="text-sm text-bad">
            {errorMessage(membersQuery.error, 'Could not load members.')}
          </p>
        ) : (
          <DataTable
            caption="Case members"
            columns={columns}
            rows={membersQuery.data ?? []}
            rowKey={(member) => member.user_id}
            loading={membersQuery.isPending}
          />
        )}
      </div>

      {isOwner && (
        <form
          onSubmit={handleAdd}
          noValidate
          className="mt-4 grid gap-3 sm:grid-cols-[1fr_9rem_auto] sm:items-end"
        >
          <Input
            label="Add member by email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            error={emailError}
          />
          <div className="space-y-1.5">
            <label htmlFor="member-role" className="block text-sm font-medium text-fg">
              Role
            </label>
            <select
              id="member-role"
              value={role}
              onChange={(event) => setRole(event.target.value as 'analyst' | 'viewer')}
              className="w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent"
            >
              <option value="analyst">Analyst</option>
              <option value="viewer">Viewer</option>
            </select>
          </div>
          <Button type="submit" loading={addMutation.isPending}>
            <UserPlus className="h-4 w-4" aria-hidden="true" />
            Add
          </Button>
        </form>
      )}

      <Dialog
        open={removing !== null}
        onClose={() => setRemoving(null)}
        title="Remove this member?"
        description="They will lose access to this case immediately."
        footer={
          <>
            <Button variant="ghost" onClick={() => setRemoving(null)}>
              Cancel
            </Button>
            <Button
              loading={removeMutation.isPending}
              onClick={() => removing && removeMutation.mutate(removing)}
            >
              Remove
            </Button>
          </>
        }
      >
        <p className="text-sm text-fg-muted">
          {removing?.full_name} ({removing?.email})
        </p>
      </Dialog>
    </Card>
  )
}

export default function CaseDetailPage() {
  const { caseId = '' } = useParams()

  const caseQuery = useQuery({
    queryKey: ['case', caseId],
    queryFn: () => fetchCase(caseId),
    enabled: caseId !== '',
  })

  const notFound =
    axios.isAxiosError(caseQuery.error) &&
    (caseQuery.error.response?.status === 404 || caseQuery.error.response?.status === 422)

  const item = caseQuery.data

  return (
    <div className="space-y-6">
      <Link
        to="/cases"
        className="inline-flex items-center gap-2 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        All cases
      </Link>

      {caseQuery.isPending && (
        <div className="space-y-4" aria-busy="true">
          <Skeleton className="h-8 w-1/2" />
          <Skeleton className="h-40 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
      )}

      {notFound && (
        <EmptyState
          icon={FolderX}
          title="Case not found"
          description="It may not exist, or you may not have access to it."
          action={
            <Link to="/cases" className="text-sm font-medium text-cyan-accent hover:underline">
              Back to cases
            </Link>
          }
        />
      )}

      {caseQuery.isError && !notFound && (
        <Card role="alert" className="flex items-center justify-between gap-4">
          <p className="text-sm text-bad">
            {errorMessage(caseQuery.error, 'Could not load this case.')}
          </p>
          <Button variant="secondary" onClick={() => void caseQuery.refetch()}>
            Try again
          </Button>
        </Card>
      )}

      {item && (
        <>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="text-2xl font-semibold">{item.title}</h1>
                <StatusBadge status={item.status} />
              </div>
              <p className="mt-1 text-sm text-fg-muted">
                <span className="font-mono">{item.case_code}</span> · Created{' '}
                {formatDate(item.created_at)} · Your role:{' '}
                <span className="capitalize">{item.my_role}</span>
              </p>
            </div>
                         <div className="flex flex-wrap items-center gap-3">
              <Link
                to={`/cases/${item.id}/evidence`}
                className="inline-flex items-center gap-2 rounded-lg border border-line bg-ink-800 px-4 py-2 text-sm font-medium text-fg hover:bg-ink-700"
              >
                <FileText className="h-4 w-4" aria-hidden="true" />
                Evidence
              </Link>
                            <Link
                to={`/cases/${item.id}/entities`}
                className="inline-flex items-center gap-2 rounded-lg border border-line bg-ink-800 px-4 py-2 text-sm font-medium text-fg hover:bg-ink-700"
              >
                <Users className="h-4 w-4" aria-hidden="true" />
                Entities
              </Link>
                            <Link
                to={`/cases/${item.id}/review`}
                className="inline-flex items-center gap-2 rounded-lg border border-line bg-ink-800 px-4 py-2 text-sm font-medium text-fg hover:bg-ink-700"
              >
                <ClipboardCheck className="h-4 w-4" aria-hidden="true" />
                Review
              </Link>
                            <Link
                to={`/cases/${item.id}/graph`}
                className="inline-flex items-center gap-2 rounded-lg border border-line bg-ink-800 px-4 py-2 text-sm font-medium text-fg hover:bg-ink-700"
              >
                <Network className="h-4 w-4" aria-hidden="true" />
                Graph
              </Link>
                            <Link
                to={`/cases/${item.id}/timeline`}
                className="inline-flex items-center gap-2 rounded-lg border border-line bg-ink-800 px-4 py-2 text-sm font-medium text-fg hover:bg-ink-700"
              >
                <Clock className="h-4 w-4" aria-hidden="true" />
                Timeline
              </Link>
              {item.my_role === 'owner' && <ArchiveControl item={item} />}
            </div>
          </div>

          <OverviewCard key={item.updated_at} item={item} />
          <MembersCard item={item} />
        </>
      )}
    </div>
  )
}