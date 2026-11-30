import { apiGet, apiSend } from './client'

export type DeviceType = 'router' | 'switch' | 'server'
export type DeviceStatus = 'online' | 'offline'

export interface DeviceCreate {
  name: string
  device_type: DeviceType
  ip_address: string
  status?: DeviceStatus
  location?: string | null
  device_id?: string | null
}

export interface Device {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
  status: DeviceStatus
  location: string | null
}

export const listDevices = () => apiGet<Device[]>('/devices')
export const createDevice = (device: DeviceCreate) => apiSend<Device>('/devices', 'POST', device)
export const updateDeviceStatus = (deviceId: string, status: DeviceStatus) =>
  apiSend<Device>(`/devices/${encodeURIComponent(deviceId)}/status`, 'PATCH', { status })