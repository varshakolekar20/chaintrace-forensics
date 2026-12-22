const BASE = '/api'

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    try {
      const err = await res.json()
      if (err?.detail) msg = err.detail
    } catch {
      // ignore parse failure
    }
    throw new Error(msg)
  }
  return res.json()
}

export const api = {
  health: () => request('/health'),
  listCases: () => request('/cases'),
  getCase: (caseId) => request(`/cases/${encodeURIComponent(caseId)}`),
  analyze: (payload) =>
    request('/analyze', { method: 'POST', body: JSON.stringify(payload) }),
  traceFunds: (caseId, payload) =>
    request(`/cases/${encodeURIComponent(caseId)}/trace`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateFlag: (caseId, flagId, disposition, actor = 'Lead Investigator') =>
    request(`/cases/${encodeURIComponent(caseId)}/flags/${encodeURIComponent(flagId)}`, {
      method: 'PATCH',
      body: JSON.stringify({ disposition, actor }),
    }),
  addNote: (caseId, noteText, author = 'Lead Investigator') =>
    request(`/cases/${encodeURIComponent(caseId)}/notes`, {
      method: 'POST',
      body: JSON.stringify({ note_text: noteText, author }),
    }),
  regenerateSummary: (caseId, actor = 'Lead Investigator') =>
    request(`/cases/${encodeURIComponent(caseId)}/ai-summary`, {
      method: 'POST',
      body: JSON.stringify({ actor }),
    }),
  async downloadExport(caseId, format) {
    const res = await fetch(`${BASE}/cases/${encodeURIComponent(caseId)}/export/${format}`)
    if (!res.ok) throw new Error(`Failed to export ${format.toUpperCase()} report.`)
    const reportSha256 = res.headers.get('X-Report-SHA256') || ''
    const datasetSha256 = res.headers.get('X-Dataset-SHA256') || ''
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${caseId}_forensic_report.${format}`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
    return { reportSha256, datasetSha256 }
  },
}
