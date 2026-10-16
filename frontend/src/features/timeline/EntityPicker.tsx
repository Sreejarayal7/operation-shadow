import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import Input from '../../components/ui/Input'
import { errorMessage } from '../../lib/api'
import { fetchEntityList } from '../../lib/entities'
import { ENTITY_TYPE_LABELS } from '../../lib/evidence'
import { useDebouncedValue } from '../../lib/useDebouncedValue'
import { NODE_COLORS } from '../graph/graphStyle'

interface EntityPickerProps {
  caseId: string
  onPick: (entityId: string) => void
}

export default function EntityPicker({ caseId, onPick }: EntityPickerProps) {
  const [text, setText] = useState('')
  const debounced = useDebouncedValue(text.trim(), 300)

  const query = useQuery({
    queryKey: ['entity-search', caseId, debounced],
    queryFn: () => fetchEntityList(caseId, { q: debounced, limit: 8 }),
    enabled: debounced.length >= 2,
  })

  return (
    <div className="space-y-2">
      <Input
        label="Filter by a record"
        type="search"
        placeholder="Type a name, place, phone or plate"
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      {debounced.length >= 2 && query.isError && (
        <p role="alert" className="text-xs text-bad">
          {errorMessage(query.error, 'Could not search the records.')}
        </p>
      )}
      {debounced.length >= 2 && query.data && query.data.items.length === 0 && (
        <p role="status" className="text-xs text-fg-muted">
          No record matches.
        </p>
      )}
      {query.data && query.data.items.length > 0 && (
        <ul className="max-h-48 space-y-1 overflow-y-auto rounded-lg border border-line bg-ink-900 p-1">
          {query.data.items.map((entity) => (
            <li key={entity.id}>
              <button
                type="button"
                onClick={() => {
                  onPick(entity.id)
                  setText('')
                }}
                className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm hover:bg-ink-700"
              >
                <span
                  aria-hidden="true"
                  className="inline-block h-3 w-3 shrink-0 rounded-full"
                  style={{ backgroundColor: NODE_COLORS[entity.entity_type] }}
                />
                <span className="min-w-0 flex-1 break-words">{entity.canonical_value}</span>
                <span className="text-xs text-fg-muted">{ENTITY_TYPE_LABELS[entity.entity_type]}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}