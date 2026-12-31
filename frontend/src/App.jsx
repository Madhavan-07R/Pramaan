import { useCallback, useEffect, useState } from 'react'
import './App.css'

const isFinance = (user) => user?.name === 'Finance Reviewer'
const ODOO_URL = 'http://localhost:8069'
const COMPANY = 'Catnip InfoTech Private Limited'
const TOKEN_KEY = 'pramaan_token'
const USER_KEY = 'pramaan_user'

const STATUS = {
  clean: { label: 'Clean', cls: 'ok' },
  review: { label: 'Needs review', cls: 'warn' },
  duplicate: { label: 'Duplicate', cls: 'info' },
  unknown_vendor: { label: 'Rejected', cls: 'bad' },
  error: { label: 'Error', cls: 'bad' },
}
const STEP_CLASS = { passed: 'ok', warning: 'warn', failed: 'bad', skipped: 'muted' }
const RESULT_CLASS = { matched: 'ok', mismatched: 'bad', missing: 'warn' }
const SEVERITY_CLASS = { high: 'bad', medium: 'warn', low: 'ok' }
const AVATAR_COLORS = ['#7c6cf0', '#ff7a59', '#4cc38a', '#3b9cff', '#e8a33d', '#d95fa6']

const ICONS = {
  grid: (
    <>
      <rect x="3" y="3" width="7" height="7" rx="1" />
      <rect x="14" y="3" width="7" height="7" rx="1" />
      <rect x="3" y="14" width="7" height="7" rx="1" />
      <rect x="14" y="14" width="7" height="7" rx="1" />
    </>
  ),
  file: (
    <>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="16" y1="13" x2="8" y2="13" />
      <line x1="16" y1="17" x2="8" y2="17" />
    </>
  ),
  tasks: (
    <>
      <polyline points="9 11 12 14 22 4" />
      <path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />
    </>
  ),
  upload: (
    <>
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
      <polyline points="17 8 12 3 7 8" />
      <line x1="12" y1="3" x2="12" y2="15" />
    </>
  ),
  bell: (
    <>
      <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
      <path d="M13.73 21a2 2 0 0 1-3.46 0" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="10" />
      <polyline points="12 6 12 12 16 14" />
    </>
  ),
  check: (
    <>
      <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
      <polyline points="22 4 12 14.01 9 11.01" />
    </>
  ),
  alert: (
    <>
      <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
      <line x1="12" y1="9" x2="12" y2="13" />
      <line x1="12" y1="17" x2="12.01" y2="17" />
    </>
  ),
}

function Icon({ name, size = 22 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {ICONS[name]}
    </svg>
  )
}

async function api(path, options = {}) {
  const token = sessionStorage.getItem(TOKEN_KEY)
  const headers = { ...(options.headers || {}) }
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(path, { ...options, headers })
  let body = null
  try {
    body = await res.json()
  } catch {
    body = null
  }
  if (res.status === 401 && token) {
    sessionStorage.removeItem(TOKEN_KEY)
    sessionStorage.removeItem(USER_KEY)
    window.dispatchEvent(new Event('pramaan-logout'))
  }
  if (!res.ok) {
    const detail = body && body.detail
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${res.status})`)
  }
  return body
}

const show = (v) => (v === null || v === undefined || v === '' ? '—' : String(v))
const when = (iso) => (iso ? new Date(iso).toLocaleString() : '—')
const percent = (c) => (typeof c === 'number' ? `${Math.round(c * 100)}%` : '—')
const money = (amount, currency) =>
  amount === null || amount === undefined
    ? '—'
    : `${currency || ''} ${Number(amount).toLocaleString('en-IN', {
        minimumFractionDigits: 2,
      })}`.trim()

function initials(text) {
  const words = String(text || '').trim().split(/\s+/).filter(Boolean)
  if (!words.length) return '?'
  return (words[0][0] + (words[1] ? words[1][0] : '')).toUpperCase()
}

function avatarColor(text) {
  let h = 0
  for (const ch of String(text || '')) h = (h * 31 + ch.charCodeAt(0)) % 997
  return AVATAR_COLORS[h % AVATAR_COLORS.length]
}

function timeAgo(iso) {
  if (!iso) return ''
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000))
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} h ago`
  return `${Math.round(hours / 24)} days ago`
}

