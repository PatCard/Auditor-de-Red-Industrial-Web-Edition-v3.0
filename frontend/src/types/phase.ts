export interface PhaseStatus {
  phase_number: number;
  status: string; // pending | running | completed | failed | aborted
  progress: number;
  started_at?: string;
  completed_at?: string;
  summary?: Record<string, unknown>;
  error_message?: string;
}

export interface PhaseLog {
  phase: number;
  level: string;
  message: string;
  timestamp: string;
}

export interface PingResult {
  target: string;
  target_label: string;
  rtt_ms?: number;
  loss: boolean;
  timestamp: string;
}

export interface HostFound {
  ip: string;
  hostname?: string;
  os_family?: string;
  vendor?: string;
  latency_ms?: number;
}

export interface PortFound {
  target: string;
  port: number;
  protocol: string;
  state: string;
  service?: string;
  version?: string;
}
