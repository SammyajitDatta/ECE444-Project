import {useEffect, useState} from 'react'
import {loadHeadshot} from '../../../api/headshot.js'

export default function ProfileHeadshot({api, photoKey, onChange}) {
  const [image,setImage] = useState('')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  useEffect(()=>{
    let active = true
    setImage('')
    loadHeadshot(api,'/headshot',photoKey).then(data=>{if(active)setImage(data)})
      .catch(err=>{if(active)setError(err.message)})
    return ()=>{active=false}
  },[api,photoKey])

  async function update(file) {
    setError('');setBusy(true)
    try {
      const data = new FormData()
      if (file) data.set('file',file)
      const result = await api('/headshot',file ? 'POST' : 'DELETE',file ? data : undefined)
      onChange(result.headshot_key)
    } catch(err){setError(err.message)}
    finally{setBusy(false)}
  }
  return <section className="profile-headshot" aria-labelledby="headshot-heading">
    {image && <img src={image} width="72" height="72" alt="Your professional headshot"/>}
    <div className="headshot-content">
      <h3 id="headshot-heading">Professional headshot</h3>
      <small id="headshot-help">For the Portrait resume template. PNG, JPEG or iPhone HEIC/HEIF, up to 20 MiB.</small>
      <div className="headshot-actions">
        <label className="file-action">{photoKey ? 'Replace photo' : 'Upload photo'}
          <input type="file" disabled={busy} aria-describedby="headshot-help"
            accept="image/png,image/jpeg,image/heic,image/heif,.jpg,.jpeg,.png,.heic,.heif" onChange={event => {
              const file = event.target.files[0]
              event.target.value = ''
              if (file) update(file)
            }}/>
        </label>
        {photoKey && <button type="button" disabled={busy} onClick={()=>update(null)}>Remove headshot</button>}
      </div>
      {busy && <small role="status">Updating headshot…</small>}
      {error && <p role="alert" className="auth-error">{error}</p>}
    </div>
  </section>
}
