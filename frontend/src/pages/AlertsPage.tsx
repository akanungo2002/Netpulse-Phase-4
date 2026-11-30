import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { listAlerts } from '../api/alerts'
import type { Alert } from '../api/alerts'

export function AlertsPage() {
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function refresh() {
    setLoading(true)
    setError('')
    try {
      setAlerts(await listAlerts())
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Something went wrong.')
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => {
    let active = true
    listAlerts()
      .then((items) => {
        if (active) setAlerts(items)
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : 'Something went wrong.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">
            MONITORING <span>/</span> ALERTS
          </div>
          <h1>Alerts</h1>
          <p>Events that need your attention.</p>
        </div>
        <button className="button secondary" onClick={() => void refresh()} disabled={loading}>
          <RefreshCw size={16} /> Refresh
        </button>
      </div>
      <section className="inventory" aria-labelledby="alerts-title">
        <div className="section-heading">
          <div>
            <div className="eyebrow">EVENT LOG</div>
            <h2 id="alerts-title">
              Recent alerts <span className="count">{alerts.length}</span>
            </h2>
          </div>
        </div>
        {error && (
          <div className="notice error" role="alert">
            {error} <button onClick={() => void refresh()}>Retry</button>
          </div>
        )}
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>EVENT</th>
                <th>DEVICE ID</th>
                <th>TIME</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={3} className="empty">
                    Loading alerts...
                  </td>
                </tr>
              ) : alerts.length === 0 ? (
                <tr>
                  <td colSpan={3} className="empty">
                    No alerts recorded.
                  </td>
                </tr>
              ) : (
                [...alerts].reverse().map((alert, index) => (
                  <tr key={`${alert.device_id}-${alert.timestamp}-${index}`}>
                    <td>
                      <span className="alert-mark" />
                      {alert.message}
                    </td>
                    <td className="mono">{alert.device_id}</td>
                    <td>{new Date(alert.timestamp).toLocaleString()}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <div className="table-footer">{alerts.length} TOTAL ALERTS</div>
      </section>
    </>
  )
}
