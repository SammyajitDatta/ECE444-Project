import { useEffect, useRef, useState } from 'react'

function AttachmentDialog({ api, onPick, onClose }) {
  const dialog = useRef(null)
  const [query, setQuery] = useState('')
  const [docs, setDocs] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const element = dialog.current
    element.showModal()
    return () => element.close()
  }, [])
  useEffect(() => {
    let active = true
    api('/documents?type=resume').then(items => { if (active) setDocs(items) })
      .catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [api])
  const matches = docs?.filter(doc => [doc.title, doc.original_filename].some(value =>
    value?.toLowerCase().includes(query.trim().toLowerCase())))
  return <dialog ref={dialog} className="attachment-dialog" aria-labelledby="attachment-dialog-title"
    onCancel={e => { e.preventDefault(); onClose() }}>
    <h2 id="attachment-dialog-title">Select saved résumé</h2>
      <input autoFocus type="search" aria-label="Search saved documents" placeholder="Search by title or filename" value={query}
        onChange={e => setQuery(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') e.preventDefault() }}/>
      {error ? <p role="alert">{error}</p> : !docs ? <p role="status">Loading documents…</p> :
        matches.length ? <ul>{matches.map(doc => <li key={doc.id}><button type="button" onClick={() => onPick(doc)}>
          <strong>{doc.title}</strong><small>{doc.original_filename}</small></button></li>)}</ul> :
        <p>{query ? 'No matching documents.' : 'No saved documents of this type.'}</p>}
    <button type="button" onClick={onClose}>Cancel</button>
  </dialog>
}

export default function ApplicationDocuments({ documents = [], applicationId, draftId, pending, busy, api, onCleared, onClearing }) {
  const [selected, setSelected] = useState(null)
  const [fileName, setFileName] = useState('')
  const [choosing, setChoosing] = useState(false)
  const [error, setError] = useState('')
  const input = useRef(null)
  const doc = selected || documents.find(item => item.document_type === 'resume')
  const builder = doc?.source_resume_id || (!doc && draftId)

  async function clear() {
    setError('')
    if (selected || fileName) {
      if (input.current) input.current.value = ''
      setFileName('')
      setSelected(null)
      return
    }
    onClearing(true)
    try {
      const updated = await api('/applications/' + applicationId + '/attachments/resume', 'DELETE', { document_id: doc.id })
      onCleared(updated)
    } catch (err) { setError(err.message) }
    finally { onClearing(false) }
  }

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
  return <section aria-label="Application resume" className="attachment-section">
    <div className="attachment-heading"><h2>Résumé</h2><small>Optional PDF · up to 20 MiB</small></div>
    <div className="attachment-slot">
      {doc && <button type="button" className="attachment-name" onClick={() => download(doc)}>{doc.title || doc.original_filename}</button>}
      {fileName && <small>{fileName}</small>}
      {selected && <input type="hidden" name="resume_document_id" value={selected.id}/>}
      <div className="attachment-actions">
        <label className="file-action" hidden={Boolean(doc || fileName)}>Upload PDF
          <input ref={input} type="file" name="resume" aria-label="Upload résumé PDF" accept=".pdf,application/pdf" disabled={busy || Boolean(doc)}
            onChange={event => setFileName(event.target.files[0]?.name || '')}/>
        </label>
        {doc || fileName
          ? <button type="button" disabled={busy} onClick={clear}>Clear</button>
          : <button type="button" disabled={busy} onClick={() => setChoosing(true)}>Select saved</button>}
        {!selected && !fileName && (builder || (pending && !doc)) &&
          <button type="submit" value="resume" disabled={busy}>{builder ? 'Open résumé draft' : 'Generate tailored résumé'}</button>}
      </div>
    </div>
    {error && <p role="alert">{error}</p>}
    {choosing && <AttachmentDialog api={api} onClose={() => setChoosing(false)}
      onPick={item => { setSelected(item); setChoosing(false) }}/>}
  </section>
}
