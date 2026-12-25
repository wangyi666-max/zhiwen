import { useEffect, useState } from 'react';
import { ArrowLeft, Boxes, Database, ExternalLink } from 'lucide-react';
import { api } from '../api';

export default function GenericSubModulePage({
  submoduleId,
  entityId,
  onBack,
}: {
  submoduleId: string;
  entityId: string;
  onBack: () => void;
}) {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    setData(null);
    setError('');
    api.get<any>(`/api/submodules/${encodeURIComponent(submoduleId)}/${encodeURIComponent(entityId)}`)
      .then(setData)
      .catch((e) => setError(e.message || '加载子模块失败'));
  }, [submoduleId, entityId]);

  if (error) return <div className="card card-pad">{error}</div>;
  if (!data) return <div className="card card-pad">正在加载子模块…</div>;

  const sub = data.submodule || {};
  const ent = data.entity;
  const url = (sub.url_template || sub.route || '').replace('{id}', encodeURIComponent(entityId));

  if (sub.type === 'iframe' || sub.type === 'external') {
    return (
      <div className="sub-page fade-up">
        <div className="sub-hero">
          <Boxes size={34} color="#a5b4fc" />
          <div>
            <div className="plate" style={{ fontSize: 22 }}>{sub.name || submoduleId}</div>
            <div className="sub">{sub.description || '配置化子模块'}</div>
          </div>
          <div className="back"><button className="btn" onClick={onBack}><ArrowLeft size={14} /> 返回问数</button></div>
        </div>
        <div className="card card-pad">
          {sub.type === 'iframe' ? (
            <iframe title={sub.name || submoduleId} src={url} style={{ width: '100%', height: 640, border: '1px solid var(--border)', borderRadius: 10 }} />
          ) : (
            <div>
              <p className="section-desc">该子模块为外部系统入口，点击下方按钮打开。</p>
              <a className="btn primary" href={url} target="_blank" rel="noreferrer"><ExternalLink size={14} /> 打开 {sub.name || submoduleId}</a>
            </div>
          )}
        </div>
      </div>
    );
  }

  if (!ent) return <div className="card card-pad">该子模块没有可展示的实体数据。</div>;
  return (
    <div className="sub-page fade-up">
      <div className="sub-hero">
        <Boxes size={34} color="#a5b4fc" />
        <div>
          <div className="plate" style={{ fontSize: 22 }}>{ent.label}</div>
          <div className="sub">{ent.name} · {sub.name || submoduleId}（由配置化子模块渲染）</div>
        </div>
        <div className="back"><button className="btn" onClick={onBack}><ArrowLeft size={14} /> 返回问数</button></div>
      </div>
      <div className="card card-pad">
        <div className="card-title"><Database size={15} /> 档案信息</div>
        {ent.description && <div className="section-desc">{ent.description}</div>}
        <div className="kv">
          {(ent.fields || []).map((f: any, i: number) => (
            <div key={`${f.column}-${i}`} style={{ display: 'contents' }}>
              <div className="k">{f.label}</div><div>{f.value ?? '—'}</div>
            </div>
          ))}
        </div>
      </div>
      {(data.related || []).map((rel: any, idx: number) => (
        <div className="card card-pad" key={`${rel.table}-${idx}`}>
          <div className="card-title"><Database size={15} /> {rel.label}</div>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr>{(rel.columns || []).map((c: any) => <th key={c.column}>{c.label}</th>)}</tr></thead>
              <tbody>
                {(rel.rows || []).map((row: any, ri: number) => (
                  <tr key={ri}>{(rel.columns || []).map((c: any) => <td key={c.column}>{row[c.column] ?? '—'}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  );
}
