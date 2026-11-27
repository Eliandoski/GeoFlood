// Reúne una capa entregada por páginas (ver la migración «geojson_por_paginas»).
export async function collectPages(fetchPage) {
  const features = []
  let after = -1
  do {
    const page = await fetchPage(after)
    for (const feature of page.features) features.push(feature)
    after = page.next
  } while (after != null)
  return { type: 'FeatureCollection', features }
}
