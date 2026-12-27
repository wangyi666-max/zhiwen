import { ArrowRight, Compass, Home, Search } from 'lucide-react';

export default function NotFoundPage({ onNavigate }: { onNavigate: (path: string) => void }) {
  return (
    <div className="not-found" data-testid="not-found">
      <div className="not-found-icon"><Compass size={28} /></div>
      <div className="not-found-code">404</div>
      <h2>这个页面不存在</h2>
      <p>可能是链接写错了，或者页面已经移动。你可以回到搜索首页，或从下面几个常用入口继续。</p>
      <div className="not-found-actions">
        <button className="btn primary" onClick={() => onNavigate('/search')}><Search size={15} /> 返回通用搜索</button>
        <button className="btn" onClick={() => onNavigate('/chat')}><Home size={15} /> 去智能问数</button>
        <button className="btn" onClick={() => onNavigate('/more')}>更多功能 <ArrowRight size={14} /></button>
      </div>
    </div>
  );
}
