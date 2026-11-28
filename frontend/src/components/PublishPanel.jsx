// RF-011 · Publicación del mapa. La base vuelve a comprobar todas las condiciones.
import { useState } from 'react'
import { Globe } from 'lucide-react'
import { Notice, PublishedBadge } from './ui'
import { setModelPublished } from '../lib/api'
import { useAuth } from '../state/AuthContext'

export function publicationBlock(model) {
  if (model.is_test_material) return 'El material de prueba no se publica.'
  if (!model.summary?.target?.met) return 'No se puede publicar: el modelo no está aceptado (no cumple la meta de AUC-ROC y Brier de la ERS).'
  return ''
}

export default function PublishPanel({ model, onChange }) {
  const { can } = useAuth()
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState('')
  const published = Boolean(model.published_at)
  const reason = publicationBlock(model)

  const change = async () => {
    const question = published
      ? '¿Retirar este mapa del visor público?'
      : '¿Publicar este mapa? Cualquier persona podrá verlo sin cuenta. Sustituye al publicado antes.'
    if (!window.confirm(question)) return
    setBusy(true); setFailure('')
    try { await setModelPublished(model.id, !published); await onChange() } catch (e) { setFailure(e.message) }
    setBusy(false)
  }

  if (published) {
    return <div className="space-y-2">
      <p><PublishedBadge /> Visible en el visor público.</p>
      {can('layers.publish') && <button type="button" className="btn-secondary" onClick={change} disabled={busy}>{busy && <span className="spinner" aria-hidden="true" />}Retirar del visor</button>}
      {failure && <Notice kind="error">{failure}</Notice>}
    </div>
  }
  return <div className="space-y-2">
    {can('layers.publish') && <button type="button" className="btn-primary" onClick={change} disabled={busy || Boolean(reason)} aria-describedby={reason ? 'motivo-publicacion' : undefined}>{busy ? <span className="spinner" aria-hidden="true" /> : <Globe size={18} aria-hidden="true" />}Publicar en el visor</button>}
    {reason && <p id="motivo-publicacion" className="text-sm text-muted">{reason}</p>}
    {failure && <Notice kind="error">{failure}</Notice>}
  </div>
}
