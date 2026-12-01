import { strToU8, zipSync } from 'fflate'
import { skillGroups } from './draft.js'
import { contactItems, educationBullets, resumeBodySize, entryTitle, richText } from './resumeText.js'

const office = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
const word = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
const mime = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
const xmlHeader = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
const railKinds = new Set(['skills', 'languages', 'links'])

function escapeXml(value) {
  return String(value ?? '').replace(/[^\t\n\r\u0020-\uD7FF\uE000-\uFFFD\u{10000}-\u{10FFFF}]/gu, '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;')
}

function paragraph(content, properties = '') {
  return content ? '<w:p><w:pPr>' + properties + '</w:pPr>' + content + '</w:p>' : ''
}

function relationships(items) {
  return '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
    items.map(({id, type, target, external}) => '<Relationship Id="' + id + '" Type="' + office + '/' + type +
      '" Target="' + escapeXml(target) + '"' + (external ? ' TargetMode="External"' : '') + '/>').join('') + '</Relationships>'
}

function photoDrawing() {
  return '<w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">' +
    '<wp:extent cx="990600" cy="990600"/><wp:docPr id="1" name="Headshot"/>' +
    '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">' +
    '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="0" name="Headshot"/><pic:cNvPicPr/></pic:nvPicPr>' +
    '<pic:blipFill><a:blip r:embed="photo"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>' +
    '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="990600" cy="990600"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>' +
    '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
}

function columns(sidebar, main) {
  const cell = (content, width, shade) => '<w:tc><w:tcPr><w:tcW w:w="' + width + '" w:type="dxa"/>' +
    (shade ? '<w:shd w:val="clear" w:fill="EEF0F3"/>' : '') + '</w:tcPr>' + (content || '<w:p/>') + '</w:tc>'
  return '<w:tbl><w:tblPr><w:tblW w:w="10800" w:type="dxa"/><w:tblLayout w:type="fixed"/>' +
    '<w:tblCellMar><w:left w:w="120" w:type="dxa"/><w:right w:w="120" w:type="dxa"/></w:tblCellMar></w:tblPr>' +
    '<w:tblGrid><w:gridCol w:w="3000"/><w:gridCol w:w="7800"/></w:tblGrid><w:tr>' +
    cell(sidebar, 3000, true) + cell(main, 7800, false) + '</w:tr></w:tbl><w:p/>'
}

