import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Copy,
  Download,
  FileText,
  Fingerprint,
  GitFork,
  History,
  Moon,
  Pause,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  Sparkles,
  Sun,
  XCircle,
} from 'lucide-react'
import { api } from './api'
import EvidenceDialog from './components/EvidenceDialog'
import MoneyTrailGraph from './components/MoneyTrailGraph'
import TransactionsTable from './components/TransactionsTable'

const TABS = [
  { id: 'graph', label: 'Money Trail & Tracer', icon: GitFork },
  { id: 'flags', label: 'Explainable Flags & Triage', icon: ShieldAlert },
  { id: 'timeline', label: 'Timeline Replay', icon: Clock },
  { id: 'transactions', label: 'Transactions', icon: FileText },
  { id: 'brief', label: 'AI Brief & Audit Log', icon: Sparkles },
]

function riskBadgeClass(level) {
  switch ((level || '').toUpperCase()) {
    case 'CRITICAL':
      return 'badge badge-critical'
    case 'HIGH':
      return 'badge badge-high'
    case 'MEDIUM':
      return 'badge badge-medium'
    default:
      return 'badge badge-low'
  }
}

function formatUtc(ts) {
  return new Date(ts * 1000).toISOString().replace('T', ' ').slice(0, 19) + ' UTC'
}

