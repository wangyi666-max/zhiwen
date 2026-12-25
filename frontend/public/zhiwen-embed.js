(function (global) {
  'use strict';

  function buildUrl(baseUrl, opts) {
    var base = (baseUrl || global.location.origin || '').replace(/\/$/, '');
    var params = new URLSearchParams();
    params.set('embed', '1');
    if (opts.packId) params.set('pack', opts.packId);
    if (opts.roleId) params.set('role', opts.roleId);
    if (opts.token) params.set('token', opts.token);
    if (opts.theme) params.set('theme', opts.theme);
    return base + '/?' + params.toString() + '#/chat';
  }

  function mount(options) {
    var opts = options || {};
    var container = typeof opts.container === 'string' ? document.querySelector(opts.container) : opts.container;
    if (!container) throw new Error('ZhiWenEmbed: container not found');
    var iframe = document.createElement('iframe');
    iframe.src = buildUrl(opts.baseUrl, opts);
    iframe.className = 'zhiwen-embed-frame';
    iframe.title = opts.title || '智问 ZhiWen';
    iframe.style.width = '100%';
    iframe.style.height = opts.height || '720px';
    iframe.style.border = '0';
    iframe.style.borderRadius = opts.borderRadius || '12px';
    iframe.style.background = '#fff';
    iframe.setAttribute('allow', 'clipboard-write');
    container.innerHTML = '';
    container.appendChild(iframe);

    function post(type, payload) {
      if (!iframe.contentWindow) return;
      iframe.contentWindow.postMessage(Object.assign({ source: 'zhiwen-host', type: type }, payload || {}), '*');
    }

    function onMessage(ev) {
      if (ev.source !== iframe.contentWindow) return;
      var d = ev.data || {};
      if (d.source !== 'zhiwen') return;
      if (d.type === 'ready' && typeof opts.onReady === 'function') opts.onReady(d);
      if (d.type === 'navigate' && typeof opts.onNavigate === 'function') opts.onNavigate(d.path, d);
      if (d.type === 'result' && typeof opts.onResult === 'function') opts.onResult(d.message, d);
      if (d.type === 'role' && typeof opts.onRoleChange === 'function') opts.onRoleChange(d.roleId, d);
      if (d.type === 'pack' && typeof opts.onPackChange === 'function') opts.onPackChange(d.packId, d);
    }

    global.addEventListener('message', onMessage);
    return {
      iframe: iframe,
      post: post,
      ask: function (question) { post('zhiwen:ask', { question: question }); },
      navigate: function (path) { post('zhiwen:navigate', { path: path }); },
      setRole: function (roleId) { post('zhiwen:setRole', { roleId: roleId }); },
      setPack: function (packId) { post('zhiwen:setPack', { packId: packId }); },
      destroy: function () {
        global.removeEventListener('message', onMessage);
        if (iframe.parentNode) iframe.parentNode.removeChild(iframe);
      },
    };
  }

  global.ZhiWenEmbed = { mount: mount, buildUrl: buildUrl };
})(window);
