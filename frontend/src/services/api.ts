import type { ChatResponse, SourceInfo } from '../types/api'

const apiBase = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')
const apiPrefix = '/api/v1'
const requestTimeoutMs = 120_000

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (!apiBase) {
    throw new Error('URL de l’API manquante. Configurez VITE_API_URL avant le build.')
  }

  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), requestTimeoutMs)
  let response: Response
  try {
    response = await fetch(`${apiBase}${apiPrefix}${path}`, {
      ...init,
      signal: controller.signal,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new Error('Le service met trop de temps à démarrer. Réessayez dans quelques instants.')
    }
    if (error instanceof TypeError) {
      throw new Error('Impossible de joindre le service. Vérifiez sa disponibilité et sa configuration CORS.')
    }
    throw error
  } finally {
    window.clearTimeout(timeout)
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null
    throw new Error(body?.detail ?? `Erreur du serveur (${response.status}).`)
  }
  return response.json() as Promise<T>
}

export function getSources(): Promise<SourceInfo> {
  return request<SourceInfo>('/sources')
}

export function askQuestion(question: string): Promise<ChatResponse> {
  return request<ChatResponse>('/chat', {
    method: 'POST',
    body: JSON.stringify({ question }),
  })
}