export default function App() {
  const [bundle, setBundle] = useState(null)
  const [savedCases, setSavedCases] = useState([])
  const [addressInput, setAddressInput] = useState('0x7a9f000000000000000000000000000000seed00')
  const [mode, setMode] = useState('demo_synthetic')
  const [maxHops, setMaxHops] = useState(4)
  const [apiKey, setApiKey] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [statusBanner, setStatusBanner] = useState('')

  const [activeTab, setActiveTab] = useState('graph')
  const tabRefs = useRef([])

  const [selectedWallet, setSelectedWallet] = useState(null)
  const [activePathIndex, setActivePathIndex] = useState(0)
  const [customTrace, setCustomTrace] = useState(null)
  const [inspectedTx, setInspectedTx] = useState(null)

  // Timeline replay state
  const [timelineIdx, setTimelineIdx] = useState(0)
  const [isPlaying, setIsPlaying] = useState(false)

  // Notes & AI summary state
  const [noteInput, setNoteInput] = useState('')
  const [noteAuthor, setNoteAuthor] = useState('Lead Investigator')
  const [lastExportSha, setLastExportSha] = useState('')

  // Theme preference (respects system default, optional manual override)
  const [themeOverride, setThemeOverride] = useState('auto')

  useEffect(() => {
    const root = document.documentElement
    if (themeOverride === 'auto') {
      root.removeAttribute('data-theme')
    } else {
      root.setAttribute('data-theme', themeOverride)
    }
  }, [themeOverride])

  const loadInitial = async () => {
    setLoading(true)
    setError('')
    try {
      const { cases } = await api.listCases()
      setSavedCases(cases || [])
      if (cases && cases.length > 0) {
        const data = await api.getCase(cases[0].id)
        applyBundle(data)
      } else {
        const data = await api.analyze({ address: 'demo', mode: 'demo_synthetic', max_hops: 4 })
        applyBundle(data)
      }
    } catch (err) {
      setError(err.message || 'Unable to connect to ChainTrace FastAPI backend.')
    } finally {
      setLoading(false)
    }
  }

  const applyBundle = (data) => {
    setBundle(data)
    setCustomTrace(data.fund_trace)
    setActivePathIndex(0)
    setTimelineIdx(0)
    setIsPlaying(false)
    const seedW = data.wallets.find((w) => w.address === data.case.seed_address) || data.wallets[0]
    setSelectedWallet(seedW || null)
  }

  useEffect(() => {
    loadInitial()
  }, [])

  // Timeline autoplay effect
  useEffect(() => {
    if (!isPlaying || !bundle?.transactions?.length) return
    const timer = setInterval(() => {
      setTimelineIdx((prev) => {
        if (prev >= bundle.transactions.length - 1) {
          setIsPlaying(false)
          return prev
        }
        return prev + 1
      })
    }, 1100)
    return () => clearInterval(timer)
  }, [isPlaying, bundle])

  const txMap = useMemo(() => {
    const m = new Map()
    if (bundle?.transactions) {
      bundle.transactions.forEach((t) => m.set(t.tx_hash, t))
    }
    return m
  }, [bundle])

  const handleAnalyzeSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    setStatusBanner('')
    try {
      const data = await api.analyze({
        address: mode === 'demo_synthetic' ? 'demo' : addressInput.trim(),
        mode,
        max_hops: Number(maxHops),
        api_key: apiKey.trim() || undefined,
      })
      applyBundle(data)
      const { cases } = await api.listCases()
      setSavedCases(cases || [])
      setStatusBanner(`Analysis complete: ${data.transactions.length} transactions across ${data.wallets.length} wallets.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleSelectCase = async (caseId) => {
    if (!caseId) return
    setLoading(true)
    setError('')
    try {
      const data = await api.getCase(caseId)
      applyBundle(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleTraceFromWallet = async (walletAddr) => {
    if (!bundle) return
    try {
      const trace = await api.traceFunds(bundle.case.id, {
        source_address: walletAddr,
        max_hops: Number(maxHops),
        min_eth: 0.0,
      })
      setCustomTrace(trace)
      setActivePathIndex(0)
      setStatusBanner(`Traced ${trace.path_count} multi-hop path(s) from ${walletAddr.slice(0, 10)}...`)
    } catch (err) {
      setError(err.message)
    }
  }

  const handleDispositionChange = async (flagId, disposition) => {
    if (!bundle) return
    try {
      await api.updateFlag(bundle.case.id, flagId, disposition, noteAuthor || 'Lead Investigator')
      const refreshed = await api.getCase(bundle.case.id)
      setBundle(refreshed)
    } catch (err) {
      setError(err.message)
    }
  }

  const handleAddNote = async (e) => {
    e.preventDefault()
    if (!bundle || !noteInput.trim()) return
    try {
      await api.addNote(bundle.case.id, noteInput.trim(), noteAuthor.trim() || 'Lead Investigator')
      setNoteInput('')
      const refreshed = await api.getCase(bundle.case.id)
      setBundle(refreshed)
    } catch (err) {
      setError(err.message)
    }
  }

  const handleRegenerateSummary = async () => {
    if (!bundle) return
    try {
      await api.regenerateSummary(bundle.case.id, noteAuthor || 'Lead Investigator')
      const refreshed = await api.getCase(bundle.case.id)
      setBundle(refreshed)
      setStatusBanner('AI Case Summary regenerated with verified transaction citations.')
    } catch (err) {
      setError(err.message)
    }
  }

  const handleExport = async (format) => {
    if (!bundle) return
    try {
      const { reportSha256 } = await api.downloadExport(bundle.case.id, format)
      setLastExportSha(reportSha256)
      setStatusBanner(`${format.toUpperCase()} Report exported · SHA-256: ${reportSha256.slice(0, 20)}...`)
      const refreshed = await api.getCase(bundle.case.id)
      setBundle(refreshed)
    } catch (err) {
      setError(err.message)
    }
  }

  const openTxByHash = (hash) => {
    const found = txMap.get(hash)
    if (found) setInspectedTx(found)
  }

  const handleTabKeyDown = (e, idx) => {
    let nextIdx = idx
    if (e.key === 'ArrowRight') nextIdx = (idx + 1) % TABS.length
    else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + TABS.length) % TABS.length
    else if (e.key === 'Home') nextIdx = 0
    else if (e.key === 'End') nextIdx = TABS.length - 1
    else return

    e.preventDefault()
    setActiveTab(TABS[nextIdx].id)
    tabRefs.current[nextIdx]?.focus()
  }

  const renderCitedSummary = (text) => {
    if (!text) return null
    const parts = text.split(/(\[tx:\s*0x[a-zA-Z0-9_]+\])/g)
    return parts.map((part, i) => {
      const match = part.match(/^\[tx:\s*(0x[a-zA-Z0-9_]+)\]$/)
      if (match) {
        const hash = match[1]
        return (
          <button
            key={i}
            type="button"
            className="tx-chip"
            onClick={() => openTxByHash(hash)}
            title={`Inspect transaction ${hash}`}
          >
            tx:{hash.slice(0, 12)}...
          </button>
        )
      }
      return <span key={i}>{part}</span>
    })
  }

  const activeHighlightPath =
    activeTab === 'graph' && customTrace?.paths?.length
      ? customTrace.paths[activePathIndex] || null
      : null

  const activeTimelineTx =
    activeTab === 'timeline' && bundle?.transactions?.length
      ? bundle.transactions[timelineIdx]
      : null

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-group">
          <div className="brand-icon" aria-hidden="true">
            <ShieldAlert size={22} />
          </div>
          <div>
            <h1 className="brand-title">ChainTrace Forensics</h1>
            <p className="brand-sub">Ethereum Multi-Hop Fund Tracing · Explainable Risk Scoring · Evidence Integrity</p>
          </div>
        </div>

        <form className="controls-form" onSubmit={handleAnalyzeSubmit}>
          <select
            className="select"
            aria-label="Data source mode"
            value={mode}
            onChange={(e) => setMode(e.target.value)}
          >
            <option value="demo_synthetic">Synthetic Demo Case (Offline Ready)</option>
            <option value="etherscan">Live Etherscan API</option>
          </select>

          {mode === 'etherscan' && (
            <>
              <input
                type="text"
                className="input input-address mono"
                placeholder="0x... Ethereum wallet address"
                aria-label="Ethereum wallet address"
                value={addressInput}
                onChange={(e) => setAddressInput(e.target.value)}
                required
              />
              <input
                type="password"
                className="input"
                placeholder="Etherscan API key (optional if .env set)"
                aria-label="Etherscan API key"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
              />
            </>
          )}

          <select
            className="select"
            aria-label="Hop depth"
            value={maxHops}
            onChange={(e) => setMaxHops(Number(e.target.value))}
          >
            <option value={2}>2 Hops</option>
            <option value={3}>3 Hops</option>
            <option value={4}>4 Hops</option>
          </select>

          <button type="submit" className="btn btn-primary" disabled={loading}>
            <Search size={16} aria-hidden="true" />
            {loading ? 'Analyzing...' : mode === 'demo_synthetic' ? 'Run 2-Min Demo Case' : 'Trace Wallet'}
          </button>

          <button
            type="button"
            className="btn"
            aria-label="Toggle color theme"
            onClick={() =>
              setThemeOverride((prev) =>
                prev === 'auto' ? 'dark' : prev === 'dark' ? 'light' : 'auto'
              )
            }
            title={`Theme: ${themeOverride}`}
          >
            {themeOverride === 'light' ? <Sun size={16} aria-hidden="true" /> : <Moon size={16} aria-hidden="true" />}
            {themeOverride}
          </button>
        </form>
      </header>

      {error && (
        <div role="alert" className="demo-banner" style={{ borderColor: 'var(--danger)' }}>
          <span style={{ color: 'var(--danger)', fontWeight: 700 }}>Error: {error}</span>
        </div>
      )}

      {statusBanner && (
        <div role="status" className="demo-banner" style={{ borderColor: 'var(--brand)' }}>
          <span>{statusBanner}</span>
        </div>
      )}

      {bundle && (
        <>
          {bundle.case.data_source === 'demo_synthetic' && (
            <div className="demo-banner">
              <div>
                <strong>SYNTHETIC DEMO DATA (MADE-UP CASE):</strong>{' '}
                <span>
                  Currently displaying <em>{bundle.case.title}</em> so you can demonstrate multi-hop fund tracing,
                  warning flags, Isolation Forest outliers, and SHA-256 PDF export even if Etherscan is offline.
                </span>
              </div>
              {savedCases.length > 1 && (
                <select
                  className="select"
                  aria-label="Switch saved investigation case"
                  value={bundle.case.id}
                  onChange={(e) => handleSelectCase(e.target.value)}
                >
                  {savedCases.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.id} ({c.risk_level} {c.overall_risk_score})
                    </option>
                  ))}
                </select>
              )}
            </div>
          )}

          {/* KPI Overview Strip */}
          <section className="kpi-grid" aria-label="Case risk and integrity metrics">
            <div className="kpi-card">
              <div className="kpi-label">
                <ShieldAlert size={14} aria-hidden="true" />
                Case Risk Score
              </div>
              <div className="kpi-value" style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                <span>{bundle.case.overall_risk_score}/100</span>
                <span className={riskBadgeClass(bundle.case.risk_level)}>{bundle.case.risk_level}</span>
              </div>
              <div className="kpi-sub">Flags mean "worth investigating", not proof of fraud.</div>
            </div>

            <div className="kpi-card">
              <div className="kpi-label">
                <GitFork size={14} aria-hidden="true" />
                Money Trail Scope
              </div>
              <div className="kpi-value">{bundle.graph_metrics.total_volume_eth.toFixed(2)} ETH</div>
              <div className="kpi-sub">
                {bundle.wallets.length} wallets · {bundle.transactions.length} txs · {bundle.case.max_hops} hops
              </div>
            </div>

            <div className="kpi-card">
              <div className="kpi-label">
                <AlertTriangle size={14} aria-hidden="true" />
                Warning Signs & ML
              </div>
              <div className="kpi-value">
                {bundle.flags.length} Flags
              </div>
              <div className="kpi-sub">
                {bundle.graph_metrics.anomaly_tx_count} Isolation Forest outlier tx(s)
              </div>
            </div>

            <div className="kpi-card">
              <div className="kpi-label">
                <Fingerprint size={14} aria-hidden="true" />
                Evidence Integrity (SHA-256)
              </div>
              <div className="kpi-value mono" style={{ fontSize: '0.88rem', wordBreak: 'break-all' }}>
                {bundle.case.dataset_sha256.slice(0, 22)}...
              </div>
              <div style={{ display: 'flex', gap: '0.4rem', marginTop: '0.45rem', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    navigator.clipboard?.writeText(bundle.case.dataset_sha256)
                    setStatusBanner('Copied Dataset SHA-256 hash to clipboard.')
                  }}
                >
                  <Copy size={13} aria-hidden="true" />
                  Copy SHA
                </button>
                <button type="button" className="btn btn-sm" onClick={() => handleExport('json')}>
                  <Download size={13} aria-hidden="true" />
                  JSON
                </button>
                <button type="button" className="btn btn-sm btn-primary" onClick={() => handleExport('pdf')}>
                  <Download size={13} aria-hidden="true" />
                  PDF Report
                </button>
              </div>
            </div>
          </section>

          {/* Main Tabbed Workbench */}
          <main className="tabs-container">
            <div role="tablist" aria-label="Forensic Investigation Views" className="tablist scroller">
              {TABS.map((tab, idx) => {
                const Icon = tab.icon
                const selected = activeTab === tab.id
                return (
                  <button
                    key={tab.id}
                    ref={(el) => (tabRefs.current[idx] = el)}
                    type="button"
                    role="tab"
                    id={`tab-${tab.id}`}
                    aria-selected={selected}
                    tabIndex={selected ? 0 : -1}
                    className="tab-btn"
                    onClick={() => setActiveTab(tab.id)}
                    onKeyDown={(e) => handleTabKeyDown(e, idx)}
                  >
                    <Icon size={16} aria-hidden="true" />
                    <span>{tab.label}</span>
                  </button>
                )
              })}
            </div>

            {/* TAB 1: MONEY TRAIL GRAPH & FUND TRACER */}
            <div role="tabpanel" aria-labelledby="tab-graph" hidden={activeTab !== 'graph'}>
              <div className="panel-inner">
                <div className="graph-workspace">
                  <div>
                    <MoneyTrailGraph
                      wallets={bundle.wallets}
                      edges={bundle.edges}
                      seedAddress={bundle.case.seed_address}
                      selectedWallet={selectedWallet}
                      onSelectWallet={setSelectedWallet}
                      highlightPath={activeHighlightPath}
                      activeTimelineTx={activeTimelineTx}
                      onTraceFromWallet={handleTraceFromWallet}
                    />

                    {/* 3-4 Hop Fund Trace Path Picker */}
                    <div className="rule-box" style={{ marginTop: '0.85rem' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                        <strong>
                          Multi-Hop Fund Tracing ({customTrace?.path_count || 0} chronological path(s) from{' '}
                          <span className="mono">{customTrace?.source_address?.slice(0, 10)}...</span>)
                        </strong>
                        <span style={{ fontSize: '0.78rem', color: 'var(--muted)' }}>
                          Select a trail to highlight its 1–4 hop money path on the graph
                        </span>
                      </div>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem', marginTop: '0.6rem' }}>
                        {(customTrace?.paths || []).slice(0, 6).map((p, i) => (
                          <button
                            key={i}
                            type="button"
                            className={`btn btn-sm ${activePathIndex === i ? 'btn-primary' : ''}`}
                            onClick={() => setActivePathIndex(i)}
                          >
                            {p.hops} Hops · {p.bottleneck_eth} ETH bottleneck ({Math.round(p.elapsed_seconds / 60)}m)
                          </button>
                        ))}
                      </div>
                      {activeHighlightPath && (
                        <div style={{ marginTop: '0.6rem', fontSize: '0.82rem' }}>
                          <div>
                            <strong>Highlighted Trail:</strong>{' '}
                            {activeHighlightPath.node_labels.join('  →  ')}
                          </div>
                          <div style={{ marginTop: '0.3rem' }}>
                            <strong>Transactions along trail:</strong>{' '}
                            {activeHighlightPath.tx_hashes.map((h) => (
                              <button
                                key={h}
                                type="button"
                                className="tx-chip"
                                onClick={() => openTxByHash(h)}
                              >
                                {h.slice(0, 14)}...
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Right Inspector: Explainable Risk Score */}
                  <aside className="inspector-card scroller" aria-label="Selected wallet explainable risk breakdown">
                    {selectedWallet ? (
                      <>
                        <div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ fontSize: '0.76rem', textTransform: 'uppercase', color: 'var(--muted)' }}>
                              Wallet Inspector ({selectedWallet.role})
                            </span>
                            <span className={riskBadgeClass(selectedWallet.risk_level)}>
                              {selectedWallet.risk_score}/100 · {selectedWallet.risk_level}
                            </span>
                          </div>
                          <h2 style={{ margin: '0.35rem 0 0.2rem', fontSize: '1rem' }}>{selectedWallet.label}</h2>
                          <div className="mono" style={{ fontSize: '0.76rem', wordBreak: 'break-all', color: 'var(--muted)' }}>
                            {selectedWallet.address}
                          </div>
                        </div>

                        <div className="rule-box" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem', fontSize: '0.82rem' }}>
                          <div><strong>Total In:</strong> {selectedWallet.total_in_eth} ETH</div>
                          <div><strong>Total Out:</strong> {selectedWallet.total_out_eth} ETH</div>
                          <div><strong>Hop Distance:</strong> {selectedWallet.hop_distance}</div>
                          <div><strong>Tx Count:</strong> {selectedWallet.tx_count}</div>
                        </div>

                        <div>
                          <h3 style={{ margin: '0 0 0.45rem', fontSize: '0.88rem' }}>
                            Explainable Risk Breakdown ({selectedWallet.rules?.length || 0} rule(s))
                          </h3>
                          {!selectedWallet.rules?.length ? (
                            <p style={{ margin: 0, fontSize: '0.82rem', color: 'var(--muted)' }}>
                              No risk rules triggered on this wallet.
                            </p>
                          ) : (
                            <div style={{ display: 'grid', gap: '0.55rem' }}>
                              {selectedWallet.rules.map((r) => (
                                <div key={r.rule_code} className="rule-box" style={{ fontSize: '0.8rem' }}>
                                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                    <strong>{r.title}</strong>
                                    <span className={riskBadgeClass(r.severity)}>+{r.points} pts</span>
                                  </div>
                                  <p style={{ margin: '0.35rem 0', color: 'var(--muted)' }}>{r.description}</p>
                                  <div>
                                    {(r.evidence_tx_hashes || []).map((h) => (
                                      <button
                                        key={h}
                                        type="button"
                                        className="tx-chip"
                                        onClick={() => openTxByHash(h)}
                                      >
                                        {h.slice(0, 14)}...
                                      </button>
                                    ))}
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      </>
                    ) : (
                      <p>Select any wallet node on the graph to inspect its risk breakdown.</p>
                    )}
                  </aside>
                </div>
              </div>
            </div>

            {/* TAB 2: EXPLAINABLE FLAGS & CASE MANAGEMENT */}
            <div role="tabpanel" aria-labelledby="tab-flags" hidden={activeTab !== 'flags'}>
              <div className="panel-inner">
                <p style={{ marginTop: 0, fontSize: '0.86rem', color: 'var(--muted)' }}>
                  Each warning sign below explains why the wallet was flagged and links directly to supporting transaction IDs.
                  Investigators can triage flags as <strong>Confirmed</strong> or <strong>False Alarm</strong> (recorded in the audit log).
                </p>
                <div style={{ display: 'grid', gap: '0.75rem' }}>
                  {bundle.flags.map((fl) => (
                    <div key={fl.id} className="rule-box" style={{ display: 'grid', gap: '0.45rem' }}>
                      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
                          <span className={riskBadgeClass(fl.severity)}>{fl.severity} · +{fl.points} pts</span>
                          <strong>{fl.title}</strong>
                          <span className="mono" style={{ fontSize: '0.78rem', color: 'var(--muted)' }}>
                            ({fl.wallet_address})
                          </span>
                        </div>
                        <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
                          <button
                            type="button"
                            className={`btn btn-sm ${fl.disposition === 'worth_investigating' ? 'btn-primary' : ''}`}
                            onClick={() => handleDispositionChange(fl.id, 'worth_investigating')}
                          >
                            <AlertTriangle size={13} aria-hidden="true" />
                            Worth Investigating
                          </button>
                          <button
                            type="button"
                            className={`btn btn-sm ${fl.disposition === 'confirmed' ? 'btn-primary' : ''}`}
                            onClick={() => handleDispositionChange(fl.id, 'confirmed')}
                          >
                            <CheckCircle2 size={13} aria-hidden="true" />
                            Confirmed
                          </button>
                          <button
                            type="button"
                            className={`btn btn-sm ${fl.disposition === 'false_alarm' ? 'btn-primary' : ''}`}
                            onClick={() => handleDispositionChange(fl.id, 'false_alarm')}
                          >
                            <XCircle size={13} aria-hidden="true" />
                            False Alarm
                          </button>
                        </div>
                      </div>
                      <p style={{ margin: 0, fontSize: '0.86rem' }}>{fl.description}</p>
                      <div>
                        <span style={{ fontSize: '0.78rem', color: 'var(--muted)', marginRight: '0.35rem' }}>
                          Evidence Tx IDs:
                        </span>
                        {(fl.evidence_tx_hashes || []).map((h) => (
                          <button key={h} type="button" className="tx-chip" onClick={() => openTxByHash(h)}>
                            {h.slice(0, 16)}...
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* TAB 3: TIMELINE REPLAY */}
            <div role="tabpanel" aria-labelledby="tab-timeline" hidden={activeTab !== 'timeline'}>
              <div className="panel-inner">
                <div className="rule-box" style={{ marginBottom: '1rem' }}>
                  <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: '0.75rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => setIsPlaying((p) => !p)}
                      >
                        {isPlaying ? <Pause size={16} aria-hidden="true" /> : <Play size={16} aria-hidden="true" />}
                        {isPlaying ? 'Pause Replay' : 'Play Money Trail'}
                      </button>
                      <button
                        type="button"
                        className="btn"
                        onClick={() => {
                          setIsPlaying(false)
                          setTimelineIdx(0)
                        }}
                      >
                        Reset
                      </button>
                    </div>
                    <div style={{ fontSize: '0.86rem' }}>
                      Step <strong>{timelineIdx + 1}</strong> of <strong>{bundle.transactions.length}</strong>
                    </div>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={Math.max(0, bundle.transactions.length - 1)}
                    value={timelineIdx}
                    aria-label="Timeline step scrubber"
                    onChange={(e) => {
                      setIsPlaying(false)
                      setTimelineIdx(Number(e.target.value))
                    }}
                    style={{ width: '100%', marginTop: '0.8rem' }}
                  />
                </div>

                {activeTimelineTx && (
                  <div className="rule-box" style={{ borderColor: 'var(--brand)', marginBottom: '1rem' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem' }}>
                      <strong>Active Transfer: {formatUtc(activeTimelineTx.tx_timestamp)}</strong>
                      <span className="badge badge-medium">
                        {activeTimelineTx.value_eth} ETH · Hop {activeTimelineTx.hop_depth}
                      </span>
                    </div>
                    <div className="mono" style={{ marginTop: '0.45rem', fontSize: '0.84rem' }}>
                      {activeTimelineTx.from_address} &nbsp;→&nbsp; {activeTimelineTx.to_address}
                    </div>
                    <div style={{ marginTop: '0.45rem', display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
                      <button type="button" className="tx-chip" onClick={() => setInspectedTx(activeTimelineTx)}>
                        Inspect {activeTimelineTx.tx_hash}
                      </button>
                      {activeTimelineTx.is_anomaly && (
                        <span className="badge badge-high">{activeTimelineTx.anomaly_reason}</span>
                      )}
                    </div>
                  </div>
                )}

                <MoneyTrailGraph
                  wallets={bundle.wallets}
                  edges={bundle.edges}
                  seedAddress={bundle.case.seed_address}
                  selectedWallet={selectedWallet}
                  onSelectWallet={setSelectedWallet}
                  highlightPath={null}
                  activeTimelineTx={activeTimelineTx}
                  onTraceFromWallet={handleTraceFromWallet}
                />
              </div>
            </div>

            {/* TAB 4: SORTABLE TRANSACTIONS TABLE */}
            <div role="tabpanel" aria-labelledby="tab-transactions" hidden={activeTab !== 'transactions'}>
              <div className="panel-inner">
                <TransactionsTable
                  transactions={bundle.transactions}
                  onInspectTx={(tx) => setInspectedTx(tx)}
                />
              </div>
            </div>

            {/* TAB 5: AI CASE SUMMARY, NOTES & AUDIT LOG */}
            <div role="tabpanel" aria-labelledby="tab-brief" hidden={activeTab !== 'brief'}>
              <div className="panel-inner" style={{ display: 'grid', gap: '1rem' }}>
                <div className="rule-box">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.6rem' }}>
                    <h2 style={{ margin: 0, fontSize: '1rem', display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                      <Sparkles size={17} aria-hidden="true" />
                      AI Case Summary (Every Claim Linked to Tx ID)
                    </h2>
                    <button type="button" className="btn btn-sm" onClick={handleRegenerateSummary}>
                      <RefreshCw size={13} aria-hidden="true" />
                      Regenerate Brief
                    </button>
                  </div>
                  <div style={{ whiteSpace: 'pre-wrap', fontSize: '0.88rem', lineHeight: 1.65 }}>
                    {renderCitedSummary(bundle.case.ai_summary)}
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '1rem' }}>
                  <div className="rule-box">
                    <h2 style={{ margin: '0 0 0.65rem', fontSize: '0.96rem' }}>Investigator Case Notes</h2>
                    <form onSubmit={handleAddNote} style={{ display: 'grid', gap: '0.5rem', marginBottom: '0.85rem' }}>
                      <input
                        type="text"
                        className="input"
                        value={noteAuthor}
                        onChange={(e) => setNoteAuthor(e.target.value)}
                        placeholder="Investigator name"
                        aria-label="Investigator name"
                      />
                      <textarea
                        className="input"
                        rows={3}
                        value={noteInput}
                        onChange={(e) => setNoteInput(e.target.value)}
                        placeholder="Record investigative findings, attribution context, or triage rationale..."
                        aria-label="Case note"
                      />
                      <button type="submit" className="btn btn-primary">Save Investigator Note</button>
                    </form>
                    <div style={{ display: 'grid', gap: '0.5rem' }}>
                      {(bundle.notes || []).map((n) => (
                        <div key={n.id} style={{ padding: '0.55rem', borderRadius: '8px', background: 'var(--surface-alt)', fontSize: '0.82rem' }}>
                          <div><strong>{n.author}</strong> <span style={{ color: 'var(--muted)' }}>· {n.created_at}</span></div>
                          <div style={{ marginTop: '0.2rem' }}>{n.note_text}</div>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="rule-box">
                    <h2 style={{ margin: '0 0 0.65rem', fontSize: '0.96rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                      <History size={16} aria-hidden="true" />
                      Evidence Integrity & Audit Trail
                    </h2>
                    {lastExportSha && (
                      <div style={{ marginBottom: '0.65rem', fontSize: '0.78rem', padding: '0.5rem', borderRadius: '8px', background: 'var(--surface-alt)' }}>
                        <strong>Latest Export SHA-256:</strong>{' '}
                        <span className="mono" style={{ wordBreak: 'break-all' }}>{lastExportSha}</span>
                      </div>
                    )}
                    <div style={{ display: 'grid', gap: '0.45rem', maxHeight: '280px', overflowY: 'auto' }}>
                      {(bundle.audit_logs || []).map((log) => (
                        <div key={log.id} style={{ padding: '0.5rem', borderRadius: '8px', background: 'var(--surface-alt)', fontSize: '0.78rem' }}>
                          <div><strong>{log.action}</strong> by {log.actor} · <span style={{ color: 'var(--muted)' }}>{log.created_at}</span></div>
                          <div>{log.details}</div>
                          {log.artifact_sha256 && (
                            <div className="mono" style={{ color: 'var(--brand)', wordBreak: 'break-all' }}>
                              SHA-256: {log.artifact_sha256}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </main>
        </>
      )}

      <EvidenceDialog
        tx={inspectedTx}
        flags={bundle?.flags || []}
        onClose={() => setInspectedTx(null)}
      />
    </div>
  )
}
