/* Thin fetch wrappers. Same-origin cookies, JSON in/out, FormData for capture. */
(function () {
  'use strict';

  async function jsonOrThrow(res) {
    const text = await res.text();
    let body = null;
    if (text) {
      try { body = JSON.parse(text); } catch (_) { body = { detail: text }; }
    }
    if (!res.ok) {
      const msg = (body && body.detail) ? body.detail : ('HTTP ' + res.status);
      const err = new Error(msg);
      err.status = res.status;
      err.body = body;
      throw err;
    }
    return body;
  }

  const api = {
    async status() {
      const r = await fetch('/api/auth/status', { credentials: 'same-origin' });
      return jsonOrThrow(r);
    },
    async setup(password) {
      const r = await fetch('/api/auth/setup', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
      });
      return jsonOrThrow(r);
    },
    async login(password) {
      const r = await fetch('/api/auth/login', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
      });
      return jsonOrThrow(r);
    },
    async logout() {
      const r = await fetch('/api/auth/logout', {
        method: 'POST', credentials: 'same-origin',
      });
      return jsonOrThrow(r);
    },
    async categories() {
      const r = await fetch('/api/categories', { credentials: 'same-origin' });
      return jsonOrThrow(r);
    },
    async items(opts) {
      opts = opts || {};
      const params = new URLSearchParams();
      if (opts.q) params.set('q', opts.q);
      if (opts.category && opts.category !== 'all') params.set('category', opts.category);
      if (opts.limit) params.set('limit', String(opts.limit));
      if (opts.offset) params.set('offset', String(opts.offset));
      const qs = params.toString();
      const r = await fetch('/api/items' + (qs ? '?' + qs : ''), {
        credentials: 'same-origin',
      });
      return jsonOrThrow(r);
    },
    async updateItem(id, body) {
      const r = await fetch('/api/items/' + id, {
        method: 'PATCH', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body || {}),
      });
      return jsonOrThrow(r);
    },
    async deleteItem(id) {
      const r = await fetch('/api/items/' + id, {
        method: 'DELETE', credentials: 'same-origin',
      });
      return jsonOrThrow(r);
    },
    async capture(args) {
      args = args || {};
      const fd = new FormData();
      if (args.text) fd.set('text', args.text);
      if (args.source) fd.set('source', args.source);
      if (args.sourceMeta) fd.set('source_meta', args.sourceMeta);
      if (args.files && args.files.length) {
        for (let i = 0; i < args.files.length; i++) fd.append('files', args.files[i]);
      }
      const r = await fetch('/api/capture', {
        method: 'POST', credentials: 'same-origin', body: fd,
      });
      return jsonOrThrow(r);
    },
    async vaultStatus() {
      const r = await fetch('/api/vault/status', { credentials: 'same-origin' });
      return jsonOrThrow(r);
    },
    async vaultSetup(password) {
      const r = await fetch('/api/vault/setup', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
      });
      return jsonOrThrow(r);
    },
    async vaultUnlock(password) {
      const r = await fetch('/api/vault/unlock', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
      });
      return jsonOrThrow(r);
    },
    async aiStatus(id) {
      const r = await fetch('/api/items/' + id + '/ai-status', { credentials: 'same-origin' });
      return jsonOrThrow(r);
    },
    async aiRetry(id) {
      const r = await fetch('/api/items/' + id + '/ai-retry', {
        method: 'POST', credentials: 'same-origin',
      });
      return jsonOrThrow(r);
    },
    async vaultLock() {
      const r = await fetch('/api/vault/lock', {
        method: 'POST', credentials: 'same-origin',
      });
      return jsonOrThrow(r);
    },
  };

  window.api = api;
})();
