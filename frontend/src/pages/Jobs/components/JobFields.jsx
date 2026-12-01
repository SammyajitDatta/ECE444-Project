import ApplicationDocuments from './ApplicationDocuments.jsx'
import { statuses, label, localTime, postingSections } from './applicationFields.js'

export default function JobFields({ job, status, onStatus, busy, api, version = 0, companyProps, companyNote, onCleared, onClearing }) {
  const options = ['Full time','Part time','Contract','Internship','Co-op','Temporary','Volunteer','Other']
  if (job.employment_type && !options.includes(job.employment_type)) options.push(job.employment_type)
  const dateValue = key => job[key] ? (job.id ? localTime(job[key]) : job[key]) : ''
  return <>
    <fieldset key={'identity'+version} disabled={busy} className="editor-fields application-identity">
      <label><span>Company <small className="required-label">Required</small></span><input name="company" required maxLength={220} defaultValue={job.company || ''} {...companyProps}/>{companyNote && <small role="status">{companyNote}</small>}</label>
      <label><span>Position <small className="required-label">Required</small></span><input name="position" required maxLength={220} defaultValue={job.position || ''}/></label>
      <label><span>Status <small className="required-label">Required</small></span><select name="status" required value={status} onChange={e=>onStatus(e.target.value)}>{statuses.map(value=><option key={value} value={value}>{label(value)}</option>)}</select></label>
      <label>Location<input name="location" maxLength={220} defaultValue={job.location || ''}/></label>
    </fieldset>
    <ApplicationDocuments onClearing={onClearing} onCleared={onCleared} applicationId={job.id} documents={job.documents} draftId={job.draft_resume_id} pending={status==='pending'} busy={busy} api={api}/>
    <fieldset className="editor-fields" disabled={busy} key={'details'+version}>
    <label>Job posting URL<input type="url" name="source_url" defaultValue={job.source_url || ''}/></label>
    <label>Job type<select name="employment_type" defaultValue={job.employment_type || ''}><option value="">Select job type</option>{options.map(value => <option key={value}>{value}</option>)}</select></label>
    <label>Applied on<input type="datetime-local" name="applied_at" disabled={status==='pending'} defaultValue={dateValue('applied_at')}/></label>
    <label>Follow up<input type="datetime-local" name="follow_up_at" defaultValue={dateValue('follow_up_at')}/></label>
    <div className="wide salary-range">{['min','max'].map(bound => <label key={bound}>{bound === 'min' ? 'Minimum salary' : 'Maximum salary'}
      <input type="number" min="0" max="9999999999.99" step=".01" name={'salary_' + bound} defaultValue={job['salary_' + bound] ?? ''}/></label>)}
      <label>Currency<select name="salary_currency" defaultValue={job.salary_currency ?? ''}>
        <option value="">Unspecified</option>{['USD', 'CAD', 'EUR'].map(code => <option key={code}>{code}</option>)}
      </select></label>
      <label>Pay period<select name="salary_period" defaultValue={job.salary_period ?? ''}>
        <option value="">Unspecified</option><option value="hour">Per hour</option><option value="year">Per year</option>
      </select></label>
    </div>
    {postingSections.map(([key,title]) => <label className="wide" key={key}>{title}
      <textarea name={key} rows={Math.min(10, Math.max(3, (job[key] || '').split('\n').length))} defaultValue={job[key] || ''}/>
    </label>)}
    <label className="wide">Application notes<textarea name="notes" rows={3} defaultValue={job.notes || ''}/></label>
    </fieldset>
  </>
}
