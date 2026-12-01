import { useEffect, useMemo, useState } from 'react'
import { NavLink, Navigate, useParams } from 'react-router'
import { profileClient } from '../../api/profile.js'
import ProfileHeadshot from './components/ProfileHeadshot.jsx'
import EntryForm from './components/EntryForm.jsx'
import AiDocumentImport from '../../components/AiDocumentImport.jsx'
import { sections } from './sections.js'
import './profile.css'

function EntryDetails({ item, profile }) {
  const labels = [
    ...(item.courses ?? []).map(course => [course.code, course.name].filter(Boolean).join(' · ') || 'Untitled course'),
    ...(item.education_ids ?? []).map(id => {
      const education = profile.educations.find(entry => entry.id === id)
      return education?.institution || education?.degree || 'Education #' + id
    }),
    ...(item.competition_ids ?? []).map(id => profile.competitions.find(entry => entry.id === id)?.name || 'Competition #' + id),
  ]
  return <>
    {item.lines?.length > 0 && <ul className="saved-bullets">{item.lines.map(line => <li key={line.id}>{line.content}</li>)}</ul>}
    {labels.length > 0 && <ul className="related-tags" aria-label={item.courses ? 'Courses' : 'Linked entries'}>
      {labels.map((label, index) => <li key={index}>{label}</li>)}
    </ul>}
  </>
}

function SectionEditor({ section, profile, save, remove, children }) {
  const [editing, setEditing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const { label, singular, fields } = sections[section]
  const basic = section === 'basics'
  const items = basic ? [] : profile[section]
  function edit(value) { setEditing(value); setDeleting(null); setError(''); setMessage('') }
  async function submit(values) {
    await save(section, editing?.id, values)
    setEditing(null)
    setRevision(n => n + 1)
    setMessage('Changes saved.')
  }
  async function confirmDelete(id) {
    setBusy(true)
    try { await remove(section, id); setDeleting(null); setMessage('Entry removed.') }
    catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }
  const formOpen = basic || editing !== null
  return <section className="editor-card">
    <div className="section-heading"><h2>{label}</h2>{!formOpen && <button className="primary-action" onClick={() => edit({})}>+ Add {singular}</button>}</div>
    {children}
    {message && <p className="success" role="status">{message}</p>}
    {error && <p className="auth-error" role="alert">{error}</p>}
    {formOpen ? <>
      {!basic && <h3>{editing.id ? 'Edit' : 'New'} {singular}</h3>}
      <EntryForm profile={profile} key={revision} section={section} original={basic ? profile : editing.id ? editing : null} onSave={submit} onCancel={basic ? null : () => edit(null)} />
    </> : items.length ? <ul className={section === 'skills' ? 'entry-list skill-list' : 'entry-list'}>{items.map(item => {
      const title = item[fields[0]] || item.url || 'Untitled ' + singular
      const detail = item[fields[1]]
      return <li key={item.id}><div><strong>{title}</strong>{typeof detail === 'string' && detail !== title && <small>{detail}</small>}<EntryDetails item={item} profile={profile} /></div>
        {deleting === item.id ? <div className="entry-controls"><span>Remove this entry?</span><button disabled={busy} onClick={() => confirmDelete(item.id)}>Remove</button><button disabled={busy} onClick={() => setDeleting(null)}>Cancel</button></div> :
        <div className="entry-controls"><button onClick={() => edit(item)}>Edit</button><button onClick={() => { setDeleting(item.id); setError(''); setMessage('') }}>Delete</button></div>}
      </li>
    })}</ul> : <div className="empty-state">No entries yet. Add your first {singular}.</div>}
  </section>
}

export default function ProfilePage({ token, onUserChange, onExpired }) {
  const { section = 'basics' } = useParams()
  const api = useMemo(() => profileClient(token), [token])
  const [profile, setProfile] = useState(null)
  const [importVersion, setImportVersion] = useState(0)
  const [importMessage, setImportMessage] = useState('')
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    api().then(data => { if (active) setProfile(data) }, err => {
      if (active) { if (err.status === 401) onExpired(); else setError(err.message) }
    })
    return () => { active = false }
  }, [api, attempt, onExpired])
  async function mutate(...args) {
    try { return await api(...args) }
    catch (err) { if (err.status === 401) onExpired(); throw err }
  }
  async function save(name, id, body) {
    if (name === 'basics') {
      const updated = await mutate('', 'PATCH', body)
      setProfile(updated); onUserChange(updated)
      return
    }
    const row = await mutate('/' + name + (id ? '/' + id : ''), id ? 'PATCH' : 'POST', body)
    setProfile(prev => ({ ...prev, [name]: id ? prev[name].map(item => item.id === id ? row : item) : [...prev[name], row] }))
  }
  async function remove(name, id) {
    await mutate('/' + name + '/' + id, 'DELETE')
    setProfile(prev => {
      const next = { ...prev, [name]: prev[name].filter(item => item.id !== id) }
      const link = { educations: 'education_ids', competitions: 'competition_ids' }[name]
      if (link) next.awards = prev.awards.map(award => ({ ...award, [link]: award[link].filter(target => target !== id) }))
      return next
    })
  }
  if (!Object.hasOwn(sections, section)) return <Navigate to="/profile" replace />
  return <main className="workspace"><h1>Your profile</h1>
    <details className="editor-card profile-import"><summary>Upload existing resume or master resume</summary>
    <AiDocumentImport label="Resume file" action="Fill profile" disabled={!profile} allowProfileReplacement
      onBusy={busy => { if (busy) setImportMessage('') }}
      importFile={async data => {
        const result = await mutate('/import', 'POST', data)
        setProfile(result.profile)
        onUserChange(result.profile)
        setImportVersion(v => v + 1)
        setImportMessage(data.get('mode') === 'replace' ? 'Profile sections replaced from your resume.' : result.changes.length
          ? 'Profile updated.'
          : 'Your profile already includes these details.')
      }}/>
    {importMessage && <small role="status">{importMessage}</small>}</details>
    <div className="profile-layout"><nav className="section-nav" aria-label="Profile sections">{Object.entries(sections).map(([key, { label }]) =>
      <NavLink key={key} end to={key === 'basics' ? '/profile' : '/profile/' + key}>{label}</NavLink>
    )}</nav>
    {profile ? <SectionEditor key={section + importVersion} section={section} profile={profile} save={save} remove={remove}>
      {section === 'basics' && <ProfileHeadshot api={api} photoKey={profile.headshot_key}
        onChange={headshot_key => setProfile(prev => ({ ...prev, headshot_key }))} />}
    </SectionEditor> :
      error ? <div role="alert">{error} <button onClick={() => { setError(''); setAttempt(n => n + 1) }}>Try again</button></div> : <p role="status">Loading profile…</p>}
    </div></main>
}
