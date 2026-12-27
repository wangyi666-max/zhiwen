import { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle, ArrowRight, BookOpen, CheckCircle2, Code2, Cpu, ExternalLink, Globe, KeyRound,
  Layers, Link2, Plug, Plus, RefreshCw, Save, Search, Server, ShieldCheck, Trash2, Wifi, X,
} from 'lucide-react';
import { api } from '../api';
import { Field, toast } from '../components/ui';
import type { BusinessConnection, ConnectionsOverview, OnlineProvider, Role } from '../types';

const PROVIDER_ICONS: Record<string, any> = {
  wikipedia: BookOpen,
  github: Code2,
  duckduckgo: Search,
  searxng: Server,
  tavily: Globe,
  brave: Globe,
  serper: Globe,
};

function kindLabel(kind: string) {
  if (kind === 'keyless') return '免 Key';
  if (kind === 'self_hosted') return '自建';
  if (kind === 'api_key') return 'API Key';
  return kind;
}

function statusLabel(status: string) {
  if (status === 'ready') return '就绪';
  if (status === 'needs_key') return '待填 Key';
  if (status === 'needs_base_url') return '待填地址';
  if (status === 'disabled') return '已停用';
  return status;
}

const EMPTY_BUSINESS = {
  id: '', name: '', base_url: '', path: '/', auth_type: 'none', auth_header: 'Authorization',
  api_key: '', description: '', tags: '', enabled: true,
};

