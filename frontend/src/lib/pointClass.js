// Nivel de un punto: se lee el color del píxel del mapa de clases ya descargado. Nada sale del navegador.

/** Posición del píxel que contiene el punto, o null si cae fuera de la imagen. bounds: [oeste, sur, este, norte]. */
export function pixelAt({ latitude, longitude }, [west, south, east, north], width, height) {
  if (longitude < west || longitude >= east || latitude <= south || latitude > north) return null
  return [Math.floor(((longitude - west) / (east - west)) * width), Math.floor(((north - latitude) / (north - south)) * height)]
}

/** Número de clase (1 a 5) de un píxel RGBA; null si es transparente o no es un color de clase. */
export function classOfPixel([r, g, b, a], colors) {
  if (!a) return null
  const at = colors.findIndex((hex) => parseInt(hex.slice(1, 3), 16) === r && parseInt(hex.slice(3, 5), 16) === g && parseInt(hex.slice(5, 7), 16) === b)
  return at < 0 ? null : at + 1
}

/** Prepara la imagen una vez y devuelve la función que consulta un punto. */
export function classReader(url, bounds, colors) {
  return new Promise((resolve, reject) => {
    const image = new Image()
    image.onload = () => {
      const canvas = document.createElement('canvas')
      canvas.width = image.naturalWidth
      canvas.height = image.naturalHeight
      const context = canvas.getContext('2d', { willReadFrequently: true })
      context.drawImage(image, 0, 0)
      resolve((point) => {
        const at = pixelAt(point, bounds, canvas.width, canvas.height)
        return at ? classOfPixel(context.getImageData(at[0], at[1], 1, 1).data, colors) : null
      })
    }
    image.onerror = () => reject(new Error('No se pudo leer la imagen del mapa.'))
    image.src = url
  })
}
