import { useCallback, useEffect, useState } from 'react'

const DAYS = [
  'Lundi', 'Mardi', 'Mercredi', 'Jeudi',
  'Vendredi', 'Samedi', 'Dimanche',
]

const EMPTY_RULE = {
  weekday: 0,
  start_time: '08:00',
  end_time: '18:00',
  is_active: true,
}

const EMPTY_FORM = {
  name: '',
  timezone: 'Africa/Abidjan',
  is_active: true,
  rules: [{ ...EMPTY_RULE }],
}

export default function ScheduleManager({ cameras, apiUrl, token }) {
  const [schedules, setSchedules] = useState([])
  const [selectedScheduleId, setSelectedScheduleId] = useState('')
  const [selectedCameraId, setSelectedCameraId] = useState(
    cameras[0]?.id ? String(cameras[0].id) : ''
  )
  const [statuses, setStatuses] = useState({})
  const [form, setForm] = useState(EMPTY_FORM)
  const [editingId, setEditingId] = useState(null)
  const [duration, setDuration] = useState(30)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const request = useCallback(async (path, options = {}) => {
    const response = await fetch(`${apiUrl}${path}`, {
      ...options,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...options.headers,
      },
    })

    const result = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(result.detail || `Erreur HTTP ${response.status}`)
    }
    return result
  }, [apiUrl, token])

  const loadSchedules = useCallback(async () => {
    const result = await request('/schedules/')
    setSchedules(Array.isArray(result) ? result : result.schedules || [])
  }, [request])

  const loadStatuses = useCallback(async () => {
    if (!cameras.length) return
    const results = await Promise.allSettled(
      cameras.map(camera =>
        request(`/schedules/cameras/${camera.id}/status`)
      )
    )
    const next = {}
    results.forEach((result, index) => {
      if (result.status === 'fulfilled') {
        next[cameras[index].id] = result.value
      }
    })
    setStatuses(next)
  }, [cameras, request])

  const refresh = useCallback(async () => {
    setError('')
    try {
      await Promise.all([loadSchedules(), loadStatuses()])
    } catch (err) {
      setError(err.message || 'Impossible de charger les programmations.')
    } finally {
      setLoading(false)
    }
  }, [loadSchedules, loadStatuses])

  useEffect(() => {
    refresh()
  }, [refresh])

  useEffect(() => {
    if (cameras.length && !cameras.some(c => String(c.id) === selectedCameraId)) {
      setSelectedCameraId(String(cameras[0].id))
    }
  }, [cameras, selectedCameraId])

  useEffect(() => {
    const assignedId = statuses[selectedCameraId]?.schedule?.id
    setSelectedScheduleId(assignedId ? String(assignedId) : '')
  }, [selectedCameraId, statuses])

  function updateRule(index, key, value) {
    setForm(current => ({
      ...current,
      rules: current.rules.map((rule, i) =>
        i === index ? { ...rule, [key]: value } : rule
      ),
    }))
  }

  function startNew() {
    setEditingId(null)
    setForm({
      ...EMPTY_FORM,
      rules: [{ ...EMPTY_RULE }],
    })
    setError('')
    setNotice('')
  }

  function editSchedule(schedule) {
    setEditingId(schedule.id)
    setSelectedScheduleId(String(schedule.id))
    setForm({
      name: schedule.name || '',
      timezone: schedule.timezone || 'Africa/Abidjan',
      is_active: schedule.is_active !== false,
      rules: (schedule.rules || []).map(rule => ({
        weekday: rule.weekday,
        start_time: rule.start_time,
        end_time: rule.end_time,
        is_active: rule.is_active !== false,
      })),
    })
    setError('')
    setNotice('')
  }

  async function saveSchedule(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')

    try {
      if (!form.name.trim()) throw new Error('Donnez un nom à ce programme.')
      if (!form.rules.length) throw new Error('Ajoutez au moins une plage horaire.')

      const payload = {
        name: form.name.trim(),
        timezone: form.timezone,
        is_active: form.is_active,
        is_default: false,
        rules: form.rules.map(rule => ({
          weekday: Number(rule.weekday),
          start_time: rule.start_time,
          end_time: rule.end_time,
          is_active: rule.is_active,
        })),
      }

      const result = await request(
        editingId ? `/schedules/${editingId}` : '/schedules/',
        {
          method: editingId ? 'PUT' : 'POST',
          body: JSON.stringify(payload),
        }
      )

      await loadSchedules()
      const saved = result.schedule
      if (saved?.id) setSelectedScheduleId(String(saved.id))
      setNotice(editingId ? 'Programme mis à jour.' : 'Programme créé.')
      setEditingId(null)
      setForm({ ...EMPTY_FORM, rules: [{ ...EMPTY_RULE }] })
    } catch (err) {
      setError(err.message || 'Enregistrement impossible.')
    } finally {
      setSaving(false)
    }
  }

  async function deleteSchedule(id) {
    if (!window.confirm('Supprimer définitivement ce programme ?')) return
    setError('')
    setNotice('')
    try {
      await request(`/schedules/${id}`, { method: 'DELETE' })
      if (String(id) === selectedScheduleId) setSelectedScheduleId('')
      if (String(id) === String(editingId)) startNew()
      await refresh()
      setNotice('Programme supprimé.')
    } catch (err) {
      setError(err.message || 'Suppression impossible.')
    }
  }

  async function assignSchedule() {
    if (!selectedCameraId) return
    setError('')
    setNotice('')
    try {
      await request(`/schedules/cameras/${selectedCameraId}/assignment`, {
        method: 'PUT',
        body: JSON.stringify({
          schedule_id: selectedScheduleId ? Number(selectedScheduleId) : null,
        }),
      })
      await loadStatuses()
      setNotice(selectedScheduleId
        ? 'Programme affecté à la caméra.'
        : 'Programme retiré de la caméra.')
    } catch (err) {
      setError(err.message || 'Affectation impossible.')
    }
  }

  async function setControl(mode) {
    if (!selectedCameraId) return
    setError('')
    setNotice('')
    try {
      await request(`/schedules/cameras/${selectedCameraId}/control`, {
        method: 'PUT',
        body: JSON.stringify({
          mode,
          ...(mode !== 'AUTO' ? { duration_minutes: Number(duration) } : {}),
        }),
      })
      await loadStatuses()
      setNotice(
        mode === 'AUTO'
          ? 'La caméra suit à nouveau son programme automatique.'
          : `Commande ${mode === 'FORCE_ON' ? 'activation' : 'désactivation'} envoyée pour ${duration} minute(s).`
      )
    } catch (err) {
      setError(err.message || 'Commande impossible.')
    }
  }

  const currentStatus = statuses[selectedCameraId]
  const assignedSchedule = currentStatus?.schedule

  if (loading) {
    return <section className="client-panel"><p className="client-empty">Chargement des programmations...</p></section>
  }

  return (
    <>
      <section className="client-panel">
        <div className="client-section-heading">
          <div>
            <h2>Programmes horaires</h2>
            <p>Définissez les jours et les heures pendant lesquels VIDA surveille vos locaux.</p>
          </div>
          <button type="button" onClick={startNew}>+ Nouveau programme</button>
        </div>

        {error && <p className="client-error" role="alert">{error}</p>}
        {notice && <p className="schedule-notice" role="status">{notice}</p>}

        {schedules.length === 0 ? (
          <p className="client-empty">Aucun programme créé. Configurez votre premier horaire ci-dessous.</p>
        ) : (
          <div className="schedule-list">
            {schedules.map(schedule => (
              <article className="schedule-item" key={schedule.id}>
                <div>
                  <strong>{schedule.name}</strong>
                  <small>
                    {schedule.rules?.length || 0} plage(s) horaire(s)
                    {' · '}
                    {schedule.is_active ? 'Programme actif' : 'Programme désactivé'}
                  </small>
                </div>
                <div className="schedule-actions">
                  <button type="button" onClick={() => editSchedule(schedule)}>Modifier</button>
                  <button type="button" className="schedule-delete" onClick={() => deleteSchedule(schedule.id)}>Supprimer</button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="client-panel">
        <div className="client-section-heading">
          <div>
            <h2>{editingId ? 'Modifier le programme' : 'Créer un programme'}</h2>
            <p>Les horaires sont interprétés selon le fuseau horaire sélectionné.</p>
          </div>
        </div>

        <form className="schedule-form" onSubmit={saveSchedule}>
          <label>
            Nom du programme
            <input
              value={form.name}
              onChange={e => setForm({ ...form, name: e.target.value })}
              placeholder="Ex. Surveillance des bureaux"
              maxLength={100}
              required
            />
          </label>

          <label>
            Fuseau horaire
            <select
              value={form.timezone}
              onChange={e => setForm({ ...form, timezone: e.target.value })}
            >
              <option value="Africa/Abidjan">Côte d'Ivoire — Africa/Abidjan</option>
            </select>
          </label>

          <label className="schedule-checkbox">
            <input
              type="checkbox"
              checked={form.is_active}
              onChange={e => setForm({ ...form, is_active: e.target.checked })}
            />
            Programme activé
          </label>

          <div className="schedule-rules-heading">
            <strong>Jours et plages horaires</strong>
            <button
              type="button"
              onClick={() => setForm(current => ({
                ...current,
                rules: [...current.rules, { ...EMPTY_RULE }],
              }))}
            >
              + Ajouter un horaire
            </button>
          </div>

          {form.rules.map((rule, index) => (
            <div className="schedule-rule" key={index}>
              <label>
                Jour
                <select
                  value={rule.weekday}
                  onChange={e => updateRule(index, 'weekday', Number(e.target.value))}
                >
                  {DAYS.map((day, weekday) => (
                    <option value={weekday} key={weekday}>{day}</option>
                  ))}
                </select>
              </label>
              <label>
                Début
                <input
                  type="time"
                  value={rule.start_time}
                  onChange={e => updateRule(index, 'start_time', e.target.value)}
                  required
                />
              </label>
              <label>
                Fin
                <input
                  type="time"
                  value={rule.end_time}
                  onChange={e => updateRule(index, 'end_time', e.target.value)}
                  required
                />
              </label>
              <label className="schedule-checkbox">
                <input
                  type="checkbox"
                  checked={rule.is_active}
                  onChange={e => updateRule(index, 'is_active', e.target.checked)}
                />
                Actif
              </label>
              <button
                type="button"
                className="schedule-delete"
                disabled={form.rules.length === 1}
                onClick={() => setForm(current => ({
                  ...current,
                  rules: current.rules.filter((_, i) => i !== index),
                }))}
              >
                Retirer
              </button>
            </div>
          ))}

          <div className="schedule-form-actions">
            <button type="submit" disabled={saving}>
              {saving ? 'Enregistrement...' : editingId ? 'Enregistrer les changements' : 'Créer le programme'}
            </button>
            {editingId && <button type="button" className="schedule-secondary" onClick={startNew}>Annuler</button>}
          </div>
        </form>
      </section>

      <section className="client-panel">
        <div className="client-section-heading">
          <div>
            <h2>Affecter un programme à une caméra</h2>
            <p>Chaque caméra utilise un seul programme à la fois.</p>
          </div>
        </div>

        {cameras.length === 0 ? (
          <p className="client-empty">Aucune caméra disponible.</p>
        ) : (
          <>
            <div className="schedule-assignment">
              <label>
                Caméra
                <select value={selectedCameraId} onChange={e => setSelectedCameraId(e.target.value)}>
                  {cameras.map(camera => (
                    <option value={camera.id} key={camera.id}>{camera.camera_name}</option>
                  ))}
                </select>
              </label>
              <label>
                Programme
                <select value={selectedScheduleId} onChange={e => setSelectedScheduleId(e.target.value)}>
                  <option value="">Aucun programme</option>
                  {schedules.map(schedule => (
                    <option value={schedule.id} key={schedule.id}>{schedule.name}</option>
                  ))}
                </select>
              </label>
              <button type="button" onClick={assignSchedule}>Appliquer</button>
            </div>

            <div className="schedule-status">
              <strong>État de la caméra sélectionnée</strong>
              {currentStatus ? (
                <div className="schedule-status-grid">
                  <span>Caméra : <b>{currentStatus.camera_name || '—'}</b></span>
                  <span>État équipement : <b>{currentStatus.camera_status || 'Inconnu'}</b></span>
                  <span>Surveillance IA : <b>{currentStatus.ai_enabled ? 'Activée' : 'Désactivée'}</b></span>
                  <span>Mode : <b>{currentStatus.control_mode || 'AUTO'}</b></span>
                  <span>Programme affecté : <b>{assignedSchedule?.name || 'Aucun'}</b></span>
                  {currentStatus.control_expires_at && (
                    <span>Fin de commande : <b>{new Date(currentStatus.control_expires_at).toLocaleString('fr-FR')}</b></span>
                  )}
                </div>
              ) : (
                <p className="client-muted">État non disponible. Actualisez les données.</p>
              )}
            </div>

            <div className="schedule-manual">
              <strong>Commandes manuelles temporaires</strong>
              <p className="client-muted">Ces commandes remplacent temporairement le programme automatique.</p>
              <label>
                Durée de la commande
                <select value={duration} onChange={e => setDuration(Number(e.target.value))}>
                  <option value={15}>15 minutes</option>
                  <option value={30}>30 minutes</option>
                  <option value={60}>1 heure</option>
                  <option value={120}>2 heures</option>
                  <option value={480}>8 heures</option>
                  <option value={1440}>24 heures</option>
                </select>
              </label>
              <div className="schedule-actions">
                <button type="button" onClick={() => setControl('FORCE_ON')}>Activer la surveillance</button>
                <button type="button" className="schedule-delete" onClick={() => setControl('FORCE_OFF')}>Désactiver temporairement</button>
                <button type="button" className="schedule-secondary" onClick={() => setControl('AUTO')}>Revenir au mode automatique</button>
                <button type="button" className="schedule-secondary" onClick={refresh}>Actualiser l'état</button>
              </div>
            </div>
          </>
        )}
      </section>
    </>
  )
}
