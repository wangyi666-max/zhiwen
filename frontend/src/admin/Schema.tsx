import { useEffect, useState } from 'react';
import { Database, Edit3, KeyRound, Table2 } from 'lucide-react';
import { api } from '../api';
import { Field, Modal, toast } from '../components/ui';

export default function Schema({ packId }: { packId: string }) {
  const [data, setData] = useState<any>(null);
  const [tableEdit, setTableEdit] = useState<any>(null);
  const [colEdit, setColEdit] = useState<any>(null);

  const load = () => api.get<any>(`/api/packs/${packId}/schema`).then(setData).catch((e) => toast(e.message, 'error'));
  useEffect(() => {
    load();
  }, [packId]);

  const saveTable = async () => {
    try {
      await api.put(`/api/packs/${packId}/tables/${tableEdit.table_name}`, { description: tableEdit.description, aliases: tableEdit.aliases });
      toast('表注释已保存');
      setTableEdit(null);
      load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };

  const saveColumn = async () => {
    try {
      await api.put(`/api/packs/${packId}/columns/${colEdit.table_name}/${colEdit.name}`, { description: colEdit.description, aliases: colEdit.aliases });
      toast('字段注释已保存，将用于大模型提示词与知识库');
      setColEdit(null);
      load();
    } catch (e: any) {
      toast(e.message, 'error');
    }
  };

  if (!data) return <div className="card card-pad">加载中…</div>;
  return (
    <>
      <div className="card card-pad">
        <div className="card-title"><Database size={16} /> 数据源与数据字典 <span className="sub">{data.datasource.name}</span></div>
        <div className="section-desc">
          表注释与字段注释会写入大模型提示词与术语知识，帮助受控 Text2SQL 正确理解字段含义；修改后立即生效。当前数据源：{data.datasource.kind} · {data.datasource.location}
        </div>
      </div>
      {data.tables.map((t: any) => (
        <div className="card card-pad" key={t.table_name}>
          <div className="row" style={{ marginBottom: 8 }}>
            <Table2 size={16} color="#2563eb" />
            <strong className="mono">{t.table_name}</strong>
            <span className="tag gray">{t.row_count.toLocaleString()} 行</span>
            <span className="grow muted small">{t.description}</span>
            <button className="btn sm" onClick={() => setTableEdit({ ...t })}><Edit3 size={12} /> 编辑表注释</button>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>字段</th><th>类型</th><th>样例值</th><th>业务含义 / 注释</th><th>别名</th><th></th></tr></thead>
              <tbody>
                {t.columns.map((c: any) => (
                  <tr key={c.name}>
                    <td className="mono">{c.pk && <KeyRound size={12} color="#d97706" style={{ verticalAlign: -2, marginRight: 4 }} />}{c.name}</td>
                    <td className="small muted">{c.type}</td>
                    <td className="small muted">{c.sample_values.slice(0, 4).join('、') || '—'}</td>
                    <td>{c.description || <span className="muted small">未填写</span>}</td>
                    <td className="small">{(c.aliases || []).join('、') || '—'}</td>
                    <td><button className="btn sm ghost" onClick={() => setColEdit({ ...c, table_name: t.table_name })} title="编辑字段注释" aria-label="编辑字段注释"><Edit3 size={12} /></button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}

      {tableEdit && (
        <Modal title={`编辑表注释 · ${tableEdit.table_name}`} onClose={() => setTableEdit(null)} footer={<><button className="btn" onClick={() => setTableEdit(null)}>取消</button><button className="btn primary" onClick={saveTable}>保存</button></>}>
          <div className="form-grid">
            <Field label="表业务含义" full>
              <textarea className="textarea plain" value={tableEdit.description} onChange={(e) => setTableEdit({ ...tableEdit, description: e.target.value })} />
            </Field>
            <Field label="别名（逗号分隔）" full>
              <input className="input" value={(tableEdit.aliases || []).join('，')} onChange={(e) => setTableEdit({ ...tableEdit, aliases: e.target.value.split(/[，,]/).map((s: string) => s.trim()).filter(Boolean) })} />
            </Field>
          </div>
        </Modal>
      )}
      {colEdit && (
        <Modal title={`编辑字段注释 · ${colEdit.table_name}.${colEdit.name}`} onClose={() => setColEdit(null)} footer={<><button className="btn" onClick={() => setColEdit(null)}>取消</button><button className="btn primary" onClick={saveColumn}>保存</button></>}>
          <div className="form-grid">
            <Field label="业务含义 / 口径说明" full>
              <textarea className="textarea plain" value={colEdit.description} onChange={(e) => setColEdit({ ...colEdit, description: e.target.value })} />
            </Field>
            <Field label="别名 / 同义词（逗号分隔）" full>
              <input className="input" value={(colEdit.aliases || []).join('，')} onChange={(e) => setColEdit({ ...colEdit, aliases: e.target.value.split(/[，,]/).map((s: string) => s.trim()).filter(Boolean) })} />
            </Field>
          </div>
        </Modal>
      )}
    </>
  );
}
