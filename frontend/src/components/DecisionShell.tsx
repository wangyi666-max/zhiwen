import { Activity, GitBranch, Plug, Scale } from 'lucide-react';
import type { ReactNode } from 'react';
import type { Role } from '../types';
import { OfflineBanner, SkipLink } from './ui';

const NAV = [
  { key: 'decision', label: '决策台', path: '/', icon: Scale },
  { key: 'runs', label: '运行与校准', path: '/runs', icon: Activity },
  { key: 'connect', label: '架构与接入', path: '/connect', icon: Plug },
];

export default function DecisionShell({
  active,
  roleId,
  roles,
  onChangeRole,
  onNavigate,
  llmReady,
  version,
  children,
}: {
  active: 'decision' | 'runs' | 'connect';
  roleId: string;
  roles: Role[];
  onChangeRole: (id: string) => void;
  onNavigate: (path: string) => void;
  llmReady?: boolean;
  version?: string;
  children: ReactNode;
}) {
  return (
    <div className="dec-shell">
      <SkipLink />
      <OfflineBanner />
      <header className="dec-topbar">
        <button className="dec-brand" onClick={() => onNavigate('/')} title="智问决策台首页">
          <span className="brand-logo" aria-hidden="true">智</span>
          <span className="dec-brand-text">
            <span className="dec-brand-name">智问 ZhiWen</span>
            <span className="dec-brand-sub">Jev-native Decision OS</span>
          </span>
        </button>
        <nav className="dec-nav" aria-label="主导航">
          {NAV.map((item) => {
            const Icon = item.icon;
            const isActive = active === item.key;
            return (
              <button
                key={item.key}
                type="button"
                className={isActive ? 'active' : ''}
                onClick={() => onNavigate(item.path)}
                aria-current={isActive ? 'page' : undefined}
              >
                <Icon size={16} aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
        <div className="dec-top-right">
          <span className="dec-pill" title="本地校准读出，不调用外部模型">
            <GitBranch size={13} aria-hidden="true" /> 本地校准
          </span>
          {roles.length > 0 && (
            <select
              className="dec-role-select"
              value={roleId}
              onChange={(e) => onChangeRole(e.target.value)}
              aria-label="当前数据权限角色"
              title="当前数据权限角色"
            >
              {roles.map((r) => (
                <option key={r.id} value={r.id}>{r.name}</option>
              ))}
            </select>
          )}
          <span className="dec-version" title={llmReady ? 'LLM 已配置（本地读出仍不调用外部模型）' : '离线可用'}>
            v{version || '4.0.0'}
          </span>
        </div>
      </header>
      <main id="main-content" tabIndex={-1} className="dec-main">
        {children}
      </main>
    </div>
  );
}
