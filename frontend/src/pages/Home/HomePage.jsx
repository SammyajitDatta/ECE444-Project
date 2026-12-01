import { Link } from 'react-router'

export default function HomePage({ user }) {
  return <main className="workspace home"><h1>Hello {user.first_name || user.last_name || user.email}</h1>
    <Link className="primary-action" to="/profile">Edit your profile →</Link>
  </main>
}
