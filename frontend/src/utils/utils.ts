// Shared fetch error handler used by all API modules.
export async function handleError(res: Response): Promise<never> {
  const body = await res.json().catch(() => ({}))
  throw new Error((body as { detail?: string }).detail ?? `HTTP ${res.status}`)
}
