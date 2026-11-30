import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import {
  Navigate,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom'
import { ApiError } from './api/client'
import {
  netpulseApi,
  type Alert,
  type Device,
  type DeviceStatus,
  type DeviceType,
  type NewDevice,
} from './api/netpulse'
import './App.css'

type Section = 'overview' | 'devices' | 'alerts'

const initialForm: NewDevice = {
  device_id: '',
  name: '',
  device_type: 'router',
  ip_address: '',
  status: 'online',
}

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message
  }
  if (error instanceof Error) {
    return error.message
  }
  return 'An unexpected error occurred.'
}

function formatTimestamp(value: string): string {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))
}

function App() {
  const location = useLocation()
  const navigate = useNavigate()
  const section: Section =
    location.pathname === '/devices'
      ? 'devices'
      : location.pathname === '/alerts'
        ? 'alerts'
        : 'overview'
  const [devices, setDevices] = useState<Device[]>([])
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [apiOnline, setApiOnline] = useState(false)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState<NewDevice>(initialForm)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  async function loadData(isRefresh = false) {
    if (isRefresh) {
      setRefreshing(true)
      setError('')
    }

    try {
      const [health, nextDevices, nextAlerts] = await Promise.all([
        netpulseApi.health(),
        netpulseApi.listDevices(),
        netpulseApi.listAlerts(),
      ])
      setApiOnline(health.status === 'ok')
      setDevices(nextDevices)
      setAlerts(nextAlerts)
    } catch (loadError) {
      setApiOnline(false)
      setError(getErrorMessage(loadError))
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }

  useEffect(() => {
    let active = true
    void Promise.all([
      netpulseApi.health(),
      netpulseApi.listDevices(),
      netpulseApi.listAlerts(),
    ])
      .then(([health, nextDevices, nextAlerts]) => {
        if (!active) {
          return
        }
        setApiOnline(health.status === 'ok')
        setDevices(nextDevices)
        setAlerts(nextAlerts)
      })
      .catch((loadError: unknown) => {
        if (active) {
          setApiOnline(false)
          setError(getErrorMessage(loadError))
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false)
        }
      })
    return () => {
      active = false
    }
  }, [])

  const onlineCount = useMemo(
    () => devices.filter((device) => device.status === 'online').length,
    [devices],
  )

  async function registerDevice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const newDevice = {
      ...form,
      device_id: form.device_id.trim(),
      name: form.name.trim(),
      ip_address: form.ip_address.trim(),
    }
    if (!newDevice.device_id || !newDevice.name) {
      setError('Device ID and device name cannot be blank.')
      return
    }

    setSaving(true)
    setError('')
    setNotice('')
    try {
      await netpulseApi.createDevice(newDevice)
      setForm(initialForm)
      setNotice(`${newDevice.name} was added to your inventory.`)
      await loadData(true)
      navigate('/devices')
    } catch (submitError) {
      setError(getErrorMessage(submitError))
    } finally {
      setSaving(false)
    }
  }

  async function changeStatus(device: Device, status: DeviceStatus) {
    setError('')
    setNotice('')
    try {
      await netpulseApi.updateDeviceStatus(device.device_id, status)
      setNotice(`${device.name} marked ${status}.`)
      await loadData(true)
    } catch (statusError) {
      setError(getErrorMessage(statusError))
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <NavLink className="brand" to="/" aria-label="NetPulse home">
          <span className="brand-mark" aria-hidden="true">
            N
          </span>
          <span>netpulse</span>
        </NavLink>
        <div className="workspace-label">WORKSPACE</div>
        <nav className="navigation" aria-label="Main navigation">
          <NavButton to="/" icon="◫">
            Overview
          </NavButton>
          <NavButton to="/devices" icon="⌘" count={devices.length}>
            Devices
          </NavButton>
          <NavButton to="/alerts" icon="◉" count={alerts.length}>
            Alerts
          </NavButton>
        </nav>
        <div className="sidebar-footer">
          <span className={`status-dot ${apiOnline ? 'is-online' : ''}`} />
          <span>{apiOnline ? 'API connected' : 'API disconnected'}</span>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Workspace</span>
            <span className="breadcrumb-divider">/</span>
            <strong>{section[0].toUpperCase() + section.slice(1)}</strong>
          </div>
          <button
            className="button button-secondary refresh-button"
            onClick={() => void loadData(true)}
            disabled={loading || refreshing}
            type="button"
          >
            <span aria-hidden="true">↻</span>
            {refreshing ? 'Refreshing…' : 'Refresh'}
          </button>
        </header>

        <div className="page-content">
          {(error || notice) && (
            <div className={`message ${error ? 'message-error' : 'message-success'}`} role="status">
              <span>{error || notice}</span>
              <button
                type="button"
                aria-label="Dismiss message"
                onClick={() => {
                  setError('')
                  setNotice('')
                }}
              >
                ×
              </button>
            </div>
          )}

          <Routes>
            <Route
              path="/"
              element={
                <Overview
                  devices={devices}
                  alerts={alerts}
                  onlineCount={onlineCount}
                  loading={loading}
                  onChangeStatus={changeStatus}
                  onNavigate={(nextSection) =>
                    navigate(nextSection === 'overview' ? '/' : `/${nextSection}`)
                  }
                />
              }
            />
            <Route
              path="/devices"
              element={
                <DevicesPage
                  devices={devices}
                  loading={loading}
                  form={form}
                  saving={saving}
                  onFormChange={setForm}
                  onSubmit={registerDevice}
                  onChangeStatus={changeStatus}
                />
              }
            />
            <Route
              path="/alerts"
              element={<AlertsPage alerts={alerts} loading={loading} />}
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </div>
      </main>
    </div>
  )
}

