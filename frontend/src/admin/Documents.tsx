import { useEffect, useState } from 'react';
import { Database, FileText, FileUp, RefreshCw, Trash2 } from 'lucide-react';
import { api, formatTime } from '../api';
import { Field, toast } from '../components/ui';

type DocItem = {
  id: string; title: string; filename: string; category: string; tags: string[];
  size: number; char_count: number; chunk_count: number; created_at: string; snippet?: string;
};

export default function Documents() {
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState('通用文档');
  const [tags, setTags] = useState('');
  const [content, setContent] = useState('');
  const [fileData, setFileData] = useState<{ name: string; type: string; base64: string; size: number } | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = () => {
    setLoading(true);
    api.get<any>('/api/documents?limit=200')
      .then((data) => { setDocs(data.documents || []); setTotal(data.total || 0); })
      .catch((e: any) => toast(e.message || '加载文档失败', 'error'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { refresh(); }, []);

  const onFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) { toast('文件超过 5 MB 限制', 'error'); return; }
    if (!title) setTitle(f.name.replace(/\.[^.]+$/, ''));
    const reader = new FileReader();
    reader.onload = () => setFileData({ name: f.name, type: f.type || '', base64: String(reader.result || ''), size: f.size });
    reader.onerror = () => toast('读取文件失败', 'error');
    reader.readAsDataURL(f);
  };

  const upload = async () => {
    if (!fileData && !content.trim()) { toast('请选择文件或粘贴文档内容', 'error'); return; }
    setBusy(true);
    try {
      const payload: any = {
        title: title || (fileData ? fileData.name.replace(/\.[^.]+$/, '') : '粘贴文档'),
        category, tags,
      };
      if (fileData) {
        payload.filename = fileData.name;
        payload.content_type = fileData.type;
        payload.content_base64 = fileData.base64;
      } else {
        payload.filename = 'pasted.txt';
        payload.content_type = 'text/plain';
        payload.content = content;
      }
      const res = await api.post<any>('/api/documents', payload);
      toast(`已收录文档「${res.title}」，共 ${res.chunk_count} 个片段`);
      setTitle(''); setTags(''); setContent(''); setFileData(null);
      const input = document.querySelector<HTMLInputElement>('.doc-file-input');
      if (input) input.value = '';
      refresh();
    } catch (e: any) { toast(e.message || '文档收录失败', 'error'); } finally { setBusy(false); }
  };

  const remove = async (doc: DocItem) => {
    if (!window.confirm(`确定删除文档「${doc.title}」？删除后将从收录索引移除。`)) return;
    try {
      await api.del(`/api/documents/${doc.id}`);
      toast('文档已删除');
      refresh();
    } catch (e: any) { toast(e.message || '删除失败', 'error'); }
  };

  const totalChars = docs.reduce((sum, d) => sum + (d.char_count || 0), 0);
  const totalChunks = docs.reduce((sum, d) => sum + (d.chunk_count || 0), 0);

  return (
    <>
      <div className="card card-pad">
        <div className="card-title"><FileUp size={16} /> 文档知识库 <span className="sub">上传文档自动切片进入收录索引，可被通用搜索与知识引擎检索并直达原文</span></div>
        <div className="section-desc">支持 TXT / Markdown / HTML / CSV / JSON / DOCX / PDF，单文件不超过 5 MB；上传后自动提取文本、按片段建立索引，搜索结果点击即可打开文档并高亮命中片段。</div>
        <div className="form-grid">
          <Field label="文档标题">
            <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="例如：门诊业务口径手册" />
          </Field>
          <Field label="分类">
            <input className="input" value={category} onChange={(e) => setCategory(e.target.value)} placeholder="通用文档" />
          </Field>
          <Field label="标签（逗号分隔）">
            <input className="input" value={tags} onChange={(e) => setTags(e.target.value)} placeholder="口径,手册,医疗" />
          </Field>
          <Field label="选择文件">
            <input className="doc-file-input" type="file" accept=".txt,.md,.markdown,.html,.htm,.csv,.json,.docx,.pdf" onChange={onFile} />
          </Field>
          <Field label="或粘贴文本内容" full hint="适合快速录入制度、口径、FAQ 或会议纪要">
            <textarea className="textarea" style={{ minHeight: 150 }} value={content} onChange={(e) => setContent(e.target.value)} placeholder="粘贴文档正文…" />
          </Field>
        </div>
        {fileData && <div className="small muted" style={{ marginTop: 8 }}>已选择文件：{fileData.name}（{(fileData.size / 1024).toFixed(1)} KB）</div>}
        <div className="row" style={{ marginTop: 12 }}>
          <button className="btn primary" onClick={upload} disabled={busy || (!fileData && !content.trim())}><FileUp size={14} /> {busy ? '解析收录中…' : '上传并收录'}</button>
          <button className="btn ghost" onClick={refresh}><RefreshCw size={14} /> 刷新列表</button>
        </div>
      </div>

      <div className="stat-grid">
        <div className="stat-card"><div className="label"><FileText size={13} /> 文档数</div><div className="value">{total}</div><div className="hint">当前租户已收录</div></div>
        <div className="stat-card"><div className="label"><Database size={13} /> 索引片段</div><div className="value">{totalChunks}</div><div className="hint">每个片段可独立命中</div></div>
        <div className="stat-card"><div className="label"><FileText size={13} /> 总字数</div><div className="value">{totalChars.toLocaleString('zh-CN')}</div><div className="hint">已提取文本</div></div>
      </div>

      <div className="card card-pad">
        <div className="card-title"><FileText size={16} /> 已收录文档 <span className="sub">共 {total} 篇</span></div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>标题</th><th>分类</th><th>文件</th><th>字数</th><th>片段</th><th>收录时间</th><th>操作</th></tr></thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id}>
                  <td><strong>{d.title}</strong>{d.tags?.length > 0 && <div className="small muted">{d.tags.join(' · ')}</div>}</td>
                  <td>{d.category}</td>
                  <td className="small">{d.filename || '—'}</td>
                  <td>{d.char_count}</td>
                  <td>{d.chunk_count}</td>
                  <td className="small muted">{formatTime(d.created_at)}</td>
                  <td>
                    <div className="row" style={{ gap: 6 }}>
                      <button className="btn sm" onClick={() => window.open(`/#/doc/${d.id}`, '_blank', 'noopener')}>查看</button>
                      <button className="btn sm ghost" onClick={() => remove(d)} title="删除文档" aria-label={`删除文档：${d.title}`}><Trash2 size={13} /></button>
                    </div>
                  </td>
                </tr>
              ))}
              {!loading && docs.length === 0 && <tr><td colSpan={7} className="empty">还没有文档，上传第一篇文档或粘贴文本开始构建知识库。</td></tr>}
              {loading && <tr><td colSpan={7} className="empty">加载中…</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
