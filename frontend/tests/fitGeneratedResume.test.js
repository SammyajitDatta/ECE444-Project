import test from 'node:test'
import assert from 'node:assert/strict'
import {PDFDocument} from '../src/vendor/pdf-lib/pdf-lib.esm.min.js'
import {entry, newDraft, section} from '../src/pages/Resume/draft.js'
import {fitGeneratedResume, generationBudget} from '../src/pages/Resume/fitGeneratedResume.js'
import {renderPdf} from '../src/pages/Resume/renderPdf.js'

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
