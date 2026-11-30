import { apiGet } from './client'

export interface Alert {
  device_id: string
  message: string
  timestamp: string
}

export const listAlerts = () => apiGet<Alert[]>('/alerts')