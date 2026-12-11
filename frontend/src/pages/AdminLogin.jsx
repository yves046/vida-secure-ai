import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import '../components/admin/Admin.css'
const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

export default function AdminLogin() {
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event) {
    event.preventDefault()
    setLoading(true)
    setError('')

    try {
      const body = new URLSearchParams()
      body.append('username', username)
      body.append('password', password)

      const response = await fetch(`${API_URL}/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
        },
        body,
      })

      const result = await response.json()

      if (!response.ok) {
        throw new Error('Adresse e-mail ou mot de passe incorrect.')
      }

      const profileResponse = await fetch(`${API_URL}/me`, {
        headers: {
          Authorization: `Bearer ${result.access_token}`,
        },
      })

      if (!profileResponse.ok) {
        throw new Error('Impossible de vérifier votre compte.')
      }

      const profile = await profileResponse.json()

      if (profile.role !== 'admin') {
        throw new Error('Accès réservé aux administrateurs VIDA.')
      }

      sessionStorage.setItem('vida_admin_token', result.access_token)
      navigate('/admin')
    } catch (err) {
      setError(err.message || 'Connexion impossible. Réessayez.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="admin-auth-page">
      <div className="admin-auth-card">
        <Link to="/" className="admin-auth-brand">
          <img src="/vida-logo.png" alt="VIDA Secure AI" />
        </Link>

        <div className="admin-auth-eyebrow">ESPACE ADMINISTRATION</div>
        <h1>Connexion</h1>
        <p className="admin-auth-description">
          Accédez à votre espace de gestion commerciale VIDA.
        </p>

        <form onSubmit={handleSubmit} className="admin-auth-form">
          <label htmlFor="admin-email">Adresse e-mail</label>
          <input
            id="admin-email"
            type="email"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="admin@vida.com"
            autoComplete="username"
            required
          />

          <label htmlFor="admin-password">Mot de passe</label>
          <input
            id="admin-password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="Votre mot de passe"
            autoComplete="current-password"
            required
          />

          {error && <p className="admin-auth-error" role="alert">{error}</p>}

          <button type="submit" disabled={loading}>
            {loading ? 'Connexion...' : 'Accéder à VIDA Admin'}
          </button>
        </form>

        <Link to="/" className="admin-auth-back">
          Retour au site VIDA
        </Link>
      </div>
    </main>
  )
}
