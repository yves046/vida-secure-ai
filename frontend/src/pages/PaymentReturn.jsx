
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'

const API_URL = import.meta.env.VITE_API_URL || 'http' + '://127.0.0.1:8000'

const MAX_ATTEMPTS = 12
const POLL_INTERVAL = 5000

export default function PaymentReturn() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()

  const reference = searchParams.get('reference')

  const [status, setStatus] = useState('checking')
  const [message, setMessage] = useState(
    'Vérification du paiement auprès de VIDA...'
  )
  const [checking, setChecking] = useState(false)
  const [attempts, setAttempts] = useState(0)
  const verificationInFlight = useRef(false)

  const verifyPayment = useCallback(async () => {
    const token = sessionStorage.getItem('vida_client_token')

    if (!token) {
      setStatus('error')
      setMessage(
        'Votre session client a expiré. Connectez-vous pour vérifier votre paiement.'
      )
      return
    }

    if (!reference) {
      setStatus('error')
      setMessage(
        'Référence de paiement absente de l’adresse de retour.'
      )
      return
    }

    if (verificationInFlight.current) return
    verificationInFlight.current = true
    setChecking(true)

    try {
      const response = await fetch(
        `${API_URL}/payments/${encodeURIComponent(reference)}/status`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      )

      const result = await response.json().catch(() => ({}))

      if (response.status === 401) {
        sessionStorage.removeItem('vida_client_token')
        setStatus('error')
        setMessage(
          'Votre session a expiré. Reconnectez-vous pour vérifier le paiement.'
        )
      } else if (!response.ok) {
        setStatus('error')
        setMessage(
          result.detail || 'Impossible de vérifier le paiement.'
        )
      } else if (result.status === 'paid') {
        setStatus('paid')
        setMessage(
          'Paiement confirmé. Votre abonnement VIDA est activé.'
        )
      } else if (result.status === 'failed') {
        setStatus('failed')
        setMessage('Le paiement a échoué ou a été annulé.')
      } else {
        setStatus('pending')
        setMessage(
          'Paiement en attente de confirmation. VIDA vérifie automatiquement son statut.'
        )
      }
    } catch {
      setStatus('error')
      setMessage(
        'Erreur de connexion. Réessayez dans quelques instants.'
      )
    } finally {
      verificationInFlight.current = false
      setChecking(false)
    }
  }, [reference])

  useEffect(() => {
    verifyPayment()
  }, [verifyPayment])

  useEffect(() => {
    if (
      status !== 'pending' ||
      checking ||
      attempts >= MAX_ATTEMPTS
    ) {
      return
    }

    const timer = setTimeout(() => {
      setAttempts(previous => previous + 1)
      verifyPayment()
    }, POLL_INTERVAL)

    return () => clearTimeout(timer)
  }, [status, checking, attempts, verifyPayment])

  function handleManualVerification() {
    setAttempts(0)
    verifyPayment()
  }

  return (
    <main className="payment-return">
      <section className="payment-return-card">
        <img src="/vida-logo.png" alt="VIDA Secure AI" />

        <h1>Vérification du paiement</h1>

        <p>{message}</p>

        {status === 'pending' && (
          <p>
            Vérification automatique : {attempts}/{MAX_ATTEMPTS}
          </p>
        )}

        {status === 'paid' && (
          <button onClick={() => navigate('/client')}>
            Accéder à mon espace client
          </button>
        )}

        {(status === 'pending' || status === 'error') && (
          <>
            {status === 'pending' && attempts >= MAX_ATTEMPTS && (
              <p>
                La vérification automatique est terminée.
                Vous pouvez vérifier manuellement.
              </p>
            )}

            <button
              onClick={handleManualVerification}
              disabled={checking}
            >
              {checking ? 'Vérification...' : 'Vérifier à nouveau'}
            </button>
            {status === 'error' && (
              <button
                onClick={() => navigate(
                  reference
                    ? `/client/login?reference=${encodeURIComponent(reference)}`
                    : '/client/login'
                )}
              >
                Se connecter
              </button>
            )}
          </>
        )}

        {status === 'failed' && (
          <button onClick={() => navigate('/client')}>
            Retour à mon espace client
          </button>
        )}
      </section>
    </main>
  )
}

