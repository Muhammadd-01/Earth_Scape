export type Role = 'ADMIN' | 'ANALYST'

export interface User {
  id: string
  email: string
  full_name: string
  role: Role
  is_active: boolean
  organization?: string | null
  job_title?: string | null
  created_at?: string
  last_login_at?: string | null
  preferences: { theme?: 'dark' | 'light'; notifications?: { in_app?: boolean; min_severity?: string; muted_categories?: string[] }; sidebar_collapsed?: boolean }
  permissions: string[]
  session_idle_minutes?: number
}

export interface Paged<T> { items: T[]; total: number; page?: number; page_size?: number }

export interface Station {
  station_id: string
  station_name?: string
  country?: string
  region?: string
  latitude: number
  longitude: number
  elevation_m?: number
  first_date?: string
  last_date?: string
  observation_count?: number
  simulated?: boolean
}

export interface Dataset {
  id: string
  name: string
  description: string
  source: string
  category: string
  file_format: string
  original_filename: string
  file_size: number
  record_count: number
  status: 'staged' | 'processing' | 'ready' | 'failed' | 'deleted'
  quality_score: number | null
  created_at: string
  uploaded_by_name?: string
  temporal_coverage?: { start: string; end: string } | null
  geographic_coverage?: { min_lat: number; max_lat: number; min_lon: number; max_lon: number; points: number } | null
  storage?: { backend: string; original: string; location: string; normalized_parts: { path: string; rows: number; bytes: number }[] }
  ingestion?: { stage: string; progress: number; message: string; error?: string; log?: { at: string; stage: string; message: string }[] }
  profile?: Profile
  checksum_sha256?: string
  observations_loaded?: number
  records_dropped?: number
  is_simulated?: boolean
}

export interface Profile {
  row_count: number
  column_count: number
  columns: { name: string; dtype: string; missing: number; unique: number | null; min?: number; max?: number; mean?: number }[]
  suggested_mapping: Record<string, string>
  issues: { duplicate_rows: number; duplicate_keys: number | null; invalid_coordinates: number | null; invalid_timestamps: number | null; outliers: Record<string, number> }
  missing_ratio: number
  quality_score: number
  temporal_coverage: { start: string; end: string } | null
  geographic_coverage: { min_lat: number; max_lat: number; min_lon: number; max_lon: number; points: number } | null
  preview?: Record<string, unknown>[]
}

export interface ResultSource { type: string; job_id: string; job: string; engine: 'hadoop' | 'local'; finished_at: string; output: string }

export interface Job {
  id: string
  job_type: string
  name: string
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled'
  engine: 'hadoop' | 'local'
  engine_reason: string
  created_at: string
  started_at?: string
  finished_at?: string
  duration_seconds?: number
  progress: { map: number; reduce: number }
  logs?: string[]
  counters?: Record<string, number>
  output_location?: string
  hadoop_job_id?: string
  tracking_url?: string
  error?: string | null
  results?: { output_files: number; records: number; by_type: Record<string, number> }
  input_datasets: { id: string; name: string; records: number }[]
  created_by_name?: string
}

export interface Alert {
  id: string
  number: number
  title: string
  description: string
  category: string
  severity: Severity
  status: 'open' | 'acknowledged' | 'resolved'
  region?: string | null
  station_id?: string | null
  trigger_value?: unknown
  threshold?: unknown
  created_at: string
  last_seen_at?: string
  occurrences: number
  assigned_to_name?: string
  simulated?: boolean
  history?: { at: string; by: string; action: string; note?: string }[]
}

export type Severity = 'info' | 'low' | 'medium' | 'high' | 'critical'

export interface Notification { id: string; title: string; message: string; severity: Severity; category: string; read: boolean; created_at: string }

export interface MlModel {
  id: string
  model_type: 'trend' | 'anomaly' | 'correlation' | 'impact'
  scope: string
  version: number
  status: 'active' | 'archived'
  name: string
  algorithm: string
  metrics: Record<string, any>
  candidates?: Record<string, any>
  created_at: string
  [k: string]: any
}

export interface Anomaly {
  id: string
  station_id: string
  station_name?: string
  region?: string
  latitude?: number
  longitude?: number
  date: string
  metric: string
  value: number
  expected: number | null
  zscore: number | null
  method: string
  severity: Severity
  explanation: string
  status: 'new' | 'investigating' | 'confirmed' | 'dismissed'
  notes?: { by: string; at: string; text: string }[]
}
