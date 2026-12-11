import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import '../components/admin/Admin.css'

const API_URL = import.meta.env.VITE_API_URL || 'http' + '://127.0.0.1:8000'

export default function ClientLogin() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const paymentReference = searchParams.get('reference')

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event) {
    event.preventDefault()
    setLoading(true)
    setError('')

    try {
      const body = new URLSearchParams()
      body.append('username', email)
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

      if (profile.role !== 'client') {
        throw new Error('Cet espace est réservé aux clients VIDA.')
      }

      sessionStorage.setItem('vida_client_token', result.access_token)
      navigate(
        paymentReference
          ? `/client/payment-return?reference=${encodeURIComponent(paymentReference)}`
          : '/client'
      )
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

        <div className="admin-auth-eyebrow">ESPACE CLIENT</div>
        <h1>Connexion</h1>

        <p className="admin-auth-description">
          Accédez à votre espace de surveillance VIDA.
        </p>

        <form onSubmit={handleSubmit} className="admin-auth-form">
          <label htmlFor="client-email">Adresse e-mail</label>
          <input
            id="client-email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="vous@entreprise.com"
            autoComplete="username"
            required
          />

          <label htmlFor="client-password">Mot de passe</label>
          <input
            id="client-password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="Votre mot de passe"
            autoComplete="current-password"
            required
          />

          {error && (
            <p className="admin-auth-error" role="alert">
              {error}
            </p>
          )}

          <button type="submit" disabled={loading}>
            {loading ? 'Connexion...' : 'Accéder à mon espace'}
          </button>
        </form>

        <Link to="/" className="admin-auth-back">
          Retour au site VIDA
        </Link>
      </div>
    </main>
  )
}
