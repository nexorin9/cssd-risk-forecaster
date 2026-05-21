export interface RiskItem {
  package_id: string;
  surgery_id: string;
  surgery_room: string;
  risk_level: 'high' | 'medium' | 'low';
  probability: number;
  estimated_arrival: string;
  suggestion: string;
  priority: number;
}

export interface RiskResponse {
  risks: RiskItem[];
  total: number;
  simulation_time_ms: number;
}

export interface SurgeryRisk {
  surgery_id: string;
  surgery_room: string;
  surgery_name: string;
  scheduled_time: string;
  risks: RiskItem[];
}

export interface HealthResponse {
  status: 'healthy' | 'unhealthy';
  simulator: 'available' | 'unavailable';
  risk_engine: 'available' | 'unavailable';
  version: string;
}

export interface ApiError {
  detail: string;
}