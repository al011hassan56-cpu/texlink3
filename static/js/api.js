// TEXLINK 4.0 API Client — HttpOnly Cookie-First (no JWT persisted in localStorage)
(function purgeLegacyToken() {
  try { localStorage.removeItem('texlink_token'); } catch (_) {}
})();

window.TexlinkAPI = {
  getToken() {
    // JWTs are intentionally NOT persisted in localStorage (HttpOnly cookie is used in browser).
    return '';
  },
  setToken(_token) {
    // Ensure legacy key stays cleared in case any older view calls setToken.
    try { localStorage.removeItem('texlink_token'); } catch (_) {}
  },
  async request(path, options = {}) {
    const headers = Object.assign({ 'Content-Type': 'application/json' }, options.headers || {});
    const res = await fetch(path, {
      method: options.method || 'GET',
      headers,
      body: options.body ? JSON.stringify(options.body) : undefined,
      credentials: 'same-origin',
    });

    let data = null;
    try {
      data = await res.json();
    } catch (_) {
      data = null;
    }

    if (!res.ok) {
      const msg = (data && (data.detail || data.message)) || `خطأ في الاتصال (${res.status})`;
      throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
    }
    return data;
  },
  get(path) {
    return this.request(path, { method: 'GET' });
  },
  post(path, body) {
    return this.request(path, { method: 'POST', body });
  },
  put(path, body) {
    return this.request(path, { method: 'PUT', body });
  },
  del(path) {
    return this.request(path, { method: 'DELETE' });
  },
  async upload(path, formData) {
    const res = await fetch(path, {
      method: 'POST',
      body: formData,
      credentials: 'same-origin',
    });
    let data = null;
    try { data = await res.json(); } catch (_) { data = null; }
    if (!res.ok) {
      const msg = (data && (data.detail || data.message)) || `خطأ في رفع الملف (${res.status})`;
      throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
    }
    return data;
  },
};
