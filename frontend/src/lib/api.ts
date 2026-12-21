export type Observation = {
  observation_id: string;
  ad_id: string;
  creative_id: string;
  title: string | null;
  description: string | null;
  call_to_action?: string | null;
  creative_image_url: string | null;
  evidence_screenshot_url?: string | null;
  publisher_id?: string;
  publisher_name: string | null;
  publisher_domain: string | null;
  country_code: string | null;
  network_id?: string;
  network_name: string | null;
  offer_name: string | null;
  advertiser_name: string | null;
  source_url: string | null;
  landing_page_url: string | null;
  device_type: string | null;
  viewport_width?: number | null;
  viewport_height?: number | null;
  observed_at: string;
};

export type Library = { items: Observation[]; total: number; limit: number; offset: number };

export type Overview = {
  totals: Record<string, number>;
  observations_24h: number;
  observations_7d: number;
  last_observed_at: string | null;
  by_network: { label: string | null; observations: number }[];
  by_publisher: { label: string | null; observations: number }[];
  by_device: { label: string | null; observations: number }[];
  observations_by_day: { day: string; observations: number }[];
  recent_observations: Observation[];
  recent_runs: {
    run_id: string; status: string; worker_name: string | null;
    started_at: string | null; finished_at: string | null;
    pages_checked: number; ads_detected: number; error_code: string | null;
  }[];
  recent_agent_logs: {
    agent_name: string; level: string; event_type: string;
    message: string; created_at: string | null;
  }[];
};

export type AdDetail = {
  ad_id: string;
  status: string;
  first_seen_at: string | null;
  last_seen_at: string | null;
  title: string | null;
  description: string | null;
  call_to_action: string | null;
  creative_image_url: string | null;
  network_name: string | null;
  advertiser_name: string | null;
  offer_name: string | null;
  landing_page_url: string | null;
  observation_count: number;
  publishers: string[];
  devices: string[];
  observations: Observation[];
};

export async function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal, cache: "no-store" });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

export async function apiSend<T>(path: string, method: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const data = await response.json();
      if (data?.detail) detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      if (data?.error) detail = data.error;
    } catch { /* keep status */ }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export function safeUrl(value: string | null | undefined): string | undefined {
  if (!value) return undefined;
  if (/^data:image\/(png|jpeg|webp|svg\+xml);/.test(value)) return value;
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) ? url.href : undefined;
  } catch {
    return undefined;
  }
}

export function fmtDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("pt-BR");
}
