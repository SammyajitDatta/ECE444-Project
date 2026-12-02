import ResearchAnswer from './ResearchAnswer.jsx'
import { useEffect, useState } from 'react'

const topics = [
  ['company', 'Company overview'],
  ['questions', 'Interview questions'],
  ['culture', 'Culture and employee sentiment'],
]

function ResearchBox({ api, row, topic, title }) {
  const [entry, setEntry] = useState(row.research?.[topic])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const path = '/applications/' + row.id

  useEffect(() => {
    if (!entry?.pending) return
    let active = true
    const timer = setTimeout(async () => {
      try {
        const updated = await api(path)
        if (active) setEntry(updated.research[topic])
      } catch (err) {
        if (active) { setError(err.message); setEntry(previous => ({ ...previous, pending: false })) }
      }
    }, 4000)
    return () => { active = false; clearTimeout(timer) }
  }, [api, entry, path, topic])

  async function research() {
    setBusy(true)
    setError('')
    try {
      setEntry(await api(path + '/research/' + topic, 'POST', { company: row.company, position: row.position }))
    } catch (err) {
      setError(err.message)
      if (err.status === 409) {
        try { setEntry((await api(path)).research[topic]) } catch (refreshError) { setError(refreshError.message) }
      }
    } finally { setBusy(false) }
  }

  const pending = busy || entry?.pending
  const saved = entry?.result && !entry.outdated
  return <section className="research-box" aria-label={title}>
    <div className="section-heading"><h2>{title}</h2>
      <button type="button" disabled={Boolean(pending || saved)} onClick={research}>
        {pending ? 'Researching…' : saved ? 'Researched' : entry?.outdated ? 'Research again' : 'Research'}
      </button></div>
    {entry?.outdated && <p><strong>Outdated</strong> · Researched for {entry.result.position} at {entry.result.company}</p>}
    {error && <p role="alert" className="auth-error">{error}</p>}
    {topic === 'questions' && saved && (entry.result.questions.length
      ? <ul>{entry.result.questions.map(({ question, url, title }) =>
          <li key={question}>{question} <a href={url} target="_blank" rel="noreferrer">{title}</a></li>)}</ul>
      : <p>No relevant reported interview questions were found for {row.position} at {row.company}.</p>)}
    {topic !== 'questions' && entry?.result && <ResearchAnswer result={entry.result}/>}
  </section>
}

export default function CompanyResearch({ api, row }) {
  return <div className="research-topics">{topics.map(([topic, title]) =>
    <ResearchBox key={topic} api={api} row={row} topic={topic} title={title}/>)}</div>
}
