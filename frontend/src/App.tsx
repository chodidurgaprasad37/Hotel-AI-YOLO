import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './auth/AuthContext'
import { Layout } from './components/Layout'
import { AdminOnly, ProtectedRoute } from './components/ProtectedRoute'
import { AdminDashboard } from './pages/AdminDashboard'
import { CamerasPage } from './pages/CamerasPage'
import { HistoryPage } from './pages/HistoryPage'
import { LivePage } from './pages/LivePage'
import { LoginPage } from './pages/LoginPage'
import { StaffDashboard } from './pages/StaffDashboard'

function RoleHome() {
  const { user } = useAuth()
  return user?.role === 'admin' ? <AdminDashboard /> : <StaffDashboard />
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<ProtectedRoute />}>
            <Route element={<Layout />}>
              <Route index element={<RoleHome />} />
              <Route path="live" element={<LivePage />} />
              <Route element={<AdminOnly />}>
                <Route path="cameras" element={<CamerasPage />} />
                <Route path="history" element={<HistoryPage />} />
              </Route>
            </Route>
          </Route>
          <Route path="*" element={<LoginPage />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
