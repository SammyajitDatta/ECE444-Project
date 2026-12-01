import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { authenticatedClient } from '../../api/profile.js'
import { label, statuses } from '../Jobs/components/applicationFields.js'
import './dashboard.css'

const fullDate = new Intl.DateTimeFormat(undefined, { dateStyle: 'full' })
const shortDate = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' })
const time = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' })

function Metric({ title, value, to, accent }) {
  return <Link className="dash-metric" data-accent={accent} to={to}>
    <span>{title}</span><strong>{value}</strong><span className="dash-arrow" aria-hidden="true">↗</span>
  </Link>
}

function Heading({ title, to, action }) {
  return <header className="dash-heading"><h2>{title}</h2>{to && <Link to={to}>{action}</Link>}</header>
}

function Dashboard({ data }) {
  const counts = data.applications_by_status
  const total = Object.values(counts).reduce((sum, value) => sum + value, 0)
  return <>
    <section className="dash-metrics" aria-label="Dashboard totals">
      <Metric title="Applications" value={total} to="/applications" accent="primary"/>
      <Metric title="Upcoming interviews" value={data.upcoming_count} to="/interviews" accent="green"/>
      <Metric title="Profile skills" value={data.skill_count} to="/profile/skills" accent="info"/>
      <Metric title="Experience entries" value={data.experience_count} to="/profile/experiences" accent="amber"/>
    </section>
    <div className="dash-grid">
      <section className="dash-panel">
        <Heading title="Recent applications" to="/applications" action="View all"/>
        {total > 0 && <ul className="dash-stages" aria-label="Application counts by status">{statuses.filter(s => counts[s]).map(s =>
          <li key={s}><Link to={'/applications?status=' + s}>{label(s)} <strong>{counts[s]}</strong></Link></li>)}</ul>}
        <ul className="dash-list">{data.recent_applications.map(job => <li key={job.id}>
          <Link className="dash-row" to={'/applications/' + job.id}>
            <span className="dash-name"><strong>{job.position || 'Untitled position'}</strong><small>{job.company}</small></span>
            <span className="dash-status" data-status={job.status}>{label(job.status)}</span>
          </Link></li>)}</ul>
        {!total && <p className="dash-empty">Add your first application to start tracking it here.</p>}
      </section>
      <section className="dash-panel">
        <Heading title="Upcoming interviews" to="/interviews" action="View interviews"/>
        <ul className="dash-list">{data.upcoming_interviews.map(item => {
          const date = new Date(item.start_at)
          return <li key={item.id}><Link className="dash-agenda" to={'/applications/' + item.application_id + '/interviews#interview-' + item.id}>
            <time dateTime={item.start_at}>{shortDate.format(date)}<small>{time.format(date)}</small></time>
            <span className="dash-name"><strong>{item.title || 'Interview'}</strong><small>{[item.company,item.position].filter(Boolean).join(' · ')}</small></span>
          </Link></li>
        })}</ul>
        {!data.upcoming_count && <p className="dash-empty">No upcoming interviews scheduled.</p>}
        <h3 className="dash-subhead">Application follow-ups</h3>
        <ul className="dash-list">{data.follow_ups.map(job => <li key={job.id}>
          <Link className="dash-row" to={'/applications/' + job.id}>
            <span className="dash-name"><strong>{job.company || job.position}</strong><small>{job.position}</small></span>
            <time className="dash-due" dateTime={job.follow_up_at}>{new Date(job.follow_up_at) < new Date() && 'Overdue · '}{shortDate.format(new Date(job.follow_up_at))}</time>
          </Link></li>)}</ul>
        {!data.follow_ups.length && <p className="dash-empty">No follow-ups scheduled for open applications.</p>}
      </section>
      <section className="dash-panel">
        <Heading title="Skills" to="/profile/skills" action="Manage skills"/>
        {data.skills.length ? <ul className="dash-skills">{data.skills.map(skill => <li key={skill}>{skill}</li>)}</ul> :
          <p className="dash-empty">Add skills to your profile to use them in resumes.</p>}
      </section>
      <section className="dash-panel">
        <Heading title="Work experience" to="/profile/experiences" action="Manage experience"/>
        <ul className="dash-list">{data.experiences.map((item, i) => <li className="dash-row" key={i}>
          <span className="dash-name"><strong>{item.job_title || 'Experience'}</strong><small>{item.organization_name}</small></span>
          {item.is_current && <span className="dash-status" data-status="accepted">Current</span>}</li>)}</ul>
        {!data.experience_count && <p className="dash-empty">Add a role to build your experience history.</p>}
      </section>
    </div>
  </>
}

export default function HomePage({ token }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    authenticatedClient(token)('/dashboard').then(result => {
      if (active) setData(result)
    }).catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [token, attempt])
  return <main className="workspace dashboard">
    <header className="dash-title"><div><p>{fullDate.format(new Date())}</p><h1>Job search dashboard</h1></div>
      <Link className="primary-action" to="/applications/new">+ Add application</Link></header>
    {error ? <div role="alert" className="dash-panel"><p>{error}</p><button onClick={() => { setError(''); setAttempt(n => n + 1) }}>Try again</button></div> :
      data ? <Dashboard data={data}/> : <p role="status">Loading your dashboard…</p>}
  </main>
}
