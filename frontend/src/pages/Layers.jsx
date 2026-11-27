import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight, Grid3x3, Layers as LayersIcon, Upload } from 'lucide-react'
import { Empty, FilterTabs, ListSkeleton, Notice, PageHeader, PublishedBadge, RefreshButton, StatusBadge, TestBadge, useLoad, usePolling } from '../components/ui'
import { wakeApi } from '../lib/api'
import { CATEGORIES, fmtDate, fmtNumber, isBusy } from '../lib/labels'
import { supabase, unwrap } from '../lib/supabase'
import { useAuth } from '../state/AuthContext'

const FILTERS = {
  all: () => true,
  active: (v) => isBusy(v) || v.status === 'awaiting_upload',
  valid: (v) => v.status === 'valid',
  problem: (v) => ['invalid', 'failed'].includes(v.status) || v.normalization_status === 'failed'
}

async function fetchOverview() {
  const [versions, grid] = await Promise.all([
    unwrap(supabase.from('layer_versions')
      .select('id, version_number, status, normalization_status, is_test_material, published_at, created_at, original_filename, grid_id, data_type, layers(name, category), data_sources(name)')
      .order('created_at', { ascending: false }).limit(200)),
    unwrap(supabase.rpc('reference_grid'))
  ])
  return { versions, grid }
}

export default function Layers() {
  const { can } = useAuth()
  const { data, error, loading, load } = useLoad(fetchOverview, [])
  const [filter, setFilter] = useState('all')
  const versions = data?.versions || []
  usePolling(versions.some(isBusy), () => load(true), 4000)
  usePolling(versions.some(isBusy), wakeApi, 60000)
  const shown = versions.filter(FILTERS[filter])
  const grid = data?.grid
  const importButton = can('layers.import') && <Link to="/tecnico/importar" className="btn-primary"><Upload size={20} aria-hidden="true" />Importar capa</Link>

  return <>
    <PageHeader title="Capas geoespaciales" subtitle="Importaciones, validaciones y versiones." actions={<div className="flex flex-wrap gap-2"><RefreshButton onClick={() => load()} loading={loading} />{importButton}</div>} />
    {error && <div className="mb-4"><Notice kind="error">{error}</Notice></div>}

    {data && <section aria-label="Cuadrícula de referencia" className="mb-5">
      {grid ? <div className="card flex flex-wrap items-center gap-3">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-plano-50 text-plano"><Grid3x3 size={22} aria-hidden="true" /></span>
        <div className="min-w-0 flex-1 basis-60"><p className="font-bold">Cuadrícula de referencia · {fmtNumber(grid.resolution_m, 1)} m · EPSG:{grid.epsg}</p><p className="num text-sm text-muted">{fmtNumber(grid.width, 0)} × {fmtNumber(grid.height, 0)} celdas · {fmtNumber(grid.cells_inside, 0)} dentro del perímetro</p></div>
        {grid.is_test_material && <TestBadge />}
        <Link to={`/tecnico/capas/${grid.perimeter_version_id}`} className="btn-ghost">Ver perímetro<ChevronRight size={18} aria-hidden="true" /></Link>
      </div> : <Notice kind="info" title="Aún no hay cuadrícula">Importa primero el perímetro urbano: de él se genera la cuadrícula común de 12,5 m.</Notice>}
    </section>}

    {versions.length > 0 && <FilterTabs value={filter} onChange={setFilter} label="Filtrar por estado" tabs={[['all', 'Todas'], ['active', 'En curso'], ['valid', 'Válidas'], ['problem', 'Con problemas']].map(([id, label]) => ({ id, label, count: versions.filter(FILTERS[id]).length }))} />}
    {loading && !data && <ListSkeleton />}
    {data && versions.length === 0 && <Empty icon={LayersIcon} title="Todavía no hay capas" action={importButton}>El primer paso es cargar el perímetro urbano de Esmeraldas.</Empty>}
    {versions.length > 0 && shown.length === 0 && <Empty title="Nada en este filtro" />}
    <ul className="space-y-3">
      {shown.map((v) => <li key={v.id}>
        <Link to={`/tecnico/capas/${v.id}`} className="panel flex items-center gap-3 p-4 transition-colors hover:border-plano/60">
          <div className="min-w-0 flex-1">
            <p className="break-words font-bold">{v.layers?.name} <span className="num font-normal text-muted">v{v.version_number}</span></p>
            <p className="break-words text-sm text-muted">{CATEGORIES[v.layers?.category]?.label} · {v.data_sources?.name} · <span className="num">{fmtDate(v.created_at)}</span></p>
            <p className="mt-2 flex flex-wrap gap-1.5"><StatusBadge status={v.status} />{v.published_at && <PublishedBadge />}{v.is_test_material && <TestBadge />}
              {v.status === 'valid' && v.data_type === 'raster' && v.normalization_status !== 'done' && <span className="badge bg-sand text-sand-ink">Sin normalizar</span>}
              {v.status === 'valid' && v.data_type === 'raster' && v.normalization_status === 'done' && grid && v.grid_id !== grid.id && <span className="badge bg-sand text-sand-ink">Cuadrícula anterior</span>}
            </p>
          </div>
          <ChevronRight className="shrink-0 text-plano" aria-hidden="true" />
        </Link>
      </li>)}
    </ul>
  </>
}
