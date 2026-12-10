/** @type {import('tailwindcss').Config} */
// Sistema visual: tinta marina, verde azulado para actuar, menta sobre oscuro y grises fríos de fondo. Los azules son del mapa.
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  // En pantallas táctiles :hover queda «pegado» tras tocar; solo se aplica con puntero que hace hover.
  future: { hoverOnlyWhenSupported: true },
  theme: {
    extend: {
      colors: {
        plano: { DEFAULT: '#0F766E', 700: '#0B5F59', 900: '#084842', 50: '#E6F4F2', 100: '#CCE9E5' },
        menta: '#5EEAD4',
        ink: '#0B1F33',
        muted: '#46586C',
        paper: '#FFFFFF',
        wash: '#F3F6F9',
        line: '#DCE3EB',
        rule: '#8796A9',
        warn: '#FCD97A',
        rose: { DEFAULT: '#F8D3DC', ink: '#7A1238' },
        leaf: { DEFAULT: '#DDF0CF', ink: '#1F4A0A' },
        sand: { DEFAULT: '#FDF0C4', ink: '#5A4100' },
        sky: { DEFAULT: '#D6E9F8', ink: '#0B3A61' },
        mark: { DEFAULT: '#C53B2C', 50: '#FDEEEB', ink: '#8E1F12' }
      },
      boxShadow: {
        suave: '0 1px 2px rgb(11 31 51 / .06), 0 4px 14px rgb(11 31 51 / .07)',
        elevada: '0 2px 6px rgb(11 31 51 / .08), 0 18px 44px rgb(11 31 51 / .14)'
      },
      fontFamily: {
        sans: ['"Atkinson Hyperlegible Next"', 'system-ui', 'sans-serif'],
        mono: ['"Atkinson Hyperlegible Mono"', 'ui-monospace', '"Cascadia Mono"', '"Roboto Mono"', 'Menlo', 'monospace']
      }
    }
  },
  plugins: []
}
