import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import './index.css'

const raiz = document.getElementById('root')
if (!raiz) {
  throw new Error('Elemento #root nao encontrado no index.html')
}

createRoot(raiz).render(
  <StrictMode>
    <App />
  </StrictMode>,
)

// Service worker sem cache (public/sw.js): só para o celular poder instalar o
// app. Fora do desenvolvimento, para não interferir no recarregamento do Vite.
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {
      // Sem service worker o site funciona igual; só não oferece "Instalar".
    })
  })
}
