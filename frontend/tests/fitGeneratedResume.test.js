import test from 'node:test'
import assert from 'node:assert/strict'
import {PDFDocument} from '../src/vendor/pdf-lib/pdf-lib.esm.min.js'
import {entry, newDraft, section} from '../src/pages/Resume/draft.js'
import {fitGeneratedResume, generationBudget} from '../src/pages/Resume/fitGeneratedResume.js'
import {measureResume, renderPdf} from '../src/pages/Resume/renderPdf.js'

const pages = async blob => (await PDFDocument.load(await blob.arrayBuffer())).getPageCount()

function fixture(style) {
  const profile = {first_name:'Test',email:'test@example.com',city:'Toronto',summary:'Original profile summary',
    projects:Array.from({length:9},(_,i)=>({id:i+1,name:'Project '+i,
      lines:Array.from({length:4},(_,j)=>({id:j+1,content:'Implemented diagnostic instrumentation for embedded devices and validated the results against a representative workload.'}))})),
    skills:Array.from({length:7},(_,i)=>({id:i+1,name:'Skill '+i,proficiency:4}))}
  const base = {...newDraft(profile),style}
  assert.deepEqual(base.sections,[])
  assert.equal(base.contact.location,'')
  const priorities = {}
  for (const kind of ['projects','skills']) {
    const s = section(kind)
    for (const row of profile[kind]) {
      const e = entry(kind,row)
      s.entries.push(e)
      priorities[e.id] = {importance:2,bullets:Object.fromEntries(e.lines.map((l,j)=>[l.id,{
        importance:row.id===9 ? 5 : 1, source_id:row.lines[j].id,compact:'Instrumented and validated embedded devices.',
      }]))}
    }
    base.sections.push(s)
  }
  return {base,profile,priorities}
}

for (const style of ['academic','engineering','portrait']) {
  test(style+' keeps the strongest late project within one PDF page', async()=>{
    const {base,profile,priorities} = fixture(style)
    const before = structuredClone(base)
    assert.ok(await pages(await renderPdf(base))>1)
    const budget = await generationBudget(base,profile)
    assert.ok(budget.main>0 && budget.entries['projects:1'].bullets.length===4)
    assert.equal(budget.sidebar>0,style==='portrait')
    const fitted = await fitGeneratedResume(base,priorities,budget,profile)
    assert.equal(await pages(fitted.pdf),1)
    assert.ok(fitted.draft.sections[0].entries.some(e=>e.sourceId===9 && e.lines.length===4))
    assert.deepEqual(base,before)
  })
}

test('summary is optional and an impossible header fails without changing the draft',async()=>{
  const {base,profile,priorities} = fixture('engineering')
  base.sections = [base.sections[0]]
  base.sections[0].entries = base.sections[0].entries.slice(0,1)
  const summary = section('summary')
  summary.entries.push(entry('summary',{summary:'Relevant embedded systems experience.'}))
  base.sections.unshift(summary)
  const budget = await generationBudget(base,profile)
  const result = await fitGeneratedResume(base,priorities,budget,profile)
  assert.equal(result.draft.sections[0].kind,'summary')
  base.name = Array(90).fill('Header').join('\n')
  const unchanged = structuredClone(base)
  await assert.rejects(fitGeneratedResume(base,priorities,budget,profile),/fits on one page/)
  assert.deepEqual(base,unchanged)
})

function workHistory(lineCounts, offerCompact) {
  const original = 'Investigated failures in the embedded test system, reproduced them with a diagnostic harness and validated the firmware changes on hardware. '.repeat(3).trim()
  const profile = {first_name:'Alex',experiences:lineCounts.map((count,index)=>({
    id:index+1, job_title:'Engineer '+(index+1), organization_name:'Company '+(index+1),
    lines:Array.from({length:count},(_,i)=>({id:i+1,content:original})),
  }))}
  const base = {...newDraft(profile),style:'engineering'}
  const summary = section('summary')
  summary.entries = [entry('summary',{summary:'Embedded software engineer with experience in firmware validation and hardware diagnostics.'})]
  const work = section('experiences')
  const priorities = {}
  for (const row of profile.experiences) {
    const job = entry('experiences',row)
    work.entries.push(job)
    priorities[job.id] = {importance:4,bullets:Object.fromEntries(job.lines.map((line,i)=>[line.id,{
      importance:row.id===1 ? 5 : 2, source_id:row.lines[i].id, covers:['firmware'],
      compact:offerCompact ? 'Validated firmware changes on hardware.' : null,
    }]))}
  }
  base.sections = [summary,work]
  return {base,profile,priorities,original}
}

test('a crowded résumé keeps a supported summary and evidence from two relevant jobs',async()=>{
  const {base,profile,priorities} = workHistory([18,3],false)
  const budget = await generationBudget(base,profile)
  const fitted = await fitGeneratedResume(base,priorities,budget,profile)
  assert.equal(await pages(fitted.pdf),1)
  assert.equal(fitted.draft.sections[0].kind,'summary')
  const work = fitted.draft.sections.find(s=>s.kind==='experiences')
  assert.deepEqual(work.entries.map(e=>e.sourceId),[1,2])
  assert.ok(work.entries.every(e=>e.lines.length>0))
  assert.ok(work.entries[0].lines.length>work.entries[1].lines.length)
})

test('fitting restores full profile bullets in unused space without losing selected evidence',async()=>{
  const {base,profile,priorities,original} = workHistory([5,5],true)
  assert.ok((await measureResume(base)).pages>1)
  const budget = await generationBudget(base,profile)
  const fitted = await fitGeneratedResume(base,priorities,budget,profile)
  assert.equal(await pages(fitted.pdf),1)
  const lines = fitted.draft.sections.find(s=>s.kind==='experiences').entries.flatMap(e=>e.lines)
  assert.equal(lines.length,10)
  const full = lines.filter(l=>l.text===original)
  assert.ok(full.length>0 && full.length<lines.length)
  assert.ok((await measureResume(fitted.draft)).used>budget.main*0.8)
})

test('a shorter rewrite that wraps to more PDF lines does not crowd out other bullets',async()=>{
  const {base,profile,priorities} = workHistory([35,3],true)
  const original = 'i'.repeat(145)
  const rewrite = 'W'.repeat(110)
  for (const job of base.sections[1].entries) {
    const source = profile.experiences.find(row=>row.id===job.sourceId)
    job.lines.forEach((line,i)=>{
      source.lines[i].content = line.text = original
      priorities[job.id].bullets[line.id].compact = rewrite
    })
  }
  const budget = await generationBudget(base,profile)
  const fitted = await fitGeneratedResume(base,priorities,budget,profile)
  assert.equal(await pages(fitted.pdf),1)
  const lines = fitted.draft.sections.find(s=>s.kind==='experiences').entries.flatMap(e=>e.lines)
  assert.ok(lines.length>20)
  assert.ok(lines.every(line=>line.text===original))
})
