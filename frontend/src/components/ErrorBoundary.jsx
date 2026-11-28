// Un fallo al dibujar una pantalla muestra un aviso con salida, no una página en blanco.
import { Component } from 'react'
import { Notice } from './ui'

export default class ErrorBoundary extends Component {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error) {
    console.error(error)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return <main className="mx-auto max-w-lg p-6">
      <Notice kind="error" title="Esta pantalla falló" action={<span className="flex flex-wrap gap-3"><button type="button" className="btn-primary" onClick={() => window.location.reload()}>Volver a cargar</button><a className="btn-secondary" href="/">Ir al visor</a></span>}>No se perdió ningún dato. Si se repite, regístralo como incidente.</Notice>
    </main>
  }
}
