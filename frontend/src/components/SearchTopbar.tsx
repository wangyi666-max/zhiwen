import { Command, Download, Smartphone } from 'lucide-react';
import type { Role } from '../types';
import { useInstallPrompt } from '../pwa';
import { OfflineBanner, SkipLink, toast } from './ui';

const NAV = [
  { key: 'search', label: '通用搜索', path: '/search' },
  { key: 'judge', label: '判断台', path: '/judge' },
  { key: 'engine', label: '决策引擎', path: '/engine' },
  { key: 'chat', label: '智能问数', path: '/chat' },
  { key: 'documents', label: '文档知识库', path: '/admin/documents' },
  { key: 'delivery', label: '交付中心', path: '/delivery' },
  { key: 'more', label: '更多', path: '/more' },
];

export default function SearchTopbar({
  active,
  roleId,
  roles,
  onChangeRole,
  onNavigate,
  llmReady,
  onlineEnabled,
  showOnlinePill = false,
}: {
  active: string;
  roleId: string;
  roles: Role[];
  onChangeRole: (id: string) => void;
  onNavigate: (path: string) => void;
  llmReady?: boolean;
  onlineEnabled?: boolean;
  showOnlinePill?: boolean;
}) {
  const { canInstall, installed, promptInstall } = useInstallPrompt();

  const install = async () => {
    if (canInstall) {
      const accepted = await promptInstall();
      if (accepted) toast('已开始安装智问到手机/电脑');
      return;
    }
    if (installed) {
      toast('智问已安装到当前设备');
      return;
    }
    toast('在浏览器菜单选择「安装应用 / 添加到主屏幕」即可安装到手机或电脑');
  };

  return (
    <>
      <SkipLink />
      <OfflineBanner />
      <header className="search-topbar">
      <button className="search-brand" onClick={() => onNavigate('/search')} title="返回智问搜索首页">
        <div className="brand-logo">智</div>
        <div>
          <div className="brand-name">智问 ZhiWen</div>
          <div className="brand-sub">问 → 判 → 办 · 决策操作系统</div>
        </div>
      </button>
      <nav className="search-nav" aria-label="主导航">
        {NAV.map((item) => (
          <button
            key={item.key}
            className={active === item.key ? 'active' : ''}
            onClick={() => onNavigate(item.path)}
            aria-current={active === item.key ? 'page' : undefined}
          >
            {item.label}
          </button>
        ))}
      </nav>
      <div className="search-top-right">
        <button className="command-trigger" onClick={() => window.dispatchEvent(new Event('zw:open-command-palette'))} title="快速导航（Ctrl/Cmd + K）" data-testid="command-trigger">
          <Command size={14} /><span>快速导航</span><kbd>⌘K</kbd>
        </button>
        <select className="search-role-select" value={roleId} onChange={(e) => onChangeRole(e.target.value)} title="当前数据权限角色" aria-label="当前数据权限角色">
          {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
        {showOnlinePill && (
          <span className={`pill ${onlineEnabled ? 'ok' : 'warn'}`}>
            {onlineEnabled ? '在线搜索已启用' : '在线搜索未启用'}
          </span>
        )}
        <span className={`pill ${llmReady ? 'ok' : 'warn'}`}>{llmReady ? 'LLM 已配置' : '离线模式'}</span>
        <button className="install-btn" onClick={install} title="安装到手机/电脑" aria-label="安装到手机/电脑" data-testid="install-app-btn">
          {canInstall ? <Download size={15} /> : <Smartphone size={15} />}
          <span className="install-label">{installed ? '已安装' : '安装'}</span>
        </button>
      </div>
      </header>
    </>
  );
}
