import React, { useMemo, useState } from 'react'
import { AlertTriangle } from 'lucide-react'

const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' })

function formatUtc(ts) {
  return new Date(ts * 1000).toISOString().replace('T', ' ').slice(0, 19) + ' UTC'
}

export default function TransactionsTable({ transactions, onInspectTx }) {
  const [sortCol, setSortCol] = useState('tx_timestamp')
  const [sortDir, setSortDir] = useState('ascending')
  const [statusMsg, setStatusMsg] = useState('')

  const toggleSort = (colKey, label) => {
    const nextDir =
      sortCol === colKey && sortDir === 'ascending' ? 'descending' : 'ascending'
    setSortCol(colKey)
    setSortDir(nextDir)
    setStatusMsg(`Sorted by ${label}, ${nextDir}, ${transactions.length} rows`)
  }

  const sortedTxs = useMemo(() => {
    const factor = sortDir === 'ascending' ? 1 : -1
    return [...transactions].sort((a, b) => {
      if (sortCol === 'tx_timestamp' || sortCol === 'value_eth' || sortCol === 'hop_depth') {
        return factor * (Number(a[sortCol]) - Number(b[sortCol]))
      }
      return factor * collator.compare(String(a[sortCol] || ''), String(b[sortCol] || ''))
    })
  }, [transactions, sortCol, sortDir])

  const columns = [
    { key: 'tx_hash', label: 'Transaction ID', type: 'text' },
    { key: 'tx_timestamp', label: 'Timestamp (UTC)', type: 'number' },
    { key: 'from_address', label: 'From', type: 'text' },
    { key: 'to_address', label: 'To', type: 'text' },
    { key: 'value_eth', label: 'Value (ETH)', type: 'number' },
    { key: 'hop_depth', label: 'Hop', type: 'number' },
  ]

  return (
    <div>
      <div role="status" className="sr-only">
        {statusMsg}
      </div>

      <div
        tabIndex={0}
        role="region"
        aria-labelledby="tx-table-caption"
        className="table-wrapper scroller"
      >
        <table className="tx-table">
          <caption id="tx-table-caption">
            Collected Blockchain Transactions ({sortedTxs.length} transfers)
          </caption>
          <thead>
            <tr>
              {columns.map((col) => (
                <th
                  key={col.key}
                  scope="col"
                  data-type={col.type}
                  aria-sort={sortCol === col.key ? sortDir : undefined}
                >
                  <button
                    type="button"
                    className="sort-btn"
                    aria-description="Sortable"
                    onClick={() => toggleSort(col.key, col.label)}
                  >
                    <span>{col.label}</span>
                    <span className="sort-icon" aria-hidden="true" />
                  </button>
                </th>
              ))}
              <th scope="col">Signals</th>
            </tr>
          </thead>
          <tbody>
            {sortedTxs.map((tx) => (
              <tr key={tx.tx_hash}>
                <th scope="row">
                  <button
                    type="button"
                    className="tx-chip"
                    onClick={() => onInspectTx(tx)}
                    title={tx.tx_hash}
                  >
                    {tx.tx_hash.slice(0, 14)}...
                  </button>
                </th>
                <td data-value={tx.tx_timestamp}>
                  <time dateTime={new Date(tx.tx_timestamp * 1000).toISOString()}>
                    {formatUtc(tx.tx_timestamp)}
                  </time>
                </td>
                <td className="mono">{tx.from_address.slice(0, 10)}..{tx.from_address.slice(-4)}</td>
                <td className="mono">{tx.to_address.slice(0, 10)}..{tx.to_address.slice(-4)}</td>
                <td data-value={tx.value_eth} className="mono">
                  <strong>{Number(tx.value_eth).toFixed(4)}</strong> ETH
                </td>
                <td data-value={tx.hop_depth}>Hop {tx.hop_depth}</td>
                <td>
                  {tx.is_anomaly ? (
                    <span className="badge badge-high" title={tx.anomaly_reason || ''}>
                      <AlertTriangle size={12} aria-hidden="true" />
                      Anomaly ({tx.anomaly_score})
                    </span>
                  ) : (
                    <span style={{ color: 'var(--muted)', fontSize: '0.78rem' }}>Routine</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
