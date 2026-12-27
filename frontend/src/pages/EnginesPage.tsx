import { useEffect, useMemo, useState } from 'react';
import {
  ArrowRight, BookOpen, Building2, CheckCircle2, Code2, Cpu, Database, ExternalLink, GitMerge,
  Globe, Layers, Link2, Search, ShieldCheck,
} from 'lucide-react';
import { api } from '../api';
import type { CatalogOverview, CatalogResult, Role, SearchEngine } from '../types';

const ENGINE_ICONS: Record<string, any> = {
  keyword: Search,
  semantic: GitMerge,
  metric: Database,
  entity: Building2,
  knowledge: BookOpen,
  api: Code2,
  module: Layers,
  external: Globe,
  web: Globe,
};

const ENGINE_SAMPLES: Record<string, string> = {
  keyword: '西安市第一医院',
  semantic: '医院档案',
  metric: '2026年各年级的平均分',
  entity: '西安市第一医院',
  knowledge: '药占比',
  api: '医院列表',
  module: '医院档案',
  external: '气象',
  web: '西安 人工智能 产业',
};

const FLOW_STEPS = [
  { title: '搜索框', desc: '一个输入框，关键词或自然语言都可以', icon: Search },
  { title: '查询理解', desc: '归一化、分词、角色与场景识别', icon: Cpu },
  { title: '多引擎召回', desc: '9 个可插拔引擎并行检索各自索引', icon: Layers },
  { title: '融合排序', desc: '引擎权重 × 匹配分 + 多引擎命中加成', icon: GitMerge },
  { title: '直达链接', desc: '医院档案 / 问数 / 接口 / 外部来源', icon: Link2 },
];

function kindLabel(kind: string) {
  const map: Record<string, string> = {
    scenario: '业务场景', metric: '指标', dimension: '维度', entity: '实体档案', knowledge: '知识',
    faq: 'FAQ', api: '接口', module: '功能模块', submodule: '子模块', example: '示例', external: '外部来源', web: '互联网',
  };
  return map[kind] || kind;
}

