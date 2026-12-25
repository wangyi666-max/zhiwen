import { useEffect, useState } from 'react';
import { Boxes, ExternalLink, Layers, RefreshCw } from 'lucide-react';
import { api } from '../api';
import type { SubmoduleMeta } from '../types';

export default function SubModulesPage({ onNavigate }: { onNavigate: (path: string) => void }) {
  const [items, setItems] = useState<SubmoduleMeta[]>([]);
  const [samples, setSamples] = useState<Record<string, any[]>>({});
  const [err, setErr] = useState('');
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    setErr('');
    try {
      const list = await api.get<SubmoduleMeta[]>('/api/submodules');
      setItems(list);
      const next: Record<string, any[]> = {};
      await Promise.all(list.filter((s) => s.type === 'entity').map(async (s) => {
        try { next[s.id] = await api.get<any[]>(`/api/submodules/${encodeURIComponent(s.id)}/entities?limit=8`); } catch { next[s.id] = []; }
      }));
      setSamples(next);
    } catch (e: any) {
      setErr(e.message || '加载子模块失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  return (
    <div className="fade-up">
      <div className="card card-pad">
        <div className="card-title"><Layers size={16} /> 子模块中心 <span className="sub">当前业务包的全部子模块与实体入口；由配置或插件声明，不再写死行业页面</span></div>
        <div className="section-desc">子模块支持 entity（实体档案）、iframe（嵌入页面）、external（外部链接）三种类型。问数结果中的深链会跳转到通用路由 /sub/&lt;子模块&gt;/&lt;实体&gt;。</div>
        <div className="row" style={{ marginBottom: 12 }}>
          <button className="btn" onClick={load} disabled={loading}><RefreshCw size={14} /> {loading ? '加载中…' : '刷新'}</button>
          <span className="small muted">共 {items.length} 个子模块</span>
        </div>
        {err && <div className="tag red" style={{ display: 'block', marginBottom: 8 }}>{err}</div>}
        <div className="arch-boxes" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))' }}>
          {items.map((s) => (
            <div className="arch-box" key={s.id}>
              <div className="t"><Boxes size={14} /> {s.name} <span className="tag indigo" style={{ marginLeft: 4 }}>{s.type}</span></div>
              <div className="d">{s.description || '配置化子模块'}</div>
              <div className="small muted" style={{ marginTop: 6 }}>路由：<code>{s.route || s.url_template || '—'}</code></div>
              {s.type === 'entity' && (
                <div style={{ marginTop: 8, display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {(samples[s.id] || []).map((e) => (
                    <button key={String(e.id)} className="btn sm" onClick={() => onNavigate(`/sub/${s.id}/${encodeURIComponent(String(e.id))}`)}>{e.label}</button>
                  ))}
                  {!(samples[s.id] || []).length && <span className="small muted">从问数结果中的实体卡进入</span>}
                </div>
              )}
              {(s.type === 'iframe' || s.type === 'external') && (
                <div style={{ marginTop: 8 }}>
                  <button className="btn sm" onClick={() => onNavigate(`/sub/${s.id}/open`)}><ExternalLink size={12} /> 打开子模块</button>
                </div>
              )}
            </div>
          ))}
          {!items.length && !loading && <div className="empty">当前业务包还没有配置子模块</div>}
        </div>
      </div>
    </div>
  );
}
