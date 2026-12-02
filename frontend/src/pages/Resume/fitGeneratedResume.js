import { entry, kinds, section } from './draft.js'
import { measureResume, renderPdf } from './renderPdf.js'

const noFitMessage = 'No relevant entry fits on one page with this header. Shorten the header and try again.'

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
    const sourceKey = s.kind+':'+e.sourceId
    const cost = budget.entries[sourceKey]
    const sourceLines = profile[s.kind]?.find(item=>item.id===e.sourceId)?.lines || []
    const details = []
    function add(key, importance, height, compact, covers=[], bulletIndex) {
      const labels = new Set(covers.map(v=>v.trim().toLowerCase()).filter(Boolean))
      details.push({
        kind:s.kind, entryId:e.id, sourceKey, bulletIndex, key,
        compact, labels, importance, height:Math.max(1,height),
      })
    }
    for (const [bulletIndex,l] of e.lines.entries()) {
      const b = rank.bullets[l.id]
      const sourceIndex = sourceLines.findIndex(line=>line.id===b.source_id)
      const plain = b.compact?.replaceAll('**','').trim()
      const compact = plain && plain.length <= l.text.length ? b.compact.trim() : null
      add(l.id,b.importance,cost?.bullets[sourceIndex] || 16,compact,b.covers,bulletIndex)
    }
    if (e.body) add('body',rank.importance,cost?.body || 16,null,rank.covers)
    if (s.kind === 'educations' || !details.length) add('entry',rank.importance,cost?.header || 14,null,rank.covers)
    for (const [i] of (e.courses || []).entries()) add('course'+i, Math.max(1,rank.importance-1),8)
    choices.push(...details)
  }
  return choices
}

function assemble(base, choices, shortened, summary) {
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
          const choice = picked.get(l.id)
          const alternate = choice.compact
          const emphasisOnly = alternate && alternate.replaceAll('**','')===l.text
          if (alternate && (emphasisOnly || shortened?.has(choice))) return {...l,text:alternate}
          return l
        }),
        courses:(e.courses || []).filter((_,i)=>picked.has('course'+i))})
    }
    if (entries.length) sections.push({...s,entries})
  }
  return {...base,sections}
}

async function packChoices(base, choices, shortened, hasSummary) {
  const remaining = new Set(choices)
  const picked = []
  const covered = new Set()
  const entryCounts = new Map()
  let summary = false
  function value(choice) {
    let score = choice.importance
    if ([...choice.labels].some(label=>!covered.has(label))) score += 0.75
    // A fourth detail from one role adds less breadth than the first from another.
    if (choice.kind === 'experiences') score -= Math.min(2,(entryCounts.get(choice.entryId) || 0) * 0.5)
    return score
  }
  function bestOf(candidates) {
    let best, bestScore = -Infinity
    for (const choice of candidates) {
      const score = value(choice)
      if (score > bestScore || (score === bestScore && choice.height < best.height)) {
        best = choice
        bestScore = score
      }
    }
    return best
  }
  async function tryChoice(choice) {
    remaining.delete(choice)
    const trial = assemble(base,[...picked,choice],shortened,summary)
    if ((await measureResume(trial)).pages !== 1) return false
    picked.push(choice)
    entryCounts.set(choice.entryId,(entryCounts.get(choice.entryId) || 0) + 1)
    for (const label of choice.labels) covered.add(label)
    return true
  }
  // Protect some substantive evidence before reserving space for a summary.
  const work = choices.filter(c=>c.kind === 'experiences' && c.importance >= 2)
  async function takeFirst(candidates) {
    const ranked = [...candidates].sort((a,b)=>value(b)-value(a) || a.height-b.height)
    for (const choice of ranked) {
      if (await tryChoice(choice)) return true
    }
    return false
  }
  if (!await takeFirst(work)) await takeFirst(remaining)
  if (!picked.length) throw new Error(noFitMessage)
  if (hasSummary) summary = (await measureResume(assemble(base,picked,shortened,true))).pages === 1
  await takeFirst(work.filter(c=>remaining.has(c) && !entryCounts.has(c.entryId)))
  // Each candidate gets at most one trial, even when a single bullet cannot fit.
  while (remaining.size) {
    await tryChoice(bestOf(remaining))
    if (remaining.size % 10 === 0) await new Promise(resolve=>setTimeout(resolve,0))
  }
  return {picked,summary}
}

export async function fitGeneratedResume(base, priorities, budget, profile) {
  const choices = choicesFor(base.sections,priorities,budget,profile)
  if (!choices.length) throw new Error(noFitMessage)
  const hasSummary = base.sections.some(s=>s.kind==='summary' && s.entries.some(e=>e.body.trim()))
  let result = assemble(base,choices,null,hasSummary)
  const originalLayout = await measureResume(result)
  if (originalLayout.pages !== 1) {
    const shortened = new Set(choices.filter(c=>c.compact))
    let selection = {picked:choices,summary:hasSummary}
    const compactLayout = shortened.size ? await measureResume(assemble(base,choices,shortened,hasSummary)) : originalLayout
    // Fewer characters can still wrap to more lines at the actual column width.
    for (const choice of shortened) {
      const originalHeight = originalLayout.budget.entries[choice.sourceKey]?.bullets[choice.bulletIndex]
      const compactHeight = compactLayout.budget.entries[choice.sourceKey]?.bullets[choice.bulletIndex]
      if (compactHeight > originalHeight) shortened.delete(choice)
    }
    if (compactLayout.pages !== 1) {
      selection = await packChoices(base,choices,shortened,hasSummary)
    }
    const {picked,summary} = selection
    result = assemble(base,picked,shortened,summary)
    // Spend leftover space on the highest ranked original wording, one bullet at a time.
    for (const choice of picked.filter(c=>shortened.has(c)).sort((a,b)=>b.importance-a.importance)) {
      shortened.delete(choice)
      const trial = assemble(base,picked,shortened,summary)
      if ((await measureResume(trial)).pages === 1) result=trial
      else shortened.add(choice)
    }
  }
  // Verify the exact artifact before replacing any editor state.
  const pdf = await renderPdf(result,count=>{
    if (count!==1) throw new Error('The generated draft could not fit on one page.')
  })
  return {draft:result,pdf}
}
