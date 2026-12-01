import { useState } from 'react'

function DraftCard({ api, row, kind, title, description, active }) {
  const [draft, setDraft] = useState(row.outreach?.[kind])
  const [recipient, setRecipient] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const path = '/applications/' + row.id

  async function generate(event) {
    event.preventDefault()
    if (busy || !recipient.trim()) return
    setBusy(true)
    setError('')
    try {
      setDraft(await api(path + '/outreach/' + kind, 'POST', {recipient: recipient.trim()}))
    } catch (err) {
      if (err.status === 409) {
        try { setDraft((await api(path)).outreach[kind]) }
        catch (refreshError) { setError(refreshError.message) }
      } else setError(err.message)
    } finally { setBusy(false) }
  }

  return <section hidden={!active} className="research-box outreach-card">
    <h2>{title}</h2>
    {draft ? <>
      <p>To {draft.recipient}</p>
      <strong>{draft.subject}</strong>
      <div className="research-answer">{draft.body}</div>
    </> : <form onSubmit={generate}>
      <p>{description} You can generate this draft once.</p>
      <label>Recipient name<input type="text" placeholder="e.g. Alex Chen" required maxLength={120} value={recipient} disabled={busy}
        onChange={event => setRecipient(event.target.value)}/></label>
      <button className="primary-action" disabled={busy || !recipient.trim()}>{busy ? 'Generating…' : 'Generate draft'}</button>
    </form>}
    {error && <p role="alert" className="auth-error">{error}</p>}
  </section>
}

export default function Outreach({ api, row }) {
  const [kind, setKind] = useState('job_outreach')
  return <div className="research-topics">
    <label className="draft-selector">Outreach type
      <select value={kind} onChange={event => setKind(event.target.value)}>
        <option value="job_outreach">Job outreach</option><option value="coffee_chat">Coffee chat</option>
      </select>
    </label>
    <DraftCard api={api} row={row} active={kind === "coffee_chat"} kind="coffee_chat" title="Coffee chat"
      description="Ask for a short conversation about the role."/>
    <DraftCard api={api} row={row} active={kind === "job_outreach"} kind="job_outreach" title="Job outreach"
      description={['pending','draft'].includes(row.status)
        ? 'Introduce yourself and offer to share your resume.'
        : 'Follow up on the role and highlight a relevant experience.'}/>
  </div>
}
