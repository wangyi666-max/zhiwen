import { Children, cloneElement, isValidElement, ReactNode, useEffect, useId, useRef, useState } from 'react';
import { X } from 'lucide-react';

export function toast(message: string, type: 'info' | 'error' = 'info') {
  window.dispatchEvent(new CustomEvent('zw-toast', { detail: { message, type } }));
}

export function ToastHost() {
  const [t, setT] = useState<{ message: string; type: string } | null>(null);
  useEffect(() => {
    let timer: any;
    const handler = (e: any) => {
      setT(e.detail);
      clearTimeout(timer);
      timer = setTimeout(() => setT(null), 2800);
    };
    window.addEventListener('zw-toast', handler);
    return () => {
      window.removeEventListener('zw-toast', handler);
      clearTimeout(timer);
    };
  }, []);
  if (!t) return null;
  return <div className={`toast ${t.type === 'error' ? 'error' : ''}`} role={t.type === 'error' ? 'alert' : 'status'} aria-live={t.type === 'error' ? 'assertive' : 'polite'}>{t.message}</div>;
}

export function Modal({
  title,
  onClose,
  children,
  footer,
  wide,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
}) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDivElement>(null);
  const restoreRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  useEffect(() => {
    restoreRef.current = document.activeElement as HTMLElement | null;
    const node = dialogRef.current;
    const focusables = () => Array.from(node?.querySelectorAll<HTMLElement>('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])') || []).filter((el) => el.getClientRects().length > 0);
    const first = focusables()[0];
    (first || node)?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onCloseRef.current();
        return;
      }
      if (e.key !== 'Tab') return;
      const list = focusables();
      if (!list.length) {
        e.preventDefault();
        node?.focus();
        return;
      }
      const firstEl = list[0];
      const lastEl = list[list.length - 1];
      if (e.shiftKey && (document.activeElement === firstEl || document.activeElement === node)) {
        e.preventDefault();
        lastEl.focus();
      } else if (!e.shiftKey && document.activeElement === lastEl) {
        e.preventDefault();
        firstEl.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      restoreRef.current?.focus?.();
    };
  }, []);
  return (
    <div className="modal-mask" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={dialogRef} className={`modal ${wide ? 'wide' : ''}`} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1}>
        <div className="modal-head">
          <h3 id={titleId}>{title}</h3>
          <div className="grow" />
          <button className="icon-btn" onClick={onClose} aria-label="关闭">
            <X size={18} />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function Field({
  label,
  hint,
  full,
  children,
}: {
  label: string;
  hint?: string;
  full?: boolean;
  children: ReactNode;
}) {
  const id = useId();
  const only = Children.count(children) === 1 && isValidElement(children) ? children : null;
  const childId = only && (only.props as any)?.id ? String((only.props as any).id) : id;
  const control = only ? cloneElement(only as any, { id: childId }) : children;
  return (
    <div className={`field ${full ? 'full' : ''}`}>
      <label htmlFor={childId}>{label}</label>
      {control}
      {hint && <div className="hint">{hint}</div>}
    </div>
  );
}

export function SkipLink({ target = 'main-content' }: { target?: string }) {
  return (
    <a
      className="skip-link"
      href={`#${target}`}
      onClick={(e) => {
        e.preventDefault();
        const el = document.getElementById(target);
        if (el) {
          el.focus();
          el.scrollIntoView({ block: 'start' });
        }
      }}
    >
      跳到主要内容
    </a>
  );
}

export function OfflineBanner() {
  const [offline, setOffline] = useState(() => (typeof navigator !== 'undefined' ? !navigator.onLine : false));
  useEffect(() => {
    const onOnline = () => setOffline(false);
    const onOffline = () => setOffline(true);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);
  if (!offline) return null;
  return (
    <div className="offline-banner" role="status" aria-live="polite">
      当前网络不可用，已进入离线壳；搜索与问数需要联网，恢复网络后会自动重试。
    </div>
  );
}

export function Empty({ text }: { text: string }) {
  return <div className="empty">{text}</div>;
}

export function PathTag({ path }: { path: string }) {
  const map: Record<string, { label: string; cls: string }> = {
    metric: { label: '语义层查询', cls: 'indigo' },
    api: { label: '业务 API', cls: 'cyan' },
    faq: { label: '知识问答', cls: 'green' },
    example: { label: '示例复用', cls: 'indigo' },
    llm_sql: { label: '大模型 SQL', cls: 'amber' },
    clarify: { label: '需要澄清', cls: 'amber' },
    refuse: { label: '超出范围', cls: 'red' },
    search: { label: '综合搜索', cls: 'indigo' },
    multi: { label: '多问题', cls: 'indigo' },
    analysis: { label: '归因分析', cls: 'cyan' },
    chitchat: { label: '对话', cls: 'green' },
    entity: { label: '实体检索', cls: 'cyan' },
    knowledge: { label: '知识检索', cls: 'green' },
    module: { label: '功能导航', cls: 'amber' },
  };
  const m = map[path] || { label: path || '未知', cls: 'gray' };
  return <span className={`tag ${m.cls}`}>{m.label}</span>;
}

export function EngineTag({ engine }: { engine: string }) {
  const map: Record<string, string> = {
    local: '确定性引擎',
    llm: 'LLM',
    api: 'API 网关',
    faq: '知识库',
    example: '示例库',
    rule: '规则路由',
  };
  return <span className="tag gray">{map[engine] || engine}</span>;
}
