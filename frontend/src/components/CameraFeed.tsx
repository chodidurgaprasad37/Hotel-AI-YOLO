import { useEffect, useState } from 'react'
import { fetchCameraFrame } from '../api/client'
import type { Camera } from '../api/types'

export function CameraFeed({ camera }: { camera: Camera }) {
  const [frameUrl, setFrameUrl] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [lastUpdated, setLastUpdated] = useState<number | null>(null)
  const [live, setLive] = useState(false)

  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    let controller: AbortController | null = null
    let currentUrl: string | null = null
    let failed = false

    const poll = async () => {
      controller = new AbortController()
      try {
        const blob = await fetchCameraFrame(camera.id, controller.signal)
        if (stopped) return
        const url = URL.createObjectURL(blob)
        if (currentUrl) URL.revokeObjectURL(currentUrl)
        currentUrl = url
        setFrameUrl(url)
        setError(null)
        setLive(true)
        setLastUpdated(Date.now())
        failed = false
      } catch (err) {
        if (stopped || (err instanceof DOMException && err.name === 'AbortError')) return
        setError(err instanceof Error ? err.message : 'Camera feed unavailable')
        setLive(false)
        failed = true
      } finally {
        if (!stopped) timer = window.setTimeout(poll, failed ? 2000 : 1000)
      }
    }

    void poll()

    return () => {
      stopped = true
      if (timer) window.clearTimeout(timer)
      controller?.abort()
      if (currentUrl) URL.revokeObjectURL(currentUrl)
    }
  }, [camera.id])

  return (
    <section className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/40">
      <header className="flex items-center justify-between gap-3 border-b border-slate-800 px-4 py-3">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold text-slate-200">{camera.name}</h2>
          <p className="truncate text-xs text-slate-500">
            {camera.location ?? 'No location'} · {camera.source}
          </p>
        </div>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
            live
              ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
              : 'border-rose-500/30 bg-rose-500/10 text-rose-300'
          }`}
        >
          <span className={`h-1.5 w-1.5 rounded-full ${live ? 'bg-emerald-400' : 'bg-rose-400'}`} />
          {live ? 'Live' : 'Offline'}
        </span>
      </header>

      <div className="relative aspect-video bg-slate-950">
        {frameUrl ? (
          <img
            src={frameUrl}
            alt={`Live feed from ${camera.name}`}
            className="h-full w-full object-contain"
          />
        ) : (
          <div className="grid h-full place-items-center p-6 text-center text-sm text-slate-500">
            {error ?? 'Waiting for the first frame…'}
          </div>
        )}
        {error && frameUrl && (
          <p className="absolute inset-x-0 bottom-0 bg-rose-950/85 px-3 py-2 text-xs text-rose-200">
            {error}
          </p>
        )}
      </div>

      <p className="border-t border-slate-800 px-4 py-2 text-[11px] text-slate-500">
        {lastUpdated
          ? `Last frame at ${new Date(lastUpdated).toLocaleTimeString()}`
          : 'No frame received yet'}{' '}
        · detection boxes and table labels are drawn by the detector
      </p>
    </section>
  )
}
