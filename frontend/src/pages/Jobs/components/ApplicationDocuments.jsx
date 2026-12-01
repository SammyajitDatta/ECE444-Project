import { useEffect, useRef, useState } from 'react'

export const documentTypes = { resume: 'Resume', cover_letter: 'Cover letter', transcript: 'Transcript' }

function AttachmentDialog({ mode, kind, api, busy, onPick, onClear, onClose }) {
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
    if (mode !== 'select') return
    let active = true
    api('/documents?type=' + kind).then(items => { if (active) setDocs(items) })
      .catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [api, kind, mode])
  const matches = docs?.filter(doc => [doc.title, doc.original_filename].some(value =>
    value?.toLowerCase().includes(query.trim().toLowerCase())))
  return <dialog ref={dialog} className="attachment-dialog" aria-labelledby="attachment-dialog-title"
    onCancel={e => { e.preventDefault(); if (!busy) onClose() }}>
    <h2 id="attachment-dialog-title">{mode === 'select' ? 'Select saved ' + documentTypes[kind].toLowerCase() : 'Clear resume attachment?'}</h2>
    {mode === 'select' ? <>
      <input autoFocus type="search" aria-label="Search saved documents" placeholder="Search by title or filename" value={query}
        onChange={e => setQuery(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') e.preventDefault() }}/>
      {error ? <p role="alert">{error}</p> : !docs ? <p role="status">Loading documents…</p> :
        matches.length ? <ul>{matches.map(doc => <li key={doc.id}><button type="button" onClick={() => onPick(doc)}>
          <strong>{doc.title}</strong><small>{doc.original_filename}</small></button></li>)}</ul> :
        <p>{query ? 'No matching documents.' : 'No saved documents of this type.'}</p>}
    </> : <><p>Keep the editable resume in Your resumes, or delete it and remove its builder links everywhere. Exported PDFs stay in Documents.</p>
      <div className="attachment-actions"><button disabled={busy} type="button" onClick={() => onClear(false)}>Unlink and keep builder</button>
      <button disabled={busy} type="button" className="remove-action" onClick={() => onClear(true)}>Delete builder</button></div></>}
    <button disabled={busy} type="button" onClick={onClose}>Cancel</button>
  </dialog>
}

export default function ApplicationDocuments({ documents = [], draftId, applicationId, pending, busy, api, onCleared, onClearing }) {
  const [selected, setSelected] = useState({})
  const [files, setFiles] = useState({})
  const [modal, setModal] = useState(null)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const inputs = useRef({})
  async function clear(kind, doc, builder, deleteBuilder = false) {
    setError('')
    if (files[kind] || selected[kind]) {
      if (inputs.current[kind]) inputs.current[kind].value = ''
      setFiles(old => ({...old, [kind]: null}))
      setSelected(old => ({...old, [kind]: null}))
      return
    }
    setWorking(true)
    onClearing?.(true)
    try {
      const updated = await api('/applications/' + applicationId + '/attachments/' + kind, 'DELETE', {
        document_id: doc?.id ?? null, builder_id: builder ?? null, delete_builder: deleteBuilder,
      })
      onCleared?.(updated)
    } catch (err) { setError(err.message) }
    finally { setModal(null); setWorking(false); onClearing?.(false) }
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
  return <section aria-label="Application documents" className="attachment-section">
    <div className="attachment-heading"><h2>Documents</h2><small>Optional PDFs · 20 MiB each</small></div>
    <div className="attachment-row">{Object.entries(documentTypes).map(([kind, title]) => {
      const doc = selected[kind] || documents.find(item => item.document_type === kind)
      const builder = doc?.source_resume_id || (kind === 'resume' && !doc ? draftId : null)
      const name = files[kind] || doc?.title || doc?.original_filename || (builder && 'Resume draft')
      const disabled = busy || working
      return <div className="attachment-slot" key={kind}><strong>{title}</strong>
        {doc ? <button type="button" className="attachment-name" title={name} onClick={() => download(doc)}>{name}</button> : name && <small>{name}</small>}
        {selected[kind] && <input type="hidden" name={kind+'_document_id'} value={selected[kind].id}/>}
        <div className="attachment-actions"><label hidden={!!name} className="attachment-picker">
          <input ref={el=>{inputs.current[kind]=el}} type="file" name={kind} disabled={disabled || !!doc || !!builder} aria-label={'Upload '+title}
            accept=".pdf,application/pdf" onChange={e=>setFiles(old=>({...old,[kind]:e.target.files[0]?.name}))}/>
          ↑ Upload PDF</label>
          {name ? <button type="button" disabled={disabled} onClick={()=>{
            if (builder && !selected[kind]) setModal({mode:'clear',kind,doc,builder})
            else clear(kind,doc,builder)
          }}>Clear</button> : <button type="button" disabled={disabled} onClick={()=>setModal({mode:'select',kind})}>Select saved</button>}
          {kind==='resume' && (builder || (pending && !name)) && <button type="submit" value="generate" disabled={disabled}
            data-builder={builder || ''}>{builder ? 'Open builder' : 'Generate resume'}</button>}
        </div></div>
    })}</div>
    {error && <p role="alert">{error}</p>}
    {modal && <AttachmentDialog {...modal} api={api} busy={working} onClose={()=>setModal(null)}
      onPick={doc=>{setSelected(old=>({...old,[modal.kind]:doc}));setModal(null)}}
      onClear={remove=>clear(modal.kind,modal.doc,modal.builder,remove)}/>}
  </section>
}
