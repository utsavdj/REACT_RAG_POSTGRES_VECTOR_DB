import { createContext, useContext, useState } from 'react'
import { BrowserRouter, NavLink, Route, Routes } from 'react-router-dom'
import { Toaster } from 'sonner'
import Sidebar from './components/Sidebar'
import Chat from './pages/Chat'
import Upload from './pages/Upload'
import type { Config } from './types'

// ── Config context ─────────────────────────────────────────────────────────

interface ConfigContextValue {
  config: Config
  setConfig: React.Dispatch<React.SetStateAction<Config>>
}

export const ConfigContext = createContext<ConfigContextValue | null>(null)

export function useConfig(): ConfigContextValue {
  const ctx = useContext(ConfigContext)
  if (!ctx) throw new Error('useConfig must be used inside ConfigContext.Provider')
  return ctx
}

const DEFAULT_CONN = 'postgresql+psycopg://postgres:postgres@localhost:54323/ragdb'

// ── App ────────────────────────────────────────────────────────────────────

export default function App() {
  const [config, setConfig] = useState<Config>({
    modelChoice: 'OpenAI GPT-5',
    githubToken: '',
    connectionString: DEFAULT_CONN,
    connected: false,
    chatKey: 0,
  })

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `no-underline px-3 py-1.5 rounded-lg font-medium text-[0.9rem] transition-[background,color] duration-150 ${
      isActive
        ? 'bg-slate-50 text-indigo-600 font-semibold'
        : 'text-slate-500 hover:bg-slate-50 hover:text-slate-800'
    }`

  return (
    <ConfigContext.Provider value={{ config, setConfig }}>
      <BrowserRouter>
        <Toaster position="top-right" richColors closeButton />
        <div className="flex h-screen overflow-hidden">
          <Sidebar />
          <div className="flex-1 flex flex-col overflow-hidden">
            <nav className="h-12 bg-white border-b border-slate-200 flex items-center gap-1 px-5 shrink-0">
              <NavLink to="/" end className={navClass}>
                💬 Chat
              </NavLink>
              <NavLink to="/upload" className={navClass}>
                📄 Upload Documents
              </NavLink>
            </nav>
            <div className="flex-1 overflow-hidden flex flex-col">
              <Routes>
                <Route path="/" element={<Chat key={config.chatKey} />} />
                <Route path="/upload" element={<Upload />} />
              </Routes>
            </div>
          </div>
        </div>
      </BrowserRouter>
    </ConfigContext.Provider>
  )
}
