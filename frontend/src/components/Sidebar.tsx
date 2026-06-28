import { useState } from 'react'
import { toast } from 'sonner'
import { testConnect, validateToken } from '../api'
import { useConfig } from '../App'

const MODELS = ['OpenAI GPT-5', 'DeepSeek-V3-0324']

export default function Sidebar() {
  const { config, setConfig } = useConfig()
  const [connecting, setConnecting] = useState(false)
  const [showToken, setShowToken] = useState(false)

  async function handleConnect() {
    setConnecting(true)
    try {
      const tokenOk = await validateToken(config.githubToken)
      if (!tokenOk) {
        toast.error('Invalid GitHub token — check it has Models access.')
        setConfig((c) => ({ ...c, connected: false }))
        return
      }

      const dbOk = await testConnect(config.connectionString)
      setConfig((c) => ({ ...c, connected: dbOk }))
      if (!dbOk) toast.error('Connection failed — check your connection string.')
      else toast.success('Connected to GitHub model and database.')
    } catch {
      setConfig((c) => ({ ...c, connected: false }))
      toast.error('Could not reach the server.')
    } finally {
      setConnecting(false)
    }
  }

  return (
    <aside className="w-[272px] min-w-[272px] bg-white border-r border-slate-200 flex flex-col gap-5 py-6 px-5 overflow-y-auto">
      <div className="flex items-center gap-2 text-[1.05rem] font-bold text-indigo-600">
        <span>🔍</span>
        <span>RAG Template</span>
      </div>

      <div className="flex flex-col gap-1.5">
        <label className="text-[0.72rem] font-semibold text-slate-500 uppercase tracking-[0.05em]">Model</label>
        <div className="flex flex-col gap-1.5">
          {MODELS.map((m) => (
            <label key={m} className="flex items-center gap-[0.45rem] text-sm cursor-pointer">
              <input
                type="radio"
                name="model"
                value={m}
                checked={config.modelChoice === m}
                onChange={() => setConfig((c) => ({ ...c, modelChoice: m }))}
              />
              {m}
            </label>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <label className="text-[0.72rem] font-semibold text-slate-500 uppercase tracking-[0.05em]">
          GitHub Personal Access Token
        </label>
        <div className="relative">
          <input
            type={showToken ? 'text' : 'password'}
            className="w-full py-2 pl-[0.7rem] pr-9 border border-slate-200 rounded-lg bg-slate-50 text-slate-800 text-sm outline-none transition-[border-color] duration-150 focus:border-indigo-600"
            placeholder="github_pat_…"
            value={config.githubToken}
            onChange={(e) => setConfig((c) => ({ ...c, githubToken: e.target.value }))}
          />
          <button
            type="button"
            onClick={() => setShowToken((v) => !v)}
            className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-indigo-600 transition-colors"
            aria-label={showToken ? 'Hide token' : 'Show token'}
          >
            {showToken ? (
              // Eye-off
              <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/>
                <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/>
                <line x1="1" y1="1" x2="23" y2="23"/>
              </svg>
            ) : (
              // Eye
              <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>
                <circle cx="12" cy="12" r="3"/>
              </svg>
            )}
          </button>
        </div>
        <details className="border border-slate-200 rounded-lg">
          <summary className="py-1.5 px-2.5 cursor-pointer text-xs font-semibold text-slate-500 select-none">
            📋 How to get your token
          </summary>
          <ol className="px-3 pb-3 pt-1 flex flex-col gap-1 text-xs text-slate-600 list-decimal list-inside marker:text-indigo-400">
            <li>Go to the <a className="text-indigo-600 hover:underline" href="https://github.com/marketplace/models" target="_blank" rel="noopener noreferrer">GitHub Models Platform</a>.</li>
            <li>Select any model and click <strong>Get developer key</strong>.</li>
            <li>Navigate to <strong>Settings → Developer settings → Personal access tokens → Fine-grained tokens</strong>.</li>
            <li>Click <strong>Generate new token</strong>.</li>
            <li>Under <em>Permissions</em>, grant <strong>Read-only</strong> access for <strong>Models</strong>.</li>
            <li>Copy the token and paste it above.</li>
          </ol>
        </details>
      </div>

      <div className="flex flex-col gap-1.5">
        <label className="text-[0.72rem] font-semibold text-slate-500 uppercase tracking-[0.05em]">
          PostgreSQL Connection
        </label>
        <input
          type="text"
          className="w-full py-2 px-[0.7rem] border border-slate-200 rounded-lg bg-slate-50 text-slate-800 text-sm outline-none transition-[border-color] duration-150 focus:border-indigo-600"
          placeholder="postgresql+psycopg://user:pass@host/db"
          value={config.connectionString}
          onChange={(e) =>
            setConfig((c) => ({
              ...c,
              connectionString: e.target.value,
              connected: false,
            }))
          }
        />
      </div>

      <button
        className="px-[1.1rem] py-2 bg-indigo-600 text-white rounded-lg text-sm font-semibold cursor-pointer transition-[background,opacity] duration-150 hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap"
        onClick={handleConnect}
        disabled={connecting || !config.githubToken || !config.connectionString}
      >
        {connecting ? 'Connecting…' : 'Connect'}
      </button>

      {config.connected && (
        <p className="text-sm text-green-800">
          🟢 Connected to <strong>{config.modelChoice}</strong>
        </p>
      )}

      <hr className="border-0 border-t border-slate-200" />

      <button
        className="px-[1.1rem] py-2 bg-slate-50 text-slate-800 border border-slate-200 rounded-lg text-sm font-semibold cursor-pointer transition-[background,opacity] duration-150 hover:bg-slate-200 disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap"
        onClick={() => setConfig((c) => ({ ...c, chatKey: c.chatKey + 1 }))}
      >
        Clear chat history
      </button>
    </aside>
  )
}
