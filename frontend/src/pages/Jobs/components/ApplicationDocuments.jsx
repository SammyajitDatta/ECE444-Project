import { useState } from 'react'

export const documentTypes = { resume: 'Resume', cover_letter: 'Cover letter', transcript: 'Transcript' }

export default function ApplicationDocuments({ documents = [], draftId, pending, busy, form, api }) {
  const [names, setNames] = useState({})
  const [error, setError] = useState('')
  async function download(doc) {
    try {
      setError('')
      const file = await api('/documents/' + doc.id + '/download', 'GET', undefined, true)
      const url = URL.createObjectURL(file)
      const link = document.createElement('a')
      link.href = url
      link.download = doc.original_filename
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) { setError(err.message) }
  }
  return <section aria-label="Application documents" className="attachment-section">
    <div className="attachment-heading"><h2>Documents</h2><small>Optional PDFs · 20 MiB each</small></div>
    <div className="attachment-row">{Object.entries(documentTypes).map(([kind, title]) => {
      const doc = documents.find(item => item.document_type === kind)
      const current = names[kind] || doc?.original_filename
      return <div className="attachment-slot" key={kind}><strong>{title}</strong>
        {current && (doc && !names[kind] ? <button type="button" className="attachment-name" title={current} onClick={() => download(doc)}>{current}</button> : <small title={current}>{current}</small>)}
        <div className="attachment-actions"><label className="attachment-picker">
          <input type="file" form={form} name={kind} disabled={busy} aria-label={'Upload ' + title} accept=".pdf,application/pdf"
            onChange={e => setNames(old => ({ ...old, [kind]: e.target.files[0]?.name }))}/>
          <span aria-hidden="true">↑</span> {current ? 'Replace' : 'Upload PDF'}
        </label>
        {kind === 'resume' && pending && !current && <button form={form} value="generate" disabled={busy}>{draftId ? 'Open draft' : 'Generate resume'}</button>}
        {!names[kind] && doc?.source_resume_id && <button type="submit" value="generate" disabled={busy}>Open builder</button>}
        </div></div>
    })}</div>{error && <p role="alert">{error}</p>}</section>
}
