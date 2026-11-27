import * as tus from 'tus-js-client'
import { SUPABASE_KEY, SUPABASE_URL } from './env'
import { supabase } from './supabase'

// Subida directa del navegador a Storage privado (protocolo reanudable TUS).
// Las políticas RLS solo permiten la ruta que la API registró para esta persona.
export async function uploadToStorage({ bucket, objectPath, file, onProgress }) {
  const { data } = await supabase.auth.getSession()
  const token = data.session?.access_token
  if (!token) throw new Error('Tu sesión terminó. Vuelve a ingresar.')

  await new Promise((resolve, reject) => {
    const upload = new tus.Upload(file, {
      endpoint: `${SUPABASE_URL}/storage/v1/upload/resumable`,
      retryDelays: [0, 2000, 5000, 10000],
      headers: { authorization: `Bearer ${token}`, apikey: SUPABASE_KEY, 'x-upsert': 'false' },
      uploadDataDuringCreation: true,
      removeFingerprintOnSuccess: true,
      storeFingerprintForResuming: false,
      chunkSize: 6 * 1024 * 1024, // tamaño que exige Supabase
      metadata: { bucketName: bucket, objectName: objectPath, contentType: file.type || 'application/octet-stream', cacheControl: '3600' },
      onProgress: (sent, total) => onProgress?.(total ? sent / total : 0),
      onSuccess: () => resolve(),
      onError: (error) => {
        console.error(error)
        const status = error?.originalResponse?.getStatus?.()
        reject(new Error(
          status === 403 || status === 401 ? 'Storage rechazó la subida: tu cuenta no tiene permiso para este archivo.'
            : status === 413 ? 'El archivo supera el tamaño que admite Storage.'
              : 'La subida se interrumpió. Revisa tu conexión e inténtalo de nuevo.'))
      }
    })
    upload.start()
  })
}
