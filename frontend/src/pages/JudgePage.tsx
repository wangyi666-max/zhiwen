import { useEffect, useMemo, useState } from 'react';
import {
  ArrowRight, Braces, CheckCircle2, ChevronDown, ChevronUp, Code2, Gauge, Layers, Play, RotateCcw,
  Scale, ShieldCheck, Sparkles,
} from 'lucide-react';
import { api } from '../api';
import type { Role } from '../types';
import SearchTopbar from '../components/SearchTopbar';
import MobileTabbar from '../components/MobileTabbar';

type QuestionSpec = {
  type: 'noul' | 'score' | 'choice';
  instructions?: string;
  criteria?: string[];
  choices?: string[];
};

type PolicyRule = {
  id?: string;
  action: string;
  label?: string;
  note?: string;
  when?: Record<string, any>;
};

type Preset = {
  id: string;
  name: string;
  desc: string;
  state: Record<string, any>;
  questions: Record<string, QuestionSpec>;
  policy: PolicyRule[];
};

type V3Manifest = {
  name: string;
  version: string;
  tagline: string;
  positioning: string;
  pillars: { key: string; label: string; name: string; desc: string; routes: string[] }[];
  presets: Preset[];
};

type JudgeAnswer = {
  type: 'noul' | 'score' | 'choice';
  noul?: number;
  score?: number;
  choice?: string;
  probabilities?: number[] | Record<string, number>;
  confidence?: number;
  trace?: Record<string, any>;
};

type JudgeResult = {
  preset_id?: string | null;
  pillar?: string;
  answers: Record<string, JudgeAnswer>;
  policy: { id?: string; action: string; label?: string; note?: string }[];
  decision: { verdict: string; labels: string[]; actions: string[]; summary: string };
  engine: { name: string; mode: string; external_model_called: boolean; architecture?: string };
  trace: { question_count: number; state_keys?: string[]; took_ms?: number };
};

const TYPE_LABEL: Record<string, string> = { noul: 'Noul · 是非概率', score: 'Score · 有序档位', choice: 'Choice · 有限选项' };

function pretty(value: any) {
  return JSON.stringify(value, null, 2);
}

function parseJson<T>(text: string): T | null {
  try {
    return JSON.parse(text) as T;
  } catch {
    return null;
  }
}

function probOf(a: JudgeAnswer, index: number): number {
  if (a.type === 'noul') return Number(a.noul ?? 0);
  if (a.type === 'score') {
    if (Array.isArray(a.probabilities)) return Number(a.probabilities[index] ?? 0);
    return index === a.score ? 1 : 0;
  }
  const choice = a.choice ?? '';
  if (Array.isArray(a.probabilities)) return Number(a.probabilities[index] ?? 0);
  if (a.probabilities && typeof a.probabilities === 'object') return Number((a.probabilities as Record<string, number>)[choice] ?? 0);
  return 0;
}

