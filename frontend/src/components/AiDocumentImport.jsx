import { useState } from 'react'

export default function AiDocumentImport({ label, action, importFile, disabled = false, onBusy, allowUrl = false }) {
  const [source, setSource] = useState('file')
  const [url, setUrl] = useState('')
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    if (busy || disabled || (source === 'file' ? !file : !url.trim())) return
    const form = event.currentTarget
    const data = new FormData()
    if (source === 'file') data.set('file', file)
    setBusy(true)
    onBusy?.(true)
    setError('')
    try {
      await importFile(source === 'url' ? { url: url.trim() } : data)
      setUrl('')
      form.reset()
      setFile(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
      onBusy?.(false)
    }
  }

  return <form onSubmit={submit} className="editor-fields document-import">
    {allowUrl && <label>Import from <select value={source} disabled={disabled || busy}
      onChange={event => { setSource(event.target.value); setFile(null); setError('') }}>
      <option value="file">Saved file</option><option value="url">Public job link</option>
    </select></label>}
    {source === 'url' ? <label>Public job link <input required type="url" value={url}
      disabled={disabled || busy} onChange={event => setUrl(event.target.value)} /></label> : <label>{label} <input type="file" accept=".html,.htm,.txt,.pdf" disabled={disabled || busy}
      onChange={event => setFile(event.target.files[0] || null)} /></label>}
    <button disabled={disabled || busy || (source === 'file' ? !file : !url.trim())}>{busy ? 'Processing…' : action}</button>
    {error && <p role="alert">{error}</p>}
  </form>
}
