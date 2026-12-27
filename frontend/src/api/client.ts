import type {
  Camera,
  CleaningHistory,
  CleaningTask,
  DashboardSummary,
  LoginResponse,
  RestaurantTable,
  TaskStatus,
  User,
} from './types'

const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')
const TOKEN_KEY = 'hotel.token'

export const WS_URL = API_URL.replace(/^http/, 'ws')

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body) headers.set('Content-Type', 'application/json')
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const response = await fetch(`${API_URL}/api/v1${path}`, { ...init, headers })

  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const body = await response.json()
      if (typeof body?.detail === 'string') message = body.detail
      else if (Array.isArray(body?.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join(', ')
    } catch {
      // keep the generic message
    }
    throw new ApiError(response.status, message)
  }

  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export const api = {
  login: async (email: string, password: string): Promise<LoginResponse> => {
    const body = new URLSearchParams({ username: email, password })
    const response = await fetch(`${API_URL}/api/v1/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body,
    })
    if (!response.ok) {
      const detail = await response.json().catch(() => null)
      throw new ApiError(
        response.status,
        typeof detail?.detail === 'string' ? detail.detail : 'Login failed',
      )
    }
    return response.json() as Promise<LoginResponse>
  },

  me: () => request<User>('/auth/me'),

  tables: () => request<RestaurantTable[]>('/tables'),

  cleanTable: (id: number) => request<RestaurantTable>(`/tables/${id}/clean`, { method: 'POST' }),

  requestCleaning: (id: number) =>
    request<CleaningTask>(`/tables/${id}/request-cleaning`, { method: 'POST' }),

  tasks: (onlyOpen = true) => request<CleaningTask[]>(`/tasks?only_open=${onlyOpen}`),

  history: (days = 7) => request<CleaningHistory>(`/tasks/history?days=${days}`),

  updateTask: (id: number, status: TaskStatus) =>
    request<CleaningTask>(`/tasks/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),

  cameras: () => request<Camera[]>('/cameras'),

  createCamera: (payload: Pick<Camera, 'name' | 'source'> & { location?: string }) =>
    request<Camera>('/cameras', { method: 'POST', body: JSON.stringify(payload) }),

  deleteCamera: (id: number) => request<void>(`/cameras/${id}`, { method: 'DELETE' }),

  summary: () => request<DashboardSummary>('/dashboard/summary'),
}

/** Fetch the newest annotated camera frame; the endpoint needs the bearer token. */
export async function fetchCameraFrame(cameraId: number, signal?: AbortSignal): Promise<Blob> {
  const headers = new Headers()
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const response = await fetch(`${API_URL}/api/v1/cameras/${cameraId}/frame`, {
    headers,
    signal,
    cache: 'no-store',
  })

  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const body = await response.json()
      if (typeof body?.detail === 'string') message = body.detail
    } catch {
      // keep the generic message
    }
    throw new ApiError(response.status, message)
  }

  return response.blob()
}
