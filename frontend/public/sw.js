/*
 * Service worker mínimo, só para o app poder ser instalado no celular.
 *
 * Não guarda NADA em cache: pontos, ranking e respostas são ao vivo, e uma
 * publicação nova tem de aparecer na hora. Ele só cuida da abertura de página
 * (navegação): vai à rede e, sem internet, mostra um aviso em vez da tela de
 * erro do navegador. Chamadas à API, imagens e o tempo real (SSE) passam direto,
 * sem passar por aqui.
 */

const SEM_INTERNET = `<!doctype html>
<html lang="pt-BR">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Sem conexão | #SDQ26</title>
  </head>
  <body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#192744;color:#fff;font-family:system-ui,sans-serif;text-align:center;padding:24px">
    <div>
      <p style="font-size:28px;font-weight:700;margin:0 0 12px">#SDQ<span style="color:#f7913d">26</span></p>
      <p style="margin:0 0 20px;opacity:.85">Sem conexão com a internet. Confira o Wi-Fi ou os dados móveis e tente de novo.</p>
      <button onclick="location.reload()" style="font:inherit;font-weight:600;padding:12px 20px;border:0;border-radius:12px;background:#fbbf24;color:#192744">Tentar de novo</button>
    </div>
  </body>
</html>`

self.addEventListener('install', () => {
  self.skipWaiting()
})

self.addEventListener('activate', (evento) => {
  evento.waitUntil(self.clients.claim())
})

self.addEventListener('fetch', (evento) => {
  if (evento.request.mode !== 'navigate') return
  evento.respondWith(
    fetch(evento.request).catch(
      () =>
        new Response(SEM_INTERNET, {
          status: 503,
          headers: { 'Content-Type': 'text/html; charset=utf-8' },
        }),
    ),
  )
})
