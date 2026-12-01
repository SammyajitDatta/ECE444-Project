import { skillGroups } from './draft.js'
import { contactItems, educationBullets, resumeBodySize, entryTitle, richText } from './resumeText.js'
import { PDFDocument, StandardFonts, PDFString, rgb, pushGraphicsState, popGraphicsState, setWordSpacing } from '../../vendor/pdf-lib/pdf-lib.esm.min.js'

const W = 612, H = 792, margin = 36
const black = rgb(0,0,0), white = rgb(1,1,1), navy = rgb(.14,.21,.29)
const blue = rgb(.09,.29,.48), slate = rgb(.24,.30,.36), ink = rgb(.1,.13,.16)
const railKinds = new Set(['skills','links','languages'])

export const renderPdf = (draft, onPageCount) => layoutResume(draft, onPageCount, false)
export const measureResume = draft => layoutResume(draft, null, true)

async function layoutResume(draft, onPageCount, measureOnly) {
  const doc = await PDFDocument.create()
  doc.setTitle(draft.title)
  const academic = draft.style === 'academic', portrait = draft.style === 'portrait'
  const bodySize = resumeBodySize(draft.style)
  const accent = academic ? black : portrait ? navy : blue
  const bodyColor = academic ? black : ink, secondary = academic ? black : slate
  const regular = await doc.embedFont(academic ? StandardFonts.TimesRoman : StandardFonts.Helvetica)
  const bold = await doc.embedFont(academic ? StandardFonts.TimesRomanBold : StandardFonts.HelveticaBold)
  const italic = await doc.embedFont(academic ? StandardFonts.TimesRomanItalic : StandardFonts.HelveticaOblique)
  const contacts = contactItems(draft)
  const sections = draft.sections.filter(s => s.enabled).map(s => {
    if (s.kind === 'skills') {
      const groups = skillGroups(s).filter(g => g.skills.some(skill => skill.title.trim()))
      return {...s, groups, entries:groups.flatMap(g => g.skills)}
    }
    return {...s, entries:s.entries.filter(e =>
      [e.title,e.subtitle,e.location,e.dates,e.url,e.repositoryUrl,e.gpa,e.body,...(e.courses || []),...e.lines.filter(l => l.enabled).map(l => l.text)].some(v => v?.trim()))}
  }).filter(s => s.entries.length)
  const side = portrait && (contacts.length > 0 || sections.some(s => railKinds.has(s.kind)))
  const railWidth = 164
  const pages = []
  function page(n) {
    while (pages.length <= n) {
      const p = doc.addPage([W,H])
      if (side && !measureOnly) p.drawRectangle({x:0,y:0,width:railWidth,height:H,color:rgb(.93,.94,.95)})
      pages.push(p)
    }
    return pages[n]
  }
  function room(c, height) {
    if (c.y - Math.min(height, H - margin * 2) < margin) {
      c.n++
      c.y = H - margin
    }
    return page(c.n)
  }

  const glyphs = new Map()
  async function measure(text, face, size, color) {
    try { return {text, width:face.widthOfTextAtSize(text,size)} }
    catch {
      // Preserve characters outside the built-in fonts' encoding.
      const key = [face.name,color.red,color.green,color.blue,text].join('/')
      if (!glyphs.has(key)) {
        const canvas = document.createElement('canvas'), ctx = canvas.getContext('2d')
        const css = (face === bold ? 'bold ' : face === italic ? 'italic ' : '') + '48px ' + (academic ? 'serif' : 'sans-serif')
        ctx.font = css
        canvas.width = Math.ceil(ctx.measureText(text).width) || 1
        canvas.height = 66
        ctx.font = css
        ctx.fillStyle = 'rgb(' + [color.red,color.green,color.blue].map(v=>Math.round(v*255)).join(',') + ')'
        ctx.fillText(text,0,50)
        glyphs.set(key, await doc.embedPng(canvas.toDataURL()))
      }
      const image = glyphs.get(key)
      return {text, image, width:image.width * size / 48}
    }
  }

  // Measure before painting so a header, bullet or course list can move as a unit.
  async function layout(value, width, opts = {}) {
    const runs = typeof value === 'string' ? richText(value) : value
    const size = opts.size || bodySize
    const leading = opts.leading || size * 1.23
    const rows = []
    let row = [], used = 0, space = null
    function flush() { rows.push({runs:row,width:used}); row = []; used = 0; space = null }
    function push(run) {
      const last = row.at(-1)
      if (last && !last.image && !run.image && last.face === run.face && last.href === run.href && last.color === run.color) {
        last.text += run.text
        last.width += run.width
      } else row.push({...run})
      used += run.width
    }
    for (const run of runs) {
      const face = run.bold ? bold : run.italic ? italic : opts.font || regular
      const color = run.href ? accent : opts.color || bodyColor
      const style = {face, color, href:run.href || ''}
      for (const token of run.text.replace(/\r\n?/g,'\n').split(/(\n|[^\S\n]+)/).filter(Boolean)) {
        if (token === '\n') { flush(); rows.at(-1).endOfParagraph = true; continue }
        const part = {...await measure(token,face,size,color),...style}
        if (!token.trim()) { space = part; continue }
        if (row.length && used + (space?.width || 0) + part.width > width) flush()
        if (row.length && space) push(space)
        space = null
        if (part.width <= width) push(part)
        else for (const ch of token) {
          const unit = {...await measure(ch,face,size,color),...style}
          if (row.length && used + unit.width > width) flush()
          push(unit)
        }
      }
    }
    if (row.length) flush()
    return {rows, size, leading, justify:opts.justify, height:rows.length * leading}
  }
  function paint(c, block, opts = {}) {
    if (opts.keep && block.height <= H - 2*margin) room(c,block.height)
    for (const [index,row] of block.rows.entries()) {
      const p = room(c,block.leading)
      if (measureOnly) { c.y -= block.leading; continue }
      const baseline = c.y - block.size
      const gaps = block.justify && !row.endOfParagraph && index < block.rows.length-1
        ? row.runs.reduce((n,run)=>n+(run.text.match(/ /g)?.length || 0),0) : 0
      const extra = gaps ? Math.max(0,(c.width-row.width)/gaps) : 0
      // Leave short lines ragged when justifying would produce conspicuous gaps.
      const wordSpacing = extra < block.size*.25 ? extra : 0
      let x = c.x + (opts.align === 'center' ? (c.width-row.width)/2 : opts.align === 'right' ? c.width-row.width : 0)
      if (opts.bullet && index === 0) {
        p.drawText('•',{x:x-9,y:baseline,font:regular,size:block.size*.85,color:bodyColor})
      }
      // PDF word spacing keeps a text line selectable and searchable as a phrase.
      if (wordSpacing) p.pushOperators(pushGraphicsState(),setWordSpacing(wordSpacing))
      for (const run of row.runs) {
        const advance = run.width + wordSpacing*(run.text.match(/ /g)?.length || 0)
        if (run.image) p.drawImage(run.image,{x,y:baseline-block.size/3,width:run.width,height:block.size*66/48})
        else p.drawText(run.text,{x,y:baseline,size:block.size,font:run.face,color:run.color})
        if (run.href) {
          p.drawLine({start:{x,y:baseline-1.3},end:{x:x+advance,y:baseline-1.3},thickness:.5,color:run.color})
          const uri = encodeURI(run.href).replace(/%25([0-9a-f]{2})/gi,'%$1').replace(/[()]/g,ch=>ch==='(' ? '%28' : '%29')
          const annotation = doc.context.obj({Type:'Annot',Subtype:'Link',Rect:[x,baseline-2,x+advance,baseline+block.size],
            Border:[0,0,0],A:{Type:'Action',S:'URI',URI:PDFString.of(uri)}})
          p.node.addAnnot(doc.context.register(annotation))
        }
        x += advance
      }
      if (wordSpacing) p.pushOperators(popGraphicsState())
      c.y -= block.leading
    }
  }
  async function paragraph(c, value, opts = {}) {
    paint(c, await layout(value,c.width,opts),opts)
  }
  const column = (x,width,y) => ({x,width,y,n:0})
  const header = column(margin,W-margin*2,H-margin)
  const photo = portrait && draft.photo
  const banner = portrait && Boolean(photo || draft.name.trim() || draft.headline.trim())
  if (banner && (side || photo)) {
    header.x = railWidth + 20
    header.width = W - margin - header.x
  }
  const name = await layout(draft.name,header.width,{size:academic ? 28 : 25,font:bold,color:banner ? white : accent})
  const headline = await layout(draft.headline,header.width,{size:bodySize,color:banner ? white : secondary})
  if (banner) {
    const height = Math.max(photo ? 95 : 72,H-header.y+name.height+headline.height+17)
    if (!measureOnly) {
      page(0).drawRectangle({x:0,y:H-height,width:W,height,color:navy})
      if (photo) page(0).drawImage(await doc.embedPng(photo),{x:48,y:H-(height+68)/2,width:68,height:68})
    }
    header.bannerBottom = H-height
  }
  const align = portrait ? 'left' : 'center'
  paint(header,name,{align})
  paint(header,headline,{align})
  if (!portrait && contacts.length) {
    header.y -= 4
    // Break between contacts first. A very long individual address can still wrap.
    let group = []
    for (const item of contacts) {
      const next = group.length ? [...group,{text:'   |   '},...item] : item
      if (group.length && (await layout(next,header.width,{size:bodySize-1})).rows.length > 1) {
        await paragraph(header,group,{align,size:bodySize-1})
        group = item
      } else group = next
    }
    await paragraph(header,group,{align,size:bodySize-1})
  }
  const top = (header.bannerBottom ?? header.y) - 13
  const mainX = side ? railWidth+20 : margin
  const main = column(mainX,W-mainX-margin,top)
  const rail = column(17,railWidth-34,top)
  async function label(c, text, follow = 27) {
    const block = await layout(academic || portrait ? text.toUpperCase() : text,c.width,
      {font:academic ? regular : bold,size:bodySize+2,color:accent})
    room(c, block.height+7+follow)
    paint(c,block)
    if (!measureOnly) page(c.n).drawLine({start:{x:c.x,y:c.y-1},end:{x:c.x+c.width,y:c.y-1},thickness:academic ? .55 : .9,color:accent})
    c.y -= 7
  }
  if (side && contacts.length) {
    await label(rail,'Contact')
    for (const item of contacts) { await paragraph(rail,item,{size:bodySize-1,keep:true}); rail.y -= 3 }
    rail.y -= 8
  }
  const budget = {main:Math.max(0,main.y-margin), sidebar:side ? Math.max(0,rail.y-margin) : 0,
    main_width:main.width, heading:(bodySize+2)*1.23+12, entries:{}}
  async function pair(c,left,right,opts) {
    const rightStyle = {size:bodySize,color:secondary,font:opts.font === italic ? italic : regular}
    const natural = await layout(right,c.width,rightStyle)
    const rightWidth = Math.min(c.width*.46, Math.max(0,...natural.rows.map(row=>row.width))+.1)
    const leftWidth = right.trim() ? c.width-rightWidth-10 : c.width
    const a = await layout(left,leftWidth,opts)
    const b = right.trim() ? await layout(right,rightWidth,rightStyle) : natural
    return {height:Math.max(a.height,b.height), draw() {
      const l = {...c,width:leftWidth}, r = {...c,x:c.x+c.width-rightWidth,width:rightWidth}
      paint(l,a)
      paint(r,b,{align:'right'})
      const end = l.n > r.n || (l.n === r.n && l.y < r.y) ? l : r
      c.y = end.y; c.n = end.n
    }}
  }
  for (const s of sections) {
    const c = portrait && railKinds.has(s.kind) ? rail : main
    if (s.kind === 'skills') {
      await label(c,s.label)
      for (const group of s.groups) {
        const skills = group.skills.filter(skill=>skill.title.trim())
        if (measureOnly) for (const skill of skills) {
          const block = await layout(skill.title,c.width)
          const height = portrait ? block.height+(draft.bars && skill.rating ? 8 : 0)
            : block.rows.reduce((total,row)=>total+row.width/c.width*block.leading,0)
          budget.entries['skills:'+skill.sourceId] = {header:Math.ceil(height),body:0,bullets:[]}
        }
        if (portrait) {
          room(c,28)
          await paragraph(c,group.name,{font:bold})
          for (const skill of skills) {
            room(c,23)
            await paragraph(c,skill.title)
            if (draft.bars && skill.rating) {
              const p = room(c,8)
              if (!measureOnly) for (let i=0;i<5;i++) p.drawRectangle({x:c.x+i*18,y:c.y-5,width:15,height:3,color:i<skill.rating ? navy : rgb(.76,.78,.8)})
              c.y -= 8
            }
          }
        } else {
          const prefix = group.name.trim() ? [{text:group.name.trim()+': ',bold:true}] : []
          await paragraph(c,[...prefix,...richText(skills.map(skill=>skill.title).join(', '))])
        }
        c.y -= 2
      }
    } else for (const [i,e] of s.entries.entries()) {
      const locationFirst = academic && s.kind === 'educations'
      const body = {...c,x:c.x+(academic ? 7 : 0),width:c.width-(academic ? 7 : 0)}
      const title = await pair(body,entryTitle(e,s.kind),locationFirst ? e.location : e.dates,{font:bold,size:bodySize+.5})
      const subtitle = await pair(body,e.subtitle,locationFirst ? e.dates : e.location,{font:italic,size:bodySize})
      const details = []
      if (e.body.trim()) details.push({block:await layout(e.body,body.width)})
      for (const line of e.lines.filter(l=>l.enabled && l.text.trim())) {
        const text = line.text.trim().replace(/^[•*-]\s+/, '')
        details.push({bullet:true,block:await layout(text,body.width-15,{justify:true})})
      }
      if (s.kind === 'educations') {
        for (const runs of educationBullets(e)) details.push({education:true,bullet:true,block:await layout(runs,body.width-15)})
      }
      if (measureOnly) budget.entries[s.kind+':'+e.sourceId] = {
        header:Math.ceil(title.height+subtitle.height+7),
        body:e.body.trim() ? Math.ceil(details[0].block.height) : 0,
        bullets:details.filter(d=>d.bullet && !d.education).map(d=>Math.ceil(d.block.height+1)),
        education_details:Math.ceil(details.reduce((total,d)=>total+(d.education ? d.block.height+1 : 0),0)),
      }
      const first = details[0]
      const follow = title.height+subtitle.height+(first ? (first.bullet && first.block.height < H-2*margin-title.height-subtitle.height-30 ? first.block.height : first.block.leading) : 0)
      if (i === 0) await label(c,s.label,follow+3)
      room(c,follow+3)
      body.n=c.n; body.y=c.y
      title.draw()
      subtitle.draw()
      if (details.length && (title.height || subtitle.height)) body.y -= 2
      for (const {block,bullet} of details) {
        const offset = bullet ? 15 : 0
        const flow = {...body,x:body.x+offset,width:body.width-offset}
        paint(flow,block,{bullet,keep:bullet})
        body.n=flow.n; body.y=flow.y-1
      }
      c.n=body.n; c.y=body.y-5
    }
    c.y -= 5
  }
  page(0)
  if (measureOnly) return {pages:pages.length,budget,
    used:Math.max(0,top-main.y)+(side ? Math.max(0,top-rail.y) : 0)}
  onPageCount?.(doc.getPageCount())
  return new Blob([await doc.save()],{type:'application/pdf'})
}