function AnswerCard({ qid, answer, spec }: { qid: string; answer: JudgeAnswer; spec?: QuestionSpec }) {
  const confidence = Number(answer.confidence ?? 0);
  const title = spec?.instructions || qid;
  const testId = 'judge-answer-' + qid;
  if (answer.type === 'noul') {
    const p = Number(answer.noul ?? 0);
    const yes = p >= 0.5;
    return (
      <div className={'judge-answer judge-answer-noul ' + (yes ? 'yes' : 'no')} data-testid={testId}>
        <div className="judge-answer-head">
          <span className="judge-type-badge">Noul</span>
          <code>{qid}</code>
          <span className="judge-confidence">置信度 {confidence.toFixed(2)}</span>
        </div>
        <div className="judge-answer-title">{title}</div>
        <div className="judge-noul-row">
          <strong className="judge-noul-value">{Math.round(p * 100)}%</strong>
          <span className={'judge-noul-verdict ' + (yes ? 'yes' : 'no')}>{yes ? '是' : '否'}</span>
        </div>
        <div className="judge-bar"><i style={{ width: Math.max(2, Math.min(100, p * 100)) + '%' }} /></div>
        <div className="judge-answer-foot">P(是) = {p.toFixed(2)} · 判断层只给概率，动作由代码策略决定</div>
      </div>
    );
  }
  if (answer.type === 'score') {
    const criteria = spec?.criteria || [];
    const score = Number(answer.score ?? 0);
    return (
      <div className="judge-answer judge-answer-score" data-testid={testId}>
        <div className="judge-answer-head">
          <span className="judge-type-badge">Score</span>
          <code>{qid}</code>
          <span className="judge-confidence">置信度 {confidence.toFixed(2)}</span>
        </div>
        <div className="judge-answer-title">{title}</div>
        <div className="judge-score-row">
          <strong className="judge-score-value">{score} / {Math.max(0, criteria.length - 1)}</strong>
          <span className="judge-score-label">{criteria[score] || '档位 ' + score}</span>
        </div>
        <div className="judge-scale">
          {criteria.map((c, i) => (
            <div key={c + '-' + i} className={'judge-scale-item ' + (i === score ? 'active' : '')}>
              <span>{c}</span>
              <i><b style={{ width: Math.round(probOf(answer, i) * 100) + '%' }} /></i>
            </div>
          ))}
        </div>
        <div className="judge-answer-foot">有序档位：{criteria.length ? criteria.join(' → ') : '—'}</div>
      </div>
    );
  }
  const choices = spec?.choices || [];
  return (
    <div className="judge-answer judge-answer-choice" data-testid={testId}>
      <div className="judge-answer-head">
        <span className="judge-type-badge">Choice</span>
        <code>{qid}</code>
        <span className="judge-confidence">置信度 {confidence.toFixed(2)}</span>
      </div>
      <div className="judge-answer-title">{title}</div>
      <div className="judge-choice-picked">{answer.choice || '—'}</div>
      <div className="judge-choice-list">
        {(choices.length ? choices : [answer.choice || '—']).map((c, i) => (
          <div key={c + '-' + i} className={'judge-choice-item ' + (c === answer.choice ? 'active' : '')}>
            <span>{c}</span>
            <i><b style={{ width: Math.round(probOf(answer, i) * 100) + '%' }} /></i>
            <em>{Math.round(probOf(answer, i) * 100)}%</em>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function JudgePage({
  roleId,
  roles,
  onChangeRole,
  onNavigate,
  llmReady,
}: {
  roleId: string;
  roles: Role[];
  onChangeRole: (id: string) => void;
  onNavigate: (path: string) => void;
  llmReady?: boolean;
}) {
  const [manifest, setManifest] = useState<V3Manifest | null>(null);
  const [presetId, setPresetId] = useState('project_review');
  const [stateText, setStateText] = useState('');
  const [questionsText, setQuestionsText] = useState('');
  const [showQuestions, setShowQuestions] = useState(false);
  const [result, setResult] = useState<JudgeResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const applyPreset = (m: V3Manifest, id: string) => {
    const preset = m.presets.find((p) => p.id === id) || m.presets[0];
    if (!preset) return;
    setPresetId(preset.id);
    setStateText(pretty(preset.state));
    setQuestionsText(pretty(preset.questions));
    setResult(null);
    setError('');
  };

  useEffect(() => {
    api.get<V3Manifest>('/api/v3/manifest')
      .then((m) => {
        setManifest(m);
        applyPreset(m, 'project_review');
      })
      .catch((e: any) => setError(e.message || '加载 3.0 判断契约失败'));
  }, []);

  const preset = useMemo(() => manifest?.presets.find((p) => p.id === presetId) || manifest?.presets[0] || null, [manifest, presetId]);
  const parsedQuestions = useMemo(() => parseJson<Record<string, QuestionSpec>>(questionsText), [questionsText]);
  const questionsForView = parsedQuestions || preset?.questions || {};

  const run = async () => {
    const state = parseJson<Record<string, any>>(stateText);
    if (!state) {
      setError('State 不是合法 JSON，请修正后再运行');
      return;
    }
    const questions = parseJson<Record<string, QuestionSpec>>(questionsText);
    if (!questions) {
      setError('Questions 不是合法 JSON，请修正后再运行');
      return;
    }
    setLoading(true);
    setError('');
    try {
      const data = await api.post<JudgeResult>('/api/v3/judge', {
        state,
        questions,
        policy: preset?.policy || [],
      });
      setResult(data);
    } catch (e: any) {
      setError(e.message || '判断失败，请稍后重试');
    } finally {
      setLoading(false);
    }
  };

  const reset = () => {
    if (manifest && preset) applyPreset(manifest, preset.id);
  };

  return (
    <div className="search-page judge-page" data-testid="judge-page">
      <SearchTopbar
        active="judge"
        roleId={roleId}
        roles={roles}
        onChangeRole={onChangeRole}
        onNavigate={onNavigate}
        llmReady={llmReady}
      />
      <main id="main-content" tabIndex={-1} className="search-main judge-main">
        <section className="judge-hero">
          <div className="eng-hero-kicker"><Scale size={14} /> 判 · 结构化判断层 · Jev 架构启发</div>
          <h1>判断台</h1>
          <p>把证据交给判断层，把动作留给代码：State + Questions → Noul / Score / Choice → 策略动作。</p>
          <div className="judge-hero-pills">
            <span className="pill ok"><CheckCircle2 size={12} /> 本地离线 · 外部模型未调用</span>
            <span className="pill"><ShieldCheck size={12} /> 判断在判断层 · 决策在代码</span>
            {manifest && <span className="pill brand">v{manifest.version}</span>}
          </div>
          <div className="zw3-flow" aria-label="问判办三层">
            <button className="zw3-step" onClick={() => onNavigate('/search')} data-testid="judge-flow-ask">
              <b>问</b><span>搜索与问数</span>
            </button>
            <ArrowRight size={15} />
            <button className="zw3-step active" onClick={() => onNavigate('/judge')}>
              <b>判</b><span>结构化判断</span>
            </button>
            <ArrowRight size={15} />
            <button className="zw3-step" onClick={() => onNavigate('/engine')} data-testid="judge-flow-act">
              <b>办</b><span>决策与交付</span>
            </button>
          </div>
        </section>

        <section className="judge-presets" aria-label="判断场景">
          <div className="judge-presets-head">
            <strong><Layers size={15} /> 判断场景</strong>
            <span>选择预设，修改证据 State，然后运行判断</span>
          </div>
          <div className="judge-preset-grid">
            {(manifest?.presets || []).map((p) => (
              <button
                key={p.id}
                className={'judge-preset-card ' + (p.id === presetId ? 'active' : '')}
                onClick={() => manifest && applyPreset(manifest, p.id)}
                data-testid={'judge-preset-' + p.id}
              >
                <strong>{p.name}</strong>
                <span>{p.desc}</span>
                <em>{Object.keys(p.questions).length} 问题 · {p.policy.length} 策略</em>
              </button>
            ))}
          </div>
        </section>

        <div className="judge-grid">
          <section className="judge-card">
            <div className="judge-card-head">
              <div>
                <h2><Braces size={17} /> State · 证据</h2>
                <p>只放判断需要的材料；状态是证据，不是结论。</p>
              </div>
              <span className="judge-endpoint">POST /api/v3/judge</span>
            </div>
            <textarea
              className="judge-json"
              value={stateText}
              onChange={(e) => setStateText(e.target.value)}
              spellCheck={false}
              aria-label="State JSON"
              data-testid="judge-state"
            />
            <button className="judge-advanced-toggle" onClick={() => setShowQuestions((v) => !v)} aria-expanded={showQuestions}>
              <Code2 size={13} /> 高级：编辑 Questions JSON {showQuestions ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
            </button>
            {showQuestions && (
              <textarea
                className="judge-json judge-json-questions"
                value={questionsText}
                onChange={(e) => setQuestionsText(e.target.value)}
                spellCheck={false}
                aria-label="Questions JSON"
                data-testid="judge-questions"
              />
            )}
          </section>

          <section className="judge-card">
            <div className="judge-card-head">
              <div>
                <h2><Gauge size={17} /> Questions · 类型化问题</h2>
                <p>每个问题写清语义；类型决定回答形态。</p>
              </div>
              <span className="context-chip">{Object.keys(questionsForView).length} 个问题</span>
            </div>
            <div className="judge-question-list">
              {Object.entries(questionsForView).map(([qid, q]) => (
                <div className="judge-question-row" key={qid}>
                  <span className={'judge-type-badge type-' + q.type}>{TYPE_LABEL[q.type] || q.type}</span>
                  <div>
                    <strong>{q.instructions || qid}</strong>
                    <code>{qid}</code>
                    {q.type === 'score' && q.criteria?.length ? <p>{q.criteria.join(' → ')}</p> : null}
                    {q.type === 'choice' && q.choices?.length ? <p>{q.choices.join(' / ')}</p> : null}
                  </div>
                </div>
              ))}
            </div>
            <div className="judge-policy-preview">
              <div className="judge-policy-preview-title"><ShieldCheck size={14} /> 代码策略（真值表）</div>
              {(preset?.policy || []).map((r) => (
                <div className="judge-policy-rule" key={r.id || r.action}>
                  <span>{r.label || r.action}</span>
                  <code>{r.action}</code>
                </div>
              ))}
            </div>
          </section>
        </div>

        <div className="judge-actions">
          <button className="btn primary" onClick={run} disabled={loading || !manifest} data-testid="judge-run">
            <Play size={15} /> {loading ? '判断中…' : '运行判断'}
          </button>
          <button className="btn" onClick={reset} disabled={loading || !preset} data-testid="judge-reset">
            <RotateCcw size={14} /> 重置预设
          </button>
          <span className="judge-action-hint"><Sparkles size={13} /> 本地离线 · 结果含概率、置信度与 trace</span>
        </div>
        {error && <div className="refused-card judge-error" data-testid="judge-error">{error}</div>}

        {result && (
          <section className="judge-result" data-testid="judge-result">
            <div className="judge-verdict">
              <div>
                <span className="judge-verdict-kicker">代码策略裁决</span>
                <h2 data-testid="judge-verdict">{result.decision.verdict}</h2>
                <p>{result.decision.summary}</p>
              </div>
              <div className="judge-verdict-meta">
                <span className="context-chip">{result.trace.question_count} 个问题</span>
                <span className="context-chip">{result.trace.took_ms ?? 0} ms</span>
                <span className="context-chip">外部模型未调用</span>
              </div>
            </div>

            <div className="judge-answers-grid">
              {Object.entries(result.answers).map(([qid, answer]) => (
                <AnswerCard key={qid} qid={qid} answer={answer} spec={questionsForView[qid]} />
              ))}
            </div>

            <div className="judge-policy-result" data-testid="judge-policy">
              <h3><ShieldCheck size={16} /> 策略动作（决策在代码）</h3>
              {result.policy.length ? (
                <div className="judge-policy-list">
                  {result.policy.map((m) => (
                    <div className="judge-policy-item" key={m.action} data-testid={'judge-policy-' + m.action}>
                      <CheckCircle2 size={16} />
                      <div>
                        <strong>{m.label || m.action} <code>{m.action}</code></strong>
                        {m.note && <p>{m.note}</p>}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="muted">未命中策略：转人工复核。</p>
              )}
            </div>

            <div className="judge-foot">
              <span><ShieldCheck size={13} /> {result.engine.mode} · {result.engine.external_model_called ? '调用了外部模型' : '外部模型未调用'}</span>
              <span><Code2 size={13} /> {result.engine.architecture || 'State + Questions + Noul/Score/Choice + Decisions in code'}</span>
              <button className="judge-next-link" onClick={() => onNavigate('/engine')}>去决策引擎 <ArrowRight size={13} /></button>
            </div>
          </section>
        )}

        <section className="judge-principles">
          <div><b>State</b><span>证据，不是结论</span></div>
          <div><b>Questions</b><span>Noul / Score / Choice 类型化问题</span></div>
          <div><b>Answers</b><span>概率 + 置信度 + trace，不生成自由文本</span></div>
          <div><b>Decisions in code</b><span>动作由真值表策略决定，可测试、可审计、可复核</span></div>
        </section>
      </main>
      <MobileTabbar active="more" onNavigate={onNavigate} />
    </div>
  );
}
