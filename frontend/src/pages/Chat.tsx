import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { queryRAG } from '../api'
import { useConfig } from '../App'
import type { ChatMessage, Source } from '../types'

function dedupeSources(sources: Source[]): Source[] {
  const seen = new Set<string>()
  return sources.filter((s) => {
    const key = `${s.file}:${s.page}:${s.line}`
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
}

export default function Chat() {
  const { config } = useConfig()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  async function handleSend() {
    const question = input.trim()
    if (!question || loading) return

    setInput('')
    setMessages((prev) => [
      ...prev,
      { id: crypto.randomUUID(), role: 'user', content: question },
    ])
    setLoading(true)

    const controller = new AbortController()
    abortRef.current = controller

    try {
      const { answer, sources } = await queryRAG(
        question,
        config.modelChoice,
        config.githubToken,
        config.connectionString,
        controller.signal,
      )
      setMessages((prev) => [
        ...prev,
        {
          id: crypto.randomUUID(),
          role: 'assistant',
          content: answer,
          sources: sources.filter((s) => s.file),
        },
      ])
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        toast.error((err as Error).message)
      }
    } finally {
      abortRef.current = null
      setLoading(false)
    }
  }

  function handleStop() {
    abortRef.current?.abort()
  }

  if (!config.connected) {
    return (
      <div className="text-slate-500 text-center py-12 px-8 text-[0.95rem] m-auto leading-[1.8]">
        Configure the sidebar and click <strong>Connect</strong> to get started.
      </div>
    )
  }

  return (
    <div className="flex flex-col h-full overflow-hidden">
      <div className="flex-1 overflow-y-auto p-6 flex flex-col gap-4">
        {messages.length === 0 && (
          <div className="text-slate-500 text-center py-12 px-8 text-[0.95rem] m-auto leading-[1.8]">
            Ask a question about your uploaded documents.
          </div>
        )}

        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex flex-col gap-1.5 max-w-[75%] ${
              msg.role === 'user' ? 'self-end items-end' : 'self-start items-start'
            }`}
          >
            {msg.role === 'assistant' && (
              <span className="text-base leading-none">🤖</span>
            )}
            <div
              className={`py-[0.7rem] px-4 rounded-lg text-[0.9rem] whitespace-pre-wrap leading-[1.65] ${
                msg.role === 'user'
                  ? 'bg-indigo-600 text-white'
                  : 'bg-white border border-slate-200'
              }`}
            >
              {msg.content}
            </div>
            {msg.sources && msg.sources.length > 0 && (
              <div className="flex flex-wrap gap-1.5 items-center text-xs text-slate-500">
                <strong>Sources:</strong>
                {dedupeSources(msg.sources).map((s, i) => (
                  <span
                    key={i}
                    className="bg-slate-50 border border-slate-200 rounded px-[0.45rem] py-[0.1rem] font-mono text-[0.72rem]"
                  >
                    {s.file}
                    {s.page !== '' ? ` · pg.${Number(s.page) + 1}` : ''}{s.line !== '' ? ` · l.${Number(s.line) + 1}` : ''}                  </span>
                ))}
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="self-start flex flex-col gap-1.5 max-w-[75%]">
            <span className="text-base leading-none">🤖</span>
            <div className="py-[0.7rem] px-4 rounded-lg bg-white border border-slate-200 loading-dots">
              <span />
              <span />
              <span />
            </div>
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      <div className="flex gap-2 py-3.5 px-6 border-t border-slate-200 bg-white shrink-0">
        <input
          className="flex-1 py-[0.55rem] px-[0.875rem] border border-slate-200 rounded-lg text-[0.9rem] outline-none bg-slate-50 text-slate-800 transition-[border-color] duration-150 focus:border-indigo-600"
          type="text"
          placeholder="Ask a question…"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && handleSend()}
          disabled={loading}
        />
        {loading ? (
          <button
            className="px-[1.1rem] py-2 bg-slate-100 text-slate-700 border border-slate-300 rounded-lg text-sm font-semibold cursor-pointer transition-[background] duration-150 hover:bg-red-50 hover:border-red-300 hover:text-red-600 flex items-center gap-1.5 whitespace-nowrap"
            onClick={handleStop}
            title="Stop generation"
          >
            <span className="inline-block w-[0.65rem] h-[0.65rem] rounded-[2px] bg-current" />
            Stop
          </button>
        ) : (
          <button
            className="px-[1.1rem] py-2 bg-indigo-600 text-white rounded-lg text-sm font-semibold cursor-pointer transition-[background,opacity] duration-150 hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap"
            onClick={handleSend}
            disabled={!input.trim()}
          >
            Send
          </button>
        )}
        {messages.length > 0 && (
          <button
            className="px-[1.1rem] py-2 bg-slate-50 text-slate-800 border border-slate-200 rounded-lg text-sm font-semibold cursor-pointer transition-[background,opacity] duration-150 hover:bg-slate-200 disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap"
            onClick={() => setMessages([])}
          >
            Clear
          </button>
        )}
      </div>
    </div>
  )
}