function useRoute() {
  const read = () => window.location.hash.replace(/^#\/?/, '') || 'overview'
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const onChange = () => setRoute(read())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}

function useApi(path) {
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const load = useCallback(() => {
    api(path)
      .then((data) => setState({ data, error: null, loading: false }))
      .catch((e) => setState({ data: null, error: e.message, loading: false }))
  }, [path])
  useEffect(() => {
    load()
  }, [load])
  return { ...state, reload: load }
}

function Badge({ cls, children }) {
  return <span className={`badge ${cls}`}>{children}</span>
}

function StatusBadge({ status }) {
  const s = STATUS[status] || { label: show(status), cls: 'muted' }
  return <Badge cls={s.cls}>{s.label}</Badge>
}

function Stat({ value, label, cls = '' }) {
  return (
    <div className={`stat ${cls}`}>
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  )
}

function StatCard({ icon, tone, value, label, onClick, active }) {
  return (
    <div className="stat-card" role="button" tabIndex={0} onClick={onClick}
      onKeyDown={(e) => e.key === 'Enter' && onClick()}
      style={{ cursor: 'pointer', borderColor: active ? '#5FD34A' : undefined }}>
      <div className={`stat-icon ${tone}`}>
        <Icon name={icon} size={26} />
      </div>
      <div>
        <div className="stat-value">{value}</div>
        <div className="stat-label">{label}</div>
      </div>
    </div>
  )
}

function Notice({ loading, error }) {
  if (loading) return <p className="muted-text">Loading…</p>
  if (error)
    return (
      <p className="error-text">
        Could not load: {error}. Is the API running on port 8000?
      </p>
    )
  return null
}

function InvoiceTable({ rows, empty }) {
  if (!rows.length) return <p className="muted-text">{empty}</p>
  return (
    <div className="scroll">
      <table className="table clickable">
        <thead>
          <tr>
            <th>Vendor</th>
            <th>Invoice</th>
            <th>Amount</th>
            <th>Status</th>
            <th>Received</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.run_id}
              onClick={() => {
                window.location.hash = `#/invoice/${r.run_id}`
              }}
            >
              <td>{show(r.vendor)}</td>
              <td>{show(r.invoice_number)}</td>
              <td>{money(r.amount, r.currency)}</td>
              <td>
                <StatusBadge status={r.status} />
              </td>
              <td>{when(r.date)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/* ---------- Login ---------- */
function Login({ onLogin }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [reveal, setReveal] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const res = await fetch('/api/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      })
      const body = await res.json().catch(() => null)
      if (!res.ok) {
        const detail = body && body.detail
        throw new Error(typeof detail === 'string' ? detail : 'Sign in failed')
      }
      sessionStorage.setItem(TOKEN_KEY, body.token)
      sessionStorage.setItem(USER_KEY, JSON.stringify(body.user))
      onLogin(body.user)
    } catch (err) {
      setError(err.message)
    }
    setBusy(false)
  }

  const steps = [
    'Invoices arrive by email or folder',
    'AI reads and validates every invoice',
    'A draft bill is created in Odoo',
    'Finance reviews and approves',
  ]

  return (
    <div className="login">
      <div className="login-left">
        <div className="brand">
          <div className="logo">
            <Icon name="file" size={24} />
          </div>
          <div>
            <div className="brand-name">PRAMAAN</div>
            <div className="brand-sub">CATNIP INFOTECH PRIVATE LIMITED</div>
          </div>
        </div>
        <h2>Welcome back. Your invoices are in safe hands.</h2>
        <p>
          Supplier invoices are read, checked and prepared in Odoo automatically. Finance only
          reviews and approves.
        </p>
        <ol className="login-steps">
          {steps.map((s, i) => (
            <li key={s}>
              <span className="step-num">{i + 1}</span>
              {s}
            </li>
          ))}
        </ol>
      </div>
      <div className="login-right">
        <form className="login-form" onSubmit={submit}>
          <h1>Sign in</h1>
          <p className="sub">Use your Odoo account to continue.</p>
          <label>
            Email <span className="req">*</span>
          </label>
          <input
            type="text"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="username"
            autoFocus
            required
          />
          <label>
            Password <span className="req">*</span>
          </label>
          <div className="pw">
            <input
              type={reveal ? 'text' : 'password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
            />
            <button type="button" className="show" onClick={() => setReveal(!reveal)}>
              {reveal ? 'Hide' : 'Show'}
            </button>
          </div>
          {error && <p className="error-text">{error}</p>}
          <button className="btn primary wide" disabled={busy || !email || !password}>
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
          <p className="sub center">Access is limited to Odoo users of this company.</p>
        </form>
      </div>
    </div>
  )
}

/* ---------- Pages ---------- */
function Overview() {
  const dash = useApi('/api/dashboard')
  const all = useApi('/api/invoices')
  const [pick, setPick] = useState('')
  const toggle = (name) => setPick(pick === name ? '' : name)
  const queue = useApi('/api/finance-queue')
  const d = dash.data
  const only = (status) => all.data && all.data.filter((r) => r.status === status)
  const lists = {
    all: ['Total invoices', all.data],
    waiting: ['Awaiting Finance approval', queue.data],
    review: ['Needs review', only('review')],
    clean: ['Clean invoices', only('clean')],
  }
  const bars = [
    ['clean', 'Clean', '#5cd84a'],
    ['review', 'Needs review', '#f0b44c'],
    ['duplicate', 'Duplicates', '#5bb6ff'],
    ['unknown_vendor', 'Rejected', '#ff6b6b'],
    ['error', 'Errors', '#a78bfa'],
  ]

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Invoice overview</h1>
          <p className="sub">Invoices processed by the PRAMAAN automation</p>
        </div>
        <button
          className="btn"
          onClick={() => {
            dash.reload()
            all.reload()
            queue.reload()
          }}
        >
          Refresh
        </button>
      </div>
      <Notice loading={dash.loading && !d} error={dash.error} />
      {d && (
        <>
          <div className="stat-cards">
            <StatCard icon="file" tone="green" value={d.processed} label="Total invoices" active={pick === 'all'} onClick={() => toggle('all')} />
            <StatCard
              icon="clock"
              tone="amber"
              value={queue.data ? queue.data.length : '—'}
              label="Awaiting Finance approval" active={pick === 'waiting'} onClick={() => toggle('waiting')}
            />
            <StatCard icon="alert" tone="violet" value={d.counts.review} label="Needs review" active={pick === 'review'} onClick={() => toggle('review')} />
            <StatCard icon="check" tone="blue" value={d.counts.clean} label="Clean invoices" active={pick === 'clean'} onClick={() => toggle('clean')} />
          </div>

          {pick && (
            <section className="card">
              <h2>{lists[pick][0]}</h2>
              {lists[pick][1] ? (
                <InvoiceTable rows={lists[pick][1]} empty="Nothing to show." />
              ) : (
                <Notice loading={!all.error && !queue.error} error={all.error || queue.error} />
              )}
            </section>
          )}

          <div className="two-col">
            <section className="card">
              <h2>Invoice pipeline</h2>
              {bars.map(([key, label, color]) => {
                const count = d.counts[key]
                const width = d.processed ? Math.max((count / d.processed) * 100, count ? 4 : 0) : 0
                return (
                  <div className="bar-row" key={key}>
                    <span className="bar-label">{label}</span>
                    <span className="bar-track">
                      <span className="bar-fill" style={{ width: `${width}%`, background: color }} />
                    </span>
                    <span className="bar-count">{count}</span>
                  </div>
                )
              })}
              <p className="sub">Last run: {when(d.last_run)}</p>
            </section>

            <section className="card">
              <h2>Recent activity</h2>
              {d.latest.length === 0 && <p className="muted-text">No invoices processed yet.</p>}
              {d.latest.map((r) => (
                <a className="activity" key={r.run_id} href={`#/invoice/${r.run_id}`}>
                  <span className="avatar" style={{ background: avatarColor(r.vendor) }}>
                    {initials(r.vendor)}
                  </span>
                  <span>
                    <strong>{show(r.invoice_number)}</strong> from {show(r.vendor)}
                    <span className="activity-status">
                      <StatusBadge status={r.status} />
                    </span>
                    <span className="sub block">{timeAgo(r.date)}</span>
                  </span>
                </a>
              ))}
            </section>
          </div>
        </>
      )}
    </>
  )
}

function Invoices() {
  const { data, error, loading } = useApi('/api/invoices')
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Invoices</h1>
          <p className="sub">Every invoice the automation has processed. Click one for details.</p>
        </div>
      </div>
      <Notice loading={loading && !data} error={error} />
      {data && (
        <section className="card">
          <InvoiceTable rows={data} empty="No invoices processed yet." />
        </section>
      )}
    </>
  )
}

function Finance() {
  const { data, error, loading } = useApi('/api/finance-queue')
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Finance queue</h1>
          <p className="sub">Draft vendor bills waiting for approval</p>
        </div>
      </div>
      <Notice loading={loading && !data} error={error} />
      {data && (
        <section className="card">
          <InvoiceTable rows={data} empty="No draft bills are waiting." />
        </section>
      )}
    </>
  )
}

