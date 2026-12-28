import { useEffect, useMemo, useRef, useState } from 'react';
import {
  BookOpen, Building2, Check, ChevronDown, ChevronRight, Compass, Copy, Database, Download, Edit3, GitBranch, Layers,
  MessageSquarePlus, Play, Plus, Search, Send, Sparkles, ThumbsDown, ThumbsUp, Trash2, TrendingUp, Wrench, X,
} from 'lucide-react';
import { askQuestion, exportCsvUrl, fetchSession, fetchSessions, formatTime, removeSession, reportUrl, runSql, sendFeedback } from '../api';
import type { Message, Role, Session } from '../types';
import ResultView from '../components/ResultView';
import VoiceButton from '../components/VoiceButton';
import { EngineTag, Modal, PathTag, toast } from '../components/ui';

const DEFAULT_EXAMPLES = [
  { q: '2026年各市的报警总数', tag: '指标 · 分组' },
  { q: '陕A00001现在在哪里？', tag: '业务 API · 深链' },
  { q: '什么是两客一危一重？', tag: '知识问答' },
];

function exampleIcon(tag: string) {
  if (tag.includes('实体')) return Building2;
  if (tag.includes('API') || tag.includes('接口')) return Wrench;
  if (tag.includes('知识') || tag.includes('问答')) return BookOpen;
  if (tag.includes('功能') || tag.includes('导航')) return Compass;
  if (tag.includes('复合') || tag.includes('综合')) return Sparkles;
  if (tag.includes('趋势')) return TrendingUp;
  if (tag.includes('归因')) return TrendingUp;
  if (tag.includes('排名') || tag.includes('占比')) return Layers;
  return Database;
}

function TracePanel({ msg }: { msg: Message }) {
  const t = msg.trace || {};
  const candidates = t.candidates || [];
  const thresholds = t.thresholds || { route: 0.72, clarify: 0.4 };
  const plan = t.plan || {};
  return (
    <div className="trace-panel">
      <div className="row" style={{ marginBottom: 8, fontWeight: 600 }}>
        <GitBranch size={14} /> 溯源与依据（可解释性）
        <span className="tag gray">决策：{t.decision || '-'}</span>
        <span className="tag gray">阈值：route≥{thresholds.route} / clarify≥{thresholds.clarify}</span>
      </div>
      {(t.blocks || []).length > 0 && (
        <div className="trace-row">
          <span className="tag indigo">结果块</span>
          <span className="grow">
            {(t.blocks || []).map((b, i) => `${i + 1}. ${b.title}（${b.kind}${typeof b.score === 'number' ? ` · ${(b.score * 100).toFixed(0)}%` : ''}）`).join('；')}
          </span>
        </div>
      )}
      {t.analysis && (
        <div className="trace-row">
          <span className="tag cyan">归因口径</span>
          <span className="grow">
            {t.analysis.metric}：{t.analysis.prev_label} {t.analysis.prev_total} → {t.analysis.cur_label} {t.analysis.cur_total}
            {t.analysis.change_pct !== null && t.analysis.change_pct !== undefined ? `（${t.analysis.change_pct > 0 ? '+' : ''}${t.analysis.change_pct}%）` : ''}
          </span>
        </div>
      )}
      {t.capabilities && (
        <div className="trace-row">
          <span className="tag green">能力范围</span>
          <span className="grow">
            {t.capabilities.metrics} 指标 · {t.capabilities.dimensions} 维度 · {t.capabilities.entities.length} 类实体 · {t.capabilities.knowledge} 条知识 · {t.capabilities.apis} 个接口 · {t.capabilities.modules.length} 个功能入口
          </span>
        </div>
      )}
      {candidates.map((c, i) => (
        <div className="trace-row" key={i}>
          <PathTag path={c.path} />
          <span className="grow">{c.reason}</span>
          <div className="trace-bar">
            <span style={{ width: `${Math.min(100, Math.round(c.score * 100))}%` }} />
          </div>
          <span className="mono" style={{ width: 40, textAlign: 'right' }}>
            {c.score.toFixed(2)}
          </span>
        </div>
      ))}
      {(t.rules_hit || []).map((r, i) => (
        <div className="trace-row" key={`r${i}`}>
          <span className="tag amber">规则命中</span>
          <span className="grow">
            {r.name}（{r.id}）→ {r.target}，关键词：{r.hits.join('、')}
          </span>
        </div>
      ))}
      {plan.matched && plan.matched.length > 0 && (
        <div className="trace-row">
          <span className="tag indigo">语义解析</span>
          <span className="grow">{(plan.matched || []).join('；')}</span>
        </div>
      )}
      {plan.residual && (
        <div className="trace-row">
          <span className="tag gray">未匹配片段</span>
          <span className="grow">{plan.residual}</span>
        </div>
      )}
      {t.masked_columns && t.masked_columns.length > 0 && (
        <div className="trace-row">
          <span className="tag red">列级脱敏</span>
          <span className="grow">{t.masked_columns.join('、')}（按当前角色权限脱敏）</span>
        </div>
      )}
      {t.comparison && (
        <div className="trace-row">
          <span className="tag cyan">自动对比</span>
          <span className="grow">
            {t.comparison.prev_label}：{t.comparison.prev_value}，变化 {t.comparison.change_pct}%
          </span>
        </div>
      )}
      {t.repair_note && (
        <div className="trace-row">
          <span className="tag amber">SQL 自修复</span>
          <span className="grow">{t.repair_note}</span>
        </div>
      )}
      {t.llm_fallback && (
        <div className="trace-row">
          <span className="tag amber">回退</span>
          <span className="grow">{t.llm_fallback}</span>
        </div>
      )}
    </div>
  );
}

