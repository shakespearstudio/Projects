/* global window */
(function () {
  const API_BASE = (window.__API_BASE__ || '').replace(/\/$/, '');

  const TokenStore = {
    key: 'ods_token',
    userKey: 'ods_user',
    get() { return localStorage.getItem(this.key) || ''; },
    set(t) { localStorage.setItem(this.key, t || ''); },
    clear() { localStorage.removeItem(this.key); localStorage.removeItem(this.userKey); },
    getUser() {
      try { return JSON.parse(localStorage.getItem(this.userKey) || 'null'); }
      catch (_) { return null; }
    },
    setUser(u) { localStorage.setItem(this.userKey, JSON.stringify(u || null)); },
  };

  async function request(path, opts = {}) {
    const headers = Object.assign({}, opts.headers || {});
    const token = TokenStore.get();
    if (token && !headers['Authorization']) headers['Authorization'] = 'Bearer ' + token;

    let body = opts.body;
    if (body && !(body instanceof FormData) && typeof body === 'object') {
      headers['Content-Type'] = headers['Content-Type'] || 'application/json';
      body = JSON.stringify(body);
    }

    const resp = await fetch(API_BASE + path, { ...opts, headers, body });
    const text = await resp.text();
    let data = null;
    if (text) {
      try { data = JSON.parse(text); } catch (_) { data = text; }
    }
    if (!resp.ok) {
      const msg = (data && data.detail) || resp.statusText || '请求失败';
      const err = new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  const API = {
    base: API_BASE,
    TokenStore,

    async register({ email, password, full_name }) {
      const data = await request('/api/auth/register', {
        method: 'POST', body: { email, password, full_name },
      });
      TokenStore.set(data.access_token); TokenStore.setUser(data.user);
      return data;
    },

    async login({ email, password }) {
      const data = await request('/api/auth/login-json', {
        method: 'POST', body: { email, password },
      });
      TokenStore.set(data.access_token); TokenStore.setUser(data.user);
      return data;
    },

    async me() { return request('/api/auth/me'); },

    async createProject(fd) {
      return request('/api/projects', { method: 'POST', body: fd });
    },

    async listProjects() { return request('/api/projects'); },
    async getProject(id) { return request('/api/projects/' + id); },
    async retryProject(id) { return request('/api/projects/' + id + '/retry', { method: 'POST' }); },

    resultUrl(id) {
      const token = TokenStore.get();
      return `${API_BASE}/api/projects/${id}/result${token ? '?_t=' + Date.now() : ''}`;
    },
    floorplanUrl(id) { return `${API_BASE}/api/projects/${id}/floorplan`; },

    // admin
    async adminStats() { return request('/api/admin/stats'); },
    async adminUsers() { return request('/api/admin/users'); },
    async adminUpdateUser(id, payload) {
      return request('/api/admin/users/' + id, { method: 'PATCH', body: payload });
    },
    async adminDeleteUser(id) {
      return request('/api/admin/users/' + id, { method: 'DELETE' });
    },
    async adminProjects() { return request('/api/admin/projects'); },
    async adminGetProject(id) { return request('/api/admin/projects/' + id); },
    async adminRetry(id) {
      return request('/api/admin/projects/' + id + '/retry', { method: 'POST' });
    },
    async adminDeleteProject(id) {
      return request('/api/admin/projects/' + id, { method: 'DELETE' });
    },

    // 下载受保护资源（走 fetch 带 token），返回 blob URL
    async fetchBlobURL(path) {
      const resp = await fetch(API_BASE + path, {
        headers: { Authorization: 'Bearer ' + TokenStore.get() },
      });
      if (!resp.ok) throw new Error('下载失败');
      const blob = await resp.blob();
      return URL.createObjectURL(blob);
    },
  };

  window.API = API;
})();
