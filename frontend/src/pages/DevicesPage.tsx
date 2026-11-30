import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowDownUp, Plus, RefreshCw, Search, X } from 'lucide-react'
import { createDevice, listDevices, updateDeviceStatus } from '../api/devices'
import type { Device, DeviceCreate, DeviceStatus, DeviceType } from '../api/devices'

const initialForm = {
  name: '',
  device_id: '',
  device_type: 'router' as DeviceType,
  ip_address: '',
  location: '',
}
const errorMessage = (error: unknown) =>
  error instanceof Error ? error.message : 'Something went wrong.'

function validIpv4(value: string) {
  const parts = value.split('.')
  return (
    parts.length === 4 &&
    parts.every((part) => /^(0|[1-9]\d{0,2})$/.test(part) && Number(part) <= 255)
  )
}

export function DevicesPage() {
  const [devices, setDevices] = useState<Device[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState(initialForm)
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)
  const [updating, setUpdating] = useState<string | null>(null)

  async function refresh() {
    setLoading(true)
    setError('')
    try {
      setDevices(await listDevices())
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    listDevices()
      .then((items) => {
        if (active) setDevices(items)
      })
      .catch((reason: unknown) => {
        if (active) setError(errorMessage(reason))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    function dismiss(event: KeyboardEvent) {
      if (event.key === 'Escape' && showForm && !saving) setShowForm(false)
    }
    window.addEventListener('keydown', dismiss)
    return () => window.removeEventListener('keydown', dismiss)
  }, [showForm, saving])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (
      !form.name.trim() ||
      !validIpv4(form.ip_address.trim()) ||
      (form.device_id && !form.device_id.trim())
    ) {
      setFormError(
        'Enter a device name and a valid IPv4 address. Device IDs cannot be blank spaces.',
      )
      return
    }
    setSaving(true)
    setFormError('')
    const payload: DeviceCreate = {
      name: form.name.trim(),
      device_type: form.device_type,
      ip_address: form.ip_address.trim(),
      ...(form.device_id.trim() ? { device_id: form.device_id.trim() } : {}),
      location: form.location.trim() || null,
    }
    try {
      const created = await createDevice(payload)
      setDevices((current) => [...current, created])
      setForm(initialForm)
      setShowForm(false)
    } catch (reason) {
      setFormError(errorMessage(reason))
    } finally {
      setSaving(false)
    }
  }

  async function changeStatus(device: Device, status: DeviceStatus) {
    setUpdating(device.device_id)
    setError('')
    try {
      const updated = await updateDeviceStatus(device.device_id, status)
      setDevices((current) =>
        current.map((item) => (item.device_id === updated.device_id ? updated : item)),
      )
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setUpdating(null)
    }
  }

  const filtered = devices.filter((device) =>
    [device.name, device.device_id, device.ip_address, device.location ?? ''].some((value) =>
      value.toLowerCase().includes(query.toLowerCase()),
    ),
  )
  const online = devices.filter((device) => device.status === 'online').length

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">
            INVENTORY <span>/</span> DEVICES
          </div>
          <h1>Devices</h1>
          <p>Your network, all in one place.</p>
        </div>
        <button
          className="button primary"
          onClick={() => {
            setShowForm(true)
            setFormError('')
          }}
        >
          <Plus size={17} /> Add device
        </button>
      </div>
      <div className="metrics" aria-label="Device summary">
        <div className="metric">
          <span>TOTAL DEVICES</span>
          <strong>{loading ? '--' : devices.length.toString().padStart(2, '0')}</strong>
          <small>Registered devices</small>
        </div>
        <div className="metric">
          <span>ONLINE</span>
          <strong>{loading ? '--' : online.toString().padStart(2, '0')}</strong>
          <small>
            <i className="dot online" /> Connected
          </small>
        </div>
        <div className="metric">
          <span>OFFLINE</span>
          <strong>{loading ? '--' : (devices.length - online).toString().padStart(2, '0')}</strong>
          <small>
            <i className="dot offline" /> Needs attention
          </small>
        </div>
      </div>
      <section className="inventory" aria-labelledby="inventory-title">
        <div className="section-heading">
          <div>
            <div className="eyebrow">YOUR NETWORK</div>
            <h2 id="inventory-title">
              Device inventory <span className="count">{devices.length}</span>
            </h2>
          </div>
          <div className="table-actions">
            <label className="search">
              <Search size={16} />
              <span className="sr-only">Search devices</span>
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search devices"
              />
            </label>
            <button
              className="icon-button"
              onClick={() => void refresh()}
              disabled={loading}
              title="Refresh devices"
              aria-label="Refresh devices"
            >
              <RefreshCw size={17} />
            </button>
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
                <th>DEVICE</th>
                <th>TYPE</th>
                <th>IP ADDRESS</th>
                <th>LOCATION</th>
                <th>STATUS</th>
                <th>
                  <span className="sr-only">Change status</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6} className="empty">
                    Loading devices...
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={6} className="empty">
                    {query
                      ? 'No devices match your search.'
                      : 'No devices registered yet. Add your first device to get started.'}
                  </td>
                </tr>
              ) : (
                filtered.map((device) => (
                  <tr key={device.device_id}>
                    <td>
                      <div className="device-name">{device.name}</div>
                      <div className="device-id">{device.device_id}</div>
                    </td>
                    <td className="capitalize">{device.device_type}</td>
                    <td className="mono">{device.ip_address}</td>
                    <td>{device.location || <span className="muted">Not set</span>}</td>
                    <td>
                      <span className={`status status-${device.status}`}>
                        <i className={`dot ${device.status}`} />
                        {device.status}
                      </span>
                    </td>
                    <td className="action-cell">
                      <button
                        className="icon-button"
                        title={`Set ${device.name} ${device.status === 'online' ? 'offline' : 'online'}`}
                        aria-label={`Set ${device.name} ${device.status === 'online' ? 'offline' : 'online'}`}
                        disabled={updating !== null}
                        onClick={() =>
                          void changeStatus(
                            device,
                            device.status === 'online' ? 'offline' : 'online',
                          )
                        }
                      >
                        <ArrowDownUp size={16} />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <div className="table-footer">
          SHOWING {filtered.length} OF {devices.length} DEVICES <span>LIVE INVENTORY</span>
        </div>
      </section>
      {showForm && (
        <div
          className="modal-backdrop"
          onClick={(event) => {
            if (event.target === event.currentTarget && !saving) setShowForm(false)
          }}
        >
          <div className="modal" role="dialog" aria-modal="true" aria-labelledby="form-title">
            <div className="modal-heading">
              <div>
                <div className="eyebrow">DEVICE REGISTRATION</div>
                <h2 id="form-title">Add a device</h2>
              </div>
              <button
                className="icon-button"
                aria-label="Close"
                title="Close"
                disabled={saving}
                onClick={() => setShowForm(false)}
              >
                <X size={19} />
              </button>
            </div>
            <form onSubmit={(event) => void submit(event)}>
              <div className="form-grid">
                <label>
                  Device name <span>*</span>
                  <input
                    required
                    maxLength={100}
                    value={form.name}
                    onChange={(event) => setForm({ ...form, name: event.target.value })}
                    placeholder="e.g. Core router"
                    autoFocus
                  />
                </label>
                <label>
                  Device ID <small>OPTIONAL</small>
                  <input
                    maxLength={100}
                    value={form.device_id}
                    onChange={(event) => setForm({ ...form, device_id: event.target.value })}
                    placeholder="Auto-generated if blank"
                  />
                </label>
                <label>
                  Device type <span>*</span>
                  <select
                    value={form.device_type}
                    onChange={(event) =>
                      setForm({ ...form, device_type: event.target.value as DeviceType })
                    }
                  >
                    <option value="router">Router</option>
                    <option value="switch">Switch</option>
                    <option value="server">Server</option>
                  </select>
                </label>
                <label>
                  IPv4 address <span>*</span>
                  <input
                    required
                    value={form.ip_address}
                    onChange={(event) => setForm({ ...form, ip_address: event.target.value })}
                    placeholder="192.168.1.1"
                  />
                </label>
                <label className="full-width">
                  Location <small>OPTIONAL</small>
                  <input
                    value={form.location}
                    onChange={(event) => setForm({ ...form, location: event.target.value })}
                    placeholder="e.g. Server room"
                  />
                </label>
              </div>
              {formError && (
                <div className="notice error" role="alert">
                  {formError}
                </div>
              )}
              <div className="form-actions">
                <button
                  className="button secondary"
                  type="button"
                  disabled={saving}
                  onClick={() => setShowForm(false)}
                >
                  Cancel
                </button>
                <button className="button primary" type="submit" disabled={saving}>
                  {saving ? 'Adding...' : 'Add device'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  )
}
