import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import Dialog from '../../components/ui/Dialog'
import { Skeleton } from '../../components/ui/Feedback'
import Input from '../../components/ui/Input'
import { errorMessage } from '../../lib/api'
import { fetchRecord, fetchRecords } from '../../lib/datasets'
import type { DatasetRecord } from '../../lib/datasets'
import { useDebouncedValue } from '../../lib/useDebouncedValue'

const PAGE_SIZE = 15
const FIELD_CLASS =
  'w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent'

const FIELD_LABELS: Record<string, string> = {
  given_name: 'Given name',
  surname: 'Surname',
  street_number: 'Street number',
  address_1: 'Address line 1',
  address_2: 'Address line 2',
  suburb: 'Suburb',
  postcode: 'Postcode',
  state: 'State',
  date_of_birth: 'Date of birth',
  date_of_birth_raw: 'Date of birth (as in the file)',
  dob_status: 'Date of birth check',
  postcode_status: 'Postcode check',
}

function Fields({ title, fields }: { title: string; fields: Record<string, string | null> }) {
  return (
    <section>
      <h3 className="text-sm font-semibold">{title}</h3>
      <dl className="mt-2 space-y-1 text-sm">
        {Object.entries(fields).map(([key, value]) => (
          <div key={key} className="grid grid-cols-[9rem_1fr] gap-2">
            <dt className="text-fg-muted">{FIELD_LABELS[key] ?? key}</dt>
            <dd className="break-words">{value ?? <span className="italic text-fg-muted">not recorded</span>}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

function fullName(record: DatasetRecord): string {
  return [record.payload.given_name, record.payload.surname].filter(Boolean).join(' ')
}

interface RecordsSectionProps {
  datasetId: string
  files: string[]
}

export default function RecordsSection({ datasetId, files }: RecordsSectionProps) {
  const [search, setSearch] = useState('')
  const [split, setSplit] = useState<'' | 'development' | 'test'>('')
  const [file, setFile] = useState('')
  const [offset, setOffset] = useState(0)
  const [selectedKey, setSelectedKey] = useState<string | null>(null)

  const debounced = useDebouncedValue(search.trim(), 300)

  const listQuery = useQuery({
    queryKey: ['dataset-records', datasetId, { q: debounced, split, file, offset }],
    queryFn: () =>
      fetchRecords(datasetId, {
        q: debounced,
        split: split || undefined,
        source_file: file || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    placeholderData: keepPreviousData,
  })

  const detailQuery = useQuery({
    queryKey: ['dataset-record', datasetId, selectedKey],
    queryFn: () => fetchRecord(datasetId, selectedKey as string),
    enabled: selectedKey !== null,
  })

  const columns: Column<DatasetRecord>[] = [
    {
      header: 'Record',
      render: (record) => (
        <button
          type="button"
          onClick={() => setSelectedKey(record.record_key)}
          className="font-mono text-cyan-accent hover:underline"
        >
          {record.record_key}
        </button>
      ),
    },
    {
      header: 'Name',
      render: (record) => (fullName(record) ? <span className="capitalize">{fullName(record)}</span> : '—'),
    },
    {
      header: 'Date of birth',
      render: (record) => record.payload.date_of_birth ?? <span className="text-fg-muted">—</span>,
    },
    {
      header: 'Suburb, postcode',
      render: (record) => (
        <span className="capitalize">
          {[record.payload.suburb, record.payload.postcode].filter(Boolean).join(', ') || '—'}
        </span>
      ),
    },
    { header: 'File', render: (record) => record.source_file },
    { header: 'Split', render: (record) => <span className="capitalize">{record.split ?? '—'}</span> },
  ]

  const total = listQuery.data?.total ?? 0
  const from = total === 0 ? 0 : offset + 1
  const to = Math.min(offset + PAGE_SIZE, total)
  const filtering = debounced !== '' || split !== '' || file !== ''
  const detail = detailQuery.data

  return (
    <div className="space-y-4">
      <p role="note" className="rounded-lg bg-ink-900 p-3 text-sm text-fg-muted">
        These are synthetic records. The ground-truth answers used for evaluation are not shown here,
        and the national-id column of the original file is not sent to the browser.
      </p>

      <div className="grid gap-4 sm:grid-cols-[1fr_12rem_14rem]">
        <Input
          label="Search records"
          type="search"
          placeholder="Name, suburb, postcode or record id"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value)
            setOffset(0)
          }}
        />
        <div className="space-y-1.5">
          <label htmlFor="record-split" className="block text-sm font-medium">
            Split
          </label>
          <select
            id="record-split"
            value={split}
            onChange={(event) => {
              setSplit(event.target.value as '' | 'development' | 'test')
              setOffset(0)
            }}
            className={FIELD_CLASS}
          >
            <option value="">All</option>
            <option value="development">Development</option>
            <option value="test">Test</option>
          </select>
        </div>
        <div className="space-y-1.5">
          <label htmlFor="record-file" className="block text-sm font-medium">
            File
          </label>
          <select
            id="record-file"
            value={file}
            onChange={(event) => {
              setFile(event.target.value)
              setOffset(0)
            }}
            className={FIELD_CLASS}
          >
            <option value="">All</option>
            {files.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {listQuery.isError && !listQuery.data ? (
        <Card role="alert" className="flex items-center justify-between gap-4">
          <p className="text-sm text-bad">{errorMessage(listQuery.error, 'Could not load the records.')}</p>
          <Button variant="secondary" onClick={() => void listQuery.refetch()}>
            Try again
          </Button>
        </Card>
      ) : (
        <>
          <DataTable
            caption="Dataset records"
            columns={columns}
            rows={listQuery.data?.items ?? []}
            rowKey={(record) => record.id}
            loading={listQuery.isPending}
            emptyTitle={filtering ? 'No matching records' : 'No records'}
            emptyDescription={filtering ? 'Try a different search or filter.' : 'Import the dataset first.'}
          />
          {total > 0 && (
            <div className="flex items-center justify-between text-sm text-fg-muted">
              <p>
                Showing {from}–{to} of {total.toLocaleString()}
              </p>
              <div className="flex gap-2">
                <Button
                  variant="secondary"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                  aria-label="Previous page"
                >
                  <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                </Button>
                <Button
                  variant="secondary"
                  disabled={offset + PAGE_SIZE >= total}
                  onClick={() => setOffset(offset + PAGE_SIZE)}
                  aria-label="Next page"
                >
                  <ChevronRight className="h-4 w-4" aria-hidden="true" />
                </Button>
              </div>
            </div>
          )}
        </>
      )}

      <Dialog
        open={selectedKey !== null}
        onClose={() => setSelectedKey(null)}
        title={`Record ${selectedKey ?? ''}`}
        description="Cleaned fields, the original row, and where the record is used."
        footer={<Button variant="secondary" onClick={() => setSelectedKey(null)}>Close</Button>}
      >
        <div className="max-h-[55vh] space-y-5 overflow-y-auto pr-1">
          {detailQuery.isPending && selectedKey !== null && <Skeleton className="h-40 w-full" />}
          {detailQuery.isError && (
            <p role="alert" className="text-sm text-bad">
              {errorMessage(detailQuery.error, 'Could not load this record.')}
            </p>
          )}
          {detail && (
            <>
              <p className="text-xs text-fg-muted">
                From {detail.source_file}, original id <span className="font-mono">{detail.source_record_id}</span>
                {detail.split && <>, {detail.split} split</>}.
              </p>
              <Fields title="Cleaned fields" fields={detail.payload} />
              <Fields title="Original row" fields={detail.raw_payload} />
              <section>
                <h3 className="text-sm font-semibold">Used in your cases</h3>
                {detail.used_in.length === 0 ? (
                  <p className="mt-2 text-xs text-fg-muted">Not used in any case you belong to.</p>
                ) : (
                  <ul className="mt-2 space-y-1 text-sm">
                    {detail.used_in.map((use) => (
                      <li key={use.evidence_id}>
                        <Link
                          to={`/cases/${use.case_id}/evidence/${use.evidence_id}`}
                          className="text-cyan-accent hover:underline"
                        >
                          {use.evidence_title}
                        </Link>
                        <span className="text-fg-muted"> in {use.case_title}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </>
          )}
        </div>
      </Dialog>
    </div>
  )
}