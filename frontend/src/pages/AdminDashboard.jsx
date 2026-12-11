import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import '../components/admin/Admin.css'
const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

const STATUS_LABELS = {
  new: 'Nouveau',
  contacted: 'Contacté',
  demo_scheduled: 'Démo planifiée',
  client: 'Client',
  lost: 'Perdu',
}

function AdminDashboard() {
  const navigate = useNavigate()
  const [token, setToken] = useState('')
  const [profile, setProfile] = useState(null)
  const [leads, setLeads] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [updatingId, setUpdatingId] = useState(null)

  const logout = useCallback(() => {
    sessionStorage.removeItem('vida_admin_token')
    navigate('/admin/login')
  }, [navigate])

  const loadLeads = useCallback(async (authToken) => {
    const response = await fetch(`${API_URL}/leads?skip=0&limit=100`, {
      headers: { Authorization: `Bearer ${authToken}` },
    })

    if (response.status === 401 || response.status === 403) {
      throw new Error('Accès administrateur refusé. Vérifie ta session.')
    }
    if (!response.ok) throw new Error('Impossible de charger les prospects.')

    const data = await response.json()
    setLeads(data.leads || [])
    setTotal(data.total || 0)
  }, [])

  useEffect(() => {
    let active = true

    async function initialize() {
      const savedToken = sessionStorage.getItem('vida_admin_token')

      if (!savedToken) {
        navigate('/admin/login')
        return
      }

      try {
        const response = await fetch(`${API_URL}/me`, {
          headers: { Authorization: `Bearer ${savedToken}` },
        })

        if (!response.ok) {
          sessionStorage.removeItem('vida_admin_token')
          navigate('/admin/login')
          return
        }

        const user = await response.json()

        if (user.role !== 'admin') {
          sessionStorage.removeItem('vida_admin_token')
          navigate('/admin/login')
          return
        }

        if (!active) return
        setToken(savedToken)
        setProfile(user)
        await loadLeads(savedToken)
      } catch (err) {
        if (active) setError(err.message || 'Erreur de connexion au serveur.')
      } finally {
        if (active) setLoading(false)
      }
    }

    initialize()
    return () => { active = false }
  }, [navigate, loadLeads])

  const filteredLeads = useMemo(() => {
    const term = search.trim().toLowerCase()

    return leads.filter((lead) => {
      const matchesSearch = !term || [
        lead.full_name,
        lead.company_name,
        lead.email,
        lead.phone,
      ].some((value) => String(value || '').toLowerCase().includes(term))

      const matchesStatus = statusFilter === 'all' || lead.status === statusFilter
      return matchesSearch && matchesStatus
    })
  }, [leads, search, statusFilter])

  const stats = useMemo(() => ({
    new: leads.filter((lead) => lead.status === 'new').length,
    contacted: leads.filter((lead) => lead.status === 'contacted').length,
    demos: leads.filter((lead) => lead.status === 'demo_scheduled').length,
    clients: leads.filter((lead) => lead.status === 'client').length,
  }), [leads])

  async function updateStatus(leadId, status) {
    setUpdatingId(leadId)
    setError('')

    try {
      const response = await fetch(`${API_URL}/leads/${leadId}/status`, {
        method: 'PATCH',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ status }),
      })

      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        throw new Error(data.detail || 'La mise à jour a échoué.')
      }

      await loadLeads(token)
    } catch (err) {
      setError(err.message)
    } finally {
      setUpdatingId(null)
    }
  }

  if (loading) {
    return <div className="admin-loading">Chargement de VIDA Admin...</div>
  }

  return (
    <div className="admin-layout">
      <aside className="admin-sidebar">
        <div className="admin-sidebar-brand">
          <img src="/vida-logo.png" alt="VIDA" />
          <span>ADMINISTRATION</span>
        </div>

        <nav className="admin-nav">
          <a className="active" href="#dashboard">Vue générale</a>
          <a href="#prospects">Prospects</a>
        </nav>

        <div className="admin-sidebar-bottom">
          <span>VIDA SECURE AI</span>
          <small>Console d'administration</small>
        </div>
      </aside>

      <main className="admin-main" id="dashboard">
        <header className="admin-topbar">
          <div>
            <span className="admin-eyebrow">ESPACE ADMINISTRATEUR</span>
            <h1>Tableau de bord</h1>
          </div>
          <div className="admin-user">
            <span>{profile?.email || 'Administrateur'}</span>
            <button onClick={logout}>Déconnexion</button>
          </div>
        </header>

        {error && <div className="admin-alert">{error}</div>}

        <section className="admin-welcome">
          <div>
            <h2>Suivi commercial VIDA</h2>
            <p>Centralise les demandes et suis leur progression.</p>
          </div>
          <button className="admin-refresh" onClick={() => loadLeads(token)}>
            Actualiser les données
          </button>
        </section>

        <section className="admin-stats">
          <article className="admin-stat-card">
            <span>Total des prospects</span>
            <strong>{total}</strong>
          </article>
          <article className="admin-stat-card">
            <span>Nouveaux</span>
            <strong>{stats.new}</strong>
          </article>
          <article className="admin-stat-card">
            <span>Démo planifiée</span>
            <strong>{stats.demos}</strong>
          </article>
          <article className="admin-stat-card">
            <span>Clients</span>
            <strong>{stats.clients}</strong>
          </article>
        </section>

        <section className="admin-prospects" id="prospects">
          <div className="admin-section-heading">
            <div>
              <h2>Gestion des prospects</h2>
              <p>{filteredLeads.length} résultat(s) affiché(s)</p>
            </div>
            <div className="admin-filters">
              <input
                type="search"
                placeholder="Rechercher un prospect..."
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
              <select
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
              >
                <option value="all">Tous les statuts</option>
                {Object.entries(STATUS_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Prospect</th>
                  <th>Entreprise</th>
                  <th>Contact</th>
                  <th>Caméras</th>
                  <th>Date</th>
                  <th>Statut</th>
                </tr>
              </thead>
              <tbody>
                {filteredLeads.map((lead) => (
                  <tr key={lead.id}>
                    <td>
                      <strong>{lead.full_name}</strong>
                      <small>Réf. #{lead.id}</small>
                    </td>
                    <td>{lead.company_name || '—'}</td>
                    <td>
                      <span>{lead.email}</span>
                      <small>{lead.phone || '—'}</small>
                    </td>
                    <td>{lead.camera_count ?? '—'}</td>
                    <td>
                      {lead.created_at
                        ? new Date(lead.created_at).toLocaleDateString('fr-FR')
                        : '—'}
                    </td>
                    <td>
                      <select
                        className={`admin-status status-${lead.status}`}
                        value={lead.status}
                        disabled={updatingId === lead.id}
                        onChange={(event) => updateStatus(lead.id, event.target.value)}
                      >
                        {Object.entries(STATUS_LABELS).map(([value, label]) => (
                          <option key={value} value={value}>{label}</option>
                        ))}
                      </select>
                    </td>
                  </tr>
                ))}
                {filteredLeads.length === 0 && (
                  <tr>
                    <td colSpan="6" className="admin-empty">
                      Aucun prospect ne correspond à cette recherche.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      </main>
    </div>
  )
}

export default AdminDashboard