export default function EnginesPage({
  roleId,
  roles,
  onChangeRole,
  onOpenResult,
  onNavigate,
  llmReady,
}: {
  roleId: string;
  roles: Role[];
  onChangeRole: (id: string) => void;
  onOpenResult: (item: CatalogResult) => void;
  onNavigate: (path: string) => void;
  llmReady?: boolean;
}) {
  const [engines, setEngines] = useState<SearchEngine[]>([]);
  const [overview, setOverview] = useState<CatalogOverview | null>(null);
  const [query, setQuery] = useState('西安市第一医院');
  const [submitted, setSubmitted] = useState('西安市第一医院');
  const [engine, setEngine] = useState('');
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get<SearchEngine[]>('/api/search/engines').then((list) => setEngines(Array.isArray(list) ? list : [])).catch(() => {});
  }, []);

  useEffect(() => {
    api.get<CatalogOverview>('/api/catalog').then(setOverview).catch(() => {});
  }, [roleId]);

  useEffect(() => {
    const q = submitted.trim();
    if (!q) { setData(null); return; }
    let cancelled = false;
    setLoading(true); setError('');
    const params = new URLSearchParams({ q, role_id: roleId, limit: '8' });
    if (engine) params.set('engines', engine);
    api.get<any>(`/api/search/multi?${params.toString()}`)
      .then((res) => { if (!cancelled) setData(res); })
      .catch((e: any) => { if (!cancelled) setError(e.message || '检索失败'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [submitted, engine, roleId]);

  const run = (value?: string) => {
    const q = (value ?? query).trim();
    setQuery(q);
    setSubmitted(q);
  };

  const engineNames = useMemo(() => Object.fromEntries(engines.map((e) => [e.id, e.name])), [engines]);
  const extByCat = useMemo(() => {
    const m: Record<string, number> = {};
    (overview?.external_sources || []).forEach((e) => { m[e.category] = (m[e.category] || 0) + 1; });
    return Object.entries(m).sort((a, b) => b[1] - a[1]);
  }, [overview]);
  const stats = overview?.stats;
  const maxMatched = Math.max(1, ...Object.values(data?.engine_stats || {}).map((s: any) => Number(s.matched) || 0));

  return (
    <div className="search-page engines-page">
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
          <button className="active" onClick={() => onNavigate('/engines')}>检索引擎</button>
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
          <span className={`pill ${llmReady ? 'ok' : 'warn'}`}>{llmReady ? 'LLM 已配置' : '离线模式'}</span>
        </div>
      </header>

      <main className="search-main engines-main">
        <section className="eng-hero">
          <div className="eng-hero-kicker"><Cpu size={14} /> 可插拔检索架构</div>
          <h1>一个搜索框，背后是 {engines.length || 9} 个检索引擎</h1>
          <p>前端只保留一个自然搜索框；后端把关键词、语义、指标、实体、知识、接口、功能模块、外部来源和互联网搜索拆成独立引擎，并行召回后按权重融合排序，结果直接跳到档案、问数、外链或网页。</p>
          <div className="eng-hero-actions">
            <button className="btn primary" onClick={() => onNavigate('/search')}>去搜索 <ArrowRight size={14} /></button>
            <button className="btn" onClick={() => document.getElementById('eng-try')?.scrollIntoView({ behavior: 'smooth' })}>实时试搜</button>
            <span className="eng-hero-meta">{stats ? `${stats.total_entries.toLocaleString('zh-CN')} 条收录 · ${overview?.external_sources?.length || 36} 个外部来源` : '4,300+ 条收录 · 36 个外部来源'}</span>
          </div>
        </section>

        <section className="eng-flow" aria-label="检索链路">
          {FLOW_STEPS.map((s, i) => {
            const Icon = s.icon;
            return (
              <div className="eng-flow-cell" key={s.title}>
                <div className="eng-step">
                  <div className="eng-step-icon"><Icon size={17} /></div>
                  <div className="eng-step-title">{s.title}</div>
                  <div className="eng-step-desc">{s.desc}</div>
                </div>
                {i < FLOW_STEPS.length - 1 && <ArrowRight className="eng-flow-arrow" size={16} />}
              </div>
            );
          })}
        </section>

        <section className="search-section">
          <div className="search-section-head">
            <h2>检索引擎清单</h2>
            <span>每个引擎独立打分、独立权重；新增引擎只需注册定义与打分函数，搜索框不变</span>
          </div>
          <div className="eng-grid">
            {engines.map((e) => {
              const Icon = ENGINE_ICONS[e.id] || Cpu;
              return (
                <div className={`eng-card ${engine === e.id ? 'active' : ''}`} key={e.id} data-engine-id={e.id}>
                  <div className="eng-card-head">
                    <span className="eng-card-icon"><Icon size={18} /></span>
                    <div className="eng-card-title">
                      <strong>{e.name}</strong>
                      <span className="mono">{e.id}</span>
                    </div>
                    <span className={`eng-card-status ${e.status === 'offline' ? 'offline' : ''}`}><CheckCircle2 size={12} /> {e.status === 'ready' ? '就绪' : e.status === 'online' ? '在线' : e.status === 'offline' ? '未启用' : e.status}</span>
                  </div>
                  <p className="eng-card-desc">{e.description}</p>
                  <div className="eng-card-meta">
                    <span>{e.id === 'web' ? '实时联网' : `${e.entries.toLocaleString('zh-CN')} 条索引`}</span>
                    <span>权重 {e.weight}</span>
                    <span>{e.id === 'web' ? (e.providers?.slice(0, 3).join(' / ') || 'Wikipedia / GitHub / DuckDuckGo') : e.kinds.map(kindLabel).join(' / ')}</span>
                  </div>
                  <div className="eng-card-foot">
                    <span className="muted small">独立召回 · 参与融合排序</span>
                    <button
                      className="search-link-btn"
                      onClick={() => { setEngine(e.id); run(ENGINE_SAMPLES[e.id] || query || '医院'); document.getElementById('eng-try')?.scrollIntoView({ behavior: 'smooth' }); }}
                    >
                      试搜 <ArrowRight size={12} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        <section className="search-section eng-try" id="eng-try">
          <div className="search-section-head">
            <h2>实时试搜</h2>
            <span>调用 /api/search/multi，一次请求并行跑选中的引擎，再融合排序</span>
          </div>
          <div className="eng-try-box">
            <div className="search-box">
              <Search size={18} />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') run(); }}
                placeholder="输入关键词或自然语言，例如：2026年各年级的平均分"
              />
              <button className="search-submit" onClick={() => run()}>试搜</button>
            </div>
          </div>
          <div className="search-engine-row">
            <span className="search-engine-label"><Cpu size={14} /> 检索引擎</span>
            <button className={`search-engine-chip ${engine === '' ? 'active' : ''}`} onClick={() => setEngine('')}>融合全部</button>
            {engines.map((e) => (
              <button key={e.id} data-engine-id={e.id} className={`search-engine-chip ${engine === e.id ? 'active' : ''}`} onClick={() => setEngine(e.id)} title={e.description}>
                {e.name}<span>{e.id === 'web' ? '实时' : e.entries.toLocaleString('zh-CN')}</span>
              </button>
            ))}
          </div>
          {loading && <div className="empty">正在并行调用检索引擎…</div>}
          {error && <div className="refused-card">{error}</div>}
          {!loading && data && (
            <>
              <div className="eng-try-summary">
                “{data.query}” · 命中 <strong>{data.total}</strong> 条 · {data.took_ms} ms · 参与引擎 {data.engines?.length || 0} 个
              </div>
              <div className="eng-try-layout">
                <div className="eng-stat-panel">
                  <div className="eng-panel-title">各引擎命中</div>
                  {engines.map((e) => {
                    const matched = Number(data.engine_stats?.[e.id]?.matched) || 0;
                    return (
                      <div className="eng-stat-row" key={e.id}>
                        <div className="eng-stat-label"><span>{e.name}</span><span>{matched}</span></div>
                        <div className="eng-stat-bar"><div style={{ width: `${Math.round((matched / maxMatched) * 100)}%` }} /></div>
                      </div>
                    );
                  })}
                  <div className="eng-stat-note">融合分 = Σ（引擎匹配分 × 引擎权重）；同一结果被多个引擎命中时累加，因此排在更前。</div>
                </div>
                <div className="eng-result-panel">
                  <div className="eng-panel-title">融合排序结果（前 {data.results?.length || 0} 条）</div>
                  <div className="eng-result-list">
                    {(data.results || []).map((item: any, i: number) => (
                      <div className="eng-result" key={`${item.id}-${i}`} onClick={() => onOpenResult(item)} role="button" tabIndex={0} onKeyDown={(ev) => { if (ev.key === 'Enter') onOpenResult(item); }}>
                        <div className="eng-result-rank">{i + 1}</div>
                        <div className="eng-result-body">
                          <div className="eng-result-top">
                            <span className={`search-kind-badge kind-${item.kind}`}>{item.kind_label || kindLabel(item.kind)}</span>
                            {(item.matched_engines || []).map((id: string) => <span className="search-engine-badge" key={id}>{engineNames[id] || id}</span>)}
                            <span className="eng-result-score">score {item.score}</span>
                          </div>
                          <div className="eng-result-title">{item.title}</div>
                          <div className="eng-result-snippet">{item.snippet}</div>
                          <div className="eng-result-link">{item.link}</div>
                        </div>
                        <ArrowRight size={14} className="eng-result-arrow" />
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </>
          )}
        </section>

        <section className="search-section">
          <div className="search-section-head">
            <h2>数据与来源</h2>
            <span>内部收录与外部来源统一进入目录索引，按角色权限过滤后参与检索</span>
          </div>
          <div className="eng-source-grid">
            <div className="eng-source-card">
              <div className="eng-source-title"><Database size={16} /> 内部收录</div>
              <div className="eng-source-big">{stats ? stats.total_entries.toLocaleString('zh-CN') : '4,300+'}</div>
              <ul className="eng-source-list">
                <li><span>业务场景</span><b>{stats?.scenarios ?? 13}</b></li>
                <li><span>指标</span><b>{stats?.metrics ?? 131}</b></li>
                <li><span>实体档案</span><b>{stats?.entities ?? 3808}</b></li>
                <li><span>知识问答</span><b>{stats?.knowledge ?? 85}</b></li>
                <li><span>接口 / 功能模块</span><b>{stats ? `${stats.apis ?? 28} / ${stats.submodules ?? 92}` : '28 / 92'}</b></li>
                <li><span>外部来源</span><b>{overview?.external_sources?.length ?? 36}</b></li>
              </ul>
            </div>
            <div className="eng-source-card">
              <div className="eng-source-title"><Globe size={16} /> 外部来源</div>
              <div className="eng-source-big">{overview?.external_sources?.length ?? 36}</div>
              <div className="eng-source-tags">
                {extByCat.map(([cat, n]) => <span className="tag gray" key={cat}>{cat} {n}</span>)}
              </div>
              <p className="muted small">人工整理官方与公开入口，只做目录跳转，不抓取、不复制第三方页面内容。</p>
            </div>
            <div className="eng-source-card">
              <div className="eng-source-title"><ShieldCheck size={16} /> 接入方式</div>
              <ul className="eng-source-list">
                <li><span>开放 API</span><b>/api/search/multi</b></li>
                <li><span>只读 MCP</span><b>/mcp</b></li>
                <li><span>插件目录</span><b>plugins/&lt;id&gt;/plugin.json</b></li>
                <li><span>数据上传</span><b>CSV / JSON</b></li>
                <li><span>在线搜索</span><b>{engines.find((e) => e.id === 'web')?.providers?.length || 0} 个提供方</b></li>
              </ul>
              <p className="muted small">外部来源与内部收录共用同一套检索、权限与跳转协议。</p>
            </div>
          </div>
        </section>

        <section className="search-section">
          <div className="search-section-head">
            <h2>如何新增一个引擎</h2>
            <span>不改搜索框，不改前端；注册后自动出现在引擎列表、搜索页 chips 与本页</span>
          </div>
          <div className="eng-plugin-grid">
            <div className="eng-plugin-step"><span>1</span><div><strong>注册引擎定义</strong><p>在 ENGINE_DEFS 声明 id、名称、权重与负责的 kind。</p></div></div>
            <div className="eng-plugin-step"><span>2</span><div><strong>实现打分函数</strong><p>在 _engine_score 中按引擎类型返回匹配分，0 表示未命中。</p></div></div>
            <div className="eng-plugin-step"><span>3</span><div><strong>自动接入融合</strong><p>/api/search/multi 并行调用并累加权重分，前端无需改动。</p></div></div>
          </div>
          <div className="code light eng-code">{`ENGINE_DEFS = [
  {"id": "keyword",  "name": "关键词检索",     "weight": 1.0, "kinds": ALL_KINDS},
  {"id": "semantic", "name": "语义相似度",     "weight": 0.8, "kinds": ALL_KINDS},
  {"id": "metric",   "name": "指标/维度/问法", "weight": 1.1, "kinds": ["metric", "dimension", "example"]},
  {"id": "entity",   "name": "实体档案",       "weight": 1.1, "kinds": ["entity"]},
  {"id": "knowledge","name": "知识与文档",     "weight": 1.0, "kinds": ["knowledge", "document", "faq"]},
  {"id": "api",      "name": "业务接口",       "weight": 1.0, "kinds": ["api"]},
  {"id": "module",   "name": "功能与场景",     "weight": 0.9, "kinds": ["module", "submodule", "scenario"]},
  {"id": "external", "name": "外部收录",       "weight": 0.7, "kinds": ["external"]},
  {"id": "web",      "name": "互联网搜索",     "weight": 1.2, "kinds": ["web"]},
]`}</div>
        </section>
      </main>
    </div>
  );
}
