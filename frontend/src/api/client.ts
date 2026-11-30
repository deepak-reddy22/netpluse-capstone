const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, '') ??
  'http://localhost:8000'

export class ApiError extends Error {
  readonly status: number

  constructor(
    message: string,
    status: number,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    credentials: 'include',
    headers: {
      Accept: 'application/json',
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
    },
  })

  const payload: unknown = await response.json()
  if (!response.ok) {
    const rawDetail =
      typeof payload === 'object' &&
      payload !== null &&
      'detail' in payload
        ? payload.detail
        : undefined
    const detail =
      typeof rawDetail === 'string'
        ? rawDetail
        : Array.isArray(rawDetail)
          ? rawDetail
              .map((item) =>
                typeof item === 'object' &&
                item !== null &&
                'msg' in item &&
                typeof item.msg === 'string'
                  ? item.msg
                  : '',
              )
              .filter(Boolean)
              .join('; ')
          : ''
    throw new ApiError(
      detail || `Request failed with status ${response.status}`,
      response.status,
    )
  }

  return payload as T
}
