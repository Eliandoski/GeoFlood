// RF-014 · Consulta de la bitácora. RNF-OTR-003 · Registro de incidentes y cambios operativos.
import { useState } from 'react'
import { Empty, Field, FilterTabs, ListSkeleton, Notice, PageHeader, RefreshButton, useLoad } from '../components/ui'
import { ACTIONS, AUDIT_FILTERS, INCIDENT_KIND, SEVERITY } from '../lib/admin'
import { recordIncident, resolveIncident } from '../lib/api'
import { fmtDate } from '../lib/labels'
import { supabase, unwrap } from '../lib/supabase'
import { useAuth } from '../state/AuthContext'

const PAGE = 50

function Log() {
  const [filter, setFilter] = useState('')
  // Cursores de las páginas anteriores, para poder volver.
  const [cursors, setCursors] = useState([])
  const before = cursors.at(-1) ?? null
  const { data, error, loading, load } = useLoad(
    () => unwrap(supabase.rpc('audit_entries', { p_before: before, p_action: filter, p_limit: PAGE }), 'No se pudo leer la bitácora.'),
    [filter, before])

  return <div className="space-y-3">
    <FilterTabs label="Tipo de operación" value={filter} onChange={(id) => { setFilter(id); setCursors([]) }} tabs={AUDIT_FILTERS.map(([id, label]) => ({ id, label }))} />
    <RefreshButton onClick={() => load()} loading={loading} />
    {error && <Notice kind="error">{error}</Notice>}
    {loading && !data && <ListSkeleton />}
    {data?.length === 0 && <Empty title="No hay operaciones" />}
    {data?.length > 0 && <div className="card min-w-0"><div className="table-wrapper" role="region" aria-labelledby="tabla-bitacora" tabIndex={0}>
      <table className="data-table">
        <caption id="tabla-bitacora">Operaciones, de la más reciente a la más antigua</caption>
        <thead><tr><th scope="col">Operación</th><th scope="col">Fecha</th><th scope="col">Cuenta</th><th scope="col">Registro</th></tr></thead>
        <tbody>{data.map((e) => <tr key={e.id}>
          <th scope="row">{ACTIONS[e.action] || e.action}</th>
          <td className="num" data-label="Fecha">{fmtDate(e.occurred_at)}</td>
          <td data-label="Cuenta">{e.actor_name || (e.actor_id ? 'Cuenta sin nombre o eliminada' : 'Administración de la base')}</td>
          <td data-label="Registro"><span className="num break-all text-[13px]">{e.entity_id || '—'}</span>{Object.keys(e.details || {}).length > 0 && <details><summary className="cursor-pointer text-sm text-plano">Detalles</summary><pre className="num whitespace-pre-wrap break-all text-[12px]">{JSON.stringify(e.details, null, 1)}</pre></details>}</td>
        </tr>)}</tbody>
      </table>
    </div></div>}
    <div className="flex flex-wrap gap-2">
      {cursors.length > 0 && <button type="button" className="btn-secondary" onClick={() => setCursors((c) => c.slice(0, -1))}>Más recientes</button>}
      {data?.length === PAGE && <button type="button" className="btn-secondary" onClick={() => setCursors((c) => [...c, data.at(-1).id])}>Anteriores</button>}
    </div>
  </div>
}

