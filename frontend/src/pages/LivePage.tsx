import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Camera } from '../api/types'
import { CameraFeed } from '../components/CameraFeed'

export function LivePage() {
  const [cameras, setCameras] = useState<Camera[]>([])
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .cameras()
      .then((list) => {
        setCameras(list)
        setSelectedId((current) => current ?? list[0]?.id ?? null)
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Could not load cameras'))
      .finally(() => setLoading(false))
  }, [])

  const selected = cameras.find((camera) => camera.id === selectedId) ?? null

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100">Live view</h1>
        <p className="mt-1 text-sm text-slate-400">
          Camera feed with YOLO detection boxes and table labels drawn by the detector.
        </p>
      </div>

      {error && (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-300">
          {error}
        </p>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Loading cameras…</p>
      ) : cameras.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 p-10 text-center text-sm text-slate-500">
          No cameras configured yet. Add one on the Cameras page.
        </div>
      ) : (
        <>
          {cameras.length > 1 && (
            <div className="flex flex-wrap gap-2">
              {cameras.map((camera) => (
                <button
                  key={camera.id}
                  type="button"
                  onClick={() => setSelectedId(camera.id)}
                  className={`rounded-lg border px-3 py-1.5 text-sm transition ${
                    camera.id === selectedId
                      ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                      : 'border-slate-700 text-slate-300 hover:border-slate-500 hover:text-slate-100'
                  }`}
                >
                  {camera.name}
                </button>
              ))}
            </div>
          )}
          {selected && <CameraFeed key={selected.id} camera={selected} />}
        </>
      )}
    </div>
  )
}