export default function ApiHubPage({
  roleId,
  roles,
  onChangeRole,
  onNavigate,
  llmReady,
  embedded,
}: {
  roleId: string;
  roles: Role[];
  onChangeRole: (id: string) => void;
  onNavigate: (path: string) => void;
  llmReady?: boolean;
  embedded?: boolean;
}) {
  const [overview, setOverview] = useState<ConnectionsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [providerForms, setProviderForms] = useState<Record<string, { base_url: string; api_key: string; enabled: boolean }>>({});
  const [testResults, setTestResults] = useState<Record<string, any>>({});
  const [saving, setSaving] = useState('');
  const [testingAll, setTestingAll] = useState(false);
  const [showBusinessForm, setShowBusinessForm] = useState(false);
  const [businessForm, setBusinessForm] = useState<any>({ ...EMPTY_BUSINESS });
  const [savingBusiness, setSavingBusiness] = useState(false);

  const load = async () => {
    setLoading(true); setError('');
    try {
      const data = await api.get<ConnectionsOverview>('/api/connections/overview');
      setOverview(data);
      const forms: Record<string, { base_url: string; api_key: string; enabled: boolean }> = {};
      data.online.providers.forEach((p) => {
        forms[p.id] = { base_url: p.base_url || '', api_key: '', enabled: p.enabled };
      });
      setProviderForms(forms);
    } catch (e: any) {
      setError(e.message || '加载 API 接入信息失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const readyCount = useMemo(() => (overview?.online.providers || []).filter((p) => p.status === 'ready').length, [overview]);
  const webProviders = overview?.online.providers || [];
  const businessList = overview?.business.connections || [];

  const saveProvider = async (p: OnlineProvider) => {
    const form = providerForms[p.id];
    if (!form) return;
    setSaving(p.id);
    try {
      const payload: any = { base_url: form.base_url, enabled: form.enabled };
      if (form.api_key.trim()) payload.api_key = form.api_key.trim();
      await api.put(`/api/connections/online/${p.id}`, payload);
      toast(`${p.name} 配置已保存`);
      await load();
    } catch (e: any) {
      toast(e.message || '保存失败', 'error');
    } finally {
      setSaving('');
    }
  };

  const testProvider = async (p: OnlineProvider) => {
    setSaving(`test-${p.id}`);
    try {
      const res = await api.post<any>(`/api/connections/online/${p.id}/test`, undefined, 60000);
      setTestResults((prev) => ({ ...prev, [p.id]: res }));
      toast(res.ok ? `${p.name} 测试通过：${res.count} 条，${res.latency_ms} ms` : `${p.name} 测试失败：${res.error || '无结果'}`, res.ok ? 'info' : 'error');
    } catch (e: any) {
      setTestResults((prev) => ({ ...prev, [p.id]: { ok: false, error: e.message } }));
      toast(e.message || '测试失败', 'error');
    } finally {
      setSaving('');
    }
  };

  const testAll = async () => {
    setTestingAll(true);
    try {
      const res = await api.post<any>('/api/connections/online/test-all', undefined, 120000);
      const map: Record<string, any> = {};
      (res.results || []).forEach((r: any) => { map[r.provider] = r; });
      setTestResults((prev) => ({ ...prev, ...map }));
      const ok = (res.results || []).filter((r: any) => r.ok).length;
      toast(`在线搜索测试完成：${ok}/${(res.results || []).length} 个提供方可用`);
    } catch (e: any) {
      toast(e.message || '测试失败', 'error');
    } finally {
      setTestingAll(false);
    }
  };

  const toggleGlobal = async () => {
    if (!overview) return;
    setSaving('global');
    try {
      await api.put('/api/connections/online', { enabled: !overview.online.enabled });
      toast(overview.online.enabled ? '在线搜索已关闭' : '在线搜索已启用');
      await load();
    } catch (e: any) {
      toast(e.message || '操作失败', 'error');
    } finally {
      setSaving('');
    }
  };

  const testLlm = async () => {
    setSaving('llm');
    try {
      const res = await api.post<any>('/api/settings/test', undefined, 90000);
      setTestResults((prev) => ({ ...prev, llm: res }));
      toast(res.ok ? `大模型连接成功：${res.model || ''} ${res.latency_ms || ''} ms` : `大模型连接失败：${res.error || ''}`, res.ok ? 'info' : 'error');
    } catch (e: any) {
      setTestResults((prev) => ({ ...prev, llm: { ok: false, error: e.message } }));
      toast(e.message || '测试失败', 'error');
    } finally {
      setSaving('');
    }
  };

  const openBusinessForm = (c?: BusinessConnection) => {
    if (c) {
      setBusinessForm({
        id: c.id, name: c.name, base_url: c.base_url, path: c.path, auth_type: c.auth_type,
        auth_header: c.auth_header, api_key: '', description: c.description, tags: (c.tags || []).join(', '), enabled: c.enabled,
      });
    } else {
      setBusinessForm({ ...EMPTY_BUSINESS });
    }
    setShowBusinessForm(true);
  };

  const saveBusiness = async () => {
    setSavingBusiness(true);
    try {
      const payload: any = { ...businessForm };
      if (!payload.api_key) delete payload.api_key;
      if (payload.id === '') delete payload.id;
      await api.post('/api/connections/business', payload);
      toast('业务 API 已保存');
      setShowBusinessForm(false);
      await load();
    } catch (e: any) {
      toast(e.message || '保存失败', 'error');
    } finally {
      setSavingBusiness(false);
    }
  };

  const deleteBusiness = async (c: BusinessConnection) => {
    if (!confirm(`确认删除业务 API「${c.name}」？`)) return;
    try {
      await api.del(`/api/connections/business/${c.id}`);
      toast('已删除');
      await load();
    } catch (e: any) {
      toast(e.message || '删除失败', 'error');
    }
  };

  const testBusiness = async (c: BusinessConnection) => {
    setSaving(`biz-${c.id}`);
    try {
      const res = await api.post<any>(`/api/connections/business/${c.id}/test`, undefined, 60000);
      setTestResults((prev) => ({ ...prev, [`biz-${c.id}`]: res }));
      toast(res.ok ? `连接成功：HTTP ${res.status_code}，${res.latency_ms} ms` : `连接失败：${res.error || `HTTP ${res.status_code}`}`, res.ok ? 'info' : 'error');
    } catch (e: any) {
      toast(e.message || '测试失败', 'error');
    } finally {
      setSaving('');
    }
  };

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast('已复制');
    } catch {
      toast('复制失败，请手动复制', 'error');
    }
  };

  if (loading && !overview) {
    return <div className="search-page api-hub-page"><main className="search-main api-hub-main"><div className="empty">正在加载 API 接入信息…</div></main></div>;
  }

  return (
    <div className={`search-page api-hub-page ${embedded ? 'embedded' : ''}`}>
      {!embedded && (
        <header className="search-topbar">
          <button className="search-brand" onClick={() => onNavigate('/search')}>
            <div className="brand-logo">智</div>
            <div>
              <div className="brand-name">智问 ZhiWen</div>
              <div className="brand-sub">通用搜索 · 多引擎 · 直达</div>
            </div>
          </button>
          <nav className="search-nav">
            <button onClick={() => onNavigate('/search')}>通用搜索</button>
            <button onClick={() => onNavigate('/engines')}>检索引擎</button>
            <button className="active" onClick={() => onNavigate('/apis')}>API 接入</button>
            <button onClick={() => onNavigate('/scenarios')}>场景中心</button>
            <button onClick={() => onNavigate('/chat')}>智能搜索工作台</button>
            <button onClick={() => onNavigate('/admin')}>管理后台</button>
            <button onClick={() => onNavigate('/arch')}>方案架构</button>
          </nav>
          <div className="search-top-right">
            <select className="search-role-select" value={roleId} onChange={(e) => onChangeRole(e.target.value)} title="当前数据权限角色">
              {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
            <span className={`pill ${llmReady ? 'ok' : 'warn'}`}>{llmReady ? 'LLM 已配置' : '离线模式'}</span>
          </div>
        </header>
      )}

      <main className="search-main api-hub-main">
        <section className="api-hub-hero">
          <div className="eng-hero-kicker"><Plug size={14} /> API 接入窗口</div>
          <h1>在线搜索、大模型与业务系统 API</h1>
          <p>这里专门管理智问对外的 API 连接：在线搜索提供方、你提供的大模型 API/key、以及向南科技等公司的业务系统接口。外部窗口、嵌入 SDK、OpenAPI 与 MCP 共用同一套连接配置。</p>
          <div className="eng-hero-actions">
            <button className="btn primary" onClick={() => onNavigate('/search')}>去搜索 <ArrowRight size={14} /></button>
            <button className="btn" onClick={testAll} disabled={testingAll}><RefreshCw size={14} className={testingAll ? 'spin' : ''} /> {testingAll ? '测试中…' : '测试全部在线搜索'}</button>
            <button className="btn" onClick={toggleGlobal} disabled={saving === 'global'}>{overview?.online.enabled ? '关闭在线搜索' : '启用在线搜索'}</button>
            <span className="eng-hero-meta">在线搜索 {overview?.online.enabled ? '已启用' : '未启用'} · {readyCount}/{webProviders.length} 个提供方就绪</span>
          </div>
        </section>

        {error && <div className="refused-card" style={{ marginTop: 14 }}>{error}</div>}

        <section className="api-hub-status-strip">
          <div className="api-hub-status"><div className="label">在线搜索</div><div className={`value ${overview?.online.enabled ? 'ok' : 'warn'}`}>{overview?.online.enabled ? '已启用' : '未启用'}</div><div className="hint">Wikipedia / GitHub / DuckDuckGo 默认可用</div></div>
          <div className="api-hub-status"><div className="label">可用提供方</div><div className="value">{readyCount}<span> / {webProviders.length}</span></div><div className="hint">SearXNG 可自建，Tavily / Brave / Serper 填 Key 即用</div></div>
          <div className="api-hub-status"><div className="label">大模型 API</div><div className={`value ${overview?.llm.available ? 'ok' : 'warn'}`}>{overview?.llm.available ? '已配置' : '未配置'}</div><div className="hint">{overview?.llm.available ? overview.llm.model : '未设置模型'}</div></div>
          <div className="api-hub-status"><div className="label">业务系统 API</div><div className="value">{overview?.business.total ?? 0}<span> 个</span></div><div className="hint">已启用 {overview?.business.enabled ?? 0} 个 · 只读 GET 测试</div></div>
        </section>

        <section className="search-section">
          <div className="search-section-head">
            <h2>在线搜索 API</h2>
            <span>免 Key 的 Wikipedia / GitHub / DuckDuckGo 默认可用；SearXNG 可自建；Tavily / Brave / Serper 填 Key 即用</span>
          </div>
          <div className="api-provider-grid">
            {webProviders.map((p) => {
              const Icon = PROVIDER_ICONS[p.id] || Globe;
              const form = providerForms[p.id] || { base_url: p.base_url, api_key: '', enabled: p.enabled };
              const tr = testResults[p.id];
              const busy = saving === p.id || saving === `test-${p.id}`;
              return (
                <div className={`api-provider-card status-${p.status}`} key={p.id} data-provider-id={p.id}>
                  <div className="api-provider-head">
                    <span className="api-provider-icon"><Icon size={17} /></span>
                    <div className="api-provider-title"><strong>{p.name}</strong><span>{kindLabel(p.kind)}</span></div>
                    <span className={`pill ${p.status === 'ready' ? 'ok' : 'warn'}`}>{statusLabel(p.status)}</span>
                  </div>
                  <p className="api-provider-desc">{p.description}</p>
                  {p.configurable_base && (
                    <Field label={p.id === 'searxng' ? 'SearXNG 地址' : 'Base URL'} hint={p.id === 'searxng' ? '自建实例并开启 JSON 输出，例如 http://127.0.0.1:8888' : '默认中文维基；可改为其他 MediaWiki API'}>
                      <input className="input mono" value={form.base_url} onChange={(e) => setProviderForms((prev) => ({ ...prev, [p.id]: { ...form, base_url: e.target.value } }))} placeholder={p.id === 'searxng' ? 'http://127.0.0.1:8888' : p.base_url} />
                    </Field>
                  )}
                  {p.requires_key && (
                    <Field label={`API Key ${p.api_key_set ? `（已配置：${p.api_key_masked}）` : '（未配置）'}`} hint="留空表示保持不变；也可通过环境变量提供">
                      <input className="input mono" type="password" value={form.api_key} onChange={(e) => setProviderForms((prev) => ({ ...prev, [p.id]: { ...form, api_key: e.target.value } }))} placeholder={p.api_key_set ? '••••••••（留空不修改）' : '粘贴 API Key'} />
                    </Field>
                  )}
                  <div className="api-provider-foot">
                    <label className="api-toggle"><input type="checkbox" checked={form.enabled} onChange={(e) => setProviderForms((prev) => ({ ...prev, [p.id]: { ...form, enabled: e.target.checked } }))} /> 启用</label>
                    <span className="grow" />
                    <button className="btn sm" onClick={() => testProvider(p)} disabled={busy}><RefreshCw size={12} className={saving === `test-${p.id}` ? 'spin' : ''} /> {saving === `test-${p.id}` ? '测试中…' : '测试'}</button>
                    <button className="btn sm primary" onClick={() => saveProvider(p)} disabled={busy}><Save size={12} /> 保存</button>
                  </div>
                  <div className="api-provider-links">
                    <a href={p.docs_url} target="_blank" rel="noreferrer">官方文档 <ExternalLink size={11} /></a>
                    {p.env_key && <span className="tag gray">环境变量已配置</span>}
                    {p.id === 'wikipedia' && <span className="tag green">长期稳定</span>}
                    {p.id === 'github' && <span className="tag gray">免 Key 有速率限制</span>}
                  </div>
                  {tr && (
                    <div className={`api-test-result ${tr.ok ? 'ok' : 'err'}`}>
                      {tr.ok ? <CheckCircle2 size={13} /> : <AlertCircle size={13} />}
                      {tr.ok ? `通过：${tr.count} 条 · ${tr.latency_ms} ms` : `失败：${tr.error || '无结果'}`}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>

        <section className="search-section">
          <div className="search-section-head">
            <h2>大模型 API</h2>
            <span>你提供的 OpenAI 兼容 API/key 已接入；用于在线搜索的 AI 改写与摘要，以及受控 Text2SQL</span>
          </div>
          <div className="api-llm-card">
            <div className="api-llm-main">
              <div className="api-llm-icon"><Cpu size={20} /></div>
              <div>
                <div className="api-llm-title">
                  大模型 API
                  {overview?.llm.available ? <span className="pill ok">已配置</span> : <span className="pill warn">未配置</span>}
                </div>
                <div className="api-llm-meta">
                  <span>Base URL：<code>{overview?.llm.base_url || '—'}</code></span>
                  <span>模型：<code>{overview?.llm.model || '—'}</code></span>
                  <span>Key：{overview?.llm.api_key_set ? overview.llm.api_key_masked : '未设置'}</span>
                  <span>模式：{overview?.llm.mode || 'auto'}</span>
                </div>
                <p className="muted small">在线搜索本身走 Wikipedia / GitHub / DuckDuckGo 等提供方；大模型用于可选的查询改写与结果摘要，以及受控 Text2SQL 与结论润色。未配置时自动回退本地确定性引擎。</p>
              </div>
            </div>
            <div className="api-llm-actions">
              <button className="btn" onClick={testLlm} disabled={saving === 'llm'}><RefreshCw size={14} className={saving === 'llm' ? 'spin' : ''} /> {saving === 'llm' ? '测试中…' : '测试连接'}</button>
              <button className="btn" onClick={() => onNavigate('/admin/settings')}>去模型设置 <ArrowRight size={14} /></button>
            </div>
            {testResults.llm && (
              <div className={`api-test-result ${testResults.llm.ok ? 'ok' : 'err'}`}>
                {testResults.llm.ok ? <CheckCircle2 size={13} /> : <AlertCircle size={13} />}
                {testResults.llm.ok ? `连接成功：${testResults.llm.model || ''} · ${testResults.llm.latency_ms || 0} ms` : `连接失败：${testResults.llm.error || '请检查 Base URL / Key / 模型名'}`}
              </div>
            )}
          </div>
        </section>

        <section className="search-section">
          <div className="search-section-head">
            <h2>业务系统 API（向南科技等）</h2>
            <span>登记公司业务接口，只读 GET 测试；写操作走 Action 网关；登记后自动进入搜索的「业务接口」引擎</span>
          </div>
          <div className="api-biz-toolbar">
            <button className="btn primary" onClick={() => openBusinessForm()}><Plus size={14} /> 新增业务 API</button>
            <span className="muted small">连接信息只保存在服务端，公开接口只返回脱敏 Key；外部窗口可嵌入宿主系统。</span>
          </div>
          {showBusinessForm && (
            <div className="api-biz-form card card-pad">
              <div className="card-title">{businessForm.id ? '编辑业务 API' : '新增业务 API'}<span className="sub">只读 GET；写操作请走 Action 网关</span></div>
              <div className="form-grid">
                <Field label="名称"><input className="input" value={businessForm.name} onChange={(e) => setBusinessForm({ ...businessForm, name: e.target.value })} placeholder="向南科技车辆接口" /></Field>
                <Field label="Base URL"><input className="input mono" value={businessForm.base_url} onChange={(e) => setBusinessForm({ ...businessForm, base_url: e.target.value })} placeholder="https://api.example.com" /></Field>
                <Field label="路径"><input className="input mono" value={businessForm.path} onChange={(e) => setBusinessForm({ ...businessForm, path: e.target.value })} placeholder="/v1/vehicles" /></Field>
                <Field label="鉴权方式">
                  <select className="select" value={businessForm.auth_type} onChange={(e) => setBusinessForm({ ...businessForm, auth_type: e.target.value })}>
                    <option value="none">none · 无鉴权</option>
                    <option value="bearer">bearer · Authorization: Bearer</option>
                    <option value="header">header · 自定义 Header</option>
                  </select>
                </Field>
                {businessForm.auth_type === 'header' && <Field label="Header 名称"><input className="input mono" value={businessForm.auth_header} onChange={(e) => setBusinessForm({ ...businessForm, auth_header: e.target.value })} placeholder="X-API-Key" /></Field>}
                {businessForm.auth_type !== 'none' && <Field label="API Key / Token" hint={businessForm.id ? '留空表示保持不变' : '只保存在服务端'}><input className="input mono" type="password" value={businessForm.api_key} onChange={(e) => setBusinessForm({ ...businessForm, api_key: e.target.value })} placeholder="粘贴 Token" /></Field>}
                <Field label="标签" hint="逗号分隔，用于搜索匹配"><input className="input" value={businessForm.tags} onChange={(e) => setBusinessForm({ ...businessForm, tags: e.target.value })} placeholder="向南科技, 车辆, 实时状态" /></Field>
                <Field label="描述" full><input className="input" value={businessForm.description} onChange={(e) => setBusinessForm({ ...businessForm, description: e.target.value })} placeholder="这个接口提供什么数据/能力" /></Field>
              </div>
              <div className="row" style={{ marginTop: 12 }}>
                <label className="api-toggle"><input type="checkbox" checked={businessForm.enabled} onChange={(e) => setBusinessForm({ ...businessForm, enabled: e.target.checked })} /> 启用并进入搜索</label>
                <span className="grow" />
                <button className="btn" onClick={() => setShowBusinessForm(false)}>取消</button>
                <button className="btn primary" onClick={saveBusiness} disabled={savingBusiness}><Save size={14} /> {savingBusiness ? '保存中…' : '保存业务 API'}</button>
              </div>
            </div>
          )}
          {businessList.length === 0 ? (
            <div className="empty">还没有登记业务系统 API。点击「新增业务 API」登记向南科技等公司的接口；登记后搜索「业务接口」引擎即可命中。</div>
          ) : (
            <div className="api-biz-grid">
              {businessList.map((c) => {
                const tr = testResults[`biz-${c.id}`];
                return (
                  <div className="api-biz-card" key={c.id} data-business-id={c.id}>
                    <div className="api-biz-head">
                      <span className="api-provider-icon"><Server size={16} /></span>
                      <div className="api-biz-title"><strong>{c.name}</strong><span className="mono">{c.method} {c.link}</span></div>
                      <span className={`pill ${c.enabled ? 'ok' : 'warn'}`}>{c.enabled ? '已启用' : '已停用'}</span>
                    </div>
                    <p className="api-provider-desc">{c.description || '外部业务系统 API'}</p>
                    <div className="api-biz-tags">
                      {(c.tags || []).map((t) => <span className="tag gray" key={t}>{t}</span>)}
                      <span className="tag gray">{c.auth_type === 'none' ? '无鉴权' : c.auth_type === 'bearer' ? 'Bearer' : `Header: ${c.auth_header}`}</span>
                      {c.api_key_set && <span className="tag gray">Key {c.api_key_masked}</span>}
                    </div>
                    <div className="api-biz-foot">
                      <button className="btn sm" onClick={() => testBusiness(c)} disabled={saving === `biz-${c.id}`}><RefreshCw size={12} className={saving === `biz-${c.id}` ? 'spin' : ''} /> 测试连接</button>
                      <button className="btn sm" onClick={() => openBusinessForm(c)}>编辑</button>
                      <span className="grow" />
                      <button className="btn sm danger" onClick={() => deleteBusiness(c)}><Trash2 size={12} /> 删除</button>
                    </div>
                    {tr && (
                      <div className={`api-test-result ${tr.ok ? 'ok' : 'err'}`}>
                        {tr.ok ? <CheckCircle2 size={13} /> : <AlertCircle size={13} />}
                        {tr.ok ? `HTTP ${tr.status_code} · ${tr.latency_ms} ms · ${tr.content_type || 'OK'}` : `失败：${tr.error || `HTTP ${tr.status_code}`}`}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <section className="search-section">
          <div className="search-section-head">
            <h2>对外接入方式</h2>
            <span>外部窗口 / 嵌入 / OpenAPI / MCP；向南科技可按需选择</span>
          </div>
          <div className="api-endpoint-grid">
            <div className="api-endpoint-card">
              <div className="api-endpoint-title"><ExternalLink size={15} /> 外部窗口</div>
              <p>独立页面 <code>/#/apis</code>，可新窗口打开，也可用 iframe 嵌入宿主系统。</p>
              <div className="api-endpoint-code">/#/apis</div>
              <div className="api-endpoint-actions">
                <button className="btn sm" onClick={() => window.open(window.location.pathname + '#/apis', '_blank', 'noopener')}>新窗口打开</button>
                <button className="btn sm" onClick={() => copy(window.location.origin + '/#/apis')}>复制地址</button>
              </div>
            </div>
            <div className="api-endpoint-card">
              <div className="api-endpoint-title"><Code2 size={15} /> OpenAPI</div>
              <p>在线搜索、融合检索、连接概览均可被宿主后端或 Agent 直接调用。</p>
              <div className="api-endpoint-code">/api/search/online<br />/api/search/multi<br />/api/connections/overview</div>
              <div className="api-endpoint-actions">
                <button className="btn sm" onClick={() => copy(window.location.origin + '/api/search/online?q=西安')}>复制在线搜索地址</button>
              </div>
            </div>
            <div className="api-endpoint-card">
              <div className="api-endpoint-title"><ShieldCheck size={15} /> 只读 MCP</div>
              <p><code>/mcp</code> 提供搜索、问数、指标与配置包元信息；不暴露交易或写操作。</p>
              <div className="api-endpoint-code">/mcp</div>
              <div className="api-endpoint-actions">
                <button className="btn sm" onClick={() => copy(window.location.origin + '/mcp')}>复制 MCP 地址</button>
              </div>
            </div>
            <div className="api-endpoint-card">
              <div className="api-endpoint-title"><Layers size={15} /> 嵌入 SDK</div>
              <p><code>zhiwen-embed.js</code> + iframe + HMAC 签名令牌，宿主系统内嵌工作台或 API 窗口。</p>
              <div className="api-endpoint-code">/zhiwen-embed.js</div>
              <div className="api-endpoint-actions">
                <button className="btn sm" onClick={() => window.open('/embed-demo.html', '_blank', 'noopener')}>打开嵌入示例</button>
              </div>
            </div>
          </div>
          <div className="code light api-embed-code">{`<iframe src="${window.location.origin}/?embed=1#/apis" width="100%" height="720" frameborder="0"></iframe>`}</div>
        </section>
      </main>
    </div>
  );
}
