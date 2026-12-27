import { Component, type ErrorInfo, type ReactNode } from 'react';

export default class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('ZhiWen UI error', error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="error-boundary">
          <div className="brand-logo">智</div>
          <h2>页面遇到了一点问题</h2>
          <p>可以刷新页面重试；如果问题持续出现，请查看浏览器控制台或后端日志。</p>
          <pre>{this.state.error.message}</pre>
          <button className="btn primary" onClick={() => window.location.reload()}>刷新页面</button>
        </div>
      );
    }
    return this.props.children;
  }
}
