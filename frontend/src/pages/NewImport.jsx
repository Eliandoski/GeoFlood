import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Upload } from 'lucide-react'
import { Field, Notice, PageHeader } from '../components/ui'
import { createImport, processImport, wakeApi } from '../lib/api'
import { API_URL } from '../lib/env'
import { ACCEPT, CATEGORIES, FORMAT_HINT, MAX_UPLOAD_MB, fmtBytes } from '../lib/labels'
import { uploadToStorage } from '../lib/upload'
import { useAuth } from '../state/AuthContext'

const today = () => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10) }

const STEPS = { registering: 'Registrando la importación…', uploading: 'Subiendo el archivo a Storage…', requesting: 'Solicitando el procesamiento…' }

export default function NewImport() {
  const { can } = useAuth()
  const navigate = useNavigate()
  // Sin tipo preseleccionado: un valor por defecto hacía fácil subir cauces o vías como perímetro.
  const [form, setForm] = useState({ category: '', layer_name: '', source_name: '', source_organization: '', source_url: '', source_date: '', license_terms: '', notes: '', value_type: 'continuous', is_test_material: false })
  const [file, setFile] = useState(null)
  const [step, setStep] = useState('')
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState(null)
  // Despierta la API mientras se rellena el formulario.
  useEffect(() => { wakeApi() }, [])

  if (!can('layers.import') || !can('layers.process')) return <><PageHeader title="Importar capa" back="/tecnico" /><Notice kind="warn" title="Sin permiso para importar">Tu cuenta puede consultar capas, pero no cargarlas. Pide el rol de analista o de administración de datos.</Notice></>

  const category = CATEGORIES[form.category]
  const type = category?.type
  const set = (key) => (event) => setForm((f) => ({ ...f, [key]: event.target.type === 'checkbox' ? event.target.checked : event.target.value }))
  const changeCategory = (event) => {
    const next = event.target.value
    setForm((f) => ({ ...f, category: next, layer_name: !f.layer_name || Object.values(CATEGORIES).some((c) => c.defaultName === f.layer_name) ? CATEGORIES[next].defaultName : f.layer_name }))
    if (type && CATEGORIES[next].type !== type) { setFile(null); const input = document.getElementById('file'); if (input) input.value = '' }
  }
  const pickFile = (event) => {
    const chosen = event.target.files?.[0] || null
    const tooBig = chosen && chosen.size > MAX_UPLOAD_MB * 1048576
    event.target.setCustomValidity(tooBig ? `El archivo supera ${MAX_UPLOAD_MB} MB.` : chosen && chosen.size === 0 ? 'El archivo está vacío.' : '')
    setFile(chosen); setError(null)
  }
  const fileProblem = file && file.size > MAX_UPLOAD_MB * 1048576 ? `El archivo supera ${MAX_UPLOAD_MB} MB.` : file && file.size === 0 ? 'El archivo está vacío.' : ''

  const submit = async (event) => {
    event.preventDefault()
    if (step) return
    setError(null); setProgress(0)
    let created = null
    try {
      setStep('registering')
      const { value_type, ...fields } = form
      created = await createImport({ ...fields, ...(type === 'raster' ? { value_type } : {}), filename: file.name, size_bytes: file.size })
      setStep('uploading')
      await uploadToStorage({ bucket: created.bucket, objectPath: created.object_path, file, onProgress: setProgress })
      setStep('requesting')
      await processImport(created.version_id, created.object_path)
      navigate(`/tecnico/capas/${created.version_id}`)
    } catch (e) {
      setStep('')
      setError({ message: e.message, versionId: created?.version_id })
    }
  }

  return <>
    <PageHeader title="Importar capa" subtitle="El archivo va directo a Storage privado y se valida en el servidor." back="/tecnico" />
    {!API_URL && <div className="mb-4"><Notice kind="warn">Falta configurar la URL de la API (<code>VITE_API_URL</code>): no se podrá importar.</Notice></div>}
    <form onSubmit={submit} className="space-y-5">
      <fieldset disabled={Boolean(step)} className="card min-w-0 space-y-4">
        <legend className="sr-only">Capa</legend>
        <Field id="category" label="Tipo de capa" as="select" required value={form.category} onChange={changeCategory} hint={category?.help || 'Elige qué contiene tu archivo.'} error="Elige el tipo de capa.">
          <option value="" disabled>Elige el tipo de capa…</option>
          <optgroup label="Vectorial">{Object.entries(CATEGORIES).filter(([, c]) => c.type === 'vector').map(([id, c]) => <option key={id} value={id}>{c.label}</option>)}</optgroup>
          <optgroup label="Ráster">{Object.entries(CATEGORIES).filter(([, c]) => c.type === 'raster').map(([id, c]) => <option key={id} value={id}>{c.label}</option>)}</optgroup>
        </Field>
        <Field id="layer_name" label="Nombre de la capa" required minLength={3} maxLength={160} value={form.layer_name} onChange={set('layer_name')} hint="Si ya existe, se crea una versión nueva." error="Escribe al menos 3 caracteres." />
        {type === 'raster' && form.category !== 'water_mask' && <Field id="value_type" label="Tipo de valores" as="select" value={form.value_type} onChange={set('value_type')} hint="Define el remuestreo: continuo (bilineal o promedio) o categórico (vecino más cercano o moda).">
          <option value="continuous">Continuos (elevación, reflectancia, lluvia)</option>
          <option value="categorical">Categóricos (clases o códigos)</option>
        </Field>}
        <Field id="file" label="Archivo" type="file" required disabled={!type} accept={type ? ACCEPT[type] : undefined} onChange={pickFile} hint={`${type ? FORMAT_HINT[type] : 'Primero elige el tipo de capa.'} Máximo ${MAX_UPLOAD_MB} MB.${file ? ` Elegido: ${fmtBytes(file.size)}.` : ''}`} error={fileProblem || 'Elige un archivo.'} />
        {fileProblem && <Notice kind="error">{fileProblem}</Notice>}
        <label className="flex cursor-pointer items-start gap-3 rounded-xl border-[1.5px] border-dashed border-sand-ink/50 bg-sand/40 p-3.5">
          <input type="checkbox" id="is_test_material" className="mt-1 h-5 w-5 shrink-0" checked={form.is_test_material} onChange={set('is_test_material')} />
          <span><span className="block font-bold">Es material de prueba (sintético)</span><span className="text-sm">Se valida igual, pero nunca puede publicarse en el visor público.</span></span>
        </label>
      </fieldset>

      <fieldset disabled={Boolean(step)} className="card min-w-0 space-y-4">
        <legend className="sr-only">Fuente</legend>
        <h2 className="text-lg font-bold">Fuente y trazabilidad</h2>
        <Field id="source_name" label="Fuente" required minLength={2} maxLength={200} value={form.source_name} onChange={set('source_name')} placeholder="Nombre del conjunto de datos" error="Indica de dónde viene el archivo." />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="source_organization" label="Institución (opcional)" maxLength={200} value={form.source_organization} onChange={set('source_organization')} />
          <Field id="source_date" label="Fecha de la fuente" type="date" required max={today()} value={form.source_date} onChange={set('source_date')} error="Indica la fecha del dato, no posterior a hoy." />
        </div>
        <Field id="source_url" label="Enlace de la fuente (opcional)" type="url" pattern="https?://.+" maxLength={500} value={form.source_url} onChange={set('source_url')} placeholder="https://…" error="Escribe una dirección que empiece con http:// o https://" />
        <Field id="license_terms" label={form.is_test_material ? 'Condiciones de uso (opcional)' : 'Condiciones de uso'} as="textarea" rows={2} required={!form.is_test_material} minLength={3} maxLength={2000} value={form.license_terms} onChange={set('license_terms')} hint="Licencia o autorización de la fuente. Es obligatoria para datos reales y no se puede editar después." error="Indica las condiciones de uso (al menos 3 caracteres)." />
        <Field id="notes" label="Notas (opcional)" as="textarea" rows={2} maxLength={2000} value={form.notes} onChange={set('notes')} />
      </fieldset>

      {error && <Notice kind="error" title="No se completó la importación" action={error.versionId && <Link className="font-bold underline" to={`/tecnico/capas/${error.versionId}`}>Ver la importación registrada</Link>}>{error.message}</Notice>}
      {step && <div className="card space-y-2">
        <p role="status" className="font-bold" id="estado-importacion">{STEPS[step]}</p>
        <progress className="bar" aria-labelledby="estado-importacion" max={1} {...(step === 'uploading' ? { value: progress } : {})} />
        {step === 'uploading' && <p className="num text-sm text-muted">{Math.round(progress * 100)} %</p>}
        {step !== 'uploading' && <p className="text-sm text-muted">Si el servicio estaba en reposo, la respuesta puede tardar alrededor de un minuto.</p>}
      </div>}
      <button type="submit" className="btn-primary w-full sm:w-auto" disabled={Boolean(step) || !API_URL}>{step ? <span className="spinner" aria-hidden="true" /> : <Upload size={20} aria-hidden="true" />}Subir y validar</button>
    </form>
  </>
}
