import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { getAuthConfig } from '../api/auth.js'

let googleIdentity
let activeButton
let buttonCount = 0

function loadGoogleIdentity() {
  googleIdentity ??= initializeGoogleIdentity().catch((error) => {
    googleIdentity = undefined
    throw error
  })
  return googleIdentity
}

async function initializeGoogleIdentity() {
  const { google_client_id: clientId } = await getAuthConfig()
  if (!clientId) return null

  const identity = await new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = 'https://accounts.google.com/gsi/client'
    script.async = true

    function fail() {
      script.remove()
      reject(new Error('Could not load Google sign-in.'))
    }

    script.onload = () => {
      const accounts = window.google?.accounts?.id
      if (accounts) resolve(accounts)
      else fail()
    }
    script.onerror = fail
    document.head.append(script)
  })

  identity.initialize({
    client_id: clientId,
    callback: ({ credential, state }) => {
      if (credential && activeButton && (!state || activeButton.id === state)) {
        activeButton.receive(credential)
      }
    },
  })
  return identity
}

export default function GoogleSignIn({ text, onCredential, disabled }) {
  const container = useRef(null)
  const [unavailable, setUnavailable] = useState(false)
  const receiveCredential = useEffectEvent((credential) => onCredential(credential))

  useEffect(() => {
    const element = container.current
    const id = 'applypilot-google-' + ++buttonCount
    let mounted = true

    loadGoogleIdentity().then((identity) => {
      if (!mounted || !identity) return
      activeButton = { id, receive: receiveCredential }
      identity.renderButton(element, {
        text,
        theme: 'outline',
        size: 'large',
        state: id,
      })
    }).catch(() => {
      if (mounted) setUnavailable(true)
    })

    return () => {
      mounted = false
      if (activeButton?.id === id) activeButton = undefined
      element.replaceChildren()
    }
  }, [text])

  return (
    <>
      <div className="auth-google" ref={container} inert={disabled} />
      {unavailable && (
        <p className="auth-error auth-google-error" role="status">
          Google sign-in is unavailable. Try again later or use email and password.
        </p>
      )}
    </>
  )
}
