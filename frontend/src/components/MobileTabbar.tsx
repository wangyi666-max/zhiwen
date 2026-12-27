import { ClipboardCheck, FileText, MessageSquareText, MoreHorizontal, Search } from 'lucide-react';

const ITEMS = [
  { key: 'search', label: '搜索', path: '/search', icon: Search },
  { key: 'chat', label: '问数', path: '/chat', icon: MessageSquareText },
  { key: 'documents', label: '文档', path: '/admin/documents', icon: FileText },
  { key: 'delivery', label: '交付', path: '/delivery', icon: ClipboardCheck },
  { key: 'more', label: '更多', path: '/more', icon: MoreHorizontal },
];

export default function MobileTabbar({ active, onNavigate }: { active: string; onNavigate: (path: string) => void }) {
  return (
    <nav className="mobile-tabbar" aria-label="移动端导航">
      {ITEMS.map((item) => {
        const Icon = item.icon;
        return (
          <button
            key={item.key}
            className={active === item.key ? 'active' : ''}
            onClick={() => onNavigate(item.path)}
            aria-current={active === item.key ? 'page' : undefined}
          >
            <Icon size={19} />
            <span>{item.label}</span>
          </button>
        );
      })}
    </nav>
  );
}
