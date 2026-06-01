export interface Project {
  id: string;
  name: string;
  description?: string;
  status: string;
  target_subnets: string[];
  gateway?: string;
  interface?: string;
  config: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface Target {
  id: number;
  ip_address: string;
  hostname?: string;
  status: string;
  os_family?: string;
  os_details?: string;
  latency_ms?: number;
  mac_address?: string;
  vendor?: string;
  last_seen_at?: string;
  ports: PortInfo[];
}

export interface PortInfo {
  id: number;
  port: number;
  protocol: string;
  state: string;
  service?: string;
  version?: string;
}

export interface Finding {
  id: number;
  finding_id: string;
  phase: number;
  severity: string;
  layer?: string;
  category?: string;
  description: string;
  evidence?: string;
  action?: string;
  source?: string;
}