function Upload() {
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

  async function submit(e) {
    e.preventDefault()
    if (!file) return
    setBusy(true)
    setError(null)
    setResult(null)
    const form = new FormData()
    form.append('file', file)
    try {
      setResult(await api('/api/upload', { method: 'POST', body: form }))
    } catch (err) {
      setError(err.message)
    }
    setBusy(false)
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Upload invoice</h1>
          <p className="sub">Choose a PDF invoice. The automation runs on it straight away.</p>
        </div>
      </div>
      <section className="card">
        <form onSubmit={submit} className="upload">
          <input
            type="file"
            accept="application/pdf"
            onChange={(e) => setFile(e.target.files[0] || null)}
          />
          <button className="btn primary" disabled={!file || busy}>
            {busy ? 'Processing…' : 'Process invoice'}
          </button>
        </form>
        {busy && <p className="muted-text">This can take up to a minute.</p>}
        {error && <p className="error-text">{error}</p>}
        {result && (
          <div className="result">
            <h2>
              Result <StatusBadge status={result.status} />
            </h2>
            <p>{show(result.message)}</p>
            <a className="btn" href={`#/invoice/${result.run_id}`}>
              Open details
            </a>
          </div>
        )}
      </section>
    </>
  )
}

function Detail({ runId, finance }) {
  const { data: r, error, loading, reload } = useApi(`/api/invoices/${runId}`)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)

  if (loading && !r) return <Notice loading />
  if (error && !r) return <Notice error={error} />
  if (!r) return null

  const inv = r.invoice || {}
  const canAct = finance && r.bill_id && r.bill && r.bill.state === 'draft'
  const summary = r.summary || {}
  const comparison = r.comparison || []
  const findings = r.findings || []

  async function act(kind) {
    const word = kind === 'approve' ? 'Approve and post' : 'Reject and cancel'
    if (!window.confirm(`${word} draft bill ${r.bill_id} in Odoo?`)) return
    setBusy(true)
    setMsg(null)
    try {
      await api(`/api/invoices/${runId}/${kind}`, { method: 'POST' })
      setMsg({
        ok: true,
        text:
          kind === 'approve'
            ? 'Bill approved and posted in Odoo.'
            : 'Bill rejected and cancelled in Odoo.',
      })
      reload()
    } catch (e) {
      setMsg({ ok: false, text: e.message })
    }
    setBusy(false)
  }

  async function openPdf() {
    const win = window.open('', '_blank')
    try {
      const token = sessionStorage.getItem(TOKEN_KEY)
      const res = await fetch(`/api/invoices/${runId}/pdf`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (!res.ok) throw new Error('The PDF is not available')
      const url = URL.createObjectURL(await res.blob())
      if (win) win.location.href = url
    } catch (e) {
      if (win) win.close()
      setMsg({ ok: false, text: e.message })
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <a className="back" href="#/invoices">
            ← Invoices
          </a>
          <h1>
            {show(inv.invoice_number)} <StatusBadge status={r.status} />
          </h1>
          <p className="sub">
            {show(inv.supplier_name)} · {money(inv.total_amount, inv.currency)}
          </p>
        </div>
        <div className="actions">
          <button className="btn" onClick={openPdf}>
            View PDF
          </button>
          {r.bill_url && (
            <a className="btn" href={r.bill_url} target="_blank" rel="noreferrer">
              Open in Odoo ↗
            </a>
          )}
          {canAct && (
            <>
              <button className="btn primary" disabled={busy} onClick={() => act('approve')}>
                Approve bill
              </button>
              <button className="btn danger" disabled={busy} onClick={() => act('reject')}>
                Reject bill
              </button>
            </>
          )}
        </div>
      </div>

      <p className="sub">{show(r.message)}</p>
      {r.bill && (
        <p className="sub">
          Bill state in Odoo: <strong>{r.bill.state}</strong>
        </p>
      )}
      {msg && <p className={msg.ok ? 'ok-text' : 'error-text'}>{msg.text}</p>}

      <section className="card">
        <h2>Pipeline</h2>
        <ol className="pipeline">
          {(r.pipeline || []).map((s) => (
            <li key={s.key}>
              <span className={`dot ${STEP_CLASS[s.status] || 'muted'}`} />
              <div>
                <div className="step-title">
                  {s.label} <span className="step-tag">Step {s.use_case_step}</span>
                </div>
                <div className="sub">{show(s.detail)}</div>
              </div>
              <Badge cls={STEP_CLASS[s.status] || 'muted'}>{s.status}</Badge>
            </li>
          ))}
        </ol>
      </section>

      {comparison.length > 0 && (
        <>
          <div className="stats">
            <Stat value={summary.matched ?? 0} label="Matched fields" cls="ok" />
            <Stat value={summary.mismatched ?? 0} label="Mismatched fields" cls="bad" />
            <Stat value={summary.missing ?? 0} label="Missing fields" cls="warn" />
            <Stat value={summary.total ?? comparison.length} label="Total fields checked" />
          </div>
          <section className="card">
            <h2>Invoice and purchase order</h2>
            <div className="scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th>Field</th>
                    <th>Invoice</th>
                    <th>PO or Odoo</th>
                    <th>Result</th>
                    <th>AI confidence</th>
                  </tr>
                </thead>
                <tbody>
                  {comparison.map((c) => (
                    <tr key={c.field}>
                      <td>{c.field}</td>
                      <td>{show(c.invoice_value)}</td>
                      <td>{show(c.po_value)}</td>
                      <td>
                        <Badge cls={RESULT_CLASS[c.result] || 'muted'}>{c.result}</Badge>
                      </td>
                      <td>{percent(c.confidence)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="sub">
              Confidence is the AI model&apos;s own estimate, not a measured accuracy.
            </p>
          </section>
        </>
      )}

      {(findings.length > 0 || r.review_note) && (
        <section className="card">
          <h2>AI review (CrewAI)</h2>
          {r.review_note && <p className="review">{r.review_note}</p>}
          {findings.length > 0 && (
            <div className="scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th>Field</th>
                    <th>Severity</th>
                    <th>Why</th>
                    <th>Suggested action</th>
                  </tr>
                </thead>
                <tbody>
                  {findings.map((f, i) => (
                    <tr key={`${f.field}-${i}`}>
                      <td>{show(f.field)}</td>
                      <td>
                        <Badge cls={SEVERITY_CLASS[f.severity] || 'muted'}>{show(f.severity)}</Badge>
                      </td>
                      <td>{show(f.why)}</td>
                      <td>{show(f.action)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="sub">The AI review is advice only. Finance makes the decision.</p>
        </section>
      )}
    </>
  )
}

function AuditLog() {
  const { data, error, loading, reload } = useApi('/api/audit')
  const [text, setText] = useState('')
  const [category, setCategory] = useState('')
  const rows = (data || []).filter(
    (e) =>
      (!category || e.category === category) &&
      `${e.user} ${e.action} ${e.detail}`.toLowerCase().includes(text.toLowerCase()),
  )
  const failed = rows.filter((e) => e.failed).length
  const field = {
    background: '#1C1C1C', color: '#fff', border: '1px solid #3a5a33',
    borderRadius: 12, padding: '10px 14px', font: 'inherit',
  }

  function download() {
    const cell = (v) => `"${String(v ?? '').replace(/^[=+\-@]/, "'$&").replace(/"/g, '""')}"`
    const lines = [['When', 'User', 'Category', 'Action', 'Detail'], ...rows.map((e) =>
      [e.when, e.user, e.category, e.action, e.detail])]
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([lines.map((l) => l.map(cell).join(',')).join('\n')]))
    link.download = 'audit_log.csv'
    link.click()
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Audit log</h1>
          <p className="sub">Who did what, when: logins, uploads, invoice runs and approvals</p>
        </div>
        <button className="btn" onClick={reload}>Refresh</button>
      </div>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center', marginBottom: 16 }}>
        <input style={field} placeholder="Search user, action, invoice…" value={text}
          onChange={(e) => setText(e.target.value)} />
        <select style={field} value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          {['Login', 'Upload', 'Invoice', 'Approval'].map((c) => <option key={c}>{c}</option>)}
        </select>
        <button className="btn" onClick={download}>Download CSV</button>
        <span>{rows.length} event(s) · <span className="error-text">{failed} failed</span></span>
      </div>
      <Notice loading={loading && !data} error={error} />
      {data && (
        <section className="card">
          <div className="scroll">
            <table className="table">
              <thead>
                <tr><th>When</th><th>User</th><th>Category</th><th>Action</th><th>Detail</th></tr>
              </thead>
              <tbody>
                {rows.map((e, i) => (
                  <tr key={i}>
                    <td>{when(e.when)}</td>
                    <td>{show(e.user)}</td>
                    <td><Badge cls="info">{e.category}</Badge></td>
                    <td className={e.failed ? 'error-text' : ''}>{e.action}</td>
                    <td>{show(e.detail)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  )
}

/* ---------- Layout ---------- */
function Sidebar({ route, finance }) {
  const items = [
    ['overview', 'Overview', 'grid'],
    ['invoices', 'Invoices', 'file'],
    ['finance', 'Finance queue', 'tasks'],
    ['upload', 'Upload', 'upload'],
    ['audit', 'Audit log', 'clock'],
  ]
  const active = route.startsWith('invoice/') ? 'invoices' : route
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="logo">
          <Icon name="file" size={22} />
        </div>
        <div>
          <div className="brand-name">PRAMAAN</div>
          <div className="brand-sub">INVOICE WORKSPACE</div>
        </div>
      </div>
      <div className="menu-label">MENU</div>
      <nav>
        {items.filter(([key]) => key !== 'audit' || !finance).filter(([key]) => finance || key !== 'finance').map(([key, label, icon]) => (
          <a key={key} href={`#/${key}`} className={`nav ${active === key ? 'active' : ''}`}>
            <Icon name={icon} size={20} />
            {label}
          </a>
        ))}
      </nav>
      <div className="side-card">
        <h3>ERP records</h3>
        <p>Draft vendor bills are created in Odoo and approved by Finance.</p>
        <a className="btn" href={ODOO_URL} target="_blank" rel="noreferrer">
          Open Odoo ↗
        </a>
      </div>
    </aside>
  )
}

function Topbar({ user, queueCount, onSignOut }) {
  const today = new Date().toLocaleDateString('en-GB', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
  return (
    <header className="topbar">
      <div className="crumb">
        {today} · {COMPANY}
      </div>
      <div className="topbar-right">
        {isFinance(user) && <a className="bell" href="#/finance" title="Bills waiting for Finance">
          <Icon name="bell" size={22} />
          {queueCount > 0 && <span className="bell-badge">{queueCount}</span>}
        </a>}
        <div className="user-pill">
          <span className="avatar small" style={{ background: avatarColor(user.name) }}>
            {initials(user.name)}
          </span>
          <span className="user-text">
            <strong>{user.name}</strong>
            <span>Signed in</span>
          </span>
          <button className="btn small" onClick={onSignOut}>
            Sign out
          </button>
        </div>
      </div>
    </header>
  )
}

export default function App() {
  const route = useRoute()
  const [user, setUser] = useState(() => {
    try {
      return sessionStorage.getItem(TOKEN_KEY) ? JSON.parse(sessionStorage.getItem(USER_KEY)) : null
    } catch {
      return null
    }
  })
  const [queueCount, setQueueCount] = useState(0)

  useEffect(() => {
    const out = () => setUser(null)
    window.addEventListener('pramaan-logout', out)
    return () => window.removeEventListener('pramaan-logout', out)
  }, [])

  useEffect(() => {
    if (!user) return
    api('/api/finance-queue')
      .then((q) => setQueueCount(q.length))
      .catch(() => {})
  }, [user, route])

  function signOut() {
    sessionStorage.removeItem(TOKEN_KEY)
    sessionStorage.removeItem(USER_KEY)
    setUser(null)
    window.location.hash = '#/overview'
  }

  if (!user) return <Login onLogin={setUser} />

  let page
  if (route.startsWith('invoice/')) {
    page = <Detail key={route} runId={route.slice('invoice/'.length)} finance={isFinance(user)} />
  } else if (route === 'invoices') {
    page = <Invoices />
  } else if (route === 'finance' && isFinance(user)) {
    page = <Finance />
  } else if (route === 'audit' && !isFinance(user)) {
    page = <AuditLog />
  } else if (route === 'upload') {
    page = <Upload />
  } else {
    page = <Overview />
  }
  return (
    <div className="app">
      <Sidebar route={route} finance={isFinance(user)} />
      <main className="main">
        <Topbar user={user} queueCount={queueCount} onSignOut={signOut} />
        {page}
      </main>
    </div>
  )
}