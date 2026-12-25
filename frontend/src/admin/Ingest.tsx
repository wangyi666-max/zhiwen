import { useState } from 'react';
import { Database, FileUp, Sparkles } from 'lucide-react';
import { api } from '../api';
import { Field, toast } from '../components/ui';

export default function Ingest({ onJump }: { onJump?: (section: string) => void }) {
  const [name, setName] = useState('');
  const [tableName, setTableName] = useState('');
  const [content, setContent] = useState('');
  const [format, setFormat] = useState('auto');
  const [activate, setActivate] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any>(null);

  const onFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    if (!name) setName(f.name.replace(/\.[^.]+$/, ''));
    if (f.name.toLowerCase().endsWith('.json')) setFormat('json');
    else if (f.name.toLowerCase().endsWith('.csv')) setFormat('csv');
    const reader = new FileReader();
    reader.onload = () => setContent(String(reader.result || ''));
    reader.readAsText(f, 'utf-8');
  };

  const doIngest = async () => {
    if (!content.trim()) { toast('请先选择或粘贴 CSV / JSON 数据', 'error'); return; }
    setBusy(true);
    try {
      const res = await api.post<any>('/api/datasources/ingest', {
        name: name || '上传数据业务包', content, format, table_name: tableName || undefined, activate,
      });
      setResult(res);
      toast(`已生成业务配置包「${res.pack?.name || res.pack_id}」`);
    } catch (e: any) { toast(e.message || '数据接入失败', 'error'); } finally { setBusy(false); }
  };

  return (
    <>
      <div className="card card-pad">
        <div className="card-title"><FileUp size={16} /> 数据接入 <span className="sub">上传 CSV / JSON，自动建表并生成可编辑的业务配置包</span></div>
        <div className="section-desc">不需要写代码：系统会推断字段类型，自动生成记录数/数值合计/平均值指标、分类维度、实体、子模块与首页示例；生成后可在「业务配置包」继续调整口径、权限与路由。</div>
        <div className="form-grid">
          <Field label="业务名称">
            <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="例如：门店巡检数据" />
          </Field>
          <Field label="数据表名（可选）">
            <input className="input" value={tableName} onChange={(e) => setTableName(e.target.value)} placeholder="默认 data" />
          </Field>
          <Field label="格式">
            <select className="select" value={format} onChange={(e) => setFormat(e.target.value)}>
              <option value="auto">自动识别</option><option value="csv">CSV</option><option value="json">JSON</option>
            </select>
          </Field>
          <Field label="生成后立即启用">
            <select className="select" value={activate ? '1' : '0'} onChange={(e) => setActivate(e.target.value === '1')}>
              <option value="0">否，保存为草稿</option><option value="1">是，切换为当前业务频道</option>
            </select>
          </Field>
          <Field label="选择 CSV / JSON 文件" full>
            <input type="file" accept=".csv,.json,text/csv,application/json" onChange={onFile} />
          </Field>
          <Field label="或粘贴数据内容" full hint="CSV 第一行为表头；JSON 支持对象数组或 {columns, rows}">
            <textarea className="textarea" style={{ minHeight: 180 }} value={content} onChange={(e) => setContent(e.target.value)} placeholder="region,amount,order_date&#10;西安,100,2026-01-05&#10;宝鸡,200,2026-01-06" />
          </Field>
        </div>
        <div className="row" style={{ marginTop: 12 }}>
          <button className="btn primary" onClick={doIngest} disabled={busy || !content.trim()}><Sparkles size={14} /> {busy ? '生成中…' : '生成业务配置包'}</button>
        </div>
      </div>

      {result && (
        <div className="card card-pad">
          <div className="card-title"><Database size={16} /> 接入结果 <span className="sub">配置包 {result.pack_id}</span></div>
          <div className="row" style={{ marginBottom: 10 }}>
            <span className="tag green">数据源 {result.datasource_id}</span>
            <span className="tag indigo">{result.row_count} 行</span>
            <span className="tag gray">{result.columns?.length || 0} 列</span>
            {onJump && <button className="btn sm" onClick={() => onJump('packs')}>查看业务配置包</button>}
          </div>
          <div className="table-wrap" style={{ marginBottom: 12 }}>
            <table className="data-table">
              <thead><tr><th>原始列名</th><th>存储列名</th><th>推断类型</th></tr></thead>
              <tbody>{(result.columns || []).map((c: any) => <tr key={c.name}><td>{c.name}</td><td className="mono">{c.safe_name}</td><td>{c.type}</td></tr>)}</tbody>
            </table>
          </div>
          <div className="card-title">数据预览（前 5 行）</div>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr>{(result.columns || []).map((c: any) => <th key={c.name}>{c.name}</th>)}</tr></thead>
              <tbody>{(result.preview || []).map((row: any, i: number) => <tr key={i}>{(result.columns || []).map((c: any) => <td key={c.name}>{row[c.name] ?? '—'}</td>)}</tr>)}</tbody>
            </table>
          </div>
          <div className="small muted" style={{ marginTop: 10 }}>已自动生成指标：{(result.pack?.metrics || []).map((m: any) => m.name).join('、')}；维度：{(result.pack?.dimensions || []).map((d: any) => d.name).join('、') || '无'}。</div>
        </div>
      )}
    </>
  );
}
