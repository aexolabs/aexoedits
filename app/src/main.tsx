import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/instrument-sans'
import '@fontsource/cormorant-garamond/600.css'
import '@fontsource-variable/jetbrains-mono'
import './styles.css'
import App from './App'
import { OverviewHost, ToastHost } from './lib'

// installable phone app (needs https, which the Tailscale address gives; skipped inside the desktop shell)
if ('serviceWorker' in navigator && location.protocol === 'https:' && !window.aexo) navigator.serviceWorker.register('/sw.js').catch(() => {})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ToastHost><OverviewHost><App /></OverviewHost></ToastHost>
  </StrictMode>,
)
