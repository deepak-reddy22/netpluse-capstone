import { apiRequest } from './client'

export type DeviceType = 'router' | 'switch' | 'server'
export type DeviceStatus = 'online' | 'offline'

export interface Device {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
  status: DeviceStatus
}

export interface NewDevice {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
  status: DeviceStatus
}

export interface Alert {
  device_id: string
  message: string
  timestamp: string
}

export interface Health {
  status: string
}

export const netpulseApi = {
  health: () => apiRequest<Health>('/health'),
  listDevices: () => apiRequest<Device[]>('/devices'),
  createDevice: (device: NewDevice) =>
    apiRequest<Device>('/devices', {
      method: 'POST',
      body: JSON.stringify(device),
    }),
  updateDeviceStatus: (deviceId: string, status: DeviceStatus) =>
    apiRequest<Device>(`/devices/${encodeURIComponent(deviceId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),
  listAlerts: () => apiRequest<Alert[]>('/alerts'),
}
