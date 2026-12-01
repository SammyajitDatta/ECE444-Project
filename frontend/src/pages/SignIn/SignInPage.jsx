import { Link, useLocation } from 'react-router'
import { signIn } from '../../api/auth.js'
import AuthForm from '../../components/AuthForm.jsx'
import FormField from '../../components/FormField.jsx'

export default function SignInPage({ onAuthenticated }) {
  const location = useLocation()
  function handleSignIn(fields) {
    return signIn({
      email: fields.get('email').trim(),
      password: fields.get('password'),
    })
  }

  return (
    <AuthForm
      title="Sign in"
      submitLabel="Sign in"
      pendingLabel="Signing in…"
      onSubmit={handleSignIn}
      onAuthenticated={onAuthenticated}
      googleButtonText="signin_with"
      footer={<>New to ApplyPilot? <Link to="/register">Create an account</Link></>}
    >
      {location.state?.passwordReset && <p role="status">Password updated. Sign in with your new password.</p>}
      <FormField label="Email or sample username" name="email" type="text" autoComplete="username" required />
      <FormField
        label="Password"
        name="password"
        type="password"
        autoComplete="current-password"
        maxLength={1024}
        required
      />
      <Link to="/forgot-password">Forgot password?</Link>
    </AuthForm>
  )
}

