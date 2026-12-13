import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import type { CleaningHistory } from '../api/types'
import { StatCard } from '../components/StatCard'
import { useLiveTables } from '../hooks/useLiveTables'
import { timeAgo } from '../lib/status'

const WINDOWS = [7, 14, 30]

export function formatDuration(seconds: number | null): string {
  if (seconds === null) return '—'
  const total = Math.round(seconds)
  if (total < 60) return `${total}s`
  const minutes = Math.floor(total / 60)
  if (minutes < 60) return `${minutes}m ${total % 60}s`
  return `${Math.floor(minutes / 60)}h ${minutes % 60}m`
}

export function HistoryPage() {
  const { taskEventCount } = useLiveTables()
  const [days, setDays] = useState(7)
  const [history, setHistory] = useState<CleaningHistory | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      setHistory(await api.history(days))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load cleaning history')
    } finally {
      setLoading(false)
    }
  }, [days])

  useEffect(() => {
    void load()
  }, [load, taskEventCount])

  const topStaff = history?.staff.reduce((max, row) => Math.max(max, row.completed), 0) ?? 0

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-slate-100">Cleaning history</h1>
          <p className="mt-1 text-sm text-slate-400">
            Completed and cancelled tasks per staff member. Closes the loop on the floor view.
          </p>
        </div>
        <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900/60 p-1">
          {WINDOWS.map((window) => (
            <button
              key={window}
              type="button"
              onClick={() => setDays(window)}
              className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
                days === window ? 'bg-slate-800 text-slate-100' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {window}d
            </button>
          ))}
        </div>
      </div>

      {error && (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-300">
          {error}
        </p>
      )}

      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard
          label="Tables cleaned"
          value={history?.completed ?? '—'}
          accent="text-emerald-300"
          hint={`last ${days} days`}
        />
        <StatCard
          label="Avg. clean time"
          value={formatDuration(history?.avg_duration_seconds ?? null)}
          hint="pick-up to completion"
        />
        <StatCard
          label="Cancelled"
          value={history?.cancelled ?? '—'}
          accent="text-rose-300"
          hint="tasks closed without cleaning"
        />
      </div>

      <section className="rounded-xl border border-slate-800 bg-slate-900/40">
        <div className="border-b border-slate-800 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-200">Per staff member</h2>
        </div>
        {!history || history.staff.length === 0 ? (
          <p className="px-4 py-8 text-center text-sm text-slate-500">
            {loading ? 'Loading…' : 'No finished tasks in this window yet.'}
          </p>
        ) : (
          <ul className="divide-y divide-slate-800">
            {history.staff.map((row) => (
              <li key={row.user_id ?? 'unassigned'} className="px-4 py-3">
                <div className="flex flex-wrap items-center gap-3">
                  <div className="min-w-40 flex-1">
                    <p className="text-sm font-medium text-slate-200">{row.full_name}</p>
                    <p className="text-xs text-slate-500">
                      {row.cancelled > 0 ? `${row.cancelled} cancelled` : 'no cancellations'}
                    </p>
                  </div>
                  <p className="text-xs text-slate-400">
                    avg {formatDuration(row.avg_duration_seconds)}
                  </p>
                  <p className="w-16 text-right text-sm font-semibold tabular-nums text-slate-200">
                    {row.completed}
                  </p>
                </div>
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="h-full rounded-full bg-emerald-500/70"
                    style={{ width: `${topStaff ? (row.completed / topStaff) * 100 : 0}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="rounded-xl border border-slate-800 bg-slate-900/40">
        <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-200">Recent activity</h2>
          <span className="text-xs text-slate-500">{history?.tasks.length ?? 0} shown</span>
        </div>
        {!history || history.tasks.length === 0 ? (
          <p className="px-4 py-8 text-center text-sm text-slate-500">
            {loading ? 'Loading…' : 'Nothing here yet.'}
          </p>
        ) : (
          <ul className="divide-y divide-slate-800">
            {history.tasks.map((task) => (
              <li key={task.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <p className="min-w-20 text-sm font-semibold text-slate-200">
                  {task.table_number ?? `#${task.id}`}
                </p>
                <p className="flex-1 text-xs text-slate-400">
                  {task.assigned_to_name ?? 'Unassigned'} · {task.notes ?? 'Cleaning requested'}
                </p>
                <span
                  className={`rounded-full border px-2 py-0.5 text-[11px] uppercase tracking-wide ${
                    task.status === 'completed'
                      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                      : 'border-slate-700 text-slate-400'
                  }`}
                >
                  {task.status}
                </span>
                <span className="w-24 text-right text-xs text-slate-500">
                  {formatDuration(task.duration_seconds)}
                </span>
                <span className="w-16 text-right text-xs text-slate-500">
                  {timeAgo(task.completed_at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
