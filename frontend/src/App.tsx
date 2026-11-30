import { useEffect, useState } from 'react'
import { Activity, Bell, Boxes, Radio } from 'lucide-react'
import { BrowserRouter, NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { getHealth } from './api/health'
import { AlertsPage } from './pages/AlertsPage'
import { DevicesPage } from './pages/DevicesPage'
import './dashboard.css'

function App() {
  const [health, setHealth] = useState<'checking' | 'online' | 'offline'>('checking')

  useEffect(() => {
    let active = true
    async function checkHealth() {
      try {
        await getHealth()
        if (active) setHealth('online')
      } catch {
        if (active) setHealth('offline')
      }
    }
    void checkHealth()
    const timer = window.setInterval(checkHealth, 30000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [])

  return (
    <BrowserRouter>
      <div className="app-shell">
        <aside className="sidebar">
          <div className="brand">
            <span className="brand-icon">
              <Activity size={21} />
            </span>
            <span>
              netpulse<span className="brand-period">.</span>
            </span>
          </div>
          <div className="workspace-label">
            WORKSPACE <span>01</span>
          </div>
          <nav aria-label="Main navigation" className="navigation">
            <NavLink to="/devices">
              <Boxes size={18} /> Devices
            </NavLink>
            <NavLink to="/alerts">
              <Bell size={18} /> Alerts
            </NavLink>
          </nav>
          <div className="sidebar-bottom">
            <Radio size={16} />
            <span>Network operations</span>
          </div>
        </aside>
        <div className="main-area">
          <header className="topbar">
            <div className="topbar-title">
              NETWORK <span>/</span> <strong>OVERVIEW</strong>
            </div>
            <div className={`health health-${health}`} role="status" aria-live="polite">
              <span className="health-dot" />
              {health === 'checking'
                ? 'Checking API'
                : health === 'online'
                  ? 'API connected'
                  : 'API unavailable'}
            </div>
          </header>
          <main className="content">
            <Routes>
              <Route path="/" element={<Navigate to="/devices" replace />} />
              <Route path="/devices" element={<DevicesPage />} />
              <Route path="/alerts" element={<AlertsPage />} />
              <Route path="*" element={<Navigate to="/devices" replace />} />
            </Routes>
          </main>
          <footer className="footer">
            <span>NETPULSE / NETWORK OPERATIONS</span>
            <span>DEVICE MONITORING</span>
          </footer>
        </div>
      </div>
    </BrowserRouter>
  )
}

export default App
