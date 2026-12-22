import React, { useEffect, useRef } from 'react'
import { AlertTriangle, X } from 'lucide-react'

export default function EvidenceDialog({ tx, flags, onClose }) {
  const dialogRef = useRef(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return

    if (tx) {
      if (!dialog.open) dialog.showModal()
    } else if (dialog.open) {
      dialog.close()
    }
  }, [tx])

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return

    const handleClose = () => {
      dialog.returnValue = ''
      onClose()
    }
    dialog.addEventListener('close', handleClose)

    // Fallback light dismiss when <dialog closedby="any"> is unsupported
    let pressedOutside = false
    const outside = (e) => {
      const r = dialog.getBoundingClientRect()
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom
    }
    const onPointerDown = (e) => {
      pressedOutside = outside(e)
    }
    const onPointerUp = (e) => {
      if (pressedOutside && outside(e)) dialog.close()
    }

    if (!('closedBy' in HTMLDialogElement.prototype)) {
      dialog.addEventListener('pointerdown', onPointerDown)
      dialog.addEventListener('pointerup', onPointerUp)
    }

    return () => {
      dialog.removeEventListener('close', handleClose)
      dialog.removeEventListener('pointerdown', onPointerDown)
      dialog.removeEventListener('pointerup', onPointerUp)
    }
  }, [onClose])

  const linkedFlags = tx
    ? flags.filter((f) => (f.evidence_tx_hashes || []).includes(tx.tx_hash))
    : []

  return (
    <dialog
      ref={dialogRef}
      className="evidence-dialog"
      aria-labelledby="evidence-dialog-title"
      {...{ closedby: 'any' }}
    >
      {tx && (
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '1rem', marginBottom: '0.85rem' }}>
            <h1 id="evidence-dialog-title" style={{ margin: 0, fontSize: '1.1rem' }}>
              Transaction Evidence Record
            </h1>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => dialogRef.current?.close()}
              aria-label="Close transaction dialog"
              autoFocus
            >
              <X size={16} aria-hidden="true" />
              Close
            </button>
          </div>

          <div className="rule-box" style={{ marginBottom: '0.85rem', fontSize: '0.84rem' }}>
            <div><strong>Tx Hash:</strong> <span className="mono" style={{ wordBreak: 'break-all' }}>{tx.tx_hash}</span></div>
            <div><strong>Timestamp (UTC):</strong> {new Date(tx.tx_timestamp * 1000).toISOString()}</div>
            <div><strong>Block:</strong> #{tx.block_number} &nbsp;|&nbsp; <strong>Hop Depth:</strong> {tx.hop_depth}</div>
            <div><strong>From:</strong> <span className="mono">{tx.from_address}</span></div>
            <div><strong>To:</strong> <span className="mono">{tx.to_address}</span></div>
            <div><strong>Value:</strong> {Number(tx.value_eth).toFixed(6)} ETH &nbsp;|&nbsp; <strong>Gas Price:</strong> {tx.gas_price_gwei} Gwei</div>
          </div>

          {tx.is_anomaly && (
            <div className="rule-box" style={{ borderColor: 'var(--warn)', marginBottom: '0.85rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', color: 'var(--warn)', fontWeight: 700 }}>
                <AlertTriangle size={16} aria-hidden="true" />
                Isolation Forest Anomaly Detected (Score: {tx.anomaly_score})
              </div>
              <p style={{ margin: '0.35rem 0 0', fontSize: '0.84rem' }}>{tx.anomaly_reason}</p>
            </div>
          )}

          <div>
            <h2 style={{ fontSize: '0.92rem', margin: '0 0 0.5rem' }}>
              Linked Forensic Rules ({linkedFlags.length})
            </h2>
            {linkedFlags.length === 0 ? (
              <p style={{ margin: 0, fontSize: '0.84rem', color: 'var(--muted)' }}>
                No warning rules directly cite this transaction.
              </p>
            ) : (
              <div style={{ display: 'grid', gap: '0.5rem' }}>
                {linkedFlags.map((fl) => (
                  <div key={fl.id} className="rule-box" style={{ fontSize: '0.82rem' }}>
                    <strong>{fl.title}</strong> (+{fl.points} pts · {fl.severity})
                    <div style={{ color: 'var(--muted)', marginTop: '0.2rem' }}>{fl.description}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </dialog>
  )
}
