// Employee database API calls.
import { handleError } from '../utils/utils'

async function dbPost(path: string, connectionString: string): Promise<string> {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ connection_string: connectionString }),
  })
  if (!res.ok) await handleError(res)
  const json = await res.json()
  return (json as { data: string }).data
}

export const getEmployees     = (cs: string) => dbPost('/api/employees',             cs)
export const getEmployeeLeave = (cs: string) => dbPost('/api/employees/leave',       cs)
export const getPerformance   = (cs: string) => dbPost('/api/employees/performance', cs)
export const getBenefits      = (cs: string) => dbPost('/api/employees/benefits',    cs)
export const getDepartments   = (cs: string) => dbPost('/api/departments',           cs)
