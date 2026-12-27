import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'

const baseLink = 'rounded-lg px-3 py-1.5 text-sm font-medium transition'
const activeLink = 'bg-slate-800 text-slate-100'
const idleLink = 'text-slate-400 hover:text-slate-200'

function navClass({ isActive }: { isActive: boolean }): string {
  return `${baseLink} ${isActive ? activeLink : idleLink}`
}

export function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  function handleLogout() {
    logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-10 border-b border-slate-800 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-3">
          <div className="mr-2 flex items-center gap-2">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-emerald-500/15 text-sm font-bold text-emerald-300">
              SH
            </span>
            <div className="leading-tight">
              <p className="text-sm font-semibold text-slate-100">Smart Hotel</p>
              <p className="text-[11px] text-slate-500">Table intelligence</p>
            </div>
          </div>

          <nav className="flex items-center gap-1">
            <NavLink to="/" end className={navClass}>
              Floor
            </NavLink>
            <NavLink to="/live" className={navClass}>
              Live
            </NavLink>
            {user?.role === 'admin' && (
              <>
                <NavLink to="/history" className={navClass}>
                  History
                </NavLink>
                <NavLink to="/cameras" className={navClass}>
                  Cameras
                </NavLink>
              </>
            )}
          </nav>

          <div className="ml-auto flex items-center gap-3">
            <div className="text-right leading-tight">
              <p className="text-sm text-slate-200">{user?.full_name}</p>
              <p className="text-[11px] uppercase tracking-wide text-slate-500">{user?.role}</p>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-300 transition hover:border-slate-500 hover:text-slate-100"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  )
}
