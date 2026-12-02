export async function loadHeadshot(api, path, key) {
  if (!key) return ''
  const blob = await api(path+'?version='+encodeURIComponent(key), 'GET', undefined, true)
  return new Promise((resolve,reject)=>{
    const reader = new FileReader()
    reader.onload = ()=>resolve(reader.result)
    reader.onerror = ()=>reject(new Error('Could not read your headshot.'))
    reader.readAsDataURL(blob)
  })
}
