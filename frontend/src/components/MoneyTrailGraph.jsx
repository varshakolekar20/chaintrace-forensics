import React, { useMemo, useRef, useState } from 'react'
import { GitFork, RotateCcw, ZoomIn, ZoomOut } from 'lucide-react'

function shortAddr(addr) {
  if (!addr) return ''
  return `${addr.slice(0, 6)}..${addr.slice(-4)}`
}

function nodeStrokeColor(wallet, seedAddress) {
  if (wallet.address === seedAddress) return '#38bdf8'
  if (wallet.is_known_scam) return '#ef4444'
  if (wallet.risk_score >= 50) return '#f59e0b'
  if (wallet.risk_score >= 25) return '#eab308'
  return '#64748b'
}

export default function MoneyTrailGraph({
  wallets,
  edges,
  seedAddress,
  selectedWallet,
  onSelectWallet,
  highlightPath,
  activeTimelineTx,
  onTraceFromWallet,
}) {
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const dragRef = useRef(null)

  const walletMap = useMemo(() => {
    const m = new Map()
    wallets.forEach((w) => m.set(w.address, w))
    return m
  }, [wallets])

  const highlightedEdgeSet = useMemo(() => {
    const set = new Set()
    if (highlightPath?.nodes?.length > 1) {
      for (let i = 0; i < highlightPath.nodes.length - 1; i++) {
        set.add(`${highlightPath.nodes[i]}->${highlightPath.nodes[i + 1]}`)
      }
    }
    return set
  }, [highlightPath])

  const highlightedNodeSet = useMemo(() => {
    return new Set(highlightPath?.nodes || [])
  }, [highlightPath])

  const handlePointerDown = (e) => {
    if (e.target.closest('[data-node]')) return
    dragRef.current = { x: e.clientX - pan.x, y: e.clientY - pan.y }
  }

  const handlePointerMove = (e) => {
    if (!dragRef.current) return
    setPan({ x: e.clientX - dragRef.current.x, y: e.clientY - dragRef.current.y })
  }

  const handlePointerUp = () => {
    dragRef.current = null
  }

  return (
    <div className="graph-stage">
      <div className="graph-toolbar">
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.6rem', alignItems: 'center', fontSize: '0.78rem' }}>
          <span><strong>Legend:</strong></span>
          <span className="badge badge-medium">● Seed</span>
          <span className="badge badge-critical">▲ Known Scam</span>
          <span className="badge badge-high">◆ High Risk</span>
          <span className="badge badge-low">○ Normal</span>
        </div>
        <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
          {selectedWallet && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onTraceFromWallet(selectedWallet.address)}
              title="Trace 1-4 hop downstream money paths from selected wallet"
            >
              <GitFork size={14} aria-hidden="true" />
              Trace 4 Hops
            </button>
          )}
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setZoom((z) => Math.min(2.2, +(z + 0.2).toFixed(2)))}
            aria-label="Zoom in graph"
          >
            <ZoomIn size={14} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.2).toFixed(2)))}
            aria-label="Zoom out graph"
          >
            <ZoomOut size={14} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              setZoom(1)
              setPan({ x: 0, y: 0 })
            }}
            aria-label="Reset graph view"
          >
            <RotateCcw size={14} aria-hidden="true" />
          </button>
        </div>
      </div>

      <svg
        className="svg-viewport"
        viewBox="0 0 1060 580"
        role="img"
        aria-label="Directed cryptocurrency money trail graph showing wallet relationships and ETH flows"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={handlePointerUp}
      >
        <defs>
          <marker id="arrow-normal" viewBox="0 0 10 10" refX="26" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" />
          </marker>
          <marker id="arrow-trace" viewBox="0 0 10 10" refX="26" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#38bdf8" />
          </marker>
          <marker id="arrow-scam" viewBox="0 0 10 10" refX="26" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#ef4444" />
          </marker>
        </defs>

        <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`}>
          {edges.map((edge) => {
            const src = walletMap.get(edge.source)
            const dst = walletMap.get(edge.target)
            if (!src || !dst) return null

            const key = `${edge.source}->${edge.target}`
            const isActiveTimeline =
              activeTimelineTx &&
              activeTimelineTx.from_address === edge.source &&
              activeTimelineTx.to_address === edge.target
            const isTraced = highlightedEdgeSet.has(key)
            const isScamEdge = dst.is_known_scam || src.is_known_scam

            const dx = dst.x - src.x
            const dy = dst.y - src.y
            const dist = Math.hypot(dx, dy) || 1
            // Subtle curve offset so reverse edges don't collide
            const nx = -dy / dist
            const ny = dx / dist
            const curve = 24
            const cx = (src.x + dst.x) / 2 + nx * curve
            const cy = (src.y + dst.y) / 2 + ny * curve

            const stroke = isActiveTimeline
              ? '#fbbf24'
              : isTraced
              ? '#38bdf8'
              : isScamEdge
              ? '#ef4444'
              : '#64748b'
            const strokeWidth = isActiveTimeline ? 4 : isTraced ? 3.2 : Math.min(3.5, 1.3 + Math.log1p(edge.total_eth) * 0.45)
            const opacity =
              highlightPath && !isTraced && !isActiveTimeline ? 0.25 : 0.88

            return (
              <g key={key} opacity={opacity}>
                <path
                  d={`M ${src.x} ${src.y} Q ${cx} ${cy} ${dst.x} ${dst.y}`}
                  fill="none"
                  stroke={stroke}
                  strokeWidth={strokeWidth}
                  strokeDasharray={isActiveTimeline ? '6 4' : undefined}
                  markerEnd={
                    isTraced || isActiveTimeline
                      ? 'url(#arrow-trace)'
                      : isScamEdge
                      ? 'url(#arrow-scam)'
                      : 'url(#arrow-normal)'
                  }
                />
                <g transform={`translate(${(src.x + 2 * cx + dst.x) / 4}, ${(src.y + 2 * cy + dst.y) / 4})`}>
                  <rect
                    x="-32"
                    y="-10"
                    width="64"
                    height="18"
                    rx="5"
                    fill="#0f172a"
                    stroke={stroke}
                    strokeWidth="0.9"
                  />
                  <text
                    textAnchor="middle"
                    dominantBaseline="central"
                    fill="#f8fafc"
                    fontSize="10"
                    fontFamily="JetBrains Mono, monospace"
                  >
                    {edge.total_eth.toFixed(2)} ETH
                  </text>
                </g>
              </g>
            )
          })}

          {wallets.map((w) => {
            const isSelected = selectedWallet?.address === w.address
            const isSeed = w.address === seedAddress
            const isTimelineEndpoint =
              activeTimelineTx &&
              (activeTimelineTx.from_address === w.address || activeTimelineTx.to_address === w.address)
            const isHighlighted = highlightedNodeSet.has(w.address)
            const dimmed = highlightPath && !isHighlighted && !isTimelineEndpoint
            const color = nodeStrokeColor(w, seedAddress)

            return (
              <g
                key={w.address}
                data-node="true"
                transform={`translate(${w.x}, ${w.y})`}
                opacity={dimmed ? 0.35 : 1}
                style={{ cursor: 'pointer' }}
                onClick={() => onSelectWallet(w)}
                role="button"
                tabIndex={0}
                aria-label={`${w.label}, risk score ${w.risk_score} out of 100`}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    onSelectWallet(w)
                  }
                }}
              >
                {(isSelected || isTimelineEndpoint) && (
                  <circle
                    r="28"
                    fill="none"
                    stroke={isTimelineEndpoint ? '#fbbf24' : '#38bdf8'}
                    strokeWidth="2.5"
                    strokeDasharray="4 3"
                  />
                )}
                <circle
                  r={isSeed ? 22 : 19}
                  fill="#0f172a"
                  stroke={color}
                  strokeWidth={isSelected ? 3.5 : 2.5}
                />
                <text
                  y="-1"
                  textAnchor="middle"
                  dominantBaseline="central"
                  fill="#f8fafc"
                  fontSize="11"
                  fontWeight="700"
                >
                  {w.risk_score}
                </text>
                <text
                  y="32"
                  textAnchor="middle"
                  fill="currentColor"
                  fontSize="10.5"
                  fontWeight="700"
                  fontFamily="JetBrains Mono, monospace"
                >
                  {shortAddr(w.address)}
                </text>
                <text
                  y="45"
                  textAnchor="middle"
                  fill="#94a3b8"
                  fontSize="9.5"
                >
                  {w.label?.replace('[DEMO] ', '').slice(0, 22)}
                </text>
              </g>
            )
          })}
        </g>
      </svg>
    </div>
  )
}
