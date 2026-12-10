/** @type {import('tailwindcss').Config} */
// Sistema visual «carta del río»: tinta marina, azul de carta, magenta para actuar, tierra amarilla y agua turquesa.
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  // En pantallas táctiles :hover queda «pegado» tras tocar; solo se aplica con puntero que hace hover.
  future: { hoverOnlyWhenSupported: true },
  theme: {
    extend: {
      colors: {
        plano: { DEFAULT: '#0B4F8A', 700: '#083D6B', 900: '#062B4C', 50: '#E8F1F8', 100: '#D3E4F1' },
        senal: { DEFAULT: '#B8146C', 700: '#960F57', 900: '#6F0A40' },
        tierra: '#F4C85A',
        agua: '#8FD8D2',
        ink: '#0E1B2C',
        muted: '#3F4D63',
        paper: '#FFFFFF',
        wash: '#E9F4F4',
        line: '#B7CBD6',
        rule: '#0E1B2C',
        warn: '#F4C85A',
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
