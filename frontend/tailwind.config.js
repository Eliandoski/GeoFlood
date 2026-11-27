/** @type {import('tailwindcss').Config} */
// Sistema visual reutilizado de Alertas Esmeraldas («copia heliográfica»).
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  // En pantallas táctiles :hover queda «pegado» tras tocar; solo se aplica con puntero que hace hover.
  future: { hoverOnlyWhenSupported: true },
  theme: {
    extend: {
      colors: {
        plano: { DEFAULT: '#0B5D52', 700: '#08483F', 900: '#053029', 50: '#E9F4F1', 100: '#CFE6E1' },
        ink: '#13302B',
        muted: '#4A615C',
        paper: '#FBFBF8',
        line: '#BFD6D0',
        rose: { DEFAULT: '#F4C7D4', ink: '#7A1F3D' },
        leaf: { DEFAULT: '#CDE7B0', ink: '#2F5A12' },
        sand: { DEFAULT: '#F8E7A1', ink: '#6B4E00' },
        sky: { DEFAULT: '#BFDDF2', ink: '#14476E' },
        mark: { DEFAULT: '#D93A2B', 50: '#FDECEA', ink: '#9E1F14' }
      },
      fontFamily: {
        sans: ['"Atkinson Hyperlegible Next"', 'system-ui', 'sans-serif'],
        mono: ['"Atkinson Hyperlegible Mono"', 'ui-monospace', '"Cascadia Mono"', '"Roboto Mono"', 'Menlo', 'monospace']
      },
      boxShadow: {
        lift: '0 1px 2px rgba(19,48,43,.06), 0 4px 12px rgba(19,48,43,.06)',
        float: '0 -1px 0 rgba(11,93,82,.12), 0 -6px 18px rgba(19,48,43,.08)'
      }
    }
  },
  plugins: []
}
