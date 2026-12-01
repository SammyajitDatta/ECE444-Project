import { useState } from 'react'

export default function AiDocumentImport({ label, action, importFile, disabled = false, onBusy, allowUrl = false, allowProfileReplacement = false }) {
  const [source, setSource] = useState('file')
  const [url, setUrl] = useState('')
  const [file, setFile] = useState(null)
  const [replace, setReplace] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    if (busy || disabled || (source === 'file' ? !file : !url.trim())) return
    const form = event.currentTarget
    const data = new FormData()
    if (source === 'file') data.set('file', file)
    if (allowProfileReplacement && replace) {
      const warning = 'Replace all profile sections with this resume?\n\nYour headshot and Basic information will be kept. All other sections, including skills, experience, education, and projects, will be rebuilt from the file. Entries missing from the resume will be removed. This cannot be undone.'
      if (!window.confirm(warning)) return
      data.set('mode', 'replace')
    }
    setBusy(true)
    onBusy?.(true)
    setError('')
    try {
      await importFile(source === 'url' ? { url: url.trim() } : data)
      setUrl('')
      form.reset()
      setFile(null)
      setReplace(false)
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
    {allowProfileReplacement && <label className="replace-profile-option wide">
      <input type="checkbox" checked={replace} disabled={disabled || busy} onChange={event => setReplace(event.target.checked)} />
      Replace all profile sections from this resume
    </label>}
    {error && <p role="alert">{error}</p>}
  </form>
}
