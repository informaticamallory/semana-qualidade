/** @type {import('tailwindcss').Config} */

// Paleta do pacote SDQ26. As estações (03_Estacoes) declaram os mesmos
// tokens em todas as páginas — --band, --ink, --muted, --line, --opt, --bg,
// --ok, --okbg, --bad, --badbg —, e as peças da campanha (05_Fontes_Canvas)
// acrescentam os tons de marinho e o laranja-escuro. Os nomes do Tailwind
// (slate, emerald, red) foram mantidos, com os tons trocados pelos do pacote:
// assim o sistema inteiro usa a mesma paleta sem reescrever cada tela.

// Certo / bom (--ok e --okbg; 300 e 400 são os verdes sobre o marinho).
const ok = {
  50: '#E3F4EA', // --okbg
  100: '#CDEBD8',
  200: '#A9DABD',
  300: '#7BE0A6', // medidor que subiu
  400: '#5BD08F', // medidor bom, relógio parado
  500: '#2E8B57',
  600: '#1E7A4A', // --ok
  700: '#1E7A4A', // --ok, também como texto
  800: '#17603A',
  900: '#123A2A',
  950: '#0B2419',
}

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Neutros das estações, puxados para o marinho.
        slate: {
          50: '#F5F7FA', // --opt: fundo de opção e de caixa
          100: '#EEF1F6', // --bg: fundo da página
          200: '#D7DDE6', // --line: linhas e bordas
          300: '#C9D3E3', // texto claro sobre o marinho
          400: '#7D8794',
          500: '#5B6478',
          600: '#4A5568', // --muted: texto secundário
          700: '#2B3650',
          800: '#1F2A3C',
          900: '#14213A', // --ink: texto
          950: '#0E1830',
        },
        emerald: ok,
        green: ok,
        // Errado / ruim (--bad e --badbg; 300 e 400 são os vermelhos sobre o
        // marinho).
        red: {
          50: '#FDE8E6', // --badbg
          100: '#FAD3CF',
          200: '#F4B4AD',
          300: '#FF9B8C', // medidor que caiu
          400: '#FF8A7A', // medidor ruim, relógio crescendo
          500: '#C0392B',
          600: '#B42318', // --bad
          700: '#B42318', // --bad, também como texto
          800: '#8F1C13',
          900: '#3D1A1C',
          950: '#2A1012',
        },
        // Marinho da campanha: 900 é a faixa das estações (--band).
        azul: {
          50: '#EEF2F8',
          100: '#E3E7EF',
          200: '#C9D3E3',
          300: '#AEBBD0',
          400: '#6F7FA0',
          500: '#3A5A8C',
          600: '#33466F',
          700: '#2C3F68',
          800: '#1F3566',
          900: '#192744', // --band
          950: '#0E1830',
        },
        laranja: {
          50: '#FFF5EC',
          100: '#FFE8D3',
          200: '#FFCEA6',
          300: '#FFB06F',
          400: '#FF9D4D',
          500: '#FE8F33', // --orange
          600: '#D9631E', // laranja-escuro das peças da campanha
          // Texto laranja sobre fundo claro: o #FE8F33 não passa no contraste
          // mínimo (WCAG AA) em letra pequena; este passa.
          700: '#B9560C',
          800: '#934410',
          900: '#773912',
        },
        amarelo: {
          50: '#FFF6DB', // opção "quase certa" da Melhoria em Cadeia
          100: '#FDEDB8',
          300: '#FDE08A',
          400: '#FCCB30', // --accent: botão principal, barras, destaques
          500: '#F2B53A',
          600: '#E0A21F',
          900: '#6E5338', // texto sobre os amarelos claros
        },
        // Papel do passaporte (peças do Passaporte da Qualidade).
        papel: {
          DEFAULT: '#f7f2e7',
          dourado: '#e9b949',
          tinta: '#d9631e',
          marinho: '#1f3566',
        },
      },
      fontFamily: {
        // As quatro famílias do pacote, nos pesos que ele usa (index.html).
        sans: ['Inter', 'Segoe UI', 'system-ui', 'sans-serif'],
        // Títulos, números e placares; cai na fonte do sistema se o Google
        // Fonts falhar.
        titulo: ['"Space Grotesk"', 'Inter', 'Segoe UI', 'system-ui', 'sans-serif'],
        mono: ['"Space Mono"', '"Courier New"', 'ui-monospace', 'monospace'],
        assinatura: ['Caveat', 'cursive'],
      },
      boxShadow: {
        // A sombra das estações é rgba(10, 20, 40, .18); aqui, mais leve,
        // porque as telas têm vários cartões lado a lado.
        cartao: '0 1px 2px rgba(10, 20, 40, 0.06), 0 8px 24px rgba(10, 20, 40, 0.08)',
      },
      borderRadius: {
        // Cantos do cartão das estações (.card: 18px).
        xl2: '1.125rem',
      },
      keyframes: {
        'sobe-suave': {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
      },
      animation: {
        'sobe-suave': 'sobe-suave 0.35s ease-out both',
      },
    },
  },
  plugins: [],
}
