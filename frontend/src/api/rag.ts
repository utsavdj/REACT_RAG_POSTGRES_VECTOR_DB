// RAG pipeline API calls: connect, upload, query, clear.
import type { Source } from '../types'
import { handleError } from '../utils/utils'

export async function testConnect(connectionString: string): Promise<boolean> {
  const res = await fetch('/api/connect', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ connection_string: connectionString }),
  })
  if (!res.ok) await handleError(res)
  const data = await res.json()
  return data.ok === true
}

export async function validateToken(githubToken: string): Promise<boolean> {
  const res = await fetch('/api/validate-token', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ github_token: githubToken }),
  })
  if (!res.ok) await handleError(res)
  const data = await res.json()
  return data.ok === true
}

export async function uploadDocuments(
  files: File[],
  githubToken: string,
  connectionString: string,
): Promise<{ chunk_count: number; processed_files: string[] }> {
  const form = new FormData()
  for (const file of files) form.append('files', file)
  form.append('github_token', githubToken)
  form.append('connection_string', connectionString)

  const res = await fetch('/api/upload', { method: 'POST', body: form })
  if (!res.ok) await handleError(res)
  return res.json()
}

export async function queryRAG(
  question: string,
  modelChoice: string,
  githubToken: string,
  connectionString: string,
  signal?: AbortSignal,
): Promise<{ answer: string; sources: Source[] }> {
  const res = await fetch('/api/query', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question,
      model_choice: modelChoice,
      github_token: githubToken,
      connection_string: connectionString,
    }),
    signal,
  })
  if (!res.ok) await handleError(res)
  return res.json()
}

export async function clearDocuments(
  githubToken: string,
  connectionString: string,
): Promise<void> {
  const res = await fetch('/api/clear', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ github_token: githubToken, connection_string: connectionString }),
  })
  if (!res.ok) await handleError(res)
}
