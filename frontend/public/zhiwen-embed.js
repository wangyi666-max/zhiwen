(function (global) {
  'use strict';

  function originOf(url) {
    try {
      var u = new URL(url || global.location.href, global.location.href);
      return u.protocol === 'http:' || u.protocol === 'https:' ? u.origin : '*';
    } catch (e) {
      return '*';
    }
  }

  function buildUrl(baseUrl, opts) {
    var base = (baseUrl || global.location.origin || '').replace(/\/$/, '');
    var params = new URLSearchParams();
    params.set('embed', '1');
    if (opts.packId) params.set('pack', opts.packId);
    if (opts.roleId) params.set('role', opts.roleId);
    if (opts.token) params.set('token', opts.token);
    if (opts.theme) params.set('theme', opts.theme);
    var hostOrigin = opts.hostOrigin || global.location.origin;
    if (hostOrigin && hostOrigin !== 'null') params.set('hostOrigin', hostOrigin);
    return base + '/?' + params.toString() + '#/chat';
  }

  function mount(options) {
    var opts = options || {};
    var container = typeof opts.container === 'string' ? document.querySelector(opts.container) : opts.container;
    if (!container) throw new Error('ZhiWenEmbed: container not found');

    var iframe = document.createElement('iframe');
    iframe.className = 'zhiwen-embed-frame';
    iframe.title = opts.title || '智问 ZhiWen';
    iframe.style.width = '100%';
    iframe.style.height = opts.height || '720px';
    iframe.style.border = '0';
    iframe.style.borderRadius = opts.borderRadius || '12px';
    iframe.style.background = '#fff';
    iframe.setAttribute('allow', 'clipboard-write');

    var expectedOrigin = originOf(opts.baseUrl || global.location.origin);
    var targetOrigin = opts.targetOrigin || (expectedOrigin === '*' ? '*' : expectedOrigin);
    var allowedOrigins = opts.allowedOrigins && opts.allowedOrigins.length
      ? opts.allowedOrigins
      : (expectedOrigin !== '*' && expectedOrigin !== 'null' ? [expectedOrigin] : null);
    var ready = false;
    var queue = [];

    function post(type, payload) {
      var msg = Object.assign({ source: 'zhiwen-host', type: type }, payload || {});
      if (!ready) {
        queue.push(msg);
        return;
      }
      if (iframe.contentWindow) iframe.contentWindow.postMessage(msg, targetOrigin);
    }

    function onMessage(ev) {
      if (ev.source !== iframe.contentWindow) return;
      if (allowedOrigins && allowedOrigins.indexOf(ev.origin) === -1) return;
      var d = ev.data || {};
      if (d.source !== 'zhiwen') return;
      if (d.type === 'ready') {
        if (!ready) {
          ready = true;
          var pending = queue.slice();
          queue = [];
          pending.forEach(function (m) {
            if (iframe.contentWindow) iframe.contentWindow.postMessage(m, targetOrigin);
          });
          if (typeof opts.onReady === 'function') opts.onReady(d);
        }
        return;
      }
      if (d.type === 'navigate' && typeof opts.onNavigate === 'function') opts.onNavigate(d.path, d);
      if (d.type === 'result' && typeof opts.onResult === 'function') opts.onResult(d.message, d);
      if (d.type === 'role' && typeof opts.onRoleChange === 'function') opts.onRoleChange(d.roleId, d);
      if (d.type === 'pack' && typeof opts.onPackChange === 'function') opts.onPackChange(d.packId, d);
    }

    global.addEventListener('message', onMessage);
    iframe.src = buildUrl(opts.baseUrl, opts);
    container.innerHTML = '';
    container.appendChild(iframe);

    return {
      iframe: iframe,
      post: post,
      ask: function (question) { post('zhiwen:ask', { question: question }); },
      navigate: function (path) { post('zhiwen:navigate', { path: path }); },
      setRole: function (roleId) { post('zhiwen:setRole', { roleId: roleId }); },
      setPack: function (packId) { post('zhiwen:setPack', { packId: packId }); },
      destroy: function () {
        global.removeEventListener('message', onMessage);
        queue = [];
        if (iframe.parentNode) iframe.parentNode.removeChild(iframe);
      },
    };
  }

  global.ZhiWenEmbed = { mount: mount, buildUrl: buildUrl };
})(window);
