import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, RotateCcw, X } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import Dialog from '../../components/ui/Dialog'
import { useToast } from '../../components/ui/Toast'
import { errorMessage } from '../../lib/api'
import { decideCandidate, fetchCandidate, reconsiderCandidate } from '../../lib/candidates'
import { formatDateTime } from '../../lib/format'

const FIELD_CLASS =
  'w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent'

type Choice = 'accept' | 'reject'

interface DecisionPanelProps {
  caseId: string
  candidateId: string
  canDecide: boolean
}

export default function DecisionPanel({ caseId, candidateId, canDecide }: DecisionPanelProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const query = useQuery({
    queryKey: ['candidate', caseId, candidateId],
    queryFn: () => fetchCandidate(caseId, candidateId),
  })

  const [choice, setChoice] = useState<Choice | null>(null)
  const [note, setNote] = useState('')
  const [reconsiderOpen, setReconsiderOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [reasonError, setReasonError] = useState<string | undefined>()

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ['candidates', caseId] })
    void queryClient.invalidateQueries({ queryKey: ['candidate', caseId] })
  }

  function closeDecision() {
    setChoice(null)
    setNote('')
  }

  function closeReconsider() {
    setReconsiderOpen(false)
    setReason('')
    setReasonError(undefined)
  }

  const decide = useMutation({
    mutationFn: (value: Choice) => decideCandidate(caseId, candidateId, value, note.trim()),
    onSuccess: (_candidate, value) => {
      refresh()
      notify(
        'success',
        value === 'accept'
          ? 'Match accepted. It is now a confirmed link.'
          : 'Suggestion rejected. It will not be suggested again.',
      )
      closeDecision()
    },
    onError: (error) => {
      notify('error', errorMessage(error, 'Could not save the decision.'))
      refresh()
      closeDecision()
    },
  })

  const reconsider = useMutation({
    mutationFn: () => reconsiderCandidate(caseId, candidateId, reason.trim()),
    onSuccess: () => {
      refresh()
      notify('success', 'The suggestion is pending again.')
      closeReconsider()
    },
    onError: (error) => {
      notify('error', errorMessage(error, 'Could not reconsider the decision.'))
      refresh()
      closeReconsider()
    },
  })

  // The details panel above already shows loading and error states.
  if (query.isPending || query.isError) return null
  const candidate = query.data

  function submitReconsider() {
    if (reason.trim().length < 3) {
      setReasonError('Give a reason of at least 3 characters.')
      return
    }
    setReasonError(undefined)
    reconsider.mutate()
  }

  const accepting = choice === 'accept'

  return (
    <Card>
      <h2 className="text-base font-semibold">Your decision</h2>

      {candidate.status === 'pending' && canDecide && (
        <>
          <p className="mt-2 text-sm text-fg-muted">
            Review the comparison above, then record your own judgement. Nothing changes until you
            confirm.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Button onClick={() => setChoice('accept')}>
              <Check className="h-4 w-4" aria-hidden="true" />
              Accept match
            </Button>
            <Button variant="secondary" onClick={() => setChoice('reject')}>
              <X className="h-4 w-4" aria-hidden="true" />
              Reject
            </Button>
          </div>
        </>
      )}

      {candidate.status === 'pending' && !canDecide && (
        <p className="mt-2 text-sm text-fg-muted">
          This suggestion is waiting for an analyst. You have view-only access, or the case is
          archived.
        </p>
      )}

      {candidate.status !== 'pending' && (
        <>
          <p className="mt-2 text-sm text-fg">
            <span className="font-medium capitalize">{candidate.status}</span>
            {candidate.decided_at && ` on ${formatDateTime(candidate.decided_at)}`}.
          </p>
          {candidate.decision_note && (
            <p className="mt-2 whitespace-pre-wrap break-words rounded-lg bg-ink-900 p-3 text-sm text-fg">
              {candidate.decision_note}
            </p>
          )}
          {candidate.status === 'accepted' && (
            <p className="mt-2 text-xs text-fg-muted">
              This is a confirmed link. It will appear in the graph.
            </p>
          )}
          {canDecide && (
            <div className="mt-4">
              <Button variant="secondary" onClick={() => setReconsiderOpen(true)}>
                <RotateCcw className="h-4 w-4" aria-hidden="true" />
                Reconsider
              </Button>
            </div>
          )}
        </>
      )}

      <Dialog
        open={choice !== null}
        onClose={closeDecision}
        title={accepting ? 'Accept this match?' : 'Reject this match?'}
        description={
          accepting
            ? 'You are recording your judgement that these two records refer to the same thing. ' +
              'This adds a confirmed link that will appear in the graph. Similar text alone is not proof.'
            : 'You are recording that these two records should not be treated as the same. ' +
              'This pair will not be suggested again unless you reconsider.'
        }
        footer={
          <>
            <Button variant="ghost" onClick={closeDecision}>
              Cancel
            </Button>
            <Button
              loading={decide.isPending}
              onClick={() => choice && decide.mutate(choice)}
            >
              {accepting ? 'Confirm: accept' : 'Confirm: reject'}
            </Button>
          </>
        }
      >
        <div className="space-y-1.5">
          <label htmlFor="decision-note" className="block text-sm font-medium text-fg">
            Note <span className="text-fg-muted">(optional)</span>
          </label>
          <textarea
            id="decision-note"
            rows={3}
            maxLength={1000}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            className={FIELD_CLASS}
          />
        </div>
      </Dialog>

      <Dialog
        open={reconsiderOpen}
        onClose={closeReconsider}
        title="Reconsider this decision?"
        description={
          'The suggestion goes back to pending. If it was accepted, its confirmed link is revoked ' +
          'and leaves the graph. Your reason is recorded in the audit log.'
        }
        footer={
          <>
            <Button variant="ghost" onClick={closeReconsider}>
              Cancel
            </Button>
            <Button loading={reconsider.isPending} onClick={submitReconsider}>
              Reconsider
            </Button>
          </>
        }
      >
        <div className="space-y-1.5">
          <label htmlFor="reconsider-reason" className="block text-sm font-medium text-fg">
            Reason
          </label>
          <textarea
            id="reconsider-reason"
            rows={3}
            maxLength={1000}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            aria-invalid={reasonError ? true : undefined}
            className={FIELD_CLASS}
          />
          {reasonError && (
            <p role="alert" className="text-xs text-bad">
              {reasonError}
            </p>
          )}
        </div>
      </Dialog>
    </Card>
  )
}