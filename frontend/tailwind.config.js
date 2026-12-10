/** @type {import('tailwindcss').Config} */
// Sistema visual de servicio público: blanco, tinta, verde esmeralda para actuar y amarillo para advertir.
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  // En pantallas táctiles :hover queda «pegado» tras tocar; solo se aplica con puntero que hace hover.
  future: { hoverOnlyWhenSupported: true },
  theme: {
    extend: {
      colors: {
        plano: { DEFAULT: '#00644B', 700: '#004C39', 900: '#00291F', 50: '#EAF3EF', 100: '#D3E7DF' },
        ink: '#101716',
        muted: '#47524F',
        paper: '#FFFFFF',
        wash: '#F1F3F2',
        line: '#C3CBC8',
        rule: '#101716',
        warn: '#FFD84D',
        rose: { DEFAULT: '#F8D3DC', ink: '#7A1238' },
        leaf: { DEFAULT: '#D6EBC2', ink: '#1F4A0A' },
        sand: { DEFAULT: '#FFEFAE', ink: '#4F3A00' },
        sky: { DEFAULT: '#CFE4F7', ink: '#0B3A61' },
        mark: { DEFAULT: '#C7321F', 50: '#FCEDEA', ink: '#8E1B0E' }
      },
      fontFamily: {
        sans: ['"Atkinson Hyperlegible Next"', 'system-ui', 'sans-serif'],
        mono: ['"Atkinson Hyperlegible Mono"', 'ui-monospace', '"Cascadia Mono"', '"Roboto Mono"', 'Menlo', 'monospace']
      }
    }
  },
  plugins: []
}
