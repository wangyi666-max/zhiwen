import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowRight, BarChart3, BookOpen, Building2, Code2, Compass, Database, ExternalLink, Factory,
  Globe, GraduationCap, HeartPulse, HelpCircle, Home, Landmark, Layers, Leaf, MapPin, Plug,
  Search, Settings2, ShieldCheck, ShoppingBag, Sparkles, Store, Truck, Utensils, Wrench, X, Zap,
} from 'lucide-react';
import { api } from '../api';
import type { CatalogOverview, CatalogResult, Role } from '../types';

function readHashQuery(): string {
  const h = window.location.hash.replace(/^#/, '');
  const idx = h.indexOf('?');
  if (idx < 0) return '';
  return new URLSearchParams(h.slice(idx + 1)).get('q') || '';
}

function writeHashQuery(q: string) {
  const next = q ? `#/search?q=${encodeURIComponent(q)}` : '#/search';
  window.history.replaceState(null, '', next);
}

function kindIcon(kind: string) {
  switch (kind) {
    case 'scenario': return <Compass size={18} />;
    case 'metric': return <Database size={18} />;
    case 'dimension': return <Layers size={18} />;
    case 'entity': return <Building2 size={18} />;
    case 'knowledge': return <BookOpen size={18} />;
    case 'faq': return <HelpCircle size={18} />;
    case 'api': return <Wrench size={18} />;
    case 'module': return <BarChart3 size={18} />;
    case 'submodule': return <Layers size={18} />;
    case 'example': return <Sparkles size={18} />;
    case 'external': return <Globe size={18} />;
    default: return <Search size={18} />;
  }
}

function scenarioIcon(category: string) {
  if (category.includes('交通')) return <Truck size={18} />;
  if (category.includes('零售')) return <Store size={18} />;
  if (category.includes('设备') || category.includes('制造')) return <Factory size={18} />;
  if (category.includes('政务')) return <Landmark size={18} />;
  if (category.includes('能源')) return <Zap size={18} />;
  if (category.includes('医疗')) return <HeartPulse size={18} />;
  if (category.includes('教育')) return <GraduationCap size={18} />;
  if (category.includes('文旅')) return <MapPin size={18} />;
  if (category.includes('农业')) return <Leaf size={18} />;
  if (category.includes('物流')) return <Truck size={18} />;
  if (category.includes('社区')) return <Home size={18} />;
  if (category.includes('餐饮')) return <Utensils size={18} />;
  if (category.includes('直播') || category.includes('电商')) return <ShoppingBag size={18} />;
  return <Compass size={18} />;
}

function actionLabel(item: CatalogResult): string {
  if (item.link_type === 'external') return '打开外链';
  if (item.action === 'ask') return '去问数';
  if (item.action === 'open') return '打开档案';
  if (item.action === 'scenario') return '进入场景';
  return '打开链接';
}

function ResultCard({ item, onOpen }: { item: CatalogResult; onOpen: () => void }) {
  return (
    <div className={`search-result-card kind-${item.kind}`} onClick={onOpen} role="button" tabIndex={0} onKeyDown={(e) => { if (e.key === 'Enter') onOpen(); }}>
      <div className="search-result-icon">{kindIcon(item.kind)}</div>
      <div className="search-result-body">
        <div className="search-result-top">
          <span className={`search-kind-badge kind-${item.kind}`}>{item.kind_label}</span>
          {item.scenario && <span className="search-result-scenario">{item.scenario}</span>}
          {item.category && item.category !== item.scenario && <span className="muted small">· {item.category}</span>}
        </div>
        <div className="search-result-title">{item.title}</div>
        <div className="search-result-snippet">{item.snippet}</div>
        <div className="search-result-meta">
          {(item.tags || []).slice(0, 5).map((t) => <span className="tag gray" key={t}>{t}</span>)}
          <span className="search-result-link">{item.link}</span>
        </div>
      </div>
      <button className="search-result-action" onClick={(e) => { e.stopPropagation(); onOpen(); }}>
        {actionLabel(item)} {item.link_type === 'external' ? <ExternalLink size={14} /> : <ArrowRight size={14} />}
      </button>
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
  const initialQ = useMemo(readHashQuery, []);
  const [query, setQuery] = useState(initialQ);
  const [submitted, setSubmitted] = useState(initialQ);
  const [kind, setKind] = useState('');
  const [results, setResults] = useState<CatalogResult[]>([]);
  const [total, setTotal] = useState(0);
  const [groups, setGroups] = useState<Record<string, number>>({});
  const [tookMs, setTookMs] = useState(0);
  const [loading, setLoading] = useState(false);
  const [overview, setOverview] = useState<CatalogOverview | null>(null);
  const [suggestions, setSuggestions] = useState<any[]>([]);
  const [showSuggest, setShowSuggest] = useState(false);
  const [error, setError] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.get<CatalogOverview>('/api/catalog').then(setOverview).catch(() => {});
  }, [roleId]);

  useEffect(() => {
    const q = submitted.trim();
    if (!q) {
      setResults([]); setTotal(0); setGroups({}); setTookMs(0); setError('');
      return;
    }
    let cancelled = false;
    setLoading(true); setError('');
    const params = new URLSearchParams({ q, role_id: roleId, limit: '50' });
    if (kind) params.set('kind', kind);
    api.get<any>(`/api/search/universal?${params.toString()}`)
      .then((data) => {
        if (cancelled) return;
        setResults(data.results || []);
        setTotal(data.total || 0);
        setGroups(data.groups || {});
        setTookMs(data.took_ms || 0);
      })
      .catch((e: any) => { if (!cancelled) setError(e.message || '搜索失败'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [submitted, kind, roleId]);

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
    writeHashQuery(q);
  };

  const reset = () => {
    setQuery(''); setSubmitted(''); setKind(''); setResults([]); setTotal(0); setGroups({});
    writeHashQuery('');
    inputRef.current?.focus();
  };

  const stats = overview?.stats;
  const statCards = stats ? [
    { label: '业务场景', value: stats.scenarios, hint: '4 内置 + 9 目录插件' },
    { label: '指标', value: stats.metrics, hint: '语义层指标' },
    { label: '实体档案', value: stats.entities, hint: '医院/学校/景区/门店等' },
    { label: '知识问答', value: stats.knowledge, hint: '知识 + FAQ' },
    { label: '子模块', value: stats.submodules, hint: 'entity / iframe / external' },
    { label: '收录条目', value: stats.total_entries, hint: '全部可搜索、可跳转' },
  ] : [];

  return (
    <div className="search-page">
      <header className="search-topbar">
        <button className="search-brand" onClick={() => onNavigate('/search')}>
          <div className="brand-logo">智</div>
          <div>
            <div className="brand-name">智问 ZhiWen</div>
            <div className="brand-sub">通用搜索 · 收录 · 直达</div>
          </div>
        </button>
        <nav className="search-nav">
          <button className="active" onClick={() => onNavigate('/search')}>通用搜索</button>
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

      <main className="search-main">
        <section className="search-hero">
          <div className="search-hero-badge"><Sparkles size={14} /> 通用搜索 · 一个入口，搜遍所有业务</div>
          <h1>智问 · 通用搜索</h1>
          <p>前面是简单的搜索框，后面是 13 个业务场景的收录索引；搜到之后，直接跳到对应的档案、问数、接口或外部链接。</p>
          <div className="search-box-wrap">
            <div className="search-box">
              <Search size={20} />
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
              {query && <button className="search-clear" onClick={() => { setQuery(''); setShowSuggest(false); }} title="清空"><X size={16} /></button>}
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
          <div className="search-hot">
            <span className="hot-label">热门搜索</span>
            {(overview?.hot_queries || []).slice(0, 10).map((q) => (
              <button key={q} className="hot-chip" onClick={() => { setQuery(q); submit(q); }}>{q}</button>
            ))}
          </div>
        </section>

        {!submitted ? (
          <>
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
                <span>人工收录，点击跳转外链</span>
              </div>
              <div className="search-external-grid">
                {(overview?.external_sources || []).map((ext) => (
                  <button className="search-external-card" key={ext.id} onClick={() => onOpenResult(ext)}>
                    <div className="search-external-top">
                      <span className="search-external-icon"><Globe size={16} /></span>
                      <span className="search-external-cat">{ext.category}</span>
                      <ExternalLink size={14} />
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
                  <span className="search-integration-icon"><Code2 size={18} /></span>
                  <div><strong>开放 API</strong><p>`POST /api/ask`、`GET /api/search/universal`，可被 IM、门户、第三方系统与 Agent 调用。</p></div>
                  <ArrowRight size={15} />
                </button>
                <button className="search-integration-card" onClick={() => onNavigate('/arch')}>
                  <span className="search-integration-icon"><ShieldCheck size={18} /></span>
                  <div><strong>只读 MCP</strong><p>`/mcp` 提供搜索、问数、指标与配置包元信息，不暴露交易或写操作。</p></div>
                  <ArrowRight size={15} />
                </button>
                <button className="search-integration-card" onClick={() => { window.open('/embed-demo.html', '_blank', 'noopener'); }}>
                  <span className="search-integration-icon"><Plug size={18} /></span>
                  <div><strong>嵌入 SDK</strong><p>`zhiwen-embed.js` + iframe + HMAC 签名令牌，宿主系统内嵌工作台。</p></div>
                  <ArrowRight size={15} />
                </button>
                <button className="search-integration-card" onClick={() => onNavigate('/admin/plugins')}>
                  <span className="search-integration-icon"><Settings2 size={18} /></span>
                  <div><strong>插件与数据接入</strong><p>放 `plugins/&lt;id&gt;/plugin.json`，或后台上传 CSV/JSON 自动生成业务配置包。</p></div>
                  <ArrowRight size={15} />
                </button>
              </div>
            </section>
          </>
        ) : (
          <section className="search-results-section">
            <div className="search-result-head">
              <div>
                <strong>“{submitted}”</strong> 的搜索结果
                <span className="muted"> 共 {total} 条 · {tookMs} ms</span>
              </div>
              <button className="btn sm ghost" onClick={reset}>返回首页</button>
            </div>
            <div className="search-kind-tabs">
              <button className={kind === '' ? 'active' : ''} onClick={() => setKind('')}>全部 <span>{total}</span></button>
              {(overview?.kinds || []).map((k) => (
                <button key={k.id} className={kind === k.id ? 'active' : ''} onClick={() => setKind(k.id)}>
                  {k.label} <span>{groups[k.id] ?? k.count}</span>
                </button>
              ))}
            </div>
            {loading && <div className="empty">正在搜索收录索引…</div>}
            {error && <div className="refused-card">{error}</div>}
            {!loading && !error && results.length === 0 && (
              <div className="empty">没有找到匹配结果。试试更短的关键词，或从场景中心浏览。</div>
            )}
            <div className="search-result-list">
              {results.map((item, i) => (
                <ResultCard key={`${item.id}-${i}`} item={item} onOpen={() => onOpenResult(item)} />
              ))}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
