import { useState } from 'react'
import './App.css'
const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'
const features = [
  {
    number: '01',
    title: 'Détection intelligente',
    description:
      'Identifiez automatiquement les personnes et les activités détectées par vos caméras.',
    icon: '◉',
  },
  {
    number: '02',
    title: 'Zones interdites',
    description:
      'Définissez des zones sensibles et détectez les intrusions dans les espaces protégés.',
    icon: '⌖',
  },
  {
    number: '03',
    title: 'Alertes instantanées',
    description:
      'Recevez des notifications lorsqu’un événement de sécurité nécessite votre attention.',
    icon: '⌁',
  },
  {
    number: '04',
    title: 'Rapports et preuves',
    description:
      'Retrouvez les incidents, les captures et les rapports pour faciliter vos vérifications.',
    icon: '▤',
  },
]

function App() {
  const [isMenuOpen, setIsMenuOpen] = useState(false)
  const [cameraCount, setCameraCount] = useState(1)
  const [formData, setFormData] = useState({
    full_name: '', company_name: '', email: '',
    phone: '', camera_count: '', message: '',
  })
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [formStatus, setFormStatus] = useState({ type: '', message: '' })

  async function handleSubmit(event) {
    event.preventDefault()
    setIsSubmitting(true)
    setFormStatus({ type: '', message: '' })

    try {
      const response = await fetch(`${API_URL}/leads`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...formData,
          camera_count: formData.camera_count ? Number(formData.camera_count) : null,
        }),
      })
      const result = await response.json()

      if (!response.ok) {
        throw new Error(response.status === 422
          ? 'Vérifiez les informations saisies.'
          : result.detail || 'Une erreur est survenue.')
      }

      setFormStatus({
        type: 'success',
        message: 'Votre demande a bien été enregistrée. L’équipe VIDA pourra vous recontacter.',
      })
      setFormData({
        full_name: '', company_name: '', email: '',
        phone: '', camera_count: '', message: '',
      })
    } catch (error) {
      setFormStatus({ type: 'error', message: error.message })
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="site-shell">
      <header className="navbar">
        <a className="brand" href="#accueil" aria-label="VIDA Secure AI, accueil">
          <img className="brand-logo" src="/vida-logo.png" alt="VIDA Secure AI" />
        </a>

        <nav className={`nav-links ${isMenuOpen ? 'open' : ''}`}>
          <a href="#accueil" onClick={() => setIsMenuOpen(false)}>Accueil</a>
          <a href="#fonctionnalites" onClick={() => setIsMenuOpen(false)}>Fonctionnalités</a>
          <a href="#solutions" onClick={() => setIsMenuOpen(false)}>Solutions</a>
          <a href="#contact" onClick={() => setIsMenuOpen(false)}>Contact</a>
        </nav>

        <a className="nav-cta" href="#contact" onClick={() => setIsMenuOpen(false)}>
          Demander une démo <span>↗</span>
        </a>

        <button
          className={`mobile-menu-toggle ${isMenuOpen ? 'active' : ''}`}
          type="button"
          aria-label={isMenuOpen ? 'Fermer le menu' : 'Ouvrir le menu'}
          aria-expanded={isMenuOpen}
          onClick={() => setIsMenuOpen(!isMenuOpen)}
        >
          <span></span>
          <span></span>
          <span></span>
        </button>
      </header>

      <main>
        <section className="hero-section" id="accueil">
          <div className="hero-glow" />
          <div className="hero-content">
            <div className="eyebrow">
              <span className="status-dot" />
              INTELLIGENCE ARTIFICIELLE & SÉCURITÉ
            </div>

            <h1>
              Vos caméras voient.
              <br />
              <span>VIDA comprend.</span>
            </h1>

            <p className="hero-description">
              Transformez votre vidéosurveillance en un système intelligent
              capable de détecter les événements importants et de vous alerter.
            </p>

            <div className="hero-actions">
              <a className="button-primary" href="#contact">
                Demander une démonstration <span>→</span>
              </a>
              <a className="button-secondary" href="#fonctionnalites">
                Découvrir VIDA
              </a>
            </div>

            <div className="hero-note">
              <span className="note-line" />
              Une nouvelle approche de la vidéosurveillance professionnelle.
            </div>
          </div>

          <div className="hero-visual" aria-label="Illustration abstraite de surveillance intelligente">
            <div className="visual-ring ring-one" />
            <div className="visual-ring ring-two" />
            <div className="visual-core">
              <div className="camera-icon">
                <div className="camera-lens" />
              </div>
              <span className="ai-label">AI VISION</span>
              <div className="scan-line" />
            </div>
            <div className="visual-tag tag-top">
              <span className="status-dot" /> SYSTÈME INTELLIGENT
            </div>
            <div className="visual-tag tag-bottom">
              <span>⌖</span> ANALYSE DES ÉVÉNEMENTS
            </div>
          </div>
        </section>

        <section className="trust-strip">
          <span>UNE SURVEILLANCE PLUS INTELLIGENTE</span>
          <span className="trust-divider" />
          <span>UNE MEILLEURE VISIBILITÉ</span>
          <span className="trust-divider" />
          <span>UNE RÉACTION PLUS RAPIDE</span>
        </section>

        <section className="features-section section" id="fonctionnalites">
          <div className="section-heading">
            <div>
              <div className="eyebrow">LES CAPACITÉS DE VIDA</div>
              <h2>La sécurité passe à <span>l'intelligence.</span></h2>
            </div>
            <p>
              Une plateforme conçue pour transformer les flux vidéo en
              informations exploitables.
            </p>
          </div>

          <div className="feature-grid">
            {features.map((feature) => (
              <article className="feature-card" key={feature.number}>
                <div className="feature-top">
                  <span className="feature-icon">{feature.icon}</span>
                  <span className="feature-number">{feature.number}</span>
                </div>
                <h3>{feature.title}</h3>
                <p>{feature.description}</p>
                <span className="feature-arrow">↗</span>
              </article>
            ))}
          </div>
        </section>

        <section className="pricing-section section" id="tarifs">
          <div className="pricing-heading">
            <div className="eyebrow">TARIFICATION TRANSPARENTE</div>
            <h2>Une sécurité intelligente, <span>à votre mesure.</span></h2>
            <p>
              Choisissez le nombre de caméras que vous souhaitez connecter
              et découvrez immédiatement le prix de votre abonnement VIDA.
            </p>
          </div>

          <div className="pricing-grid pricing-grid-single">
            <article className="pricing-card pricing-calculator-card">
              <div className="pricing-label">CALCULATEUR D'ABONNEMENT</div>
              <h3>Combien de caméras souhaitez-vous connecter ?</h3>

              <div className="pricing-calculator-row">
                <label htmlFor="public-camera-count">Nombre de caméras</label>
                <strong>{cameraCount} {cameraCount > 1 ? 'caméras' : 'caméra'}</strong>
              </div>

              <input
                id="public-camera-count"
                className="pricing-range"
                type="range"
                min="1"
                max="10"
                step="1"
                value={cameraCount}
                onChange={event => setCameraCount(Number(event.target.value))}
                aria-label="Nombre de caméras"
              />

              <div className="pricing-range-labels">
                <span>1 caméra</span>
                <span>10 caméras</span>
              </div>

              <div className="pricing-divider" />

              <p className="pricing-total-label">Votre abonnement mensuel</p>
              <div className="pricing-price">
                {(15000 + (cameraCount - 1) * 10000).toLocaleString('fr-FR')}
                <span> FCFA / mois</span>
              </div>

              <p className="pricing-calculator-note">
                15 000 FCFA pour la première caméra,
                puis 10 000 FCFA pour chaque caméra supplémentaire.
              </p>

              <a
                className="pricing-button pricing-button-primary"
                href="#contact"
                onClick={() => setFormData(current => ({
                  ...current,
                  camera_count: String(cameraCount)
                }))}
              >
                Demander une démonstration →
              </a>
            </article>
          </div>

          <p className="pricing-disclaimer">
            Abonnement logiciel VIDA Secure AI, hors fourniture de caméras.
            Pour plus de 10 caméras, contactez notre équipe.
          </p>
        </section>

        <section className="solutions-section section" id="solutions">
          <div className="solution-panel">
            <div className="eyebrow">CONÇU POUR LES PROFESSIONNELS</div>
            <h2>Gardez un œil sur ce qui compte.</h2>
            <p>
              VIDA accompagne les organisations qui souhaitent mieux exploiter
              leurs infrastructures de vidéosurveillance.
            </p>
            <div className="solution-tags">
              <span>Entreprises</span>
              <span>Commerces</span>
              <span>Entrepôts</span>
              <span>Sites industriels</span>
              <span>Bureaux</span>
            </div>
          </div>
        </section>

        <section className="contact-section section" id="contact">
          <div className="contact-content">
            <div className="eyebrow">PASSEZ À LA SURVEILLANCE INTELLIGENTE</div>
            <h2>Découvrez ce que VIDA peut apporter à votre sécurité.</h2>
            <p>Présentez-nous votre besoin. Notre équipe pourra étudier votre installation et organiser une démonstration.</p>

            <form className="lead-form" onSubmit={handleSubmit}>
              <div className="form-grid">
                <label>Nom complet *
                  <input name="full_name" value={formData.full_name} onChange={e => setFormData({...formData, full_name:e.target.value})} minLength="2" maxLength="150" required placeholder="Votre nom" />
                </label>
                <label>Entreprise *
                  <input name="company_name" value={formData.company_name} onChange={e => setFormData({...formData, company_name:e.target.value})} minLength="2" maxLength="150" required placeholder="Nom de votre entreprise" />
                </label>
                <label>Adresse e-mail *
                  <input type="email" name="email" value={formData.email} onChange={e => setFormData({...formData, email:e.target.value})} required placeholder="vous@entreprise.com" />
                </label>
                <label>Téléphone *
                  <input type="tel" name="phone" value={formData.phone} onChange={e => setFormData({...formData, phone:e.target.value})} minLength="8" maxLength="50" required placeholder="+225 ..." />
                </label>
                <label className="form-full">Nombre de caméras
                  <input type="number" name="camera_count" value={formData.camera_count} onChange={e => setFormData({...formData, camera_count:e.target.value})} min="1" max="10000" placeholder="Ex. : 5" />
                </label>
                <label className="form-full">Votre besoin
                  <textarea name="message" value={formData.message} onChange={e => setFormData({...formData, message:e.target.value})} maxLength="2000" rows="5" placeholder="Décrivez brièvement votre besoin en matière de surveillance..." />
                </label>
              </div>

              <button className="button-primary form-submit" type="submit" disabled={isSubmitting}>
                {isSubmitting ? 'Envoi en cours...' : 'Demander une démonstration'}
                {!isSubmitting && <span>→</span>}
              </button>

              {formStatus.message && (
                <p className={`form-status ${formStatus.type}`} role="status" aria-live="polite">
                  {formStatus.message}
                </p>
              )}
              <small>Les champs marqués d’un * sont obligatoires.</small>
            </form>
          </div>
        </section>
      </main>

      <footer className="footer">
        <a className="brand" href="#accueil">
          <img className="brand-logo" src="/vida-logo.png" alt="VIDA Secure AI" />
        </a>
        <p>© {new Date().getFullYear()} VIDA Secure AI. Tous droits réservés.</p>
        <a href="#accueil">Retour en haut ↑</a>
      </footer>
    </div>
  )
}

export default App
