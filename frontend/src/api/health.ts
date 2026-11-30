import { apiGet } from './client'

export const getHealth = () => apiGet<{ status: 'ok' }>('/health')