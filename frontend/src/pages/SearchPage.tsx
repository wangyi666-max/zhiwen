import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowRight, BarChart3, BookOpen, Building2, Clock, Code2, Compass, Cpu, Database, ExternalLink, Factory,
  FileText, Globe, GraduationCap, HeartPulse, HelpCircle, Home, Landmark, Layers, Leaf, Link2, MapPin, Pin, Plug,
  Search, Settings2, ShieldCheck, ShoppingBag, Store, Truck, Utensils, Wrench, X, Zap,
} from 'lucide-react';
import { api } from '../api';
import { toast } from '../components/ui';
import type { CatalogOverview, CatalogResult, Role, SearchEngine } from '../types';

function readHashState(): { q: string; kind: string; engine: string } {
  const h = window.location.hash.replace(/^#/, '');
  const idx = h.indexOf('?');
  if (idx < 0) return { q: '', kind: '', engine: '' };
  const p = new URLSearchParams(h.slice(idx + 1));
  return { q: p.get('q') || '', kind: p.get('kind') || '', engine: p.get('engine') || '' };
}

function writeHashState(q: string, kind: string, engine: string) {
  if (!q) {
    window.history.replaceState(null, '', '#/search');
    return;
  }
  const p = new URLSearchParams({ q });
  if (kind) p.set('kind', kind);
  if (engine) p.set('engine', engine);
  window.history.replaceState(null, '', `#/search?${p.toString()}`);
}

const RECENT_KEY = 'zw_recent_searches';

function loadRecent(): string[] {
  try {
    const raw = JSON.parse(localStorage.getItem(RECENT_KEY) || '[]');
    return Array.isArray(raw) ? raw.filter((x) => typeof x === 'string').slice(0, 8) : [];
  } catch {
    return [];
  }
}

function saveRecent(q: string): string[] {
  const clean = q.trim();
  if (!clean) return loadRecent();
  const next = [clean, ...loadRecent().filter((x) => x !== clean)].slice(0, 8);
  try { localStorage.setItem(RECENT_KEY, JSON.stringify(next)); } catch { /* ignore */ }
  return next;
}

function kindIcon(kind: string) {
  switch (kind) {
    case 'scenario': return <Compass size={16} />;
    case 'metric': return <Database size={16} />;
    case 'dimension': return <Layers size={16} />;
    case 'entity': return <Building2 size={16} />;
    case 'knowledge': return <BookOpen size={16} />;
    case 'document': return <FileText size={16} />;
    case 'faq': return <HelpCircle size={16} />;
    case 'api': return <Wrench size={16} />;
    case 'module': return <BarChart3 size={16} />;
    case 'submodule': return <Layers size={16} />;
    case 'example': return <Search size={16} />;
    case 'external': return <Globe size={16} />;
    case 'web': return <Globe size={16} />;
    default: return <Search size={16} />;
  }
}

function scenarioIcon(category: string) {
  if (category.includes('交通')) return <Truck size={17} />;
  if (category.includes('零售')) return <Store size={17} />;
  if (category.includes('设备') || category.includes('制造')) return <Factory size={17} />;
  if (category.includes('政务')) return <Landmark size={17} />;
  if (category.includes('能源')) return <Zap size={17} />;
  if (category.includes('医疗')) return <HeartPulse size={17} />;
  if (category.includes('教育')) return <GraduationCap size={17} />;
  if (category.includes('文旅')) return <MapPin size={17} />;
  if (category.includes('农业')) return <Leaf size={17} />;
  if (category.includes('物流')) return <Truck size={17} />;
  if (category.includes('社区')) return <Home size={17} />;
  if (category.includes('餐饮')) return <Utensils size={17} />;
  if (category.includes('直播') || category.includes('电商')) return <ShoppingBag size={17} />;
  return <Compass size={17} />;
}

function actionLabel(item: CatalogResult): string {
  if (item.kind === 'web') return '打开网页';
  if (item.kind === 'document') return '查看文档';
  if (item.link_type === 'external') return '打开外链';
  if (item.action === 'ask') return '去问数';
  if (item.action === 'open') return '打开档案';
  if (item.action === 'scenario') return '进入场景';
  return '打开链接';
}

function kindLabel(kind: string) {
  const map: Record<string, string> = {
    scenario: '场景', metric: '指标', dimension: '维度', entity: '实体', knowledge: '知识', document: '文档',
    faq: 'FAQ', api: '接口', module: '功能', submodule: '子模块', example: '问法', external: '外部', web: '互联网',
  };
  return map[kind] || kind;
}

function ResultCard({ item, onOpen, onCopy, engineNames }: { item: CatalogResult; onOpen: () => void; onCopy: () => void; engineNames: Record<string, string> }) {
  const matched = item.matched_engines;
  const seenTags = new Set<string>();
  const tags = (item.tags || []).filter((t) => {
    if (!t || t === item.kind_label || t === item.scenario || t === item.category) return false;
    if (matched?.some((id) => (engineNames[id] || id) === t)) return false;
    if (seenTags.has(t)) return false;
    seenTags.add(t);
    return true;
  }).slice(0, 4);
  return (
    <div className={`search-result-card kind-${item.kind}`} data-kind={item.kind} onClick={onOpen} role="button" tabIndex={0} onKeyDown={(e) => { if (e.key === 'Enter') onOpen(); }}>
      <div className="search-result-icon">{kindIcon(item.kind)}</div>
      <div className="search-result-body">
        <div className="search-result-top">
          <span className="search-result-scenario">{item.scenario || item.kind_label}</span>
          {item.category && item.category !== item.scenario && <span className="muted small">· {item.category}</span>}
          <span className="search-result-link">{item.link}</span>
        </div>
        <div className="search-result-title">{item.title}</div>
        <div className="search-result-snippet">{item.snippet}</div>
        <div className="search-result-meta">
          <span className={`search-kind-badge kind-${item.kind}`}>{item.kind_label}</span>
          {item.pinned && <span className="search-pin-badge"><Pin size={11} /> 置顶</span>}
          {matched?.map((id) => <span className="search-engine-badge" key={id}>{engineNames[id] || id}</span>)}
          {tags.map((t) => <span className="tag gray" key={t}>{t}</span>)}
        </div>
      </div>
      <div className="search-result-actions">
        <button className="search-result-copy" title="复制直达链接" aria-label="复制直达链接" onClick={(e) => { e.stopPropagation(); onCopy(); }}>
          <Link2 size={14} />
        </button>
        <button className="search-result-action" onClick={(e) => { e.stopPropagation(); onOpen(); }}>
          {actionLabel(item)} {item.link_type === 'external' ? <ExternalLink size={13} /> : <ArrowRight size={13} />}
        </button>
      </div>
    </div>
  );
}

export default function SearchPage({
  roleId,
  roles,
  onChangeRole,
  onOpenResult,
  onOpenScenario,
  onNavigate,
  llmReady,
}: {
  roleId: string;
  roles: Role[];
  onChangeRole: (id: string) => void;
  onOpenResult: (item: CatalogResult) => void;
  onOpenScenario: (packId: string, question?: string) => void;
  onNavigate: (path: string) => void;
  llmReady?: boolean;
}) {
  const initial = useMemo(readHashState, []);
  const [query, setQuery] = useState(initial.q);
  const [submitted, setSubmitted] = useState(initial.q);
  const [kind, setKind] = useState(initial.kind);
  const [engine, setEngine] = useState(initial.engine);
  const [recent, setRecent] = useState<string[]>(() => loadRecent());
  const [engines, setEngines] = useState<SearchEngine[]>([]);
  const [results, setResults] = useState<CatalogResult[]>([]);
  const [total, setTotal] = useState(0);
  const [groups, setGroups] = useState<Record<string, number>>({});
  const [engineStats, setEngineStats] = useState<Record<string, any>>({});
  const [tookMs, setTookMs] = useState(0);
  const [loading, setLoading] = useState(false);
  const [overview, setOverview] = useState<CatalogOverview | null>(null);
  const [suggestions, setSuggestions] = useState<any[]>([]);
  const [showSuggest, setShowSuggest] = useState(false);
  const [error, setError] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    writeHashState(submitted, kind, engine);
  }, [submitted, kind, engine]);

  useEffect(() => {
    api.get<CatalogOverview>('/api/catalog').then(setOverview).catch(() => {});
  }, [roleId]);

  useEffect(() => {
    api.get<SearchEngine[]>('/api/search/engines').then((list) => setEngines(Array.isArray(list) ? list : [])).catch(() => {});
  }, []);

  useEffect(() => {
    const q = submitted.trim();
    if (!q) {
      setResults([]); setTotal(0); setGroups({}); setEngineStats({}); setTookMs(0); setError('');
      return;
    }
    let cancelled = false;
    setLoading(true); setError('');
    setResults([]); setTotal(0); setGroups({}); setEngineStats({});
    const params = new URLSearchParams({ q, role_id: roleId, limit: '50' });
    if (kind) params.set('kind', kind);
    if (engine) params.set('engines', engine);
    api.get<any>(`/api/search/multi?${params.toString()}`)
      .then((data) => {
        if (cancelled) return;
        setResults(data.results || []);
        setTotal(data.total || 0);
        setGroups(data.groups || {});
        setEngineStats(data.engine_stats || {});
        setTookMs(data.took_ms || 0);
      })
      .catch((e: any) => { if (!cancelled) setError(e.message || '搜索失败'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [submitted, kind, engine, roleId]);

  useEffect(() => {
    const q = query.trim();
    if (!q) { setSuggestions([]); return; }
    const timer = window.setTimeout(() => {
      api.get<any>(`/api/search/suggest?q=${encodeURIComponent(q)}&role_id=${encodeURIComponent(roleId)}`)
        .then((data) => setSuggestions(data.suggestions || []))
        .catch(() => {});
    }, 180);
    return () => window.clearTimeout(timer);
  }, [query, roleId]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === '/' && document.activeElement !== inputRef.current) {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const submit = (value?: string) => {
    const q = (value ?? query).trim();
    setQuery(q);
    setSubmitted(q);
    setKind('');
    setShowSuggest(false);
    if (q) setRecent(saveRecent(q));
  };

  const reset = () => {
    setQuery(''); setSubmitted(''); setKind(''); setEngine(''); setResults([]); setTotal(0); setGroups({}); setEngineStats({});
    inputRef.current?.focus();
  };

  const openItem = (item: CatalogResult) => {
    if (submitted.trim()) {
      api.post('/api/search/click', {
        query: submitted.trim(), entry_id: item.id, kind: item.kind, title: item.title, link: item.link,
      }).catch(() => {});
    }
    onOpenResult(item);
  };

  const copyLink = async (item: CatalogResult) => {
    const raw = item.link || '';
    const url = raw.startsWith('http') ? raw : window.location.origin + (raw.startsWith('/') ? raw : '/' + raw);
    try {
      await navigator.clipboard.writeText(url);
      toast('已复制直达链接');
    } catch {
      toast('复制失败，请手动复制链接', 'error');
    }
  };

  const copySearchLink = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      toast('已复制搜索链接');
    } catch {
      toast('复制失败，请手动复制地址栏链接', 'error');
    }
  };

  const engineNames = useMemo(() => Object.fromEntries(engines.map((e) => [e.id, e.name])), [engines]);
  const activeEngine = engines.find((e) => e.id === engine);
  const stats = overview?.stats;
  const statCards = stats ? [
    { label: '业务场景', value: stats.scenarios, hint: '4 内置 + 9 目录插件' },
    { label: '指标', value: stats.metrics, hint: '语义层指标' },
    { label: '实体档案', value: stats.entities, hint: '医院/学校/景区/门店等' },
    { label: '知识文档', value: stats.knowledge + Math.max(stats.documents || 0, stats.by_kind?.document || 0), hint: '知识 + FAQ + 文档' },
    { label: '检索引擎', value: engines.length || 9, hint: '可插拔、并行召回' },
    { label: '收录条目', value: stats.total_entries, hint: '全部可搜索、可跳转' },
  ] : [];

  const searchBox = (
    <div className="search-box-wrap">
      <div className="search-box">
        <Search size={19} />
        <input
          ref={inputRef}
          value={query}
          onChange={(e) => { setQuery(e.target.value); setShowSuggest(true); }}
          onFocus={() => setShowSuggest(true)}
          onBlur={() => window.setTimeout(() => setShowSuggest(false), 150)}
          onKeyDown={(e) => { if (e.key === 'Enter') submit(); if (e.key === 'Escape') setShowSuggest(false); }}
          placeholder="搜索指标、医院、学校、景区、门店、知识、接口或系统…"
          autoFocus
        />
        {query && <button className="search-clear" onClick={() => { setQuery(''); setShowSuggest(false); }} title="清空"><X size={15} /></button>}
        <button className="search-submit" onClick={() => submit()}>搜索</button>
      </div>
      {showSuggest && suggestions.length > 0 && (
        <div className="search-suggest">
          {suggestions.map((s, i) => (
            <button key={`${s.kind}-${s.text}-${i}`} onMouseDown={(e) => { e.preventDefault(); setQuery(s.text); submit(s.text); }}>
              <span className={`suggest-icon kind-${s.kind}`}>{kindIcon(s.kind)}</span>
              <span className="suggest-text">{s.text}</span>
              <span className="suggest-kind">{s.kind_label}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );

  const engineChips = (
    <div className="search-engine-row">
      <span className="search-engine-label"><Cpu size={14} /> 检索引擎</span>
      <button className={`search-engine-chip ${engine === '' ? 'active' : ''}`} onClick={() => setEngine('')}>融合全部</button>
      {engines.map((e) => (
        <button
          key={e.id}
          data-engine-id={e.id}
          className={`search-engine-chip ${engine === e.id ? 'active' : ''}`}
          onClick={() => setEngine(e.id)}
          title={e.description}
        >
          {e.name}<span>{e.id === 'web' ? '实时' : e.entries.toLocaleString('zh-CN')}</span>
        </button>
      ))}
    </div>
  );

  return (
    <div className="search-page">
      <header className="search-topbar">
        <button className="search-brand" onClick={() => onNavigate('/search')}>
          <div className="brand-logo">智</div>
          <div>
            <div className="brand-name">智问 ZhiWen</div>
            <div className="brand-sub">通用搜索 · 多引擎 · 直达</div>
          </div>
        </button>
        <nav className="search-nav">
          <button className="active" onClick={() => onNavigate('/search')}>通用搜索</button>
          <button onClick={() => onNavigate('/engines')}>检索引擎</button>
          <button onClick={() => onNavigate('/apis')}>API 接入</button>
          <button onClick={() => onNavigate('/scenarios')}>场景中心</button>
          <button onClick={() => onNavigate('/chat')}>智能搜索工作台</button>
          <button onClick={() => onNavigate('/admin')}>管理后台</button>
          <button onClick={() => onNavigate('/arch')}>方案架构</button>
        </nav>
        <div className="search-top-right">
          <select className="search-role-select" value={roleId} onChange={(e) => onChangeRole(e.target.value)} title="当前数据权限角色">
            {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
          {engines.some((e) => e.id === 'web') && <span className={`pill ${engines.find((e) => e.id === 'web')?.status === 'online' ? 'ok' : 'warn'}`}>{engines.find((e) => e.id === 'web')?.status === 'online' ? '在线搜索已启用' : '在线搜索未启用'}</span>}
          <span className={`pill ${llmReady ? 'ok' : 'warn'}`}>{llmReady ? 'LLM 已配置' : '离线模式'}</span>
        </div>
      </header>

      <main className={`search-main ${submitted ? 'with-results' : ''}`}>
        {!submitted ? (
          <>
            <section className="search-hero">
              <h1>智问搜索</h1>
              <p>一个搜索框，背后是 {engines.length || 9} 个可插拔检索引擎与 {stats ? stats.total_entries.toLocaleString('zh-CN') : '4,300+'} 条收录，并实时连接互联网搜索。指标、档案、知识、文档、接口、外部来源和网页结果，搜到即直达。</p>
              {searchBox}
              {engineChips}
              <div className="search-hot">
                <span className="hot-label">热门搜索</span>
                {overview ? (overview.hot_queries || []).slice(0, 10).map((q) => (
                  <button key={q} className="hot-chip" onClick={() => { setQuery(q); submit(q); }}>{q}</button>
                )) : [0, 1, 2, 3, 4].map((i) => <span key={i} className="hot-chip hot-skeleton" aria-hidden="true" />)}
              </div>
              {recent.length > 0 && (
                <div className="search-hot search-recent">
                  <span className="hot-label"><Clock size={12} /> 最近搜索</span>
                  {recent.map((q) => (
                    <button key={q} className="hot-chip" onClick={() => { setQuery(q); submit(q); }}>{q}</button>
                  ))}
                  <button className="search-recent-clear" onClick={() => { localStorage.removeItem(RECENT_KEY); setRecent([]); }}>清除</button>
                </div>
              )}
            </section>

            <section className="search-stats">
              {statCards.map((s) => (
                <div className="search-stat" key={s.label}>
                  <div className="search-stat-value">{s.value.toLocaleString('zh-CN')}</div>
                  <div className="search-stat-label">{s.label}</div>
                  <div className="search-stat-hint">{s.hint}</div>
                </div>
              ))}
            </section>

            <section className="search-section">
              <div className="search-section-head">
                <h2>检索引擎</h2>
                <span>{engines.length || 9} 个引擎并行召回、按权重融合排序；点选引擎可限定检索范围</span>
                <button className="search-link-btn" onClick={() => onNavigate('/engines')}>查看检索架构 <ArrowRight size={13} /></button>
              </div>
              <div className="search-engine-grid">
                {engines.map((e) => (
                  <button
                    key={e.id}
                    data-engine-id={e.id}
                    className={`search-engine-card ${engine === e.id ? 'active' : ''}`}
                    onClick={() => { setEngine(e.id); inputRef.current?.focus(); }}
                  >
                    <div className="search-engine-card-top">
                      <span className="search-engine-card-name">{e.name}</span>
                      <span className="search-engine-card-count">{e.id === 'web' ? '实时联网' : `${e.entries.toLocaleString('zh-CN')} 条`}</span>
                    </div>
                    <div className="search-engine-card-desc">{e.description}</div>
                    <div className="search-engine-card-meta">权重 {e.weight} · {e.kinds.length >= 10 ? '全部类型' : e.kinds.map(kindLabel).join(' / ')}</div>
                  </button>
                ))}
              </div>
            </section>

            <section className="search-section">
              <div className="search-section-head">
                <h2>按场景浏览</h2>
                <span>13 个业务场景 · 点击进入场景并带入示例问题</span>
              </div>
              <div className="search-scenario-grid">
                {(overview?.scenarios || []).map((s) => (
                  <button className="search-scenario-card" key={s.id} onClick={() => onOpenScenario(s.id, s.home_examples?.[0]?.q)}>
                    <div className="search-scenario-top">
                      <span className="search-scenario-icon">{scenarioIcon(s.category)}</span>
                      <span className="search-scenario-cat">{s.category}</span>
                      <span className={`tag ${s.source === 'directory' ? 'cyan' : 'indigo'}`}>{s.source === 'directory' ? '目录插件' : '内置包'}</span>
                    </div>
                    <div className="search-scenario-name">{s.name}</div>
                    <div className="search-scenario-desc">{s.description}</div>
                    <div className="search-scenario-meta">
                      <span>{s.metrics} 指标</span><span>{s.dimensions} 维度</span><span>{s.benchmark_total} 题基准</span>
                    </div>
                    {s.home_examples?.[0]?.q && <div className="search-scenario-example">示例：{s.home_examples[0].q}</div>}
                  </button>
                ))}
              </div>
            </section>

            <section className="search-section">
              <div className="search-section-head">
                <h2>外部收录 · 权威来源与同行参考</h2>
                <span>{overview?.external_sources?.length || 36} 个外部来源 · 人工收录，点击跳转外链</span>
              </div>
              <div className="search-external-grid">
                {(overview?.external_sources || []).map((ext) => (
                  <button className="search-external-card" key={ext.id} onClick={() => openItem(ext)}>
                    <div className="search-external-top">
                      <span className="search-external-icon"><Globe size={15} /></span>
                      <span className="search-external-cat">{ext.category}</span>
                      <ExternalLink size={13} />
                    </div>
                    <div className="search-external-title">{ext.title}</div>
                    <div className="search-external-desc">{ext.snippet}</div>
                    <div className="search-external-url">{ext.link}</div>
                  </button>
                ))}
              </div>
            </section>

            <section className="search-section">
              <div className="search-section-head">
                <h2>把智问接入你的系统</h2>
                <span>开放 API / MCP / 嵌入 SDK / 插件与数据接入</span>
              </div>
              <div className="search-integration-grid">
                <button className="search-integration-card" onClick={() => onNavigate('/arch')}>
                  <span className="search-integration-icon"><Code2 size={17} /></span>
                  <div><strong>开放 API</strong><p>POST /api/ask、GET /api/search/universal 与 /api/search/multi，可被 IM、门户、第三方系统与 Agent 调用。</p></div>
                  <ArrowRight size={15} />
                </button>
                <button className="search-integration-card" onClick={() => onNavigate('/arch')}>
                  <span className="search-integration-icon"><ShieldCheck size={17} /></span>
                  <div><strong>只读 MCP</strong><p>/mcp 提供搜索、问数、指标与配置包元信息，不暴露交易或写操作。</p></div>
                  <ArrowRight size={15} />
                </button>
                <button className="search-integration-card" onClick={() => { window.open('/embed-demo.html', '_blank', 'noopener'); }}>
                  <span className="search-integration-icon"><Plug size={17} /></span>
                  <div><strong>嵌入 SDK</strong><p>zhiwen-embed.js + iframe + HMAC 签名令牌，宿主系统内嵌工作台。</p></div>
                  <ArrowRight size={15} />
                </button>
                <button className="search-integration-card" onClick={() => onNavigate('/admin/plugins')}>
                  <span className="search-integration-icon"><Settings2 size={17} /></span>
                  <div><strong>插件与数据接入</strong><p>放 plugins/&lt;id&gt;/plugin.json，或后台上传 CSV/JSON 自动生成业务配置包。</p></div>
                  <ArrowRight size={15} />
                </button>
              </div>
            </section>
          </>
        ) : (
          <section className="search-results-section">
            <div className="search-results-search">{searchBox}</div>
            <div className="search-result-head">
              <div>
                <strong>“{submitted}”</strong> 的搜索结果
                <span className="muted"> 共 {total} 条 · {tookMs} ms</span>
              </div>
              <div className="row" style={{ gap: 6 }}>
                <button className="btn sm ghost" onClick={copySearchLink}><Link2 size={13} /> 复制搜索链接</button>
                <button className="btn sm ghost" onClick={reset}>返回首页</button>
              </div>
            </div>
            {engineChips}
            <div className="search-kind-tabs">
              <button className={kind === '' ? 'active' : ''} onClick={() => setKind('')}>全部 <span>{total}</span></button>
              {(overview?.kinds || []).map((k) => (
                <button key={k.id} className={kind === k.id ? 'active' : ''} onClick={() => setKind(k.id)}>
                  {k.label} <span>{groups[k.id] ?? 0}</span>
                </button>
              ))}
              {((groups.web ?? 0) > 0 || engine === 'web') && (
                <button className={kind === 'web' ? 'active' : ''} onClick={() => setKind('web')}>互联网 <span>{groups.web ?? 0}</span></button>
              )}
            </div>
            {activeEngine && (
              <div className="search-engine-note">
                当前仅使用「{activeEngine.name}」引擎（权重 {activeEngine.weight}）
                {engineStats[activeEngine.id]?.matched != null && <span> · 命中 {engineStats[activeEngine.id].matched} 条</span>}
                {activeEngine.id === 'web' && engineStats.web?.providers && (
                  <span className="search-provider-stats">
                    {Object.entries(engineStats.web.providers).map(([pid, st]: any) => (
                      <span key={pid} className={`search-provider-chip ${st.ok ? 'ok' : 'err'}`}>{pid} {st.count}{st.error ? ' · 失败' : ''}</span>
                    ))}
                  </span>
                )}
                <button className="search-link-btn" onClick={() => setEngine('')}>切回融合全部</button>
              </div>
            )}
            {loading && <div className="empty">正在搜索收录索引…</div>}
            {error && <div className="refused-card">{error}</div>}
            {!loading && !error && results.length === 0 && (
              <div className="empty search-zero">
                <div>没有找到匹配结果。试试更短的关键词，或切回融合全部引擎。</div>
                <button className="btn sm" onClick={() => onNavigate('/admin/searchops')}>去搜索运营补充收录</button>
              </div>
            )}
            <div className="search-result-list">
              {results.map((item, i) => (
                <ResultCard key={`${item.id}-${i}`} item={item} onOpen={() => openItem(item)} onCopy={() => copyLink(item)} engineNames={engineNames} />
              ))}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
