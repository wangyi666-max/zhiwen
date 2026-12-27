import { useEffect, useState } from 'react';
import { CheckCircle2, Download, History, Package, RotateCcw, ShieldCheck, Upload } from 'lucide-react';
import { api, downloadJson, formatTime } from '../api';
import type { PackMeta } from '../types';
import { Field, Modal, toast } from '../components/ui';

export default function Packs() {
  const [packs, setPacks] = useState<PackMeta[]>([]);
  const [snapshots, setSnapshots] = useState<any[]>([]);
  const [importOpen, setImportOpen] = useState(false);
  const [importText, setImportText] = useState('');
  const [importName, setImportName] = useState('');
  const [activateOnImport, setActivateOnImport] = useState(true);
  const [snapNote, setSnapNote] = useState('');
  const [issues, setIssues] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const active = packs.find((p) => p.is_active);

  const load = async () => {
    const list = await api.get<PackMeta[]>('/api/packs');
    setPacks(list);
    const act = list.find((p) => p.is_active);
    if (act) setSnapshots(await api.get<any[]>(`/api/packs/${act.id}/snapshots`));
  };
  useEffect(() => {
    load().catch(() => {});
  }, []);

  const doExport = async (p: PackMeta) => {
    try {
      const data = await api.get<any>(`/api/packs/${p.id}/export`);
      downloadJson(`${p.name}-v${p.version}.json`, data);
      toast('配置包已导出为 JSON');
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };

  const doValidate = async () => {
    if (!active) return;
    try {
      const res = await api.post<any>(`/api/packs/${active.id}/validate`);
      setIssues(res.issues);
      toast(res.ok ? '配置体检通过' : '配置体检发现问题', res.ok ? 'info' : 'error');
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };

  const doImport = async () => {
    let parsed: any;
    try {
      parsed = JSON.parse(importText);
    } catch {
      toast('JSON 解析失败，请检查格式', 'error');
      return;
    }
    setBusy(true);
    try {
      const res = await api.post<any>('/api/packs/import', { pack: parsed, activate: activateOnImport, name: importName || undefined });
      toast('配置包导入成功' + (res.issues?.warnings?.length ? `（${res.issues.warnings.length} 条提示）` : ''));
      setImportOpen(false);
      setImportText('');
      setImportName('');
      await load();
    } catch (e: any) {
      toast(e.message || '导入失败', 'error');
    } finally {
      setBusy(false);
    }
  };

  const doActivate = async (p: PackMeta) => {
    try {
      await api.post(`/api/packs/${p.id}/activate`);
      toast(`已切换到配置包「${p.name}」`);
      await load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };

  const doSnapshot = async () => {
    if (!active) return;
    try {
      await api.post(`/api/packs/${active.id}/snapshot`, { note: snapNote || '手动快照' });
      setSnapNote('');
      toast('已创建快照');
      await load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };

  const doRestore = async (vid: number) => {
    if (!active || !confirm('确认回滚到该快照？当前配置将被覆盖。')) return;
    try {
      await api.post(`/api/packs/${active.id}/restore`, { version_id: vid });
      toast('已回滚到所选快照');
      await load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };

  const onFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    const reader = new FileReader();
    reader.onload = () => setImportText(String(reader.result || ''));
    reader.readAsText(f, 'utf-8');
  };

  return (
    <>
      <div className="card card-pad">
        <div className="card-title"><Package size={16} /> 业务配置包 <span className="sub">业务差异全部沉淀在配置包里，引擎代码保持业务无关</span></div>
        <div className="section-desc">配置包包含：指标、维度、术语规则、示例问答、业务 API、知识问答、路由策略、角色权限、表/字段注释。支持 JSON 导入导出、版本快照与回滚。</div>
        <div className="row" style={{ marginBottom: 12 }}>
          <button className="btn primary" onClick={() => setImportOpen(true)}><Upload size={14} /> 导入配置包</button>
          <button className="btn" onClick={doValidate}><ShieldCheck size={14} /> 配置体检</button>
          {active && <button className="btn" onClick={() => doExport(active)}><Download size={14} /> 导出当前配置包</button>}
        </div>
        {issues && (
          <div style={{ marginBottom: 12 }}>
            {issues.errors?.map((e: string, i: number) => <div key={i} className="tag red" style={{ display: 'block', marginBottom: 4 }}>错误：{e}</div>)}
            {issues.warnings?.map((w: string, i: number) => <div key={i} className="tag amber" style={{ display: 'block', marginBottom: 4 }}>提示：{w}</div>)}
            {!issues.errors?.length && !issues.warnings?.length && <div className="tag green"><CheckCircle2 size={12} /> 校验通过，未发现问题</div>}
          </div>
        )}
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>配置包</th><th>版本</th><th>规模</th><th>状态</th><th>更新时间</th><th>操作</th></tr></thead>
            <tbody>
              {packs.map((p) => (
                <tr key={p.id}>
                  <td><strong>{p.name}</strong><div className="small muted">{p.description}</div></td>
                  <td className="mono">v{p.version}</td>
                  <td className="small">指标 {p.metric_count} · 维度 {p.dimension_count} · 术语 {p.term_count} · 示例 {p.example_count} · API {p.api_count}</td>
                  <td>{p.is_active ? <span className="tag green">当前启用</span> : <span className="tag gray">未启用</span>}{p.is_builtin && <span className="tag indigo" style={{ marginLeft: 4 }}>内置</span>}</td>
                  <td className="small muted">{formatTime(p.updated_at)}</td>
                  <td>
                    <div className="row" style={{ gap: 6 }}>
                      {!p.is_active && <button className="btn sm" onClick={() => doActivate(p)}>启用</button>}
                      <button className="btn sm" onClick={() => doExport(p)}>导出</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {active && (
        <div className="card card-pad">
          <div className="card-title"><History size={16} /> 版本快照 <span className="sub">当前配置包：{active.name}</span></div>
          <div className="row" style={{ marginBottom: 12 }}>
            <input className="input" aria-label="快照说明" style={{ maxWidth: 320 }} placeholder="快照说明，例如：上线前基线 / 新增两客一危指标" value={snapNote} onChange={(e) => setSnapNote(e.target.value)} />
            <button className="btn primary" onClick={doSnapshot}>创建快照</button>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>ID</th><th>版本</th><th>说明</th><th>大小</th><th>时间</th><th></th></tr></thead>
              <tbody>
                {snapshots.map((s) => (
                  <tr key={s.id}>
                    <td>#{s.id}</td><td className="mono">v{s.version}</td><td>{s.note || '—'}</td><td className="small muted">{s.size} B</td><td className="small muted">{formatTime(s.created_at)}</td>
                    <td><button className="btn sm" onClick={() => doRestore(s.id)}><RotateCcw size={12} /> 回滚</button></td>
                  </tr>
                ))}
                {snapshots.length === 0 && <tr><td colSpan={6} className="empty">暂无快照</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {importOpen && (
        <Modal
          title="导入业务配置包"
          wide
          onClose={() => setImportOpen(false)}
          footer={
            <>
              <button className="btn" onClick={() => setImportOpen(false)}>取消</button>
              <button className="btn primary" onClick={doImport} disabled={busy || !importText.trim()}>{busy ? '导入中…' : '校验并导入'}</button>
            </>
          }
        >
          <div className="form-grid">
            <Field label="配置包名称（可选，默认取 JSON 中的 name）">
              <input className="input" value={importName} onChange={(e) => setImportName(e.target.value)} placeholder="例如：某保险公司问数配置包" />
            </Field>
            <Field label="导入后立即启用">
              <select className="select" value={activateOnImport ? '1' : '0'} onChange={(e) => setActivateOnImport(e.target.value === '1')}>
                <option value="1">是，切换为当前配置包</option>
                <option value="0">否，仅保存为草稿</option>
              </select>
            </Field>
            <Field label="选择 JSON 文件" full>
              <input type="file" accept=".json,application/json" onChange={onFile} />
            </Field>
            <Field label="或直接粘贴配置包 JSON" full hint="格式与「导出配置包」一致：metrics / dimensions / joins / terms / examples / apis / faqs / routing / roles / tables / columns">
              <textarea className="textarea" style={{ minHeight: 220 }} value={importText} onChange={(e) => setImportText(e.target.value)} placeholder='{"name": "我的业务配置包", "metrics": [...], "dimensions": [...], ...}' />
            </Field>
          </div>
        </Modal>
      )}
    </>
  );
}
