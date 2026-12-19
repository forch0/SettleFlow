import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import App from './App.tsx'

document.documentElement.dataset.theme =
  localStorage.getItem('sf-theme') === 'system'
    ? matchMedia('(prefers-color-scheme: light)').matches
      ? 'light'
      : 'dark'
    : localStorage.getItem('sf-theme') || 'dark'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
