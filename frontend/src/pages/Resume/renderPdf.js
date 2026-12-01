import { skillGroups } from './draft.js'
import { PDFDocument, StandardFonts, PDFString, rgb } from '../../vendor/pdf-lib/pdf-lib.esm.min.js'

const W = 612, H = 792
const navy = rgb(.19,.23,.29), ink = rgb(.11,.13,.16), muted = rgb(.28,.31,.35), white = rgb(1,1,1)
const visible = e => [e.title,e.subtitle,e.location,e.dates,e.url,e.body,...e.lines.filter(l => l.enabled).map(l => l.text)].some(v => v?.trim())
const sidebarKinds = ['skills','languages','links']

export async function renderPdf(draft, onPageCount) {
  const doc = await PDFDocument.create()
  doc.setTitle(draft.title)
  const portrait = draft.style === 'portrait', classic = draft.style === 'academic'
  const regular = await doc.embedFont(classic ? StandardFonts.TimesRoman : StandardFonts.Helvetica)
  const bold = await doc.embedFont(classic ? StandardFonts.TimesRomanBold : StandardFonts.HelveticaBold)
  const italic = await doc.embedFont(classic ? StandardFonts.TimesRomanItalic : StandardFonts.HelveticaOblique)
  const contacts = draft.showContact===false ? [] : Object.entries(draft.contact).filter(([,v])=>v.trim()).map(([key,v])=>({value:v.trim(),text:draft.contactLabels===false ? v.trim() : key.charAt(0).toUpperCase()+key.slice(1)+': '+v.trim()}))
  const sections = draft.sections.filter(s => s.enabled).map(s => {
    if (s.kind !== 'skills') return {...s, entries:s.entries.filter(visible)}
    const groups = skillGroups(s).map(g => ({...g, skills:g.skills.filter(skill => skill.title.trim())}))
    return {...s, groups:groups.filter(g => g.skills.length), entries:groups.flatMap(g => g.skills)}
  }).filter(s => s.entries.length)
  const side = portrait && (contacts.length || sections.some(s => sidebarKinds.includes(s.kind)))
  const margin = 22
  const pages = []
  function page(n) {
    while (pages.length <= n) {
      const p = doc.addPage([W,H])
      if (side) p.drawRectangle({ x:0,y:0,width:174,height:H,color:rgb(.91,.92,.93) })
      pages.push(p)
    }
    return pages[n]
  }
  const glyphs = new Map()
  // Standard PDF fonts cover Latin text. Embed a transparent glyph image for other scripts.
  async function measure(word, font, size) {
    try { return { word, font, size, width:font.widthOfTextAtSize(word,size) } }
    catch {
      const key = font.name + '/' + word
      if (!glyphs.has(key)) {
        const canvas = document.createElement('canvas'), ctx = canvas.getContext('2d')
        const css = (font === bold ? 'bold ' : font === italic ? 'italic ' : '') + '48px sans-serif'
        ctx.font = css
        canvas.width = Math.ceil(ctx.measureText(word).width) || 1
        canvas.height = 66
        ctx.font = css
        ctx.fillText(word,0,50)
        glyphs.set(key, await doc.embedPng(canvas.toDataURL()))
      }
      const image = glyphs.get(key)
      return { image, size, width:image.width * size / 48 }
    }
  }
  function column(x,width,top) {
    return { x,width,y:top,n:0 }
  }
  function room(c,h) {
    if (c.y-h < 22) { c.n++; c.y=H-22 }
    return page(c.n)
  }
  async function paragraph(c, value, opts={}) {
    if (!value?.trim()) return
    const { size=10, font=regular, color=ink, align='left', indent=0 } = opts
    let row=[], width=0
    const limit=c.width-indent
    function flush() {
      const p=room(c,size*1.3)
      let x=c.x+indent+(align==='center' ? (limit-width)/2 : align==='right' ? limit-width : 0)
      const merged=[]
      for (const run of row) {
        const last=merged.at(-1)
        if (last && !last.image && !run.image && last.font===run.font) {
          last.word+=run.word; last.width+=run.width
        } else merged.push({...run})
      }
      if (/^https?:\/\//i.test(opts.href || '')) {
        const annotation=doc.context.obj({Type:'Annot',Subtype:'Link',Rect:[x,c.y-size*1.25,x+width,c.y],
          Border:[0,0,0],A:{Type:'Action',S:'URI',URI:PDFString.of(opts.href)}})
        p.node.addAnnot(doc.context.register(annotation))
      }
      for (const run of merged) {
        if (run.image) p.drawImage(run.image,{x,y:c.y-size*1.3,width:run.width,height:run.size*66/48})
        else if (run.word.trim()) p.drawText(run.word,{x,y:c.y-size,size,font:run.font,color})
        x+=run.width
      }
      c.y-=size*1.3
      row=[]; width=0
    }
    for (const part of value.trim().split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g)) {
      const strong=part.startsWith('**') && part.endsWith('**') && part.length>4
      const em=!strong && part.startsWith('*') && part.endsWith('*') && part.length>2
      const content=strong ? part.slice(2,-2) : em ? part.slice(1,-1) : part
      const face=strong ? bold : em ? italic : font
      for (const word of content.split(/(\n|[^\S\n]+)/).filter(Boolean)) {
        if (word==='\n') { flush(); continue }
        const run=await measure(word,face,size)
        if (width+run.width>limit && row.length) flush()
        if (!row.length && !word.trim()) continue
        if (run.width>limit) {
          for (const ch of word) {
            const unit=await measure(ch,face,size)
            if (width+unit.width>limit) flush()
            row.push(unit); width+=unit.width
          }
        } else { row.push(run); width+=run.width }
      }
    }
    if (row.length) flush()
  }
  const header=column(margin,W-margin*2,H-25)
  const photo=portrait && draft.photo
  const banner=portrait && Boolean(photo || draft.name.trim() || draft.headline.trim())
  if (banner) {
    const headerX=photo || side ? 188 : margin
    header.x=headerX; header.width=W-headerX-margin
    page(0).drawRectangle({x:0,y:H-100,width:W,height:100,color:navy})
    if (photo) page(0).drawImage(await doc.embedPng(photo),{x:42,y:H-93,width:78,height:78})
  }
  const heading={align:portrait ? 'left' : 'center',color:portrait ? white : ink}
  await paragraph(header,draft.name,{...heading,size:classic ? 24 : 22,font:bold})
  await paragraph(header,draft.headline,{...heading,size:11})
  if (!portrait) await paragraph(header,contacts.map(c=>c.text).join('  |  '),{align:'center',size:9,color:muted})
  const top=banner ? Math.min(H-122,header.y-12) : header.y-12
  const main=column(side ? 194 : margin, W-(side ? 194 : margin)-margin,top)
  const rail=column(17,140,top)
  async function label(c,text) {
    room(c,43)
    const marked=portrait && c===main && text.trim()
    if (marked) {
      const p=page(c.n)
      p.drawCircle({x:c.x+5,y:c.y-8,size:4.5,color:navy})
      p.drawLine({start:{x:c.x+5,y:c.y-13},end:{x:c.x+5,y:c.y-23},thickness:.7,color:muted})
    }
    await paragraph(c,classic || portrait ? text.toUpperCase() : text,{font:classic ? regular : bold,size:portrait ? 13 : 12,color:navy,indent:marked ? 17 : 0})
    page(c.n).drawLine({start:{x:c.x,y:c.y-1},end:{x:c.x+c.width,y:c.y-1},thickness:.6,color:muted})
    c.y-=7
  }
  if (portrait && contacts.length) {
    await label(rail,'Contact')
    for (const v of contacts) await paragraph(rail,v.text,{size:9,href:v.value})
    rail.y-=12
  }
  async function pair(c,left,right,opts={}) {
    if (!right) return paragraph(c,left,opts)
    const a={...c,width:c.width*.62}, b={...c,x:c.x+c.width*.65,width:c.width*.35}
    await paragraph(a,left,opts)
    await paragraph(b,right,{size:9,align:'right',color:muted})
    const end=a.n>b.n || (a.n===b.n && a.y<b.y) ? a : b
    c.n=end.n; c.y=end.y
  }
  for (const s of sections) {
    const c=portrait && sidebarKinds.includes(s.kind) ? rail : main
    await label(c,s.label)
    if (s.kind==='skills') {
      for (const group of s.groups) {
        if (!portrait) {
          const prefix=group.name.trim() ? '**'+group.name.trim()+'**: ' : ''
          await paragraph(c,prefix+group.skills.map(skill=>skill.title).join(', '))
          continue
        }
        room(c,28)
        await paragraph(c,group.name,{font:bold})
        for (const skill of group.skills) {
          room(c,23)
          await paragraph(c,skill.title)
          if (draft.bars && skill.rating) {
            const p=room(c,8)
            for(let i=0;i<5;i++) p.drawRectangle({x:c.x+i*18,y:c.y-5,width:15,height:3,color:i<skill.rating ? navy : rgb(.76,.78,.8)})
            c.y-=8
          }
        }
        c.y-=4
      }
    } else for (const e of s.entries) {
      room(c,26)
      const locationFirst=classic && s.kind==='educations'
      await pair(c,e.title,locationFirst ? e.location : e.dates,{font:bold,size:10.5})
      await pair(c,e.subtitle,locationFirst ? e.dates : e.location,{font:portrait ? regular : italic,size:10})
      await paragraph(c,e.url,{size:9,color:navy,href:e.url})
      await paragraph(c,e.body)
      for (const l of e.lines.filter(l => l.enabled && l.text.trim())) await paragraph(c,'•  '+l.text,{indent:6})
      c.y-=4
    }
    c.y-=7
  }
  page(0)
  onPageCount?.(doc.getPageCount())
  return new Blob([await doc.save()],{type:'application/pdf'})
}