function Incident({ item, canWrite, onDone }) {
  const [text, setText] = useState('')
  const [state, setState] = useState({})
  const close = async (event) => {
    event.preventDefault()
    setState({ busy: true })
    try { await resolveIncident(item.id, text); onDone() } catch (e) { setState({ error: e.message }) }
  }
  const [severity, tone] = SEVERITY[item.severity]
  return <li className="panel space-y-2 p-4">
    <p className="font-bold break-words">{item.title}</p>
    <p className="flex flex-wrap gap-1.5"><span className="badge bg-plano-50 text-plano">{INCIDENT_KIND[item.kind]}</span><span className={`badge ${tone}`}>Gravedad {severity.toLowerCase()}</span><span className={`badge ${item.status === 'open' ? 'bg-sand text-sand-ink' : 'bg-leaf text-leaf-ink'}`}>{item.status === 'open' ? 'Abierto' : 'Cerrado'}</span></p>
    <p className="num text-sm text-muted">{fmtDate(item.occurred_at)}</p>
    {item.description && <p className="whitespace-pre-wrap break-words">{item.description}</p>}
    {item.status === 'resolved' && <p className="whitespace-pre-wrap break-words"><span className="font-semibold">Resolución ({fmtDate(item.resolved_at)}):</span> {item.resolution}</p>}
    {item.status === 'open' && canWrite && <details><summary className="cursor-pointer font-semibold text-plano">Cerrar</summary>
      <form onSubmit={close} className="mt-2 space-y-2">
        <Field id={`resolucion-${item.id}`} label="Cómo se resolvió" as="textarea" rows={2} required minLength={3} maxLength={4000} value={text} onChange={(e) => setText(e.target.value)} error="Describe la resolución." />
        {state.error && <Notice kind="error">{state.error}</Notice>}
        <button type="submit" className="btn-secondary" disabled={state.busy}>Guardar y cerrar</button>
      </form>
    </details>}
  </li>
}

function Incidents() {
  const { can } = useAuth()
  const empty = { kind: 'incident', title: '', description: '', severity: 'low' }
  const [form, setForm] = useState(empty)
  const [state, setState] = useState({})
  const { data, error, loading, load } = useLoad(
    () => unwrap(supabase.from('incidents').select('*').order('occurred_at', { ascending: false }).limit(200), 'No se pudieron leer los incidentes.'), [])
  const set = (key) => (event) => setForm((f) => ({ ...f, [key]: event.target.value }))
  const submit = async (event) => {
    event.preventDefault()
    setState({ busy: true })
    try { await recordIncident(form); setForm(empty); setState({ done: true }); load(true) } catch (e) { setState({ error: e.message }) }
  }
  return <div className="space-y-3">
    {can('operations.manage') && <details className="card"><summary className="cursor-pointer text-lg font-bold">Registrar un incidente o cambio</summary>
      <form onSubmit={submit} className="mt-4 space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="kind" label="Tipo" as="select" value={form.kind} onChange={set('kind')}>{Object.entries(INCIDENT_KIND).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</Field>
          <Field id="severity" label="Gravedad" as="select" value={form.severity} onChange={set('severity')}>{Object.entries(SEVERITY).map(([id, [label]]) => <option key={id} value={id}>{label}</option>)}</Field>
        </div>
        <Field id="title" label="Título" required minLength={3} maxLength={160} value={form.title} onChange={set('title')} error="Escribe al menos 3 caracteres." />
        <Field id="description" label="Descripción (sin datos personales)" as="textarea" rows={3} maxLength={4000} value={form.description} onChange={set('description')} />
        {state.error && <Notice kind="error">{state.error}</Notice>}
        <button type="submit" className="btn-primary w-full sm:w-auto" disabled={state.busy}>Registrar</button>
      </form>
    </details>}
    {state.done && <Notice kind="ok">Registrado.</Notice>}
    <RefreshButton onClick={() => load()} loading={loading} />
    {error && <Notice kind="error">{error}</Notice>}
    {loading && !data && <ListSkeleton />}
    {data?.length === 0 && <Empty title="No hay incidentes ni cambios registrados" />}
    <ul className="space-y-3">{data?.map((item) => <Incident key={item.id} item={item} canWrite={can('operations.manage')} onDone={() => load(true)} />)}</ul>
  </div>
}

export default function Audit() {
  const { can } = useAuth()
  const [tab, setTab] = useState('log')
  if (!can('audit.read')) return <><PageHeader title="Bitácora e incidentes" back="/tecnico/cuenta" /><Empty title="Tu cuenta no puede consultar la bitácora" /></>
  return <div>
    <PageHeader title="Bitácora e incidentes" back="/tecnico/cuenta" />
    <FilterTabs label="Sección" value={tab} onChange={setTab} tabs={[{ id: 'log', label: 'Bitácora' }, { id: 'incidents', label: 'Incidentes y cambios' }]} />
    {tab === 'log' ? <Log /> : <Incidents />}
  </div>
}
