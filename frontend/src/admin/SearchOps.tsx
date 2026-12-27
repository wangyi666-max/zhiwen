import { useEffect, useState } from 'react';
import { BarChart3, Database, Link2, Pin, Plus, RefreshCw, Search, Tags, Trash2 } from 'lucide-react';
import { api, formatTime } from '../api';
import { Field, toast } from '../components/ui';

const TABS = [
  { id: 'analytics', label: '搜索分析' },
  { id: 'synonyms', label: '同义词' },
  { id: 'extras', label: '自定义收录' },
  { id: 'pins', label: '置顶结果' },
  { id: 'catalog', label: '收录索引' },
];

export default function SearchOps() {
  const [tab, setTab] = useState('analytics');
  const [analytics, setAnalytics] = useState<any>(null);
  const [synonyms, setSynonyms] = useState<any[]>([]);
  const [extras, setExtras] = useState<any[]>([]);
  const [pins, setPins] = useState<any[]>([]);
  const [entries, setEntries] = useState<any[]>([]);
  const [entryTotal, setEntryTotal] = useState(0);
  const [entryKind, setEntryKind] = useState('');
  const [entryQ, setEntryQ] = useState('');
  const [catalog, setCatalog] = useState<any>(null);
  const [docTotal, setDocTotal] = useState(0);
  const [synTerm, setSynTerm] = useState('');
  const [synList, setSynList] = useState('');
  const [exTitle, setExTitle] = useState('');
  const [exUrl, setExUrl] = useState('');
  const [exCategory, setExCategory] = useState('');
  const [exDesc, setExDesc] = useState('');
  const [exTags, setExTags] = useState('');
  const [pinQuery, setPinQuery] = useState('');
  const [pinTitle, setPinTitle] = useState('');
  const [pinUrl, setPinUrl] = useState('');
  const [pinDesc, setPinDesc] = useState('');
  const [pinPos, setPinPos] = useState('0');

  const loadAnalytics = () => api.get<any>('/api/search/analytics?days=7').then(setAnalytics).catch(() => {});
  const loadSynonyms = () => api.get<any>('/api/search/synonyms').then((d) => setSynonyms(d.synonyms || [])).catch(() => {});
  const loadExtras = () => api.get<any>('/api/search/extras').then((d) => setExtras(d.extras || [])).catch(() => {});
  const loadPins = () => api.get<any>('/api/search/pins').then((d) => setPins(d.pins || [])).catch(() => {});
  const loadCatalog = () => api.get<any>('/api/catalog').then(setCatalog).catch(() => {});
  const loadDocTotal = () => api.get<any>('/api/documents?limit=1').then((d) => setDocTotal(d.total || 0)).catch(() => {});
  const loadEntries = (kind = entryKind, q = entryQ) => {
    const params = new URLSearchParams({ limit: '50' });
    if (kind) params.set('kind', kind);
    if (q.trim()) params.set('q', q.trim());
    api.get<any>(`/api/catalog/entries?${params.toString()}`)
      .then((d) => { setEntries(d.entries || []); setEntryTotal(d.total || 0); })
      .catch((e: any) => toast(e.message || '加载收录索引失败', 'error'));
  };

  useEffect(() => {
    loadAnalytics(); loadSynonyms(); loadExtras(); loadPins(); loadCatalog(); loadDocTotal(); loadEntries('', '');
  }, []);

  const saveSynonym = async () => {
    if (!synTerm.trim() || !synList.trim()) { toast('请填写主词和同义词', 'error'); return; }
    try {
      await api.post('/api/search/synonyms', { term: synTerm, synonyms: synList });
      toast('同义词已保存，搜索已生效');
      setSynTerm(''); setSynList('');
      loadSynonyms();
    } catch (e: any) { toast(e.message || '保存失败', 'error'); }
  };

  const removeSynonym = async (id: number) => {
    try { await api.del(`/api/search/synonyms/${id}`); toast('同义词已删除'); loadSynonyms(); }
    catch (e: any) { toast(e.message || '删除失败', 'error'); }
  };

  const saveExtra = async () => {
    if (!exTitle.trim() || !exUrl.trim()) { toast('请填写标题和链接', 'error'); return; }
    try {
      await api.post('/api/search/extras', { title: exTitle, url: exUrl, category: exCategory, description: exDesc, tags: exTags });
      toast('自定义收录已保存，已进入搜索索引');
      setExTitle(''); setExUrl(''); setExCategory(''); setExDesc(''); setExTags('');
      loadExtras(); loadCatalog(); loadEntries();
    } catch (e: any) { toast(e.message || '保存失败', 'error'); }
  };

  const removeExtra = async (id: string) => {
    try { await api.del(`/api/search/extras/${id}`); toast('自定义收录已删除'); loadExtras(); loadCatalog(); loadEntries(); }
    catch (e: any) { toast(e.message || '删除失败', 'error'); }
  };

  const savePin = async () => {
    if (!pinQuery.trim() || !pinTitle.trim() || !pinUrl.trim()) { toast('请填写查询词、标题和链接', 'error'); return; }
    try {
      await api.post('/api/search/pins', { query: pinQuery, title: pinTitle, url: pinUrl, description: pinDesc, position: Number(pinPos) || 0 });
      toast('置顶结果已保存');
      setPinQuery(''); setPinTitle(''); setPinUrl(''); setPinDesc(''); setPinPos('0');
      loadPins();
    } catch (e: any) { toast(e.message || '保存失败', 'error'); }
  };

  const removePin = async (id: number) => {
    try { await api.del(`/api/search/pins/${id}`); toast('置顶结果已删除'); loadPins(); }
    catch (e: any) { toast(e.message || '删除失败', 'error'); }
  };

  const reindex = async () => {
    try {
      const res = await api.post<any>('/api/catalog/reindex');
      setCatalog(res);
      toast(`索引已重建，共 ${res.stats?.total_entries ?? 0} 条`);
      loadEntries();
    } catch (e: any) { toast(e.message || '重建失败', 'error'); }
  };

  const fillExtraFromQuery = (q: string) => {
    setTab('extras');
    setExTitle(q);
    setExCategory('搜索补录');
    setExDesc(`来自零结果搜索词「${q}」的补充收录`);
    setExUrl('https://');
  };

  return (
    <>
      <div className="card card-pad">
        <div className="card-title"><BarChart3 size={16} /> 搜索运营 <span className="sub">搜索分析 · 零结果词 · 同义词 · 自定义收录 · 置顶结果 · 收录索引</span></div>
        <div className="section-desc">记录每次搜索与点击，帮助管理员发现零结果需求；通过同义词扩展、自定义外部收录、查询置顶和索引重建，让「啥都可以搜、搜到即直达」持续可运营。</div>
        <div className="tabs">
          {TABS.map((t) => <button key={t.id} className={`tab ${tab === t.id ? 'active' : ''}`} onClick={() => setTab(t.id)}>{t.label}</button>)}
        </div>

        {tab === 'analytics' && (
          <>
            <div className="stat-grid">
              <div className="stat-card"><div className="label"><Search size={13} /> 搜索次数</div><div className="value">{analytics?.total_searches ?? 0}</div><div className="hint">近 {analytics?.days ?? 7} 天</div></div>
              <div className="stat-card"><div className="label"><Tags size={13} /> 独立查询词</div><div className="value">{analytics?.unique_queries ?? 0}</div><div className="hint">去重后的搜索词</div></div>
              <div className="stat-card"><div className="label"><Database size={13} /> 零结果率</div><div className="value">{analytics?.zero_result_rate ?? 0}<small>%</small></div><div className="hint">{analytics?.zero_result_searches ?? 0} 次无结果</div></div>
              <div className="stat-card"><div className="label"><Link2 size={13} /> 点击 / CTR</div><div className="value">{analytics?.clicks ?? 0}<small>次 · {analytics?.ctr ?? 0}%</small></div><div className="hint">结果直达点击</div></div>
              <div className="stat-card"><div className="label"><BarChart3 size={13} /> 平均耗时</div><div className="value">{analytics?.avg_took_ms ?? 0}<small>ms</small></div><div className="hint">多引擎融合检索</div></div>
            </div>
            <div className="split-2" style={{ marginTop: 14 }}>
              <div>
                <div className="card-title">高频搜索词 <span className="sub">Top 12</span></div>
                <div className="table-wrap">
                  <table className="data-table">
                    <thead><tr><th>搜索词</th><th>次数</th><th>零结果</th><th>点击</th></tr></thead>
                    <tbody>
                      {(analytics?.top_queries || []).map((q: any) => (
                        <tr key={q.query}><td>{q.query}</td><td>{q.count}</td><td>{q.zero_count}</td><td>{q.clicks}</td></tr>
                      ))}
                      {(!analytics?.top_queries || analytics.top_queries.length === 0) && <tr><td colSpan={4} className="empty">暂无搜索记录，去通用搜索页搜几次试试。</td></tr>}
                    </tbody>
                  </table>
                </div>
              </div>
              <div>
                <div className="card-title">零结果搜索词 <span className="sub">优先补充收录</span></div>
                <div className="table-wrap">
                  <table className="data-table">
                    <thead><tr><th>搜索词</th><th>次数</th><th>最近时间</th><th>操作</th></tr></thead>
                    <tbody>
                      {(analytics?.zero_result_queries || []).map((q: any) => (
                        <tr key={q.query}>
                          <td>{q.query}</td><td>{q.count}</td><td className="small muted">{formatTime(q.last_at)}</td>
                          <td><button className="btn sm" onClick={() => fillExtraFromQuery(q.query)}>补收录</button></td>
                        </tr>
                      ))}
                      {(!analytics?.zero_result_queries || analytics.zero_result_queries.length === 0) && <tr><td colSpan={4} className="empty">暂无零结果搜索词。</td></tr>}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
            <div className="split-2" style={{ marginTop: 14 }}>
              <div>
                <div className="card-title">热门点击结果 <span className="sub">Top 12</span></div>
                <div className="table-wrap">
                  <table className="data-table">
                    <thead><tr><th>标题</th><th>类型</th><th>次数</th></tr></thead>
                    <tbody>
                      {(analytics?.top_clicked || []).map((x: any, i: number) => (
                        <tr key={`${x.title}-${i}`}><td>{x.title}</td><td>{x.kind}</td><td>{x.count}</td></tr>
                      ))}
                      {(!analytics?.top_clicked || analytics.top_clicked.length === 0) && <tr><td colSpan={3} className="empty">暂无点击记录。</td></tr>}
                    </tbody>
                  </table>
                </div>
              </div>
              <div>
                <div className="card-title">最近搜索 <span className="sub">最近 20 条</span></div>
                <div className="table-wrap">
                  <table className="data-table">
                    <thead><tr><th>时间</th><th>搜索词</th><th>结果数</th><th>耗时</th></tr></thead>
                    <tbody>
                      {(analytics?.recent || []).map((r: any, i: number) => (
                        <tr key={i}><td className="small muted">{formatTime(r.created_at)}</td><td>{r.query}</td><td>{r.result_count}</td><td>{r.took_ms} ms</td></tr>
                      ))}
                      {(!analytics?.recent || analytics.recent.length === 0) && <tr><td colSpan={4} className="empty">暂无记录。</td></tr>}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </>
        )}

        {tab === 'synonyms' && (
          <>
            <div className="form-grid">
              <Field label="主词"><input className="input" value={synTerm} onChange={(e) => setSynTerm(e.target.value)} placeholder="例如：医院" /></Field>
              <Field label="同义词（逗号/顿号分隔）"><input className="input" value={synList} onChange={(e) => setSynList(e.target.value)} placeholder="医疗机构, 卫生院" /></Field>
            </div>
            <div className="row" style={{ marginTop: 10 }}><button className="btn primary" onClick={saveSynonym}><Plus size={14} /> 保存同义词</button></div>
            <div className="table-wrap" style={{ marginTop: 14 }}>
              <table className="data-table">
                <thead><tr><th>主词</th><th>同义词</th><th>状态</th><th>创建时间</th><th>操作</th></tr></thead>
                <tbody>
                  {synonyms.map((s) => (
                    <tr key={s.id}><td><strong>{s.term}</strong></td><td>{(s.synonyms || []).join('、')}</td><td><span className={`tag ${s.enabled ? 'green' : 'gray'}`}>{s.enabled ? '启用' : '停用'}</span></td><td className="small muted">{formatTime(s.created_at)}</td><td><button className="btn sm ghost" onClick={() => removeSynonym(s.id)} title="删除同义词" aria-label="删除同义词"><Trash2 size={13} /></button></td></tr>
                  ))}
                  {synonyms.length === 0 && <tr><td colSpan={5} className="empty">还没有同义词，添加后搜索会自动扩展召回。</td></tr>}
                </tbody>
              </table>
            </div>
          </>
        )}

        {tab === 'extras' && (
          <>
            <div className="form-grid">
              <Field label="标题"><input className="input" value={exTitle} onChange={(e) => setExTitle(e.target.value)} placeholder="例如：陕西省医保局" /></Field>
              <Field label="链接（http/https）"><input className="input" value={exUrl} onChange={(e) => setExUrl(e.target.value)} placeholder="https://..." /></Field>
              <Field label="分类"><input className="input" value={exCategory} onChange={(e) => setExCategory(e.target.value)} placeholder="医疗健康" /></Field>
              <Field label="标签（逗号分隔）"><input className="input" value={exTags} onChange={(e) => setExTags(e.target.value)} placeholder="医保,政策" /></Field>
              <Field label="描述" full><input className="input" value={exDesc} onChange={(e) => setExDesc(e.target.value)} placeholder="一句话说明这个来源能查什么" /></Field>
            </div>
            <div className="row" style={{ marginTop: 10 }}><button className="btn primary" onClick={saveExtra}><Plus size={14} /> 保存自定义收录</button></div>
            <div className="table-wrap" style={{ marginTop: 14 }}>
              <table className="data-table">
                <thead><tr><th>标题</th><th>分类</th><th>链接</th><th>标签</th><th>操作</th></tr></thead>
                <tbody>
                  {extras.map((x) => (
                    <tr key={x.id}><td><strong>{x.title}</strong><div className="small muted">{x.description}</div></td><td>{x.category}</td><td className="small"><a href={x.url} target="_blank" rel="noreferrer">{x.url}</a></td><td>{(x.tags || []).join('、')}</td><td><button className="btn sm ghost" onClick={() => removeExtra(x.id)} title="删除自定义收录" aria-label="删除自定义收录"><Trash2 size={13} /></button></td></tr>
                  ))}
                  {extras.length === 0 && <tr><td colSpan={5} className="empty">还没有自定义收录，添加后会自动进入外部收录与搜索索引。</td></tr>}
                </tbody>
              </table>
            </div>
          </>
        )}

        {tab === 'pins' && (
          <>
            <div className="form-grid">
              <Field label="查询词"><input className="input" value={pinQuery} onChange={(e) => setPinQuery(e.target.value)} placeholder="例如：医保" /></Field>
              <Field label="置顶标题"><input className="input" value={pinTitle} onChange={(e) => setPinTitle(e.target.value)} placeholder="例如：国家医保局官网" /></Field>
              <Field label="链接（http/https 或站内路径）"><input className="input" value={pinUrl} onChange={(e) => setPinUrl(e.target.value)} placeholder="https://... 或 /#/scenarios" /></Field>
              <Field label="排序（越小越靠前）"><input className="input" value={pinPos} onChange={(e) => setPinPos(e.target.value)} placeholder="0" /></Field>
              <Field label="描述" full><input className="input" value={pinDesc} onChange={(e) => setPinDesc(e.target.value)} placeholder="置顶原因或说明" /></Field>
            </div>
            <div className="row" style={{ marginTop: 10 }}><button className="btn primary" onClick={savePin}><Pin size={14} /> 保存置顶结果</button></div>
            <div className="table-wrap" style={{ marginTop: 14 }}>
              <table className="data-table">
                <thead><tr><th>查询词</th><th>置顶标题</th><th>链接</th><th>排序</th><th>操作</th></tr></thead>
                <tbody>
                  {pins.map((p) => (
                    <tr key={p.id}><td><strong>{p.query}</strong></td><td>{p.title}<div className="small muted">{p.description}</div></td><td className="small">{p.url}</td><td>{p.position}</td><td><button className="btn sm ghost" onClick={() => removePin(p.id)} title="删除置顶结果" aria-label="删除置顶结果"><Trash2 size={13} /></button></td></tr>
                  ))}
                  {pins.length === 0 && <tr><td colSpan={5} className="empty">还没有置顶结果，配置后命中查询词的结果会排在第一位。</td></tr>}
                </tbody>
              </table>
            </div>
          </>
        )}

        {tab === 'catalog' && (
          <>
            <div className="row" style={{ flexWrap: 'wrap', gap: 8 }}>
              <select className="select" aria-label="按类型筛选收录" style={{ width: 150 }} value={entryKind} onChange={(e) => { setEntryKind(e.target.value); loadEntries(e.target.value, entryQ); }}>
                <option value="">全部类型</option>
                {(catalog?.kinds || []).map((k: any) => <option key={k.id} value={k.id}>{k.label}（{k.count}）</option>)}
              </select>
              <input className="input" aria-label="按标题标签摘要筛选收录" style={{ width: 240 }} value={entryQ} onChange={(e) => setEntryQ(e.target.value)} placeholder="按标题/标签/摘要筛选" onKeyDown={(e) => { if (e.key === 'Enter') loadEntries(entryKind, entryQ); }} />
              <button className="btn" onClick={() => loadEntries(entryKind, entryQ)}><Search size={14} /> 查询</button>
              <button className="btn ghost" onClick={reindex}><RefreshCw size={14} /> 重建索引</button>
              <span className="small muted" style={{ alignSelf: 'center' }}>共 {entryTotal} 条 · 总收录 {catalog?.stats?.total_entries ?? '—'} 条 · 文档 {docTotal} 篇</span>
            </div>
            <div className="table-wrap" style={{ marginTop: 14 }}>
              <table className="data-table">
                <thead><tr><th>类型</th><th>标题</th><th>场景/分类</th><th>直达链接</th><th>动作</th></tr></thead>
                <tbody>
                  {entries.map((e) => (
                    <tr key={e.id}>
                      <td><span className={`search-kind-badge kind-${e.kind}`}>{e.kind_label}</span></td>
                      <td><strong>{e.title}</strong><div className="small muted">{String(e.snippet || '').slice(0, 80)}</div></td>
                      <td>{e.scenario || e.category || '—'}</td>
                      <td className="small" style={{ maxWidth: 260, wordBreak: 'break-all' }}>{e.link}</td>
                      <td>{e.action}</td>
                    </tr>
                  ))}
                  {entries.length === 0 && <tr><td colSpan={5} className="empty">没有匹配的收录条目。</td></tr>}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </>
  );
}