function NavButton({
  children,
  count,
  icon,
  to,
}: {
  children: string
  count?: number
  icon: string
  to: string
}) {
  return (
    <NavLink
      className={({ isActive }) =>
        `nav-item ${isActive ? 'nav-item-active' : ''}`
      }
      to={to}
      end={to === '/'}
    >
      <span className="nav-icon" aria-hidden="true">
        {icon}
      </span>
      <span>{children}</span>
      {count !== undefined && <span className="nav-count">{count}</span>}
    </NavLink>
  )
}

function PageHeading({
  eyebrow,
  title,
  subtitle,
}: {
  eyebrow: string
  title: string
  subtitle: string
}) {
  return (
    <div className="page-heading">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
    </div>
  )
}

function Overview({
  devices,
  alerts,
  onlineCount,
  loading,
  onChangeStatus,
  onNavigate,
}: {
  devices: Device[]
  alerts: Alert[]
  onlineCount: number
  loading: boolean
  onChangeStatus: (device: Device, status: DeviceStatus) => Promise<void>
  onNavigate: (section: Section) => void
}) {
  return (
    <>
      <PageHeading
        eyebrow="NETWORK OPERATIONS"
        title="Overview"
        subtitle="Monitor your network health and manage connected devices."
      />
      <section className="stats-grid" aria-label="Network summary">
        <StatCard label="Total devices" value={loading ? '—' : devices.length} icon="⌘" />
        <StatCard
          label="Online devices"
          value={loading ? '—' : onlineCount}
          icon="↗"
          accent="green"
        />
        <StatCard
          label="Offline devices"
          value={loading ? '—' : devices.length - onlineCount}
          icon="↘"
          accent="red"
        />
        <StatCard
          label="Recorded alerts"
          value={loading ? '—' : alerts.length}
          icon="◉"
          accent="amber"
        />
      </section>
      <section className="panel device-panel">
        <div className="panel-header">
          <div>
            <h2>Device inventory</h2>
            <p>Your registered network devices</p>
          </div>
          <button className="text-button" onClick={() => onNavigate('devices')} type="button">
            View all <span aria-hidden="true">→</span>
          </button>
        </div>
        <DeviceTable
          devices={devices.slice(0, 5)}
          loading={loading}
          onChangeStatus={onChangeStatus}
        />
      </section>
      <section className="panel alerts-panel">
        <div className="panel-header">
          <div>
            <h2>Recent alerts</h2>
            <p>Latest network events</p>
          </div>
          <button className="text-button" onClick={() => onNavigate('alerts')} type="button">
            View all <span aria-hidden="true">→</span>
          </button>
        </div>
        <AlertList alerts={alerts.slice(0, 4)} loading={loading} />
      </section>
    </>
  )
}

function StatCard({
  label,
  value,
  icon,
  accent = 'blue',
}: {
  label: string
  value: number | string
  icon: string
  accent?: string
}) {
  return (
    <article className="stat-card">
      <div className="stat-topline">
        <span>{label}</span>
        <span className={`stat-icon stat-icon-${accent}`} aria-hidden="true">
          {icon}
        </span>
      </div>
      <div className="stat-value">{value}</div>
      <div className="stat-caption">Current network status</div>
    </article>
  )
}

