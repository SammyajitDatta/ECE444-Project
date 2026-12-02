export default function FormField({ label, hint, ...inputProps }) {
  const id = inputProps.name
  return (
    <div className="auth-field">
      <label htmlFor={id}>{label}</label>
      <input id={id} aria-describedby={hint ? id + '-hint' : undefined} {...inputProps} />
      {hint && <small id={id + '-hint'}>{hint}</small>}
    </div>
  )
}
