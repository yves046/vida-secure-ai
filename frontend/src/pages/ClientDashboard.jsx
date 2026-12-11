import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import '../components/client/Client.css'
import CameraZoneEditor from '../components/client/CameraZoneEditor'
import ScheduleManager from '../components/client/ScheduleManager'

const API_URL = import.meta.env.VITE_API_URL || 'http' + '://127.0.0.1:8000'

const HISTORICAL_PAGE_SIZE = 20

const navigation = [
  { id: 'overview', label: 'Vue générale', icon: '▦' },
  { id: 'cameras', label: 'Mes caméras', icon: '◉' },
  { id: 'schedule', label: 'Programmation', icon: '◷' },
  { id: 'health', label: 'Santé des caméras', icon: '⌁' },
  { id: 'incidents', label: 'Incidents et preuves', icon: '⚑' },
  { id: 'historical', label: 'Archives historiques', icon: '◴' },
  { id: 'subscription', label: 'Abonnement', icon: '◇' },
]

export default function ClientDashboard() {
  const navigate = useNavigate()
  const [activeSection, setActiveSection] = useState('overview')
  const [profile, setProfile] = useState(null)
  const [stats, setStats] = useState(null)
  const [cameras, setCameras] = useState([])
  const [editingCameraId, setEditingCameraId] = useState(null)
  const [alerts, setAlerts] = useState([])
  const [health, setHealth] = useState([])

  const [historicalAlerts, setHistoricalAlerts] = useState([])
  const [historicalTotal, setHistoricalTotal] = useState(0)
  const [historicalOffset, setHistoricalOffset] = useState(0)
  const [historicalLoading, setHistoricalLoading] = useState(false)
  const [historicalError, setHistoricalError] = useState('')
  const [historicalVideoId, setHistoricalVideoId] = useState(null)
  const [historicalVideoUrl, setHistoricalVideoUrl] = useState(null)
  const [historicalVideoLoadingId, setHistoricalVideoLoadingId] = useState(null)

  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState({})
  const [checkoutLoading, setCheckoutLoading] = useState('')
  const [checkoutError, setCheckoutError] = useState('')
  const [subscriptionCameraCount, setSubscriptionCameraCount] = useState(1)


  const logout = useCallback(() => {
    sessionStorage.removeItem('vida_client_token')
    navigate('/client/login')
  }, [navigate])

  const loadData = useCallback(async () => {
    const token = sessionStorage.getItem('vida_client_token')

    if (!token) {
      logout()
      return
    }

    const headers = { Authorization: `Bearer ${token}` }

    async function request(path) {
      const response = await fetch(`${API_URL}${path}`, { headers })

      if (response.status === 401) {
        logout()
        throw new Error('Session expirée.')
      }

      if (!response.ok) {
        const result = await response.json().catch(() => ({}))
        throw new Error(result.detail || `Erreur HTTP ${response.status}`)
      }

      return response.json()
    }

    const endpoints = [
      ['profile', '/me'],
      ['stats', '/stats'],
      ['cameras', '/cameras'],
      ['alerts', '/alerts'],
      ['health', '/camera-health'],
    ]

    const results = await Promise.allSettled(
      endpoints.map(([, path]) => request(path))
    )

    const nextErrors = {}

    results.forEach((result, index) => {
      const [key] = endpoints[index]

      if (result.status === 'fulfilled') {
        switch (key) {
          case 'profile': setProfile(result.value); break
          case 'stats': setStats(result.value); break
          case 'cameras': setCameras(result.value); break
          case 'alerts': setAlerts(result.value); break
          case 'health': setHealth(result.value); break
          default: break
        }
      } else {
        nextErrors[key] = result.reason.message
      }
    })

    setErrors(nextErrors)
    setLoading(false)
  }, [logout])

  const loadHistoricalAlerts = useCallback(async (offset = 0) => {
    const token = sessionStorage.getItem('vida_client_token')

    if (!token) {
      setHistoricalLoading(false)
      logout()
      return
    }

    setHistoricalLoading(true)
    setHistoricalError('')

    try {
      const response = await fetch(
        `${API_URL}/historical-alerts?limit=${HISTORICAL_PAGE_SIZE}&offset=${offset}`,
        { headers: { Authorization: `Bearer ${token}` } }
      )

      if (response.status === 401) {
        logout()
        return
      }

      const result = await response.json().catch(() => ({}))

      if (!response.ok) {
        throw new Error(result.detail || `Erreur HTTP ${response.status}`)
      }

      const items = Array.isArray(result.items) ? result.items : []
      const total = Number(result.total)

      setHistoricalAlerts(items)
      setHistoricalTotal(
        Number.isFinite(total) && total >= 0 ? total : items.length
      )
    } catch (error) {
      setHistoricalError(
        error.message || 'Impossible de charger les archives historiques.'
      )
    } finally {
      setHistoricalLoading(false)
    }
  }, [logout])

  const openHistoricalVideo = useCallback(async (alertId) => {
    const token = sessionStorage.getItem('vida_client_token')

    if (!token) {
      logout()
      return
    }

    setHistoricalVideoLoadingId(alertId)
    setHistoricalError('')

    try {
      const response = await fetch(
        `${API_URL}/secure-alert-video/${alertId}`,
        { headers: { Authorization: `Bearer ${token}` } }
      )

      if (response.status === 401) {
        logout()
        return
      }

      if (!response.ok) {
        const result = await response.json().catch(() => ({}))
        throw new Error(
          result.detail || 'Cette vidéo ne peut pas être consultée.'
        )
      }

      const blob = await response.blob()

      if (!blob.size) {
        throw new Error('Le fichier vidéo reçu est vide.')
      }

      setHistoricalVideoUrl(URL.createObjectURL(blob))
      setHistoricalVideoId(alertId)
    } catch (error) {
      setHistoricalError(
        error.message || 'Impossible de lire cette vidéo.'
      )
      setHistoricalVideoUrl(null)
      setHistoricalVideoId(null)
    } finally {
      setHistoricalVideoLoadingId(null)
    }
  }, [logout])


  useEffect(() => {
    loadData()
  }, [loadData])

  useEffect(() => {
    if (activeSection === 'historical') {
      loadHistoricalAlerts(historicalOffset)
    }
  }, [activeSection, historicalOffset, loadHistoricalAlerts])

  useEffect(() => {
    return () => {
      if (historicalVideoUrl) {
        URL.revokeObjectURL(historicalVideoUrl)
      }
    }
  }, [historicalVideoUrl])


  if (loading) {
    return <div className="client-loading">Chargement de votre espace VIDA...</div>
  }

  const pageTitle = navigation.find(item => item.id === activeSection)?.label

  function renderOverview() {
    return (
      <>
        <div className="client-welcome">
          <div>
            <h2>Bienvenue dans votre espace VIDA</h2>
            <p>Voici un aperçu de votre système de surveillance.</p>
          </div>
          <button className="client-refresh" onClick={loadData}>↻ Actualiser</button>
        </div>

        <div className="client-stats">
          <article className="client-stat">
            <span>Caméras enregistrées</span>
            <strong>{stats?.cameras ?? '—'}</strong>
          </article>
          <article className="client-stat">
            <span>Caméras actives</span>
            <strong>{stats?.online_cameras ?? '—'}</strong>
          </article>
          <article className="client-stat">
            <span>Caméras hors ligne</span>
            <strong>{stats?.offline_cameras ?? '—'}</strong>
          </article>
          <article className="client-stat">
            <span>Incidents enregistrés</span>
            <strong>{stats?.alerts ?? '—'}</strong>
          </article>
        </div>

        <section className="client-panel">
          <div className="client-section-heading">
            <div>
              <h2>État de mes caméras</h2>
              <p>État actuel des équipements enregistrés.</p>
            </div>
            <button onClick={() => setActiveSection('cameras')}>Voir tout →</button>
          </div>

          {errors.cameras ? (
            <p className="client-error">{errors.cameras}</p>
          ) : cameras.length === 0 ? (
            <p className="client-empty">Aucune caméra enregistrée pour le moment.</p>
          ) : (
            <div className="client-list">
              {cameras.slice(0, 5).map(camera => (
                <div className="client-list-row" key={camera.id}>
                  <div>
                    <strong>{camera.camera_name}</strong>
                    <small>{camera.site_name || camera.location || 'Emplacement non renseigné'}</small>
                  </div>
                  <span className={`client-status ${camera.status === 'ACTIVE' ? 'online' : 'offline'}`}>
                    {camera.status || 'INCONNU'}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="client-panel">
          <div className="client-section-heading">
            <div>
              <h2>Derniers incidents</h2>
              <p>Les événements de sécurité les plus récents.</p>
            </div>
            <button onClick={() => setActiveSection('incidents')}>Voir tout →</button>
          </div>
          {errors.alerts ? (
            <p className="client-error">{errors.alerts}</p>
          ) : alerts.length === 0 ? (
            <p className="client-empty">Aucun incident enregistré.</p>
          ) : (
            <div className="client-list">
              {alerts.slice(0, 5).map((alert, index) => (
                <div className="client-list-row" key={alert.id || index}>
                  <div>
                    <strong>{alert.type || 'Événement détecté'}</strong>
                    <small>{alert.zone || 'Zone non précisée'}</small>
                  </div>
                  <span className="client-muted">
                    {alert.timestamp ? new Date(alert.timestamp).toLocaleString('fr-FR') : 'Date inconnue'}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      </>
    )
  }

  function renderCameras() {
    const token = sessionStorage.getItem('vida_client_token')

    return (
      <section className="client-panel">
        <div className="client-section-heading">
          <div>
            <h2>Mes équipements</h2>
            <p>Gérez vos caméras et leurs zones de surveillance.</p>
          </div>
          <span className="client-count">{cameras.length} caméra(s)</span>
        </div>

        {errors.cameras ? (
          <p className="client-error">{errors.cameras}</p>
        ) : cameras.length === 0 ? (
          <p className="client-empty">Vous n'avez pas encore ajouté de caméra.</p>
        ) : (
          <div className="client-list">
            {cameras.map(camera => (
              <div className="client-camera-item" key={camera.id}>
                <div className="client-list-row">
                  <div>
                    <strong>{camera.camera_name}</strong>
                    <small>{camera.site_name || camera.location || 'Emplacement non renseigné'}</small>
                    <small>{camera.description || ''}</small>
                  </div>

                  <span className={`client-status ${camera.status === 'ACTIVE' ? 'online' : 'offline'}`}>
                    {camera.status || 'INCONNU'}
                  </span>
                </div>

                <button
                  type="button"
                  className="client-zone-toggle"
                  onClick={() => setEditingCameraId(
                    editingCameraId === camera.id ? null : camera.id
                  )}
                >
                  {editingCameraId === camera.id ? 'Fermer l’éditeur' : 'Configurer les zones'}
                </button>

                {editingCameraId === camera.id && (
                  <CameraZoneEditor
                    camera={camera}
                    apiUrl={API_URL}
                    token={token}
                    onSaved={loadData}
                  />
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    )
  }

  function renderHealth() {
    return (
      <section className="client-panel">
        <div className="client-section-heading">
          <div>
            <h2>Historique de santé</h2>
            <p>Interruptions et rétablissements des flux vidéo.</p>
          </div>
        </div>
        {errors.health ? (
          <p className="client-error">{errors.health}</p>
        ) : health.length === 0 ? (
          <p className="client-empty">Aucune interruption enregistrée pour le moment.</p>
        ) : (
          <div className="client-list">
            {health.map(event => (
              <div className="client-list-row" key={event.id}>
                <div>
                  <strong>{event.camera_name}</strong>
                  <small>{event.reason}</small>
                  <small>Début : {new Date(event.started_at).toLocaleString('fr-FR')}</small>
                  {event.resolved_at && (
                    <small>Rétablissement : {new Date(event.resolved_at).toLocaleString('fr-FR')}</small>
                  )}
                </div>
                <span className={`client-status ${event.status === 'RESOLVED' ? 'online' : 'offline'}`}>
                  {event.status}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>
    )
  }

  function renderIncidents() {
    return (
      <section className="client-panel">
        <div className="client-section-heading">
          <div>
            <h2>Incidents et preuves</h2>
            <p>Consultez les événements enregistrés par VIDA.</p>
          </div>
        </div>
        {errors.alerts ? (
          <p className="client-error">{errors.alerts}</p>
        ) : alerts.length === 0 ? (
          <p className="client-empty">Aucun incident disponible.</p>
        ) : (
          <div className="client-list">
            {alerts.map((alert, index) => (
              <div className="client-list-row" key={alert.id || index}>
                <div>
                  <strong>{alert.type || 'Événement détecté'}</strong>
                  <small>Zone : {alert.zone || 'Non précisée'}</small>
                  <small>Personnes détectées : {alert.persons ?? 'Non précisé'}</small>
                  <small>{alert.timestamp ? new Date(alert.timestamp).toLocaleString('fr-FR') : 'Date inconnue'}</small>
                </div>
                <div className="client-evidence">
                  {alert.image && <span>Image disponible</span>}
                  {alert.video && <span>Vidéo disponible</span>}
                  {alert.pdf && <span>Rapport PDF disponible</span>}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    )
  }


  function renderHistoricalAlerts() {
    const totalPages = Math.max(
      1,
      Math.ceil(historicalTotal / HISTORICAL_PAGE_SIZE)
    )
    const currentPage =
      Math.floor(historicalOffset / HISTORICAL_PAGE_SIZE) + 1

    const statusLabels = {
      FIRST_FRAME_OK: 'Vidéo disponible',
      NO_REFERENCE: 'Aucune référence vidéo',
      NO_VIDEO_STREAM: 'Flux vidéo inexploitable',
      UNVERIFIED_CONTENT: 'Contenu vidéo non vérifié',
      MISSING_FILE: 'Fichier vidéo manquant',
    }

    return (
      <section className="client-panel">
        <div className="client-section-heading">
          <div>
            <h2>Archives historiques</h2>
            <p>Consultez les anciennes alertes et les preuves vidéo disponibles.</p>
          </div>
          <span className="client-count">
            {historicalTotal.toLocaleString('fr-FR')} archive(s)
          </span>
        </div>

        <div className="client-section-heading">
          <span className="client-muted">
            {historicalTotal > 0
              ? `Page ${currentPage} sur ${totalPages}`
              : 'Aucune archive'}
          </span>
          <button
            type="button"
            onClick={() => loadHistoricalAlerts(historicalOffset)}
            disabled={historicalLoading}
          >
            {historicalLoading ? 'Chargement...' : '↻ Actualiser'}
          </button>
        </div>

        {historicalError && (
          <p className="client-error">{historicalError}</p>
        )}

        {historicalLoading ? (
          <p className="client-empty">Chargement des archives historiques...</p>
        ) : historicalAlerts.length === 0 && !historicalError ? (
          <p className="client-empty">Aucune archive historique disponible.</p>
        ) : (
          <div className="client-list">
            {historicalAlerts.map(alert => {
              const playable = alert.video_status === 'FIRST_FRAME_OK'
              const videoOpen =
                historicalVideoId === alert.id && Boolean(historicalVideoUrl)

              return (
                <article className="client-camera-item" key={alert.id}>
                  <div className="client-list-row">
                    <div>
                      <strong>
                        {alert.message ||
                          `Alerte historique #${alert.source_alert_id ?? alert.id}`}
                      </strong>
                      <small>
                        Date : {alert.timestamp
                          ? new Date(alert.timestamp).toLocaleString('fr-FR')
                          : 'Inconnue'}
                      </small>
                      <small>
                        Référence : #{alert.source_alert_id ?? alert.id}
                      </small>
                    </div>
                    <span className="client-muted">
                      {statusLabels[alert.video_status] || 'Statut inconnu'}
                    </span>
                  </div>

                  {playable && (
                    <div className="client-evidence">
                      <button
                        type="button"
                        disabled={historicalVideoLoadingId === alert.id}
                        onClick={() => {
                          if (videoOpen) {
                            setHistoricalVideoId(null)
                            setHistoricalVideoUrl(null)
                          } else {
                            openHistoricalVideo(alert.id)
                          }
                        }}
                      >
                        {historicalVideoLoadingId === alert.id
                          ? 'Chargement de la vidéo...'
                          : videoOpen
                            ? 'Fermer la vidéo'
                            : 'Lire la vidéo'}
                      </button>
                    </div>
                  )}

                  {videoOpen && (
                    <video
                      controls
                      preload="metadata"
                      src={historicalVideoUrl}
                      style={{
                        display: 'block',
                        width: '100%',
                        maxWidth: '720px',
                        marginTop: '12px',
                      }}
                    >
                      Votre navigateur ne prend pas en charge la lecture vidéo.
                    </video>
                  )}
                </article>
              )
            })}
          </div>
        )}

        {historicalTotal > HISTORICAL_PAGE_SIZE && (
          <div className="client-section-heading">
            <button
              type="button"
              disabled={historicalLoading || historicalOffset === 0}
              onClick={() => {
                setHistoricalOffset(
                  Math.max(0, historicalOffset - HISTORICAL_PAGE_SIZE)
                )
                setHistoricalVideoId(null)
                setHistoricalVideoUrl(null)
              }}
            >
              ← Précédent
            </button>

            <span className="client-muted">
              Page {currentPage} / {totalPages}
            </span>

            <button
              type="button"
              disabled={
                historicalLoading ||
                historicalOffset + HISTORICAL_PAGE_SIZE >= historicalTotal
              }
              onClick={() => {
                setHistoricalOffset(
                  historicalOffset + HISTORICAL_PAGE_SIZE
                )
                setHistoricalVideoId(null)
                setHistoricalVideoUrl(null)
              }}
            >
              Suivant →
            </button>
          </div>
        )}
      </section>
    )
  }

  async function startCheckout(cameraCount) {
    const token = sessionStorage.getItem('vida_client_token')

    if (!token) {
      logout()
      return
    }

    setCheckoutLoading(String(cameraCount))
    setCheckoutError('')

    try {
      const response = await fetch(`${API_URL}/payments/checkout`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ camera_count: cameraCount }),
      })

      const result = await response.json().catch(() => ({}))

      if (response.status === 401) {
        logout()
        return
      }

      if (!response.ok) {
        throw new Error(result.detail || 'Impossible de créer la session de paiement.')
      }

      const checkoutUrl = new URL(result.checkout_url)

      if (checkoutUrl.protocol !== 'https:') {
        throw new Error('Adresse de paiement sécurisée invalide.')
      }

      window.location.assign(checkoutUrl.toString())
    } catch (error) {
      setCheckoutError(error.message || 'Une erreur est survenue.')
      setCheckoutLoading('')
    }
  }

  function renderSubscription() {
    const minimumCameraCount = Math.min(10, Math.max(1, cameras.length))
    const selectedCameraCount = Math.max(
      subscriptionCameraCount,
      minimumCameraCount
    )
    const subscriptionPrice = 15000 + (selectedCameraCount - 1) * 10000

    return (
      <>
        <section className="client-panel">
          <div className="client-section-heading">
            <div>
              <h2>Mon abonnement</h2>
              <p>Informations relatives à votre compte VIDA.</p>
            </div>
          </div>

          {errors.profile ? (
            <p className="client-error">{errors.profile}</p>
          ) : profile ? (
            <div className="client-account">
              <div><span>Adresse e-mail</span><strong>{profile.email}</strong></div>
              <div><span>Type de compte</span><strong>{profile.role}</strong></div>
              <div><span>Abonnement payant</span><strong>{profile.paid ? 'Actif' : 'Non activé'}</strong></div>
              <div><span>Fin de l'abonnement</span><strong>{profile.paid_until ? new Date(profile.paid_until).toLocaleDateString('fr-FR') : 'Non renseignée'}</strong></div>
              <div><span>Début de l'essai</span><strong>{profile.trial_started_at ? new Date(profile.trial_started_at).toLocaleDateString('fr-FR') : 'Non renseigné'}</strong></div>
              <div><span>Fin de l'essai</span><strong>{profile.trial_until ? new Date(profile.trial_until).toLocaleDateString('fr-FR') : 'Non renseignée'}</strong></div>
            </div>
          ) : (
            <p className="client-empty">Informations du compte indisponibles.</p>
          )}
        </section>

        <section className="client-panel">
          <div className="client-section-heading">
            <div>
              <h2>Choisir une offre VIDA</h2>
              <p>Abonnement mensuel payable via SasPay.</p>
            </div>
          </div>

          {checkoutError && (
            <p className="client-error">{checkoutError}</p>
          )}

          <div className="client-pricing-calculator">
            <div className="client-pricing-row">
              <label htmlFor="client-camera-count">Nombre de caméras</label>
              <strong>
                {selectedCameraCount} {selectedCameraCount > 1 ? 'caméras' : 'caméra'}
              </strong>
            </div>

            <input
              id="client-camera-count"
              className="client-pricing-range"
              type="range"
              min={minimumCameraCount}
              max="10"
              step="1"
              value={selectedCameraCount}
              onChange={event => setSubscriptionCameraCount(Number(event.target.value))}
              aria-label="Nombre de caméras à souscrire"
            />

            <div className="client-pricing-range-labels">
              <span>{minimumCameraCount} caméra(s)</span>
              <span>10 caméras</span>
            </div>

            <div className="client-pricing-summary">
              <span>Montant de votre abonnement mensuel</span>
              <strong>{subscriptionPrice.toLocaleString('fr-FR')} FCFA</strong>
              <small>
                15 000 FCFA pour la première caméra, puis
                10 000 FCFA par caméra supplémentaire.
              </small>
            </div>

            {cameras.length > 0 && (
              <p className="client-pricing-note">
                Votre compte possède déjà {cameras.length} caméra(s).
                Le choix proposé ne peut pas être inférieur à ce nombre.
              </p>
            )}

            <button
              type="button"
              className="client-pricing-button"
              onClick={() => startCheckout(selectedCameraCount)}
              disabled={Boolean(checkoutLoading) || minimumCameraCount > 10}
            >
              {checkoutLoading === String(selectedCameraCount)
                ? 'Préparation...'
                : 'Continuer avec SasPay'}
            </button>

            <p className="client-pricing-note">
              Pour plus de 10 caméras, contactez l'équipe VIDA.
            </p>
          </div>
        </section>
      </>
    )
  }

  return (
    <div className="client-layout">
      <aside className="client-sidebar">
        <div className="client-brand">
          <img src="/vida-logo.png" alt="VIDA Secure AI" />
          <span>ESPACE CLIENT</span>
        </div>

        <nav className="client-nav">
          {navigation.map(item => (
            <button
              key={item.id}
              className={activeSection === item.id ? 'active' : ''}
              onClick={() => setActiveSection(item.id)}
            >
              <span>{item.icon}</span>{item.label}
            </button>
          ))}
        </nav>

        <div className="client-sidebar-bottom">
          <small>Connecté en tant que</small>
          <strong>{profile?.email || 'Client VIDA'}</strong>
          <button onClick={logout}>Déconnexion</button>
        </div>
      </aside>

      <main className="client-main">
        <header className="client-topbar">
          <div>
            <span className="client-eyebrow">VIDA SECURE AI</span>
            <h1>{pageTitle}</h1>
          </div>
          <div className="client-topbar-user">{profile?.email}</div>
        </header>

        {Object.entries(errors).some(([key]) => key !== 'profile') && (
          <div className="client-notice">
            Certaines données ne sont pas disponibles. Vérifiez votre abonnement ou réessayez.
          </div>
        )}

        {activeSection === 'overview' && renderOverview()}
        {activeSection === 'cameras' && renderCameras()}
        {activeSection === 'schedule' && (
          <ScheduleManager
            cameras={cameras}
            apiUrl={API_URL}
            token={sessionStorage.getItem('vida_client_token')}
          />
        )}
        {activeSection === 'health' && renderHealth()}
        {activeSection === 'incidents' && renderIncidents()}
        {activeSection === 'historical' && renderHistoricalAlerts()}
        {activeSection === 'subscription' && renderSubscription()}
      </main>
    </div>
  )
}
