import { useEffect, useState } from 'react';
import { Boxes, Power, Puzzle, RefreshCw, Trash2, Upload } from 'lucide-react';
import { api, formatTime } from '../api';
import type { PluginMeta } from '../types';
import { Field, Modal, toast } from '../components/ui';

export default function Plugins() {
  const [items, setItems] = useState<PluginMeta[]>([]);
  const [schema, setSchema] = useState<any>(null);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      setItems(await api.get<PluginMeta[]>('/api/plugins'));
    } catch (e: any) { toast(e.message || '加载插件失败', 'error'); }
  };
  useEffect(() => { load(); api.get<any>('/api/plugins/schema').then(setSchema).catch(() => {}); }, []);

  const doInstall = async () => {
    let parsed: any;
    try { parsed = JSON.parse(text); } catch { toast('JSON 解析失败，请检查格式', 'error'); return; }
    setBusy(true);
    try {
      const res = await api.post<any>('/api/plugins/install', parsed);
      toast(`插件「${res.plugin?.name || parsed.id}」安装成功`);
      setOpen(false); setText('');
      await load();
    } catch (e: any) { toast(e.message || '安装失败', 'error'); } finally { setBusy(false); }
  };

  const toggle = async (p: PluginMeta) => {
    try {
      await api.post(`/api/plugins/${encodeURIComponent(p.id)}/${p.enabled ? 'disable' : 'enable'}`);
      toast(`已${p.enabled ? '停用' : '启用'}插件「${p.name}」`);
      await load();
    } catch (e: any) { toast(e.message, 'error'); }
  };

  const remove = async (p: PluginMeta) => {
    if (!confirm(`确认卸载插件「${p.name}」？其业务配置包与子模块会一并移除。`)) return;
    try {
      await api.del(`/api/plugins/${encodeURIComponent(p.id)}`);
      toast('插件已卸载');
      await load();
    } catch (e: any) { toast(e.message, 'error'); }
  };

  const reload = async () => {
    try {
      const res = await api.post<any>('/api/plugins/reload');
      setItems(res.plugins || []);
      toast(res.errors?.length ? `已重载，${res.errors.length} 个插件有错误` : '已重载 plugins/ 目录');
    } catch (e: any) { toast(e.message, 'error'); }
  };

  return (
    <>
      <div className="card card-pad">
        <div className="card-title"><Puzzle size={16} /> 插件与子模块 <span className="sub">目录插件自动发现 + 后台声明式安装；业务能力以插件方式放入，不改引擎代码</span></div>
        <div className="section-desc">插件可携带业务配置包、CSV/JSON seed 数据源、子模块声明、声明式 mock API 与闭卷基准。内置四个业务包也以插件形式登记；<code>plugins/</code> 下当前有 9 个目录插件（能源、医疗、教育、文旅、农业、物流、物业、餐饮、直播电商），共 13 个业务场景。</div>
        <div className="row" style={{ marginBottom: 12 }}>
          <button className="btn primary" onClick={() => setOpen(true)}><Upload size={14} /> 安装声明式插件</button>
          <button className="btn" onClick={reload}><RefreshCw size={14} /> 重载 plugins/ 目录</button>
          <span className="small muted">共 {items.length} 个插件</span>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>插件</th><th>来源 / 类型</th><th>业务包</th><th>子模块</th><th>状态</th><th>操作</th></tr></thead>
            <tbody>
              {items.map((p) => (
                <tr key={p.id}>
                  <td><strong>{p.name}</strong><div className="small muted mono">{p.id} · v{p.version}</div><div className="small muted">{p.description}</div></td>
                  <td><span className={`tag ${p.source === 'builtin' ? 'indigo' : 'green'}`}>{p.source === 'builtin' ? '内置' : p.source === 'directory' ? '目录插件' : '后台安装'}</span><div className="small muted">{p.kind}</div></td>
                  <td>{p.pack?.name ? <><strong>{p.pack.name}</strong><div className="small muted">{p.pack.metrics} 指标 · {p.pack.dimensions} 维度 · {p.pack.apis} API</div></> : <span className="tag red">配置包缺失</span>}</td>
                  <td>{(p.submodules || []).map((s) => <span key={s.id} className="tag gray" style={{ marginRight: 4 }}>{s.name}</span>)}{!(p.submodules || []).length && <span className="small muted">—</span>}</td>
                  <td>{p.enabled ? <span className="tag green">已启用</span> : <span className="tag gray">已停用</span>}<div className="small muted">{formatTime(p.updated_at)}</div></td>
                  <td>
                    <div className="row" style={{ gap: 6 }}>
                      <button className="btn sm" onClick={() => toggle(p)}><Power size={12} /> {p.enabled ? '停用' : '启用'}</button>
                      {p.source !== 'builtin' && <button className="btn sm" onClick={() => remove(p)}><Trash2 size={12} /> 卸载</button>}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card card-pad">
        <div className="card-title"><Boxes size={16} /> 插件清单格式（声明式）</div>
        <div className="section-desc">声明式插件只包含 JSON 与 CSV/JSON 数据，不执行任意代码；Python 入口（entry）仅支持本地 plugins/ 目录，需信任代码。</div>
        <pre className="code light" style={{ maxHeight: 360, overflow: 'auto' }}>{JSON.stringify(schema?.schema || {}, null, 2)}</pre>
      </div>

      {open && (
        <Modal title="安装声明式插件" wide onClose={() => setOpen(false)} footer={
          <>
            <button className="btn" onClick={() => setOpen(false)}>取消</button>
            <button className="btn primary" onClick={doInstall} disabled={busy || !text.trim()}>{busy ? '安装中…' : '校验并安装'}</button>
          </>
        }>
          <div className="form-grid">
            <Field label="插件 JSON（manifest + pack + seed）" full hint="可粘贴 {plugin, pack, seed} 或直接粘贴包含 pack/seed 的插件清单；格式见下方示例">
              <textarea className="textarea" style={{ minHeight: 300 }} value={text} onChange={(e) => setText(e.target.value)} placeholder={JSON.stringify(schema?.schema || {}, null, 2)} />
            </Field>
          </div>
        </Modal>
      )}
    </>
  );
}
