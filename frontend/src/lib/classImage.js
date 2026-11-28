// RF-011 · Filtro por clase sobre la imagen del mapa: oculta los píxeles de los colores apagados.
// La imagen es PNG sin suavizado, así que cada píxel tiene exactamente el color de su clase.

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))

/** Pone transparente cada píxel RGBA cuyo color pertenece a una clase oculta (1 a 5). */
export function hideClasses(pixels, colors, hidden) {
  const targets = colors.map(rgb).filter((_, i) => hidden.has(i + 1))
  for (let at = 0; at < pixels.length; at += 4) {
    if (targets.some(([r, g, b]) => pixels[at] === r && pixels[at + 1] === g && pixels[at + 2] === b)) pixels[at + 3] = 0
  }
  return pixels
}

/**
 * Imagen que debe mostrar el mapa. Sin filtro, la original. Con filtro, la copia filtrada de esa misma
 * imagen; mientras se prepara (o si la imagen aún no llegó) se usa la original, que puede no existir.
 */
export function visibleImage(url, filtering, filtered) {
  if (!url || !filtering) return url
  return filtered && filtered.url === url ? filtered.result : url
}

/** Devuelve la dirección de una copia de la imagen sin las clases ocultas. */
export function filteredImage(url, colors, hidden) {
  return new Promise((resolve, reject) => {
    const image = new Image()
    image.onload = () => {
      const canvas = document.createElement('canvas')
      canvas.width = image.naturalWidth
      canvas.height = image.naturalHeight
      const context = canvas.getContext('2d', { willReadFrequently: true })
      context.drawImage(image, 0, 0)
      const data = context.getImageData(0, 0, canvas.width, canvas.height)
      hideClasses(data.data, colors, hidden)
      context.putImageData(data, 0, 0)
      resolve(canvas.toDataURL('image/png'))
    }
    image.onerror = () => reject(new Error('No se pudo preparar la imagen del mapa.'))
    image.src = url
  })
}
