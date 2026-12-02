import { useEffect, useState } from 'react'

const groups = { hiring: 'HR and recruiting', general: 'Other employees' }
const messageTypes = {
  job_outreach: { label: 'Job outreach', audience: 'HR and recruiting contacts only' },
  coffee_chat: { label: 'Coffee chat', audience: 'Open to everyone at the company' },
}

function searchMessage(result, group) {
  const status = result.status?.[group]
  const label = group === 'hiring' ? 'hiring contact' : 'general contact'
  const saved = result[group].length > 0
  let message
  if (status === 'timed_out') message = `Couldn’t find a ${label} within 30 seconds.`
  else if (status === 'unverified') message = `Couldn’t verify the employer to identify a ${label}.`
  else if (status === 'error') message = 'The contact search did not return results.'
  else if (!saved) message = `Couldn’t find a public ${label} for this posting.`
  return message && message + (saved ? ' Showing previously saved contacts.' : ' You can enter a name below.')
}

function contactUrlKey(href) {
  try {
    const url = new URL(href)
    if (url.hostname === 'www.linkedin.com') url.hostname = 'linkedin.com'
    for (const key of [...url.searchParams.keys()]) {
      if (key.startsWith('utm_') || (url.hostname === 'linkedin.com' && key === 'trk')) url.searchParams.delete(key)
    }
    return url.origin + url.pathname.replace(/\/$/, '') + url.search + url.hash
  } catch { return href }
}

function contactLinks(person) {
  const links = new Map()
  const destinations = [
    ['LinkedIn', person.linkedin], ['Professional website', person.website],
    ['Source', person.source_url], ['Email source', person.email_source_url],
  ]
  for (const [label, href] of destinations) {
    if (!href) continue
    const key = contactUrlKey(href)
    const existing = links.get(key)
    if (!existing) links.set(key, { label, href })
    else if (label === 'Source' || (label === 'Email source' && key !== contactUrlKey(person.source_url))) {
      links.set(key, { label: `${existing.label} (${label.toLowerCase()})`, href })
    }
  }
  return [...links.values()]
}

function ContactFinder({ api, path, row, entry, setEntry }) {
  const [group, setGroup] = useState('hiring')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const result = entry?.outdated || entry?.pending ? null : entry?.result
  const pending = busy || entry?.pending

  useEffect(() => {
    if (!entry?.pending) return
    let active = true
    const timer = setTimeout(async () => {
      try {
        const updated = await api(path)
        if (active) setEntry(updated.contacts)
      } catch (err) {
        if (active) {
          setError(err.message)
          setEntry({ ...entry, pending: false })
        }
      }
    }, 3500)
    return () => { active = false; clearTimeout(timer) }
  }, [api, path, entry, setEntry])

  async function search() {
    setBusy(true)
    setError('')
    try {
      setEntry(await api(path + '/research/contacts', 'POST', {company: row.company, position: row.position}))
    } catch (err) {
      setError(err.message)
      try { setEntry((await api(path)).contacts) }
      catch (refreshError) { setError(refreshError.message) }
    } finally { setBusy(false) }
  }

  function navigateTabs(event) {
    const next = {Home: 'hiring', End: 'general', ArrowLeft: group === 'hiring' ? 'general' : 'hiring',
      ArrowRight: group === 'hiring' ? 'general' : 'hiring'}[event.key]
    if (!next) return
    event.preventDefault()
    setGroup(next)
    event.currentTarget.querySelector('#contact-tab-' + next).focus()
  }

  return <section className="research-box">
    <div className="section-heading"><h2>Find a contact</h2>
      {(!entry?.result || pending) && <button type="button" disabled={pending || !row.company || !row.position} onClick={search}>
        {pending ? 'Searching the web…' : 'Search the web'}
      </button>}
    </div>
    {!entry?.result && <p>Search both groups at {row.company} once, or enter a recipient below.</p>}
    {entry?.outdated && <p role="status">The posting changed after the contact search. Enter a recipient below.</p>}
    {error && <p role="alert" className="auth-error">{error}</p>}
    <div role="tablist" aria-label="Contact groups" className="contact-tabs" onKeyDown={navigateTabs}>
      {Object.entries(groups).map(([key, label]) => <button key={key} type="button" role="tab"
        id={'contact-tab-' + key} aria-selected={key === group} tabIndex={key === group ? 0 : -1}
        aria-controls={'contact-panel-' + key} onClick={() => setGroup(key)}>
        {label}{result && ' (' + result[key].length + ')'}
      </button>)}
    </div>
    {Object.keys(groups).map(key => <div key={key} role="tabpanel" id={'contact-panel-' + key}
      aria-labelledby={'contact-tab-' + key} hidden={key !== group}>
      <p className="contact-guidance">{key === 'hiring'
        ? <><strong>Job outreach or coffee chat.</strong> Ask HR and recruiting contacts about your application or the team.</>
        : <><strong>Coffee chats only.</strong> Ask employees outside HR and recruiting about their work or team.</>}</p>
      {result && <p role="status">{searchMessage(result, key)}</p>}
      {result?.[key].length ? <ul className="outreach-contacts">{result[key].map(person =>
        <li key={person.id}><strong>{person.name}</strong> · {person.title}
          <p>{person.relevance}</p>
          <div className="contact-links">
            {person.email && <a href={'mailto:' + person.email}>{person.email}</a>}
            {contactLinks(person).map(({ label, href }) =>
              <a key={href} href={href} target="_blank" rel="noreferrer">{label}</a>)}
          </div>
        </li>)}</ul> : null}
    </div>)}
  </section>
}

