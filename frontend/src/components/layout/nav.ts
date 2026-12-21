import { Activity, AlertTriangle, Bell, BrainCircuit, Cpu, Database, FileBarChart, Gauge, Globe2, LayoutDashboard, LifeBuoy, Settings, Telescope, TrendingUp, UploadCloud, Users, type LucideIcon } from 'lucide-react'

export interface NavItem { path: string; label: string; icon: LucideIcon; permission: string; group: string }

/** Navigation and route permissions (the backend enforces the same permissions). */
export const NAV: NavItem[] = [
  { path: '/', label: 'Overview', icon: LayoutDashboard, permission: 'data:explore', group: 'Intelligence' },
  { path: '/monitoring', label: 'Climate Monitoring', icon: Activity, permission: 'stream:read', group: 'Intelligence' },
  { path: '/explorer', label: 'Data Explorer', icon: Telescope, permission: 'data:explore', group: 'Intelligence' },
  { path: '/geo', label: 'Geospatial Analytics', icon: Globe2, permission: 'data:explore', group: 'Intelligence' },
  { path: '/ingestion', label: 'Data Ingestion', icon: UploadCloud, permission: 'datasets:read', group: 'Data platform' },
  { path: '/processing', label: 'Big Data Processing', icon: Cpu, permission: 'jobs:read', group: 'Data platform' },
  { path: '/ml', label: 'Machine Learning', icon: BrainCircuit, permission: 'ml:read', group: 'Analytics' },
  { path: '/predictions', label: 'Predictions', icon: TrendingUp, permission: 'ml:read', group: 'Analytics' },
  { path: '/anomalies', label: 'Anomaly Detection', icon: AlertTriangle, permission: 'anomalies:read', group: 'Analytics' },
  { path: '/alerts', label: 'Alerts & Notifications', icon: Bell, permission: 'alerts:read', group: 'Operations' },
  { path: '/reports', label: 'Reports', icon: FileBarChart, permission: 'reports:read', group: 'Operations' },
  { path: '/support', label: 'Support Center', icon: LifeBuoy, permission: 'support:create', group: 'Operations' },
  { path: '/system', label: 'System Monitoring', icon: Gauge, permission: 'monitoring:read', group: 'Administration' },
  { path: '/users', label: 'User Management', icon: Users, permission: 'users:manage', group: 'Administration' },
  { path: '/settings', label: 'Settings', icon: Settings, permission: 'profile:manage', group: 'Administration' },
]

export const DatasetIcon = Database
