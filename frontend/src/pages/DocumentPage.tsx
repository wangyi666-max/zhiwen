import { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Clock, Copy, FileText, Hash, Layers } from 'lucide-react';
import { api, formatTime } from '../api';
import { toast } from '../components/ui';

function readParams() {
  const h = window.location.hash.replace(/^#/, '');
  const idx = h.indexOf('?');
  if (idx < 0) return { q: '', chunk: 0 };
  const p = new URLSearchParams(h.slice(idx + 1));
  return { q: p.get('q') || '', chunk: Number(p.get('chunk') || 0) };
}

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function highlight(text: string, query: string) {
  const tokens = query.split(/\s+/).map((t) => t.trim()).filter((t) => t.length >= 1);
  if (!tokens.length) return text;
  const re = new RegExp(`(${tokens.map(escapeRegExp).join('|')})`, 'gi');
  return text.split(re).map((part, i) => (
    tokens.some((t) => t.toLowerCase() === part.toLowerCase()) ? <mark key={i}>{part}</mark> : <span key={i}>{part}</span>
  ));
}

export default function DocumentPage({ docId, onNavigate }: { docId: string; onNavigate: (path: string) => void }) {
  const params = useMemo(readParams, [docId]);
  const [doc, setDoc] = useState<any>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true); setError('');
    api.get<any>(`/api/documents/${encodeURIComponent(docId)}`)
      .then((data) => { if (!cancelled) setDoc(data); })
      .catch((e: any) => { if (!cancelled) setError(e.message || '文档加载失败'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [docId]);

  useEffect(() => {
    if (!doc || !params.chunk) return;
    const timer = window.setTimeout(() => {
      document.getElementById(`doc-chunk-${params.chunk}`)?.scrollIntoView({ block: 'center' });
    }, 120);
    return () => window.clearTimeout(timer);
  }, [doc, params.chunk]);

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      toast('已复制文档链接');
    } catch {
      toast('复制失败，请手动复制地址栏链接', 'error');
    }
  };

  if (loading) return <div className="doc-page"><div className="card card-pad">正在加载文档…</div></div>;
  if (error || !doc) {
    return (
      <div className="doc-page">
        <div className="card card-pad">
          <div className="card-title"><FileText size={16} /> 文档无法打开</div>
          <div className="section-desc">{error || '文档不存在或已被删除。'}</div>
          <button className="btn" onClick={() => onNavigate('/search')}><ArrowLeft size={14} /> 返回通用搜索</button>
        </div>
      </div>
    );
  }

  const chunks = doc.chunks?.length ? doc.chunks : [{ chunk_no: 1, text: doc.text || '' }];
  const tokens = params.q.split(/\s+/).filter((t) => t.trim());
  const isHit = (text: string) => tokens.some((t) => text.toLowerCase().includes(t.toLowerCase()));

  return (
    <div className="doc-page">
      <div className="doc-hero">
        <div className="doc-hero-top">
          <button className="btn sm ghost" onClick={() => onNavigate('/search')}><ArrowLeft size={14} /> 返回搜索</button>
          <button className="btn sm ghost" onClick={copyLink}><Copy size={14} /> 复制链接</button>
        </div>
        <div className="doc-hero-main">
          <div className="doc-hero-icon"><FileText size={24} /></div>
          <div>
            <h1>{doc.title}</h1>
            <div className="doc-meta">
              <span><FileText size={12} /> {doc.filename || '粘贴文本'}</span>
              <span><Layers size={12} /> {doc.category || '通用文档'}</span>
              <span><Hash size={12} /> {doc.char_count} 字 · {doc.chunk_count} 个片段</span>
              <span><Clock size={12} /> {formatTime(doc.created_at)}</span>
            </div>
            {doc.tags?.length > 0 && (
              <div className="doc-tags">{doc.tags.map((t: string) => <span className="tag gray" key={t}>{t}</span>)}</div>
            )}
          </div>
        </div>
        {params.q && (
          <div className="doc-query-note">
            当前检索词：<strong>{params.q}</strong> · 命中片段已高亮
          </div>
        )}
      </div>

      <div className="doc-chunks">
        {chunks.map((chunk: any) => (
          <section
            key={chunk.chunk_no}
            id={`doc-chunk-${chunk.chunk_no}`}
            className={`doc-chunk ${isHit(chunk.text) ? 'hit' : ''}`}
          >
            <div className="doc-chunk-no">片段 {chunk.chunk_no} / {chunks.length}</div>
            <div className="doc-chunk-text">{highlight(chunk.text, params.q)}</div>
          </section>
        ))}
      </div>
    </div>
  );
}
