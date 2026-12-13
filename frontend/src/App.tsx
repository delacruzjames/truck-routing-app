import { useEffect, useState } from 'react'
import './App.css'

const RETRY_DELAY_MS = 2000
const MAX_ATTEMPTS = 5

function App() {
  const [status, setStatus] = useState('checking...')

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout>

    const check = (attempt: number) => {
      fetch('/api/health')
        .then((res) => {
          if (!res.ok) throw new Error(`HTTP ${res.status}`)
          return res.json()
        })
        .then((data) => !cancelled && setStatus(data.status))
        .catch(() => {
          if (cancelled) return
          if (attempt < MAX_ATTEMPTS) {
            timer = setTimeout(() => check(attempt + 1), RETRY_DELAY_MS)
          } else {
            setStatus('unreachable')
          }
        })
    }

    check(1)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [])

  return (
    <main className="app">
      <h1>Weather-Aware Truck Routing</h1>
      <p>Backend status: {status}</p>
    </main>
  )
}

export default App