function DraftCard({ api, path, draft, contacts, kind, active, template, setDraft, busy, setBusy, reloadDrafts }) {
  const [choice, setChoice] = useState(null)
  const [customName, setCustomName] = useState(draft?.recipient ?? '')
  const [edit, setEdit] = useState(null)
  const [error, setError] = useState('')
  const matches = contacts.filter(person => person.name === draft?.recipient)
  const selected = choice ?? (matches.length === 1 ? matches[0].id : 'custom')
  const selectedContact = contacts.find(person => person.id === selected)
  const manual = !selectedContact
  const recipientName = manual ? customName.trim() : selectedContact.name
  const recipient = manual ? {recipient: recipientName} : {contact_id: selected}
  const hasNewRecipient = Boolean(recipientName && recipientName !== draft?.recipient)
  const endpoint = path + '/outreach/' + kind

  async function submit(event) {
    event.preventDefault()
    if (busy || (!edit && !hasNewRecipient)) return
    setBusy(true)
    setError('')
    try {
      if (edit) {
        setDraft(await api(endpoint, 'PATCH', {...edit, revision: draft.revision}))
        setEdit(null)
      } else if (draft) {
        setDraft(await api(endpoint + '/recipient', 'PATCH', {...recipient, revision: draft.revision}))
      } else {
        setDraft(await api(template ? endpoint + '/template' : endpoint, 'POST', recipient))
      }
    } catch (err) {
      setError(err.message)
      if (!draft && err.status === 409) {
        try { reloadDrafts((await api(path)).outreach) }
        catch (refreshError) { setError(refreshError.message) }
      }
    }
    finally { setBusy(false) }
  }

  return <section hidden={!active} className="research-box outreach-card">
    <h2>{messageTypes[kind].label}</h2>
    <form onSubmit={submit}>
      {edit ? <>
        <p>To {draft.recipient}</p>
        <label>Subject<input required maxLength={49} value={edit.subject} disabled={busy}
          onChange={e => setEdit({...edit, subject: e.target.value})}/></label>
        <label className="outreach-body">Message<textarea required rows={9} maxLength={12000}
          value={edit.body} disabled={busy} onChange={e => setEdit({...edit, body: e.target.value})}/></label>
        <div className="contact-links"><button className="primary-action" disabled={busy || !edit.subject.trim() || !edit.body.trim()}>
          {busy ? 'Saving…' : 'Save changes'}</button>
          <button type="button" disabled={busy} onClick={() => { setEdit(null); setError('') }}>Cancel</button></div>
      </> : <>
        {contacts.length > 0 && <label>Recipient<select value={manual ? 'custom' : selected} disabled={busy}
          onChange={event => setChoice(event.target.value)}>
          <option value="custom">Enter a name</option>
          {contacts.map(person => <option key={person.id} value={person.id}>{person.name} · {person.title}</option>)}
        </select></label>}
        {manual && <label>{kind === 'job_outreach' ? 'HR or recruiting contact name' : 'Recipient name'}
          <input required maxLength={120} value={customName} disabled={busy} autoComplete="off"
            onChange={event => { setChoice('custom'); setCustomName(event.target.value) }}/>
        </label>}
        {!draft && <small>{template ? 'Your AI draft is saved for the other message type. This template is editable and uses no AI credits.'
          : 'You can generate one AI draft per application.'}</small>}
        {(!draft || hasNewRecipient) && <button className="primary-action" disabled={busy || !hasNewRecipient}>
          {draft ? (busy ? 'Updating…' : 'Refresh greeting') : template ? 'Use template' : (busy ? 'Writing…' : 'Generate draft')}
        </button>}
      </>}
    </form>
    {draft && !edit && <div className="saved-outreach">
      <div className="section-heading"><p>To {draft.recipient}</p>
        <button type="button" disabled={busy} onClick={() => { setEdit({subject: draft.subject, body: draft.body}); setError('') }}>Edit draft</button></div>
      <strong>{draft.subject}</strong><div className="research-answer">{draft.body}</div>
    </div>}
    {error && <p role="alert" className="auth-error">{error}</p>}
  </section>
}

export default function Outreach({ api, row }) {
  const [drafts, setDrafts] = useState(row.outreach ?? {})
  const [kind, setKind] = useState(row.outreach?.coffee_chat && !row.outreach.job_outreach ? 'coffee_chat' : 'job_outreach')
  const [busy, setBusy] = useState(false)
  const [entry, setEntry] = useState(row.contacts)
  const result = entry?.outdated ? null : entry?.result
  const hiring = result?.hiring ?? []
  const path = '/applications/' + row.id
  return <div className="research-topics">
    <ContactFinder api={api} path={path} row={row} entry={entry} setEntry={setEntry}/>
    <fieldset className="draft-selector" disabled={busy}>
      <legend>Message type</legend>
      <div className="draft-options">{Object.entries(messageTypes).map(([value, {label, audience}]) =>
        <label key={value}>
          <input type="radio" name="outreach-message-type" value={value}
            checked={kind === value} onChange={() => setKind(value)}/>
          <span><strong>{label}</strong><small>{audience}</small></span>
        </label>)}</div>
    </fieldset>
    {Object.keys(messageTypes).map(type => <DraftCard key={type} api={api} path={path} draft={drafts[type]} kind={type}
      active={kind === type} template={!drafts[type] && Object.keys(drafts).length > 0}
      contacts={type === 'job_outreach' ? hiring : [...hiring, ...(result?.general ?? [])]}
      busy={busy} setBusy={setBusy} reloadDrafts={setDrafts}
      setDraft={draft => setDrafts(current => ({...current, [type]: draft}))}/>)}
  </div>
}
