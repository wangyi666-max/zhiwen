import type { Message, Session } from './types';

export class ApiError extends Error {
  status: number;
  detail: any;
  constructor(status: number, message: string, detail?: any) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

export function setTenant(tenantId?: string | null) {
  if (tenantId) localStorage.setItem('zw_tenant', tenantId);
  else localStorage.removeItem('zw_tenant');
}

export function withTenant(url: string): string {
  const tenant = localStorage.getItem('zw_tenant');
  if (!tenant) return url;
  return url + (url.includes('?') ? '&' : '?') + 'tenant_id=' + encodeURIComponent(tenant);
}

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { ...(options.headers as Record<string, string> | undefined) };
  if (options.body && !headers['Content-Type']) headers['Content-Type'] = 'application/json';
  const tenant = localStorage.getItem('zw_tenant');
  if (tenant && !headers['X-Tenant-Id']) headers['X-Tenant-Id'] = tenant;
  const resp = await fetch(url, { ...options, headers });
  const text = await resp.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!resp.ok) {
    const detail = data?.detail ?? data;
    let msg = typeof detail === 'string' ? detail : detail?.message || JSON.stringify(detail);
    if (detail?.issues) {
      const errs = [...(detail.issues.errors || []), ...(detail.issues.warnings || []).map((w: string) => '提示：' + w)];
      msg = errs.join('；');
    }
    throw new ApiError(resp.status, msg || `请求失败（${resp.status}）`, detail);
  }
  return data as T;
}

export const api = {
  get: <T>(url: string) => request<T>(url),
  post: <T>(url: string, body?: any) => request<T>(url, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }),
  put: <T>(url: string, body?: any) => request<T>(url, { method: 'PUT', body: body === undefined ? undefined : JSON.stringify(body) }),
  del: <T>(url: string) => request<T>(url, { method: 'DELETE' }),
};

export const askQuestion = (payload: { question: string; session_id?: string | null; role_id?: string; force?: string; pack_id?: string }) =>
  api.post<Message>('/api/ask', payload);

export const fetchSessions = () => api.get<Session[]>('/api/sessions');
export const fetchSession = (id: string) => api.get<{ session: Session; messages: Message[] }>(`/api/sessions/${id}`);
export const removeSession = (id: string) => api.del(`/api/sessions/${id}`);
export const sendFeedback = (messageId: string, payload: { rating: number; comment?: string; corrected_sql?: string }) =>
  api.post<{ ok: boolean; example_added: boolean }>(`/api/messages/${messageId}/feedback`, payload);
export const exportCsvUrl = (messageId: string) => withTenant(`/api/messages/${messageId}/export`);
export const reportUrl = (messageId: string) => withTenant(`/api/messages/${messageId}/report`);
export const runSql = (sql: string) => api.post<any>('/api/sql/run', { sql });

export function downloadJson(filename: string, data: any) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function formatTime(iso?: string) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getMonth() + 1}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function formatNumber(v: any): string {
  if (v === null || v === undefined) return '—';
  if (typeof v === 'number') {
    if (Number.isInteger(v)) return v.toLocaleString('zh-CN');
    return v.toLocaleString('zh-CN', { maximumFractionDigits: 2 });
  }
  return String(v);
}