export default function ChatPage({
  roleId,
  roles,
  pack,
  packId,
  packs,
  onSwitchPack,
  onNavigate,
  hostOrigin,
  initialQuestion,
  onConsumed,
}: {
  roleId: string;
  roles: Role[];
  pack?: any;
  packId?: string;
  packs?: any[];
  onSwitchPack?: (id: string) => void;
  onNavigate: (path: string) => void;
  hostOrigin?: string;
  initialQuestion?: string | null;
  onConsumed?: () => void;
}) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, { sql?: boolean; trace?: boolean }>>({});
  const [ratings, setRatings] = useState<Record<string, number>>({});
  const [sqlModal, setSqlModal] = useState<{ msg: Message; sql: string; result?: any; error?: string; running?: boolean } | null>(null);
  const [correctModal, setCorrectModal] = useState<{ msg: Message; sql: string; comment: string } | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const role = useMemo(() => roles.find((r) => r.id === roleId), [roles, roleId]);
  const restricted = role && ((role.row_rules || []).length > 0 || (role.col_rules || []).length > 0);
  const routing = pack?.routing || {};
  const homeExamples: { q: string; tag: string }[] = useMemo(() => {
    if (Array.isArray(routing.home_examples) && routing.home_examples.length) return routing.home_examples;
    const ex = (pack?.examples || []).slice(0, 3).map((e: any) => ({ q: e.question, tag: '示例' }));
    const fq = (pack?.faqs || []).slice(0, 2).map((f: any) => ({ q: f.question, tag: '知识问答' }));
    return [...ex, ...fq].length ? [...ex, ...fq] : DEFAULT_EXAMPLES;
  }, [pack, routing]);
  const homeTitle = routing.home_title || '问数据、查业务、找知识';
  const homeSubtitle = routing.home_subtitle || '一个入口，同时检索指标、业务实体、业务接口、知识文档和功能入口；支持多轮追问、复合问题与归因分析。';
  const homeHint = routing.home_hint || '输入问题、企业/车辆名称、业务知识或功能名称…';
  const visibleSessions = useMemo(() => (packId ? sessions.filter((s) => s.pack_id === packId) : sessions), [sessions, packId]);
  const lastMsg = messages.length ? messages[messages.length - 1] : null;
  const ctx = lastMsg?.trace?.context || {};
  const contextChips: string[] = [];
  if (ctx.entity) contextChips.push(`实体：${ctx.entity}`);
  if (ctx.time) contextChips.push(`时间：${ctx.time}`);
  if (ctx.metrics?.length) contextChips.push(`指标：${ctx.metrics.join('、')}`);
  if (ctx.dimensions?.length) contextChips.push(`维度：${ctx.dimensions.join('、')}`);
  if (ctx.granularity) contextChips.push(`粒度：${{ month: '按月', quarter: '按季度', year: '按年', day: '按天' }[ctx.granularity as string] || ctx.granularity}`);
  if (ctx.filters?.length) contextChips.push(`筛选：${ctx.filters.join('；')}`);

  const refreshSessions = async () => {
    try {
      setSessions(await fetchSessions());
    } catch {
      /* ignore */
    }
  };

  useEffect(() => {
    refreshSessions();
  }, []);

  useEffect(() => {
    if (!initialQuestion) return;
    if (!roles.length || !roles.some((r) => r.id === roleId)) return;
    setActiveId(null);
    setMessages([]);
    send(initialQuestion, { sessionId: null });
    onConsumed?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialQuestion, roleId, roles]);

  useEffect(() => {
    const pending = localStorage.getItem('zw_pending_ask');
    if (pending) {
      localStorage.removeItem('zw_pending_ask');
      setActiveId(null);
      setMessages([]);
      send(pending, { sessionId: null });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [packId]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    if (!messages.length && !pendingQuestion) {
      el.scrollTo({ top: 0 });
      return;
    }
    const nodes = el.querySelectorAll('.msg-ai');
    const last = nodes[nodes.length - 1] as HTMLElement | undefined;
    if (last && last.offsetHeight > el.clientHeight - 120) {
      last.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else {
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    }
  }, [messages, pendingQuestion]);

  const openSession = async (id: string) => {
    if (loading) return;
    try {
      const data = await fetchSession(id);
      setActiveId(id);
      setMessages(data.messages);
      setExpanded({});
    } catch (e: any) {
      toast(e.message || '加载会话失败', 'error');
    }
  };

  const newChat = () => {
    setActiveId(null);
    setMessages([]);
    setExpanded({});
    setInput('');
    inputRef.current?.focus();
  };

  const deleteSession = async (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    try {
      await removeSession(id);
      if (activeId === id) newChat();
      refreshSessions();
    } catch (err: any) {
      toast(err.message || '删除失败', 'error');
    }
  };

  const send = async (question: string, opts: { force?: string; sessionId?: string | null } = {}) => {
    const q = question.trim();
    if (!q || loading) return;
    setInput('');
    setLoading(true);
    setPendingQuestion(q);
    try {
      const msg = await askQuestion({
        question: q,
        session_id: opts.sessionId !== undefined ? opts.sessionId : activeId,
        role_id: roleId,
        force: opts.force,
        pack_id: packId,
      });
      setActiveId(msg.session_id);
      setMessages((prev) => [...prev, msg]);
      refreshSessions();
      if (window.parent !== window) {
        window.parent.postMessage({ source: 'zhiwen', type: 'result', message: msg }, hostOrigin || '*');
      }
    } catch (e: any) {
      toast(e.message || '问数失败，请稍后重试', 'error');
      setInput(q);
    } finally {
      setPendingQuestion(null);
      setLoading(false);
    }
  };

  const toggle = (id: string, key: 'sql' | 'trace') => {
    setExpanded((prev) => ({ ...prev, [id]: { ...prev[id], [key]: !prev[id]?.[key] } }));
  };

  const copy = async (text: string, label = '已复制') => {
    try {
      await navigator.clipboard.writeText(text);
      toast(label);
    } catch {
      toast('复制失败，请手动选择复制', 'error');
    }
  };

  const rate = async (msg: Message, rating: number) => {
    try {
      await sendFeedback(msg.id, { rating });
      setRatings((prev) => ({ ...prev, [msg.id]: rating }));
      toast(rating > 0 ? '感谢反馈，已记录为正向样本' : '已记录反馈，可点击「纠正 SQL」帮助系统学习');
    } catch (e: any) {
      toast(e.message || '反馈失败', 'error');
    }
  };

  const submitCorrection = async () => {
    if (!correctModal) return;
    try {
      const res = await sendFeedback(correctModal.msg.id, { rating: -1, comment: correctModal.comment, corrected_sql: correctModal.sql });
      toast(res.example_added ? '已保存为已验证示例，后续相似问题将优先复用该 SQL' : '已提交反馈');
      setRatings((prev) => ({ ...prev, [correctModal.msg.id]: -1 }));
      setCorrectModal(null);
    } catch (e: any) {
      toast(e.message || '纠正失败', 'error');
    }
  };

  const runEditedSql = async () => {
    if (!sqlModal) return;
    setSqlModal({ ...sqlModal, running: true, error: undefined });
    try {
      const res = await runSql(sqlModal.sql);
      setSqlModal({ ...sqlModal, running: false, result: res });
    } catch (e: any) {
      setSqlModal({ ...sqlModal, running: false, error: e.message || '执行失败', result: undefined });
    }
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send(input);
    }
  };

  const autoResize = (el: HTMLTextAreaElement) => {
    el.style.height = 'auto';
    el.style.height = Math.min(140, el.scrollHeight) + 'px';
  };

  return (
    <div className="chat-layout">
      <aside className="session-rail">
        <button className="btn primary new-btn" onClick={newChat}>
          <MessageSquarePlus size={15} /> 新建会话
        </button>
        <div className="session-list">
          {visibleSessions.length === 0 && <div className="small muted" style={{ padding: '10px 8px' }}>暂无历史会话</div>}
          {visibleSessions.map((s) => (
            <div key={s.id} className={`session-item ${activeId === s.id ? 'active' : ''}`}>
              <button className="session-open" onClick={() => openSession(s.id)} aria-label={`打开会话：${s.title}`}>
                <span className="title">{s.title}</span>
              </button>
              <button className="icon-btn del" onClick={(e) => deleteSession(e, s.id)} title="删除会话" aria-label={`删除会话：${s.title}`}>
                <Trash2 size={13} />
              </button>
            </div>
          ))}
        </div>
        <div className="small muted" style={{ padding: '8px 6px 0', lineHeight: 1.5 }}>
          会话与追问上下文保存在本地，支持多轮继承条件。
        </div>
      </aside>

      <div className="chat-main">
        <div className="chat-scroll" ref={scrollRef}>
          <div className="chat-inner">
            {restricted && role && (
              <div className="role-banner">
                <Sparkles size={14} />
                当前身份：<strong>{role.name}</strong> · {role.description}
              </div>
            )}
            {messages.length === 0 && !pendingQuestion && (
              <div className="hero">
                <div className="hero-badge">
                  <Search size={13} /> 通用搜索与问数引擎 · 指标 · 实体 · 接口 · 知识 · 功能
                </div>
                <h2>{homeTitle}</h2>
                <p>{homeSubtitle}</p>
                <div className="example-grid">
                  {homeExamples.map((ex) => {
                    const Icon = exampleIcon(ex.tag || '');
                    return (
                      <div key={ex.q} className="example-card" onClick={() => send(ex.q)}>
                        <div className="q">{ex.q}</div>
                        <div className="meta">
                          <Icon size={12} /> {ex.tag}
                        </div>
                      </div>
                    );
                  })}
                </div>
                {Array.isArray(routing.modules) && routing.modules.length > 0 && (
                  <div className="system-direct">
                    <div className="system-direct-title"><Compass size={13} /> 系统直达</div>
                    <div className="system-direct-grid">
                      {routing.modules.map((m: any) => (
                        <button key={m.name} className="system-direct-card" onClick={() => onNavigate(m.route)} title={m.description}>
                          <span className="system-direct-name">{m.name}</span>
                          <span className="system-direct-desc">{m.description}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                {Array.isArray(packs) && packs.length > 1 && (
                  <div className="system-direct">
                    <div className="system-direct-title"><Layers size={13} /> 业务频道（后台导入的业务包）</div>
                    <div className="channel-grid">
                      {packs.map((p: any) => (
                        <button
                          key={p.id}
                          className={`channel-card ${p.id === packId ? 'on' : ''}`}
                          onClick={() => p.id !== packId && onSwitchPack?.(p.id)}
                          title={p.description}
                        >
                          <span className="channel-name">{p.name}{p.id === packId ? ' · 当前' : ''}</span>
                          <span className="channel-desc">{p.description}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {messages.map((m) => {
              const exp = expanded[m.id] || {};
              const rating = ratings[m.id];
              return (
                <div key={m.id} className="fade-up">
                  <div className="msg-user">
                    <div className="bubble">{m.question}</div>
                  </div>
                  <div className="msg-ai">
                    <div className="ai-card">
                      <div className="ai-head">
                        <PathTag path={m.path} />
                        <EngineTag engine={m.engine} />
                        {m.status === 'ok' && m.result_type === 'table' && (
                          <span className="meta">
                            <Database size={12} /> {m.row_count} 行
                          </span>
                        )}
                        {['multi', 'search', 'analysis'].includes(m.result_type) && (m.trace.blocks || []).length > 0 && (
                          <span className="meta">
                            <Layers size={12} /> {m.trace.blocks!.length} 条结果
                          </span>
                        )}
                        <span className="meta">置信度 {(m.confidence * 100).toFixed(0)}%</span>
                        <span className="meta">{m.elapsed_ms} ms</span>
                        <span className="spacer" />
                        <span className="meta">{formatTime(m.created_at)}</span>
                      </div>

                      {m.result_type !== 'faq' && m.insight && (
                        <div className="insight-box">
                          <Sparkles size={16} className="icon" />
                          <div className="insight">{m.insight}</div>
                        </div>
                      )}

                      <ResultView
                        msg={m}
                        onNavigate={onNavigate}
                        onForce={(force) => send(m.question, { force, sessionId: m.session_id })}
                        onSwitchPackAndAsk={(packId, question) => {
                          localStorage.setItem('zw_pending_ask', question);
                          onSwitchPack?.(packId);
                        }}
                      />

                      {m.followups && m.followups.length > 0 && (
                        <div className="followups">
                          <span className="small muted">继续追问：</span>
                          {m.followups.map((f) => (
                            <button key={f} className="followup-chip" onClick={() => send(f, { sessionId: m.session_id })}>
                              {f}
                            </button>
                          ))}
                        </div>
                      )}

                      <div className="msg-actions">
                        {m.sql && (
                          <>
                            <button className={`action-btn ${exp.sql ? 'on' : ''}`} onClick={() => toggle(m.id, 'sql')}>
                              {exp.sql ? <ChevronDown size={14} /> : <ChevronRight size={14} />} 查看 SQL
                            </button>
                            <button className="action-btn" onClick={() => copy(m.sql, 'SQL 已复制')}>
                              <Copy size={14} /> 复制 SQL
                            </button>
                            <button className="action-btn" onClick={() => setSqlModal({ msg: m, sql: m.sql })}>
                              <Edit3 size={14} /> 编辑并重跑
                            </button>
                          </>
                        )}
                        {m.result_type === 'table' && m.columns.length > 0 && (
                          <a className="action-btn" href={exportCsvUrl(m.id)} target="_blank" rel="noreferrer">
                            <Download size={14} /> 导出 CSV
                          </a>
                        )}
                        <a className="action-btn" href={reportUrl(m.id)} target="_blank" rel="noreferrer">
                          <Download size={14} /> 导出报告
                        </a>
                        <button className={`action-btn ${exp.trace ? 'on' : ''}`} onClick={() => toggle(m.id, 'trace')}>
                          {exp.trace ? <ChevronDown size={14} /> : <ChevronRight size={14} />} 溯源与依据
                        </button>
                        <span className="spacer" />
                        <button className={`action-btn up ${rating === 1 ? 'on' : ''}`} onClick={() => rate(m, 1)} title="结果正确">
                          <ThumbsUp size={14} /> 有用
                        </button>
                        <button className={`action-btn down ${rating === -1 ? 'on' : ''}`} onClick={() => rate(m, -1)} title="结果不对">
                          <ThumbsDown size={14} /> 不准确
                        </button>
                        {m.sql && (
                          <button className="action-btn" onClick={() => setCorrectModal({ msg: m, sql: m.sql, comment: '' })}>
                            <Wrench size={14} /> 纠正 SQL
                          </button>
                        )}
                      </div>

                      {exp.sql && m.sql && (
                        <div className="sql-panel">
                          <div className="sql-head">
                            <span>口径说明：{m.explanation || '—'}</span>
                          </div>
                          <pre className="code">{m.sql}</pre>
                        </div>
                      )}
                      {exp.trace && <TracePanel msg={m} />}
                    </div>
                  </div>
                </div>
              );
            })}

            {pendingQuestion && (
              <div className="fade-up">
                <div className="msg-user">
                  <div className="bubble">{pendingQuestion}</div>
                </div>
                <div className="msg-ai">
                  <div className="ai-card">
                    <div className="row">
                      <span className="typing">
                        <i />
                        <i />
                        <i />
                      </span>
                      <span className="muted">正在理解问题、匹配配置包并执行查询…</span>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="composer-wrap">
          {contextChips.length > 0 && (
            <div className="context-bar">
              <span className="context-label"><GitBranch size={12} /> 当前上下文</span>
              {contextChips.map((c) => (
                <span className="context-chip" key={c}>{c}</span>
              ))}
              <button className="context-clear" onClick={newChat}>清除上下文</button>
            </div>
          )}
          <div className="composer">
            <textarea
              ref={inputRef}
              rows={1}
              aria-label="输入问题"
              placeholder={homeHint}
              value={input}
              onChange={(e) => {
                setInput(e.target.value);
                autoResize(e.target);
              }}
              onKeyDown={onKeyDown}
              disabled={loading}
            />
            <VoiceButton
              onTranscript={(text) => { setInput(text); window.setTimeout(() => inputRef.current?.focus(), 0); }}
              disabled={loading}
              label="语音输入"
            />
            <button className="send-btn" onClick={() => send(input)} disabled={loading || !input.trim()} title="发送" aria-label="发送">
              <Send size={17} />
            </button>
          </div>
          <div className="composer-hint">
            <span className="hint-desktop">Enter 发送 · Shift+Enter 换行 · 支持多轮追问（「它今年呢」「为什么下降」）、复合问题与综合搜索</span>
            <span className="hint-mobile">Enter 发送 · Shift+Enter 换行</span>
            <span>当前身份：{role?.name || roleId}</span>
          </div>
        </div>
      </div>

      {sqlModal && (
        <Modal
          title="编辑 SQL 并重跑（只读护栏校验）"
          wide
          onClose={() => setSqlModal(null)}
          footer={
            <>
              <button className="btn" onClick={() => setSqlModal(null)}>
                关闭
              </button>
              <button className="btn primary" onClick={runEditedSql} disabled={sqlModal.running}>
                <Play size={14} /> {sqlModal.running ? '执行中…' : '运行 SQL'}
              </button>
            </>
          }
        >
          <div className="small muted" style={{ marginBottom: 8 }}>
            问题：{sqlModal.msg.question}。SQL 会经过 AST 护栏（仅单条 SELECT、表白名单、自动 LIMIT、只读连接、超时中断）后执行，不会修改任何数据。
          </div>
          <textarea className="textarea" aria-label="编辑 SQL" style={{ minHeight: 150 }} value={sqlModal.sql} onChange={(e) => setSqlModal({ ...sqlModal, sql: e.target.value })} />
          {sqlModal.error && (
            <div className="refused-card" style={{ marginTop: 12 }}>
              {sqlModal.error}
            </div>
          )}
          {sqlModal.result && (
            <div style={{ marginTop: 12 }}>
              <div className="row small muted" style={{ marginBottom: 6 }}>
                <Check size={14} color="#059669" /> 执行成功 · {sqlModal.result.row_count} 行 · {sqlModal.result.elapsed_ms} ms
              </div>
              <div className="result-table-wrap" style={{ maxHeight: 280 }}>
                <table className="result-table">
                  <thead>
                    <tr>
                      {sqlModal.result.columns.map((c: string, i: number) => (
                        <th key={i}>{c}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {sqlModal.result.rows.slice(0, 100).map((r: any[], ri: number) => (
                      <tr key={ri}>
                        {r.map((v, ci) => (
                          <td key={ci}>{v === null ? '—' : String(v)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </Modal>
      )}

      {correctModal && (
        <Modal
          title="纠正 SQL · 回流为已验证示例"
          wide
          onClose={() => setCorrectModal(null)}
          footer={
            <>
              <button className="btn" onClick={() => setCorrectModal(null)}>
                取消
              </button>
              <button className="btn primary" onClick={submitCorrection}>
                校验并保存为示例
              </button>
            </>
          }
        >
          <div className="small muted" style={{ marginBottom: 10 }}>
            问题：<strong>{correctModal.msg.question}</strong>。提交后系统会先校验并执行你给出的 SQL，成功后写入当前配置包的「示例问答」，后续相似问题将优先复用该口径。
          </div>
          <textarea className="textarea" aria-label="纠正后的 SQL" style={{ minHeight: 150 }} value={correctModal.sql} onChange={(e) => setCorrectModal({ ...correctModal, sql: e.target.value })} />
          <div style={{ marginTop: 10 }}>
            <input className="input" aria-label="补充说明" placeholder="补充说明（可选），例如：口径应为已处理订单" value={correctModal.comment} onChange={(e) => setCorrectModal({ ...correctModal, comment: e.target.value })} />
          </div>
        </Modal>
      )}
    </div>
  );
}
