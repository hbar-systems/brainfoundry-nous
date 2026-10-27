import Head from 'next/head'
import RolePicker from '../components/RolePicker'

// /roles (2026-10-27): pick where to start. A fresh brain with no role is sent here once, after the
// welcome film (ui/pages/index.js); later, Settings shows the same picker.
export default function RolesPage() {
  return (
    <div style={{ maxWidth: 1000, margin: '0 auto', padding: '40px 24px' }}>
      <Head><title>Pick where to start</title></Head>
      <h1 style={{ fontSize: 22, fontFamily: 'Lora, Georgia, serif', color: 'var(--text)', margin: '0 0 6px 0' }}>Pick where to start</h1>
      <p style={{ color: 'var(--muted)', fontSize: 14, margin: '0 0 24px 0' }}>
        Each role opens your brain through a few apps and one first task under fifteen minutes.
        You can switch any time in Settings; nothing is lost.
      </p>
      <RolePicker />
    </div>
  )
}