function DevicesPage({
  devices,
  loading,
  form,
  saving,
  onFormChange,
  onSubmit,
  onChangeStatus,
}: {
  devices: Device[]
  loading: boolean
  form: NewDevice
  saving: boolean
  onFormChange: (form: NewDevice) => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  onChangeStatus: (device: Device, status: DeviceStatus) => Promise<void>
}) {
  function update<K extends keyof NewDevice>(field: K, value: NewDevice[K]) {
    onFormChange({ ...form, [field]: value })
  }

  return (
    <>
      <PageHeading
        eyebrow="INVENTORY"
        title="Devices"
        subtitle="Register, review, and update your network equipment."
      />
      <section className="panel form-panel">
        <div className="panel-header">
          <div>
            <h2>Register a device</h2>
            <p>Add a device to your network inventory.</p>
          </div>
        </div>
        <form className="device-form" onSubmit={onSubmit}>
          <label>
            Device ID
            <input
              required
              value={form.device_id}
              onChange={(event) => update('device_id', event.target.value)}
              placeholder="RTR-101"
            />
          </label>
          <label>
            Device name
            <input
              required
              value={form.name}
              onChange={(event) => update('name', event.target.value)}
              placeholder="Branch Router"
            />
          </label>
          <label>
            Type
            <select
              value={form.device_type}
              onChange={(event) => update('device_type', event.target.value as DeviceType)}
            >
              <option value="router">Router</option>
              <option value="switch">Switch</option>
              <option value="server">Server</option>
            </select>
          </label>
          <label>
            IPv4 address
            <input
              required
              inputMode="decimal"
              pattern="^(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$"
              title="Enter a valid IPv4 address, such as 192.168.10.1."
              value={form.ip_address}
              onChange={(event) => update('ip_address', event.target.value)}
              placeholder="192.168.10.1"
            />
          </label>
          <label>
            Initial status
            <select
              value={form.status}
              onChange={(event) => update('status', event.target.value as DeviceStatus)}
            >
              <option value="online">Online</option>
              <option value="offline">Offline</option>
            </select>
          </label>
          <button className="button button-primary form-submit" type="submit" disabled={saving}>
            {saving ? 'Adding device…' : '+ Add device'}
          </button>
        </form>
      </section>
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>All devices</h2>
            <p>{devices.length} devices registered</p>
          </div>
        </div>
        <DeviceTable devices={devices} loading={loading} onChangeStatus={onChangeStatus} />
      </section>
    </>
  )
}

function DeviceTable({
  devices,
  loading,
  onChangeStatus,
}: {
  devices: Device[]
  loading: boolean
  onChangeStatus: (device: Device, status: DeviceStatus) => Promise<void>
}) {
  if (loading) {
    return <div className="empty-state">Loading devices…</div>
  }
  if (!devices.length) {
    return (
      <div className="empty-state">
        <span className="empty-icon" aria-hidden="true">
          ⌘
        </span>
        <strong>No devices yet</strong>
        <span>Register your first device to start monitoring your network.</span>
      </div>
    )
  }

  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>DEVICE</th>
            <th>TYPE</th>
            <th>IP ADDRESS</th>
            <th>STATUS</th>
            <th className="actions-heading">ACTION</th>
          </tr>
        </thead>
        <tbody>
          {devices.map((device) => (
            <tr key={device.device_id}>
              <td>
                <div className="device-identity">
                  <span className={`device-avatar device-${device.device_type}`}>
                    {device.device_type[0].toUpperCase()}
                  </span>
                  <span>
                    <strong>{device.name}</strong>
                    <small>{device.device_id}</small>
                  </span>
                </div>
              </td>
              <td>
                <span className="type-label">{device.device_type}</span>
              </td>
              <td className="ip-address">{device.ip_address}</td>
              <td>
                <StatusBadge status={device.status} />
              </td>
              <td className="actions-cell">
                <button
                  type="button"
                  className="action-button"
                  onClick={() =>
                    void onChangeStatus(
                      device,
                      device.status === 'online' ? 'offline' : 'online',
                    )
                  }
                >
                  Mark {device.status === 'online' ? 'offline' : 'online'}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function StatusBadge({ status }: { status: DeviceStatus }) {
  return (
    <span className={`status-badge status-${status}`}>
      <span className="status-dot" />
      {status}
    </span>
  )
}

function AlertsPage({ alerts, loading }: { alerts: Alert[]; loading: boolean }) {
  return (
    <>
      <PageHeading
        eyebrow="EVENTS"
        title="Alerts"
        subtitle="Review device status changes recorded by NetPulse."
      />
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Alert history</h2>
            <p>{alerts.length} alerts recorded</p>
          </div>
        </div>
        <AlertList alerts={alerts} loading={loading} />
      </section>
    </>
  )
}

function AlertList({ alerts, loading }: { alerts: Alert[]; loading: boolean }) {
  if (loading) {
    return <div className="empty-state">Loading alerts…</div>
  }
  if (!alerts.length) {
    return (
      <div className="empty-state compact-empty">
        <strong>No alerts</strong>
        <span>Device status alerts will appear here.</span>
      </div>
    )
  }

  return (
    <div className="alert-list">
      {alerts.map((alert, index) => (
        <article className="alert-item" key={`${alert.device_id}-${alert.timestamp}-${index}`}>
          <span className="alert-icon" aria-hidden="true">
            !
          </span>
          <div className="alert-copy">
            <strong>{alert.message}</strong>
            <span>Device ID: {alert.device_id}</span>
          </div>
          <time dateTime={alert.timestamp}>{formatTimestamp(alert.timestamp)}</time>
        </article>
      ))}
    </div>
  )
}

export default App
