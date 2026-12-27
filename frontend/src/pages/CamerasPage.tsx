import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../api/client'
import type { Camera } from '../api/types'

export function CamerasPage() {
  const [cameras, setCameras] = useState<Camera[]>([])
  const [name, setName] = useState('')
  const [location, setLocation] = useState('')
  const [source, setSource] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)

  async function load() {
    try {
      setCameras(await api.cameras())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load cameras')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError(null)
    try {
      await api.createCamera({ name, source, location: location || undefined })
      setName('')
      setLocation('')
      setSource('')
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add camera')
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(camera: Camera) {
    const confirmed = window.confirm(`Delete camera "${camera.name}"? This cannot be undone.`)
    if (!confirmed) return
    setDeletingId(camera.id)
    setError(null)
    try {
      await api.deleteCamera(camera.id)
      setCameras((current) => current.filter((item) => item.id !== camera.id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete camera')
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100">Cameras</h1>
        <p className="mt-1 text-sm text-slate-400">
          Sources the detector reads. Table ROIs live in{' '}
          <code className="rounded bg-slate-800 px-1 py-0.5 text-xs">detector/config/cameras.yaml</code>{' '}
          and are matched by table number.
        </p>
      </div>

      {error && (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-300">
          {error}
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
        <section className="rounded-xl border border-slate-800 bg-slate-900/40">
          <div className="border-b border-slate-800 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-200">Configured cameras</h2>
          </div>
          {cameras.length === 0 ? (
            <p className="px-4 py-8 text-center text-sm text-slate-500">No cameras yet.</p>
          ) : (
            <ul className="divide-y divide-slate-800">
              {cameras.map((camera) => (
                <li key={camera.id} className="flex items-center gap-3 px-4 py-3">
                  <span className="grid h-8 w-8 place-items-center rounded-lg bg-slate-800 text-xs font-semibold text-slate-300">
                    {camera.id}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-slate-200">{camera.name}</p>
                    <p className="truncate text-xs text-slate-500">
                      {camera.location ?? 'No location'} · {camera.source}
                    </p>
                  </div>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[11px] ${
                      camera.is_active
                        ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                        : 'border-slate-700 text-slate-400'
                    }`}
                  >
                    {camera.is_active ? 'Active' : 'Paused'}
                  </span>
                  <button
                    type="button"
                    disabled={deletingId === camera.id}
                    onClick={() => handleDelete(camera)}
                    className="rounded-lg border border-rose-500/40 px-2.5 py-1 text-xs font-medium text-rose-300 transition hover:border-rose-400 hover:bg-rose-500/10 disabled:opacity-40"
                  >
                    {deletingId === camera.id ? 'Deleting…' : 'Delete'}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
          <h2 className="text-sm font-semibold text-slate-200">Add camera</h2>
          <form onSubmit={handleSubmit} className="mt-3 space-y-3">
            <input
              required
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Camera name"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm outline-none focus:border-emerald-500"
            />
            <input
              value={location}
              onChange={(event) => setLocation(event.target.value)}
              placeholder="Location (optional)"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm outline-none focus:border-emerald-500"
            />
            <input
              required
              value={source}
              onChange={(event) => setSource(event.target.value)}
              placeholder="0 or rtsp://user:pass@host/stream"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm outline-none focus:border-emerald-500"
            />
            <button
              type="submit"
              disabled={saving}
              className="w-full rounded-lg bg-emerald-500 px-3 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
            >
              {saving ? 'Adding…' : 'Add camera'}
            </button>
          </form>
          <p className="mt-3 text-xs leading-relaxed text-slate-500">
            Use the same id in <code className="text-slate-400">cameras.yaml</code> so the detector
            posts to the right camera. The seeded camera is id 1.
          </p>
        </section>
      </div>
    </div>
  )
}
