import { entry, kinds, section } from './draft.js'
import { measureResume, renderPdf } from './renderPdf.js'

export async function generationBudget(draft, profile) {
  const sections = []
  for (const kind of Object.keys(kinds)) {
    if (kind === 'links' || !Array.isArray(profile[kind]) || !profile[kind].length) continue
    const s = section(kind)
    s.entries = profile[kind].map(item => ({...entry(kind,item), location:'',courses:(item.courses || []).map(c=>c.name || c.code).filter(Boolean)}))
    sections.push(s)
  }
  const {budget} = await measureResume({...draft,sections})
  return budget
}

// Each choice brings its entry heading and section along the first time it is used.
// A role with selected evidence can never appear as an orphaned heading.
function choicesFor(sections, priorities, budget, profile) {
  const choices = []
  for (const s of sections) for (const e of s.entries) {
    if (s.kind === 'summary') continue
    const rank = priorities[e.id]
    const cost = budget.entries[s.kind+':'+e.sourceId]
    const sourceLines = profile[s.kind]?.find(item=>item.id===e.sourceId)?.lines || []
    const details = []
    function add(key, importance, height, compact, covers=[]) {
      const labels = new Set(covers.map(v=>v.trim().toLowerCase()).filter(Boolean))
      details.push({entryId:e.id,key,compact,labels,weight:4 ** importance,height:Math.max(1,height)})
    }
    for (const l of e.lines) {
      const b = rank.bullets[l.id]
      const sourceIndex = sourceLines.findIndex(line=>line.id===b.source_id)
      add(l.id,b.importance,cost?.bullets[sourceIndex] || 16,b.compact,b.covers)
    }
    if (e.body) add('body',rank.importance,cost?.body || 16,null,rank.covers)
    if (s.kind === 'educations' || !details.length) add('entry',rank.importance,cost?.header || 14,null,rank.covers)
    for (const [i] of (e.courses || []).entries()) add('course'+i, Math.max(1,rank.importance-1),8)
    choices.push(...details)
  }
  return choices
}

function assemble(base, choices, compact, summary) {
  const byEntry = new Map()
  for (const choice of choices) {
    if (!byEntry.has(choice.entryId)) byEntry.set(choice.entryId,new Map())
    byEntry.get(choice.entryId).set(choice.key,choice)
  }
  const sections = []
  for (const s of base.sections) {
    if (s.kind === 'summary') {
      if (summary) sections.push(s)
      continue
    }
    const entries = []
    for (const e of s.entries) {
      const picked = byEntry.get(e.id)
      if (!picked) continue
      entries.push({...e,body:picked.has('body') ? e.body : '',
        lines:e.lines.filter(l=>picked.has(l.id)).map(l=>{
          const alternate = picked.get(l.id).compact
          const emphasisOnly = alternate && alternate.replaceAll('**','')===l.text
          return {...l,text:(compact || emphasisOnly) && alternate || l.text}
        }),
        courses:(e.courses || []).filter((_,i)=>picked.has('course'+i))})
    }
    if (entries.length) sections.push({...s,entries})
  }
  return {...base,sections}
}

export async function fitGeneratedResume(base, priorities, budget, profile) {
  const choices = choicesFor(base.sections,priorities,budget,profile)
  let best = null
  async function consider(picked,compact) {
    const draft = assemble(base,picked,compact,false)
    const layout = await measureResume(draft)
    if (layout.pages !== 1) return false
    const coverage = new Map()
    for (const c of picked) for (const label of c.labels) {
      coverage.set(label, Math.max(coverage.get(label) || 0,c.weight))
    }
    const score = [...coverage.values()].reduce((sum,w)=>sum+w,0) + picked.reduce((sum,c)=>sum+c.weight,0)
    if (!best || score>best.score || (score===best.score && layout.used>best.used)) {
      best = {draft,score,used:layout.used}
    }
    return true
  }
  const canCompact = choices.some(c=>c.compact)
  if (!await consider(choices,false) && !(canCompact && await consider(choices,true))) {
    // Compare importance-first against value per vertical space. Both try later
    // alternatives after an overflow, so a long optional item cannot block a short one.
    const modes = [{compact:false,density:false},{compact:canCompact,density:true}]
    if (canCompact) modes.push({compact:true,density:false})
    for (const mode of modes) {
      const covered = new Map()
      const value = c => {
        let gain = c.weight
        for (const label of c.labels) gain += Math.max(0,c.weight-(covered.get(label) || 0))
        return mode.density ? gain/c.height : gain
      }
      const remaining = [...choices]
      const picked = []
      while (remaining.length) {
        let next = 0
        for (let i=1;i<remaining.length;i++) if (value(remaining[i])>value(remaining[next])) next=i
        const [c] = remaining.splice(next,1)
        const trial = [...picked,c]
        if (await consider(trial,mode.compact)) {
          picked.push(c)
          for (const label of c.labels) covered.set(label,Math.max(covered.get(label) || 0,c.weight))
        }
        if (remaining.length%10===0) await new Promise(resolve=>setTimeout(resolve,0))
      }
    }
  }
  if (!best?.draft.sections.length) throw new Error('No relevant entry fits on one page with this header. Shorten the header and try again.')
  let result = best.draft
  const summary = base.sections.find(s=>s.kind==='summary')
  if (summary) {
    const withSummary = {...result,sections:[summary,...result.sections]}
    if ((await measureResume(withSummary)).pages===1) result=withSummary
  }
  // Verify the exact artifact before replacing any editor state.
  const pdf = await renderPdf(result,count=>{
    if (count!==1) throw new Error('The generated draft could not fit on one page.')
  })
  return {draft:result,pdf}
}