export function renderWord(draft) {
  const size = resumeBodySize(draft.style)*2
  const portrait = draft.style === 'portrait'
  const academic = draft.style === 'academic'
  const font = academic ? 'Times New Roman' : 'Calibri'
  const accent = academic ? '000000' : portrait ? '243649' : '174A7A'
  const files = {}
  const rels = [{id:'styles', type:'styles', target:'styles.xml'}, {id:'lists', type:'numbering', target:'numbering.xml'}]
  function runs(value, format = '') {
    return (typeof value === 'string' ? richText(value) : value).map(run => {
      let style = format
      if (run.bold && !style.includes('<w:b/>')) style += '<w:b/>'
      if (run.italic && !style.includes('<w:i/>')) style += '<w:i/>'
      if (run.href) style += '<w:color w:val="'+accent+'"/><w:u w:val="single"/>'
      const content = '<w:r><w:rPr>'+style+'</w:rPr>'+run.text.split(/\r\n?|\n/).map(line=>
        '<w:t xml:space="preserve">'+escapeXml(line)+'</w:t>').join('<w:br/>')+'</w:r>'
      if (!run.href) return content
      const id = 'link' + rels.length
      rels.push({id, type:'hyperlink', target:run.href, external:true})
      return '<w:hyperlink r:id="'+id+'">'+content+'</w:hyperlink>'
    }).join('')
  }
  const heading = text => paragraph(runs(academic || portrait ? text.toUpperCase() : text), '<w:pStyle w:val="Heading1"/>')
  const bullet = '<w:keepLines/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr><w:jc w:val="both"/>'
  const contacts = contactItems(draft).map(item=>runs(item))
  const hasSidebar = portrait && (draft.photo || contacts.length || draft.sections.some(s=>
    s.enabled && railKinds.has(s.kind) && (s.entries.length || s.groups?.some(g=>g.skills.length))))
  const alignment = portrait ? '' : '<w:jc w:val="center"/>'
  let main = paragraph(runs(draft.name,'<w:b/><w:color w:val="'+accent+'"/><w:sz w:val="52"/>'), alignment) + paragraph(runs(draft.headline), alignment)
  let sidebar = ''
  if (portrait && draft.photo) {
    files['word/media/headshot.png'] = Uint8Array.from(atob(draft.photo.split(',')[1]), ch=>ch.charCodeAt(0))
    rels.push({id:'photo',type:'image',target:'media/headshot.png'})
    sidebar += photoDrawing()
  }
  if (portrait && contacts.length) sidebar += heading('Contact') + contacts.map(c=>paragraph(c)).join('')
  else main += paragraph(contacts.join(runs([{text:'   |   '}])), alignment)

  for (const section of draft.sections.filter(item=>item.enabled)) {
    let content = ''
    if (section.kind === 'skills') {
      for (const group of skillGroups(section)) {
        const skills = group.skills.filter(skill=>skill.title.trim()).map(skill=>
          skill.title + (portrait && draft.bars && skill.rating ? ' (' + skill.rating + '/5)' : ''))
        if (skills.length) content += paragraph((group.name.trim() ? runs([{text:group.name + ': ', bold:true}]) : '') + runs(skills.join(', ')))
      }
    } else {
      for (const item of section.entries) {
        const locationFirst = academic && section.kind === 'educations'
        const width = hasSidebar ? (railKinds.has(section.kind) ? 2760 : 7560) : 10800
        const pair = (left, right, format, spacing='') => paragraph(runs(left,format) +
          (right.trim() ? '<w:r><w:tab/></w:r>'+runs(right) : ''),
          '<w:keepNext/><w:tabs><w:tab w:val="right" w:pos="'+width+'"/></w:tabs>'+spacing)
        content += pair(entryTitle(item,section.kind), locationFirst ? item.location : item.dates, '<w:b/><w:sz w:val="'+(size+1)+'"/>',
          '<w:spacing w:before="65" w:after="12"/>')
        content += pair(item.subtitle, locationFirst ? item.dates : item.location, '<w:i/>')
        content += paragraph(runs(item.body))
        for (const line of item.lines.filter(l=>l.enabled && l.text.trim())) content += paragraph(runs(line.text.trim().replace(/^[•*-]\s+/, '')), bullet)
        if (section.kind === 'educations') {
          for (const detail of educationBullets(item)) content += paragraph(runs(detail), bullet)
        }
      }
    }
    if (!content) continue
    const block = heading(section.label) + content
    if (portrait && railKinds.has(section.kind)) sidebar += block
    else main += block
  }

  const body = sidebar ? columns(sidebar, main) : main
  const parts = {
    '[Content_Types].xml': '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' +
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="png" ContentType="image/png"/>' +
      ['document','styles','numbering'].map(name=>'<Override PartName="/word/'+name+'.xml" ContentType="'+'application/vnd.openxmlformats-officedocument.wordprocessingml.'+(name==='document'?'document.main':name)+'+xml"/>').join('') + '</Types>',
    '_rels/.rels': relationships([{id:'document',type:'officeDocument',target:'word/document.xml'}]),
    'word/_rels/document.xml.rels': relationships(rels),
    'word/document.xml': '<w:document xmlns:w="'+word+'" xmlns:r="'+office+'"><w:body>'+body+
      '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="720" w:right="720" w:bottom="720" w:left="720" w:header="360" w:footer="360" w:gutter="0"/></w:sectPr></w:body></w:document>',
    'word/styles.xml': '<w:styles xmlns:w="'+word+'"><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>' +
      '<w:pPr><w:spacing w:after="24" w:line="255" w:lineRule="auto"/></w:pPr><w:rPr><w:rFonts w:ascii="'+font+'" w:hAnsi="'+font+'"/><w:color w:val="'+(academic ? '000000' : '1A2129')+'"/><w:sz w:val="'+size+'"/></w:rPr></w:style>' +
      '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>' +
      '<w:pPr><w:keepNext/><w:pBdr><w:bottom w:val="single" w:sz="5" w:space="2" w:color="'+accent+'"/></w:pBdr><w:spacing w:before="150" w:after="80"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr>'+(academic ? '' : '<w:b/>')+'<w:color w:val="'+accent+'"/><w:sz w:val="'+(size+4)+'"/></w:rPr></w:style></w:styles>',
    'word/numbering.xml': '<w:numbering xmlns:w="'+word+'"><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/>' +
      '<w:pPr><w:tabs><w:tab w:val="num" w:pos="300"/></w:tabs><w:ind w:left="300" w:hanging="180"/></w:pPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>',
  }
  for (const [path,xml] of Object.entries(parts)) files[path] = strToU8(xmlHeader + xml)
  return new Blob([zipSync(files)], {type:mime})
}
