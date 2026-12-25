import { useEffect, useMemo, useState } from 'react';
import { ArrowRight, Boxes, Compass, Layers, RefreshCw, Search, Sparkles } from 'lucide-react';
import { api } from '../api';
import type { ScenarioItem } from '../types';

type Props = {
  activePackId: string;
  onOpen: (packId: string, question?: string, target?: 'chat' | 'submodules') => void;
};

export default function ScenarioGalleryPage({ activePackId, onOpen }: Props) {
  const [items, setItems] = useState<ScenarioItem[]>([]);
  const [category, setCategory] = useState('全部');
  const [keyword, setKeyword] = useState('');
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState('');

  const load = async () => {
    setLoading(true);
    setErr('');
    try {
      setItems(await api.get<ScenarioItem[]>('/api/scenarios'));
    } catch (e: any) {
      setErr(e.message || '加载场景失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const categories = useMemo(() => ['全部', ...Array.from(new Set(items.map((s) => s.category)))], [items]);
  const filtered = useMemo(() => {
    const kw = keyword.trim().toLowerCase();
    return items.filter((s) => {
      if (category !== '全部' && s.category !== category) return false;
      if (!kw) return true;
      return [s.name, s.description, s.category, ...(s.tags || []), ...(s.highlights || [])].join(' ').toLowerCase().includes(kw);
    });
  }, [items, category, keyword]);

  const totalMetrics = items.reduce((n, s) => n + s.metrics, 0);
  const totalSubs = items.reduce((n, s) => n + (s.submodules?.length || 0), 0);
  const totalBench = items.reduce((n, s) => n + s.benchmark_total, 0);
  const passedBench = items.reduce((n, s) => n + (s.last_eval?.passed || 0), 0);
  const evaluated = items.filter((s) => s.last_eval).length;

  return (
    <div className="fade-up">
      <div className="card card-pad" style={{ background: 'linear-gradient(120deg,#111a35,#1e2b5c)', color: '#fff', border: 'none', marginBottom: 14 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 20, fontWeight: 800 }}>
          <Compass size={22} /> 场景中心 · {items.length} 个业务场景
        </div>
        <div style={{ color: '#a5b4fc', fontSize: 13, marginTop: 6, lineHeight: 1.7 }}>
          引擎不懂业务，场景以插件方式放入：每个场景自带指标、维度、术语、实体、业务 API、FAQ、角色权限、子模块与闭卷基准。
          可目录放入、后台安装，也可用 CSV/JSON 数据接入自动生成。
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 12 }}>
          <span className="context-chip" style={{ background: 'rgba(255,255,255,.12)', borderColor: 'rgba(255,255,255,.2)', color: '#fff' }}>场景 {items.length}</span>
          <span className="context-chip" style={{ background: 'rgba(255,255,255,.12)', borderColor: 'rgba(255,255,255,.2)', color: '#fff' }}>指标 {totalMetrics}</span>
          <span className="context-chip" style={{ background: 'rgba(255,255,255,.12)', borderColor: 'rgba(255,255,255,.2)', color: '#fff' }}>子模块 {totalSubs}</span>
          <span className="context-chip" style={{ background: 'rgba(255,255,255,.12)', borderColor: 'rgba(255,255,255,.2)', color: '#fff' }}>基准题 {totalBench}</span>
          <span className="context-chip" style={{ background: 'rgba(255,255,255,.12)', borderColor: 'rgba(255,255,255,.2)', color: '#fff' }}>已评测 {evaluated} 个场景 · 通过 {passedBench} 题</span>
        </div>
      </div>

      <div className="card card-pad" style={{ marginBottom: 14 }}>
        <div className="row" style={{ flexWrap: 'wrap', gap: 8 }}>
          <button className="btn" onClick={load} disabled={loading}><RefreshCw size={14} /> {loading ? '加载中…' : '刷新'}</button>
          <div style={{ position: 'relative', flex: '1 1 220px', maxWidth: 320 }}>
            <Search size={14} style={{ position: 'absolute', left: 10, top: 10, color: 'var(--muted)' }} />
            <input className="input" style={{ paddingLeft: 30 }} placeholder="搜索场景、行业、能力…" value={keyword} onChange={(e) => setKeyword(e.target.value)} />
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {categories.map((c) => (
              <button key={c} className={`btn sm ${category === c ? 'primary' : ''}`} onClick={() => setCategory(c)}>{c}</button>
            ))}
          </div>
        </div>
        {err && <div className="tag red" style={{ display: 'block', marginTop: 10 }}>{err}</div>}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(340px, 1fr))', gap: 12 }}>
        {filtered.map((s) => {
          const active = s.pack_id === activePackId;
          const evalText = s.last_eval ? `基准 ${s.last_eval.passed}/${s.last_eval.total} · ${s.last_eval.accuracy}%` : `基准 ${s.benchmark_total} 题`;
          return (
            <div key={s.id} className="card card-pad" style={{ borderColor: active ? '#818cf8' : undefined, boxShadow: active ? '0 0 0 2px rgba(99,102,241,.15)' : undefined }}>
              <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 8 }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                    <span className="tag indigo">{s.category}</span>
                    <span className={`tag ${s.source === 'builtin' ? 'gray' : 'cyan'}`}>{s.source === 'builtin' ? '内置业务包' : '目录插件'}</span>
                    {active && <span className="tag green">当前场景</span>}
                  </div>
                  <div style={{ fontSize: 15, fontWeight: 800, marginTop: 8 }}>{s.name}</div>
                </div>
                <div style={{ textAlign: 'right', flexShrink: 0 }}>
                  <div className="tag green" style={{ whiteSpace: 'nowrap' }}>{evalText}</div>
                  <div className="small muted" style={{ marginTop: 4 }}>{s.metrics} 指标 · {s.dimensions} 维度</div>
                </div>
              </div>
              <div className="small muted" style={{ marginTop: 8, lineHeight: 1.65, minHeight: 42 }}>{s.description}</div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginTop: 8 }}>
                {(s.highlights || []).map((h) => <span key={h} className="context-chip">{h}</span>)}
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginTop: 8 }}>
                {(s.submodules || []).map((sub) => (
                  <button key={sub.id} className="btn sm" onClick={() => onOpen(s.pack_id, undefined, 'submodules')} title={sub.description || sub.name}>
                    <Layers size={12} /> {sub.name}
                  </button>
                ))}
                {!(s.submodules || []).length && <span className="small muted">无子模块</span>}
              </div>
              <div style={{ marginTop: 10, borderTop: '1px dashed var(--line)', paddingTop: 10 }}>
                <div className="small muted" style={{ marginBottom: 6 }}><Sparkles size={12} style={{ verticalAlign: -2 }} /> 示例问题（点击直达问数）</div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {(s.home_examples || []).slice(0, 3).map((ex) => (
                    <button key={ex.q} className="btn sm" onClick={() => onOpen(s.pack_id, ex.q)} title={ex.tag || ''}>{ex.q}</button>
                  ))}
                </div>
              </div>
              <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
                <button className="btn primary" style={{ flex: 1 }} onClick={() => onOpen(s.pack_id)}>
                  {active ? '进入当前场景问数' : '切换并进入问数'} <ArrowRight size={14} />
                </button>
                <button className="btn" onClick={() => onOpen(s.pack_id, undefined, 'submodules')} title="查看该场景的子模块">
                  <Boxes size={14} /> 子模块
                </button>
              </div>
            </div>
          );
        })}
      </div>
      {!filtered.length && !loading && <div className="empty">没有匹配的场景，试试其他关键词或分类。</div>}
    </div>
  );
}
