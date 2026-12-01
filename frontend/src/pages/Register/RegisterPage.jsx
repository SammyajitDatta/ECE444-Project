import { Link } from 'react-router'
import { register } from '../../api/auth.js'
import AuthForm from '../../components/AuthForm.jsx'
import FormField from '../../components/FormField.jsx'

export default function RegisterPage({ onAuthenticated }) {
  function handleRegister(fields) {
    const firstName = fields.get('first_name').trim()
    if (!firstName) throw new Error('Enter your first name.')

    return register({
      first_name: firstName,
      last_name: fields.get('last_name').trim() || null,
      email: fields.get('email').trim(),
      password: fields.get('password'),
    })
  }

  return (
    <AuthForm
      title="Create an account"
      submitLabel="Create account"
      pendingLabel="Creating account…"
      onSubmit={handleRegister}
      onAuthenticated={onAuthenticated}
      googleButtonText="signup_with"
      footer={<>Already have an account? <Link to="/login">Sign in</Link></>}
    >
      <div className="auth-name-fields">
        <FormField label="First name" name="first_name" autoComplete="given-name" maxLength={100} required />
        <FormField label="Last name (optional)" name="last_name" autoComplete="family-name" maxLength={100} />
      </div>
      <FormField label="Email" name="email" type="email" autoComplete="username" required />
      <FormField
        label="Password"
        name="password"
        type="password"
        autoComplete="new-password"
        minLength={12}
        maxLength={1024}
        hint="Use at least 12 characters."
        required
      />
    </AuthForm>
  )
}

