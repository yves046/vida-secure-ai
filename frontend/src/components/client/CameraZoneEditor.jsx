import { useCallback, useEffect, useState } from 'react'
import './CameraZoneEditor.css'

function getDisplayPoints(zone, width, height) {
  if (zone.type === 'rectangle') {
    return [
      [zone.x * width, zone.y * height],
      [(zone.x + zone.width) * width, zone.y * height],
      [(zone.x + zone.width) * width, (zone.y + zone.height) * height],
      [zone.x * width, (zone.y + zone.height) * height],
    ]
  }

  return (zone.points || []).map(([x, y]) =>
    zone.coordinate_system === 'normalized'
      ? [x * width, y * height]
      : [x, y]
  )
}

export default function CameraZoneEditor({ camera, apiUrl, token, onSaved }) {
  const [zones, setZones] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [drawing, setDrawing] = useState(false)
  const [draftPoints, setDraftPoints] = useState([])
  const [zoneName, setZoneName] = useState('Nouvelle zone')
  const [imageUrl, setImageUrl] = useState('')
  const [imageSize, setImageSize] = useState({ width: 0, height: 0 })
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const headers = { Authorization: `Bearer ${token}` }

  useEffect(() => {
    let cancelled = false
    let timer

    async function refreshFrame() {
      try {
        const response = await fetch(
          `${apiUrl}/camera_frame/${camera.id}?t=${Date.now()}`,
          { headers }
        )
        if (!response.ok) throw new Error('Image caméra indisponible.')
        const blob = await response.blob()
        if (cancelled) return

        const nextUrl = URL.createObjectURL(blob)
        setImageUrl(previous => {
          if (previous) URL.revokeObjectURL(previous)
          return nextUrl
        })
        setError('')
      } catch (err) {
        if (!cancelled) setError(err.message)
      } finally {
        if (!cancelled) timer = setTimeout(refreshFrame, 2000)
      }
    }

    refreshFrame()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [camera.id, apiUrl, token])

  useEffect(() => {
    return () => {
      if (imageUrl) URL.revokeObjectURL(imageUrl)
    }
  }, [imageUrl])

  useEffect(() => {
    let cancelled = false

    async function loadZones() {
      setLoading(true)
      try {
        const response = await fetch(
          `${apiUrl}/cameras/${camera.id}/zones`,
          { headers }
        )
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Impossible de charger les zones.')
        if (!cancelled) setZones(Array.isArray(data.zones) ? data.zones : [])
      } catch (err) {
        if (!cancelled) setError(err.message)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    loadZones()
    return () => { cancelled = true }
  }, [camera.id, apiUrl, token])

  const getSvgPoint = useCallback(event => {
    const svg = event.currentTarget.ownerSVGElement || event.currentTarget
    const point = svg.createSVGPoint()
    point.x = event.clientX
    point.y = event.clientY
    const transformed = point.matrixTransform(svg.getScreenCTM().inverse())

    return [
      Math.max(0, Math.min(1, transformed.x / imageSize.width)),
      Math.max(0, Math.min(1, transformed.y / imageSize.height)),
    ]
  }, [imageSize])

  function handleDrawingClick(event) {
    if (!drawing || !imageSize.width || !imageSize.height) return
    const point = getSvgPoint(event)
    setDraftPoints(points => [...points, point])
  }

  function updateVertex(event, zoneId, vertexIndex) {
    if (!selectedId || selectedId !== zoneId) return
    const point = getSvgPoint(event)
    setZones(current => current.map(zone => {
      if (zone.id !== zoneId || zone.type === 'rectangle') return zone
      const points = getDisplayPoints(zone, imageSize.width, imageSize.height)
        .map(([x, y]) => [x / imageSize.width, y / imageSize.height])
      points[vertexIndex] = point
      return { ...zone, type: 'polygon', coordinate_system: 'normalized', points }
    }))
  }

  function finishDrawing() {
    if (draftPoints.length < 3) {
      setError('Un polygone doit avoir au moins trois sommets.')
      return
    }

    const id = `zone-${Date.now()}`
    setZones(current => [
      ...current,
      {
        id,
        name: zoneName.trim() || 'Nouvelle zone',
        type: 'polygon',
        coordinate_system: 'normalized',
        points: draftPoints,
      },
    ])
    setSelectedId(id)
    setDraftPoints([])
    setDrawing(false)
    setMessage('Zone ajoutée. Pensez à enregistrer.')
    setError('')
  }

  function deleteSelected() {
    setZones(current => current.filter(zone => zone.id !== selectedId))
    setSelectedId(null)
    setMessage('Zone supprimée. Pensez à enregistrer.')
  }

  async function saveZones() {
    setSaving(true)
    setError('')
    setMessage('')

    try {
      const response = await fetch(`${apiUrl}/cameras/${camera.id}/zones`, {
        method: 'PUT',
        headers: { ...headers, 'Content-Type': 'application/json' },
        body: JSON.stringify({ zones }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Échec de l’enregistrement.')
      setMessage('Zones enregistrées avec succès.')
      if (onSaved) onSaved()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="zone-editor">
      <div className="zone-editor-heading">
        <div>
          <h3>Zones de surveillance</h3>
          <p>Dessinez les zones à surveiller sur l’image de la caméra.</p>
        </div>
        <span>{zones.length} zone(s)</span>
      </div>

      <div className="zone-editor-toolbar">
        <button
          type="button"
          onClick={() => {
            setDrawing(true)
            setDraftPoints([])
            setSelectedId(null)
            setError('')
          }}
        >
          Nouvelle zone
        </button>

        {drawing && (
          <>
            <input
              value={zoneName}
              onChange={event => setZoneName(event.target.value)}
              aria-label="Nom de la zone"
              placeholder="Nom de la zone"
            />
            <button type="button" onClick={finishDrawing} disabled={draftPoints.length < 3}>
              Terminer le polygone
            </button>
            <button type="button" onClick={() => {
              setDrawing(false)
              setDraftPoints([])
            }}>
              Annuler
            </button>
          </>
        )}

        {selectedId && !drawing && (
          <button type="button" className="zone-delete-button" onClick={deleteSelected}>
            Supprimer la zone sélectionnée
          </button>
        )}

        <button type="button" onClick={saveZones} disabled={saving || loading}>
          {saving ? 'Enregistrement…' : 'Enregistrer les zones'}
        </button>
      </div>

      {error && <p className="zone-editor-error">{error}</p>}
      {message && <p className="zone-editor-message">{message}</p>}

      {loading ? (
        <p>Chargement des zones…</p>
      ) : (
        <div className="zone-editor-preview">
          {imageUrl ? (
            <>
              <img
                src={imageUrl}
                alt={`Image de ${camera.camera_name}`}
                onLoad={event => setImageSize({
                  width: event.currentTarget.naturalWidth,
                  height: event.currentTarget.naturalHeight,
                })}
              />
              {imageSize.width > 0 && (
                <svg
                  viewBox={`0 0 ${imageSize.width} ${imageSize.height}`}
                  preserveAspectRatio="none"
                  onClick={handleDrawingClick}
                >
                  {zones.map(zone => {
                    const points = getDisplayPoints(zone, imageSize.width, imageSize.height)
                    const selected = zone.id === selectedId
                    return (
                      <g key={zone.id}>
                        <polygon
                          points={points.map(point => point.join(',')).join(' ')}
                          className={selected ? 'zone-polygon selected' : 'zone-polygon'}
                          onClick={event => {
                            event.stopPropagation()
                            if (!drawing) setSelectedId(zone.id)
                          }}
                        />
                        {selected && zone.type !== 'rectangle' && points.map((point, index) => (
                          <circle
                            key={index}
                            cx={point[0]}
                            cy={point[1]}
                            r={Math.max(7, imageSize.width / 100)}
                            className="zone-vertex"
                            onPointerDown={event => {
                              event.stopPropagation()
                              event.currentTarget.setPointerCapture(event.pointerId)
                            }}
                            onPointerMove={event => {
                              if (event.buttons === 1) updateVertex(event, zone.id, index)
                            }}
                          />
                        ))}
                        <text x={points[0]?.[0] || 0} y={(points[0]?.[1] || 0) - 10}>
                          {zone.name || 'Zone'}
                        </text>
                      </g>
                    )
                  })}

                  {drawing && draftPoints.length > 0 && (
                    <g key="draft">
                      <polyline
                        points={draftPoints.map(([x, y]) =>
                          `${x * imageSize.width},${y * imageSize.height}`
                        ).join(' ')}
                        className="zone-draft-line"
                      />
                      {draftPoints.map(([x, y], index) => (
                        <circle
                          key={index}
                          cx={x * imageSize.width}
                          cy={y * imageSize.height}
                          r={Math.max(6, imageSize.width / 120)}
                          className="zone-vertex"
                        />
                      ))}
                    </g>
                  )}
                </svg>
              )}
            </>
          ) : (
            <p>En attente de l’image de la caméra…</p>
          )}
        </div>
      )}

      <p className="zone-editor-help">
        {drawing
          ? 'Cliquez sur l’image pour placer les sommets. Trois sommets minimum sont nécessaires.'
          : 'Sélectionnez un polygone pour déplacer ses sommets ou le supprimer.'}
      </p>
    </div>
  )
}
