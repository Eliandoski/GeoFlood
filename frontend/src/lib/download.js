// Guarda en el equipo un contenido generado por la aplicación.
export function saveFile(name, content, type) {
  const url = URL.createObjectURL(new Blob([content], { type }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  // El navegador necesita la dirección hasta empezar la descarga.
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
