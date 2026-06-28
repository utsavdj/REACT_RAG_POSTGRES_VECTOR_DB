export interface Config {
  modelChoice: string
  githubToken: string
  connectionString: string
  connected: boolean
  chatKey: number
}

export interface Source {
  file: string
  page: string | number
  line: string | number
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: Source[]
}
