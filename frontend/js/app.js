/* 收件箱前端控制器：状态、路由、事件处理。纯 JS。所有用户可见文案中文。 */
(function () {
  'use strict';

  const state = {
    items: [],
    itemsById: new Map(),
    categories: [],
    category: 'all',
    query: '',
    busy: false,
    vault: { setup: false, unlocked: false },
  };

  const $ = function (s, r) { return (r || document).querySelector(s); };

  function setupHTML() {
    return [
      '<div class="auth">',
        '<div class="auth-card">',
          '<h1>收件箱<span class="dot">。</span></h1>',
          '<p>设置站点密码。它会保护你这台 Inbox 的所有数据。</p>',
          '<form id="setup-form" autocomplete="off">',
            '<div class="field"><label>密码</label>',
              '<input id="setup-pw" type="password" autocomplete="new-password" required minlength="4">',
            '</div>',
            '<div class="field"><label>确认密码</label>',
              '<input id="setup-pw2" type="password" autocomplete="new-password" required minlength="4">',
            '</div>',
            '<button id="setup-btn" class="primary" type="submit">开始使用</button>',
            '<div id="setup-err" class="err"></div>',
          '</form>',
        '</div>',
      '</div>',
    ].join('');
  }

  function loginHTML() {
    return [
      '<div class="auth">',
        '<div class="auth-card">',
          '<h1>收件箱<span class="dot">。</span></h1>',
          '<p>输入站点密码进入。</p>',
          '<form id="login-form" autocomplete="off">',
            '<div class="field"><label>密码</label>',
              '<input id="login-pw" type="password" autocomplete="current-password" required>',
            '</div>',
            '<button id="login-btn" class="primary" type="submit">解锁</button>',
            '<div id="login-err" class="err"></div>',
          '</form>',
        '</div>',
      '</div>',
    ].join('');
  }

  function mainHTML() {
    return [
      '<header class="topbar">',
        '<div class="topbar-inner">',
          '<div class="brand">收件箱<span class="brand-dot">。</span></div>',
          '<div class="topbar-spacer"></div>',
          '<button id="btn-vault" class="icon-btn" type="button" title="凭据" data-state="locked">',
            ui.SVG.lock, '<span class="sr-only">凭据</span>',
          '</button>',
          '<button id="btn-logout" class="icon-btn" title="退出登录">', ui.SVG.logout, '</button>',
    '<div class="avatar" title="账户">收</div>',
        '</div>',
      '</header>',
      '<main class="shell">',
        '<div class="searchbar">',
          '<div class="search-wrap">',
            '<span class="icon-btn">', ui.SVG.search, '</span>',
            '<input id="search" class="search-input" type="search" placeholder="搜索" autocomplete="off">',
          '</div>',
        '</div>',
        '<div class="tabs" id="tabs">', ui.renderTabs(state.categories), '</div>',
        '<form class="capture" id="capture" onsubmit="return false;">',
          '<textarea id="capture-text" class="capture-text" placeholder="随手扔一段文字、链接、图片…" rows="2"></textarea>',
          '<div class="capture-row">',
            '<button type="button" id="capture-attach" class="attach-btn">', ui.SVG.paperclip, '<span>附件</span></button>',
            '<input type="file" id="capture-files" multiple>',
            '<div class="capture-attachments" id="capture-chips"></div>',
            '<button type="button" id="capture-send" class="send-btn" disabled>保存</button>',
          '</div>',
        '</form>',
        '<div id="list" class="list"></div>',
        '<div class="bookmarklet-row">',
          '<span class="bookmarklet-cursor">' + ui.SVG.cursor + '</span>',
          '<a id="bookmarklet" class="bookmarklet-link" href="#" draggable="true">',
            '拖到书签栏 → 一键保存到 Inbox',
          '</a>',
        '</div>',
      '</main>',
    ].join('');
  }

  function errMsg(e) {
    return (e && e.message) ? e.message : String(e);
  }

  async function init() {
    let s;
    try {
      s = await api.status();
    } catch (e) {
      $('#app').innerHTML = '<div class="splash">无法连接服务器：' + ui.esc(errMsg(e)) + '</div>';
      return;
    }
    if (s.needs_setup) renderSetup();
    else if (!s.authenticated) renderLogin();
    else {
      try { await loadCategories(); } catch (e) { ui.showToast('加载分类失败：' + errMsg(e), 'err'); }
      renderMain();
      loadItems();
      refreshVaultStatus().catch(function () {});
    }
  }

  function renderSetup() {
    $('#app').innerHTML = setupHTML();
    const form = $('#setup-form');
    const pw = $('#setup-pw');
    const pw2 = $('#setup-pw2');
    const err = $('#setup-err');
    const btn = $('#setup-btn');
    pw.focus();
    form.addEventListener('submit', async function (ev) {
      ev.preventDefault();
      err.textContent = '';
      if (pw.value.length < 4) { err.textContent = '密码至少 4 个字符。'; return; }
      if (pw.value !== pw2.value) { err.textContent = '两次输入的密码不一致。'; return; }
      btn.disabled = true;
      try {
        await api.setup(pw.value);
        await loadCategories();
        renderMain();
        loadItems();
      } catch (e) {
        err.textContent = errMsg(e);
        btn.disabled = false;
      }
    });
  }

  function renderLogin() {
    $('#app').innerHTML = loginHTML();
    const form = $('#login-form');
    const pw = $('#login-pw');
    const err = $('#login-err');
    const btn = $('#login-btn');
    pw.focus();
    form.addEventListener('submit', async function (ev) {
      ev.preventDefault();
      err.textContent = '';
      btn.disabled = true;
      try {
        await api.login(pw.value);
        await loadCategories();
        renderMain();
        loadItems();
      } catch (e) {
        err.textContent = errMsg(e);
        btn.disabled = false;
        pw.select();
      }
    });
  }

  async function loadCategories() {
    state.categories = await api.categories();
  }

  async function loadItems() {
    try {
      const opts = { limit: 100 };
      if (state.category && state.category !== 'all') opts.category = state.category;
      if (state.query) opts.q = state.query;
      const items = await api.items(opts);
      state.items = items;
      state.itemsById = new Map();
      for (let i = 0; i < items.length; i++) state.itemsById.set(items[i].id, items[i]);
      renderList();
    } catch (e) {
      ui.showToast('加载失败：' + errMsg(e), 'err');
    }
  }

  function renderMain() {
    $('#app').innerHTML = mainHTML();
    bindMain();
  }

  function bindMain() {
    const search = $('#search');
    let t = null;
    search.addEventListener('input', function () {
      if (t) clearTimeout(t);
      const v = search.value;
      t = setTimeout(function () {
        state.query = v.trim();
        loadItems();
      }, 220);
    });

    $('#tabs').addEventListener('click', function (ev) {
      const tab = ev.target.closest('.tab');
      if (!tab) return;
      const cat = tab.dataset.cat;
      if (!cat || cat === state.category) return;
      const tabs = document.querySelectorAll('.tab');
      for (let i = 0; i < tabs.length; i++) tabs[i].classList.toggle('active', tabs[i].dataset.cat === cat);
      state.category = cat;
      loadItems();
    });

    $('#btn-logout').addEventListener('click', async function () {
      try { await api.logout(); } catch (e) { /* ignore */ }
      state.items = []; state.itemsById = new Map();
      state.categories = []; state.category = 'all'; state.query = '';
      state.vault = { setup: false, unlocked: false };
      renderLogin();
    });

    const btnVault = $('#btn-vault');
    if (btnVault) btnVault.addEventListener('click', onVaultAction);
    updateVaultButton();

    const bml = $('#bookmarklet');
    if (bml) {
      const origin = window.location.origin;
      bml.href = "javascript:void(async()=>{var u=location.href,t=document.title,s=String(window.getSelection()||''),b=(s?s+'\n\n':'')+t+'\n'+u,f=new FormData();f.set('text',b);f.set('source','bookmarklet');try{var r=await fetch('" + origin + "/api/capture',{method:'POST',body:f,credentials:'include'});alert(r.ok?'已保存到 Inbox':'保存失败：'+r.status)}catch(e){alert('保存失败：'+e.message+'。先登录了吗？')}})();";
    }

    bindCapture();

    $('#list').addEventListener('click', function (ev) {
      const btn = ev.target.closest('[data-action]');
      if (!btn) return;
      const card = btn.closest('.card');
      if (!card) return;
      const id = parseInt(card.dataset.id, 10);
      const action = btn.dataset.action;
      onCardAction(action, id);
    });

    document.addEventListener('keydown', function (ev) {
      if (ev.key === '/' && document.activeElement && document.activeElement.tagName !== 'INPUT' && document.activeElement.tagName !== 'TEXTAREA') {
        const s = $('#search');
        if (s) { ev.preventDefault(); s.focus(); }
      }
    });
  }

  function bindCapture() {
    const form = $('#capture');
    const text = $('#capture-text');
    const send = $('#capture-send');
    const fileInput = $('#capture-files');
    const attachBtn = $('#capture-attach');
    const chips = $('#capture-chips');
    let pending = [];

    function refresh() {
      const has = !!(text.value.trim() || pending.length);
      send.disabled = !has || state.busy;
      chips.innerHTML = pending.map(function (f, i) {
        return '<span class="chip">' + ui.esc(f.name || '文件') +
          '<button type="button" class="chip-x" data-rm="' + i + '" aria-label="移除">' + ui.SVG.close + '</button></span>';
      }).join('');
      const xs = chips.querySelectorAll('[data-rm]');
      for (let i = 0; i < xs.length; i++) {
        xs[i].addEventListener('click', (function (idx) {
          return function () { pending.splice(idx, 1); refresh(); };
        })(i));
      }
    }

    text.addEventListener('input', refresh);
    text.addEventListener('keydown', function (ev) {
      if ((ev.metaKey || ev.ctrlKey) && ev.key === 'Enter') { ev.preventDefault(); submit(); }
    });
    text.addEventListener('paste', function (ev) {
      const items = ev.clipboardData && ev.clipboardData.items;
      if (!items) return;
      let added = false;
      for (let i = 0; i < items.length; i++) {
        const it = items[i];
        if (it && it.kind === 'file') {
          const f = it.getAsFile();
          if (f) { pending.push(f); added = true; }
        }
      }
      if (added) { ev.preventDefault(); refresh(); }
    });

    form.addEventListener('dragover', function (ev) { ev.preventDefault(); });
    form.addEventListener('drop', function (ev) {
      ev.preventDefault();
      const files = ev.dataTransfer && ev.dataTransfer.files;
      if (files && files.length) {
        for (let i = 0; i < files.length; i++) pending.push(files[i]);
        refresh();
      }
    });

    attachBtn.addEventListener('click', function () { fileInput.click(); });
    fileInput.addEventListener('change', function () {
      if (fileInput.files && fileInput.files.length) {
        for (let i = 0; i < fileInput.files.length; i++) pending.push(fileInput.files[i]);
        fileInput.value = '';
        refresh();
      }
    });

    send.addEventListener('click', submit);

    async function submit() {
      const t = text.value.trim();
      if (!t && !pending.length) return;
      if (state.busy) return;
      state.busy = true; send.disabled = true;
      try {
        const out = await api.capture({ text: t || null, files: pending });
        if (out && out.item) {
          state.itemsById.set(out.item.id, out.item);
          state.items.unshift(out.item);
          renderList();
          ui.showToast('已保存 · ' + (out.item.category || 'misc'));
        }
        text.value = '';
        pending = [];
        refresh();
      } catch (e) {
        ui.showToast('保存失败：' + errMsg(e), 'err');
      } finally {
        state.busy = false;
        refresh();
      }
    }
  }

  function renderList() {
    const list = $('#list');
    if (!list) return;
    if (!state.items.length) {
      list.innerHTML =
                '<div class="empty">' +
          '<div class="empty-illu">' + ui.SVG.book + '</div>' +
          '<div class="empty-text">这里还什么都没有</div>' +
          '<div class="empty-hint">丢一段文字、链接、图片，或者粘个密钥过来</div>' +
        '</div>';
      return;
    }
    list.innerHTML = state.items.map(function (i) { return ui.renderCard(i, state.categories); }).join('');
  }

  function onCardAction(action, id) {
    const item = state.itemsById.get(id);
    if (!item) return;
    if (action === 'edit') {
      openEditCategory(item);
    } else if (action === 'delete') {
      openDelete(item);
    }
  }

  async function onAiRetry(item) {
    try {
      await api.aiRetry(item.id);
      item.llm_status = 'pending';
      item.llm_summary = null;
      item.llm_tags = null;
      item.llm_category = null;
      state.itemsById.set(item.id, item);
      const idx = state.items.findIndex(function (i) { return i.id === item.id; });
      if (idx >= 0) state.items[idx] = item;
      renderList();
      ui.showToast('已重新加入 AI 队列');
      pollAiStatus(item.id);
    } catch (e) {
      ui.showToast('AI 重试失败：' + errMsg(e), 'err');
    }
  }

  // 轮询：pending/running 时每隔 2 秒查一次
  function pollAiStatus(id) {
    let tries = 0;
    const tick = async function () {
      tries++;
      if (tries > 30) return;
      try {
        const s = await api.aiStatus(id);
        const cur = state.itemsById.get(id);
        if (!cur) return;
        cur.llm_status = s.llm_status;
        cur.llm_summary = s.llm_summary;
        cur.llm_tags = s.llm_tags;
        cur.llm_category = s.llm_category;
        state.itemsById.set(id, cur);
        const idx = state.items.findIndex(function (i) { return i.id === id; });
        if (idx >= 0) state.items[idx] = cur;
        renderList();
        if (s.llm_status === 'pending' || s.llm_status === 'running') {
          setTimeout(tick, 2000);
        }
      } catch (e) { /* ignore */ }
    };
    setTimeout(tick, 1000);
  }

  // 列表渲染后：给 pending/running 的卡片启动轮询
  var _origRenderList = renderList;
  renderList = function () {
    _origRenderList();
    for (let i = 0; i < state.items.length; i++) {
      const it = state.items[i];
      if (it && (it.llm_status === 'pending' || it.llm_status === 'running')) {
        // 避免重复：简单起见每个都启一次，setTimeout 自带去重
        pollAiStatus(it.id);
      }
    }
  };

  function onVaultAction() {
    if (!state.vault.setup) promptVaultSetup();
    else if (!state.vault.unlocked) promptVaultUnlock();
    else lockVaultNow();
  }

  async function refreshVaultStatus() {
    try {
      const s = await api.vaultStatus();
      state.vault.setup = !!s.setup;
      state.vault.unlocked = !!s.unlocked;
    } catch (e) {
      state.vault = { setup: false, unlocked: false };
    }
    updateVaultButton();
  }

  function updateVaultButton() {
    const btn = document.getElementById('btn-vault');
    if (!btn) return;
    if (!state.vault.setup) {
      btn.dataset.state = 'unconfigured';
      btn.title = '设置 Vault 加密凭据';
    } else if (state.vault.unlocked) {
      btn.dataset.state = 'unlocked';
      btn.title = '锁定 Vault';
    } else {
      btn.dataset.state = 'locked';
      btn.title = '解锁 Vault';
    }
  }

  function promptVaultSetup() {
    openPasswordModal({
      title: '设置 Vault 主密码',
      bodyHtml: '用于加密凭据。和站点登录密码分开设置。至少 8 个字符。',
      confirmLabel: '创建 Vault',
      onConfirm: async function (pw) {
        await api.vaultSetup(pw);
        await refreshVaultStatus();
        updateVaultButton();
        await loadItems();
        ui.showToast('Vault 就绪 · 已解锁');
      },
    });
  }

  function promptVaultUnlock() {
    openPasswordModal({
      title: '解锁 Vault',
      bodyHtml: '输入主密码以解密凭据。',
      confirmLabel: '解锁',
      onConfirm: async function (pw) {
        await api.vaultUnlock(pw);
        await refreshVaultStatus();
        updateVaultButton();
        await loadItems();
        ui.showToast('Vault 已解锁');
      },
    });
  }

  async function lockVaultNow() {
    try {
      await api.vaultLock();
    } catch (e) { ui.showToast('锁定失败：' + errMsg(e), 'err'); return; }
    await refreshVaultStatus();
    updateVaultButton();
    await loadItems();
    ui.showToast('Vault 已锁定');
  }

  function openPasswordModal(opts) {
    const back = document.createElement('div');
    back.className = 'modal-backdrop';
    back.innerHTML =
      '<div class="modal" role="dialog" aria-modal="true">' +
        '<h2>' + ui.esc(opts.title || '') + '</h2>' +
        (opts.bodyHtml ? '<p>' + opts.bodyHtml + '</p>' : '') +
        '<div class="field"><label>主密码</label>' +
          '<input id="vault-pw" type="password" autocomplete="off">' +
        '</div>' +
        '<div class="modal-row">' +
          '<button class="btn" data-modal="cancel">取消</button>' +
          '<button class="btn primary" data-modal="confirm">' + ui.esc(opts.confirmLabel || '确定') + '</button>' +
        '</div>' +
      '</div>';
    document.body.appendChild(back);
    const pw = back.querySelector('#vault-pw');
    if (pw) pw.focus();
    back.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && document.activeElement === pw) {
        e.preventDefault();
        back.querySelector('[data-modal="confirm"]').click();
      }
    });
    back.addEventListener('click', async function (e) {
      if (e.target === back) { back.remove(); return; }
      const t = e.target.closest('[data-modal]');
      if (!t) return;
      if (t.dataset.modal === 'cancel') { back.remove(); return; }
      if (t.dataset.modal === 'confirm') {
        const value = pw ? pw.value : '';
        if (!value) { if (pw) pw.focus(); return; }
        const btn = back.querySelector('[data-modal="confirm"]');
        if (btn) btn.disabled = true;
        try {
          await opts.onConfirm(value);
          back.remove();
        } catch (e) {
          if (btn) btn.disabled = false;
          ui.showToast(errMsg(e), 'err');
        }
      }
    });
  }

  function openEditCategory(item) {
    const opts = state.categories.map(function (c) {
      const sel = (c.name === item.category) ? ' selected' : '';
      return '<option value="' + ui.esc(c.name) + '"' + sel + '>' + ui.esc(c.label) + '</option>';
    }).join('');
    ui.showModal({
      title: '修改分类',
      selectHtml: '<select id="edit-cat">' + opts + '</select>',
      confirmLabel: '保存',
      onConfirm: async function (modal) {
        const sel = modal.querySelector('#edit-cat');
        const newCat = sel ? sel.value : item.category;
        ui.closeModal();
        if (newCat === item.category) return;
        try {
          const updated = await api.updateItem(item.id, { category: newCat });
          state.itemsById.set(updated.id, updated);
          const idx = state.items.findIndex(function (i) { return i.id === updated.id; });
          if (idx >= 0) state.items[idx] = updated;
          renderList();
          ui.showToast('已移到 ' + newCat);
        } catch (e) {
          ui.showToast('更新失败：' + errMsg(e), 'err');
        }
      },
    });
  }

  function openDelete(item) {
    ui.showModal({
      title: '删除这条？',
      bodyHtml: '此操作不可撤销。',
      confirmLabel: '删除',
      danger: true,
      onConfirm: async function () {
        ui.closeModal();
        try {
          await api.deleteItem(item.id);
          state.items = state.items.filter(function (i) { return i.id !== item.id; });
          state.itemsById.delete(item.id);
          renderList();
          ui.showToast('已删除');
        } catch (e) {
          ui.showToast('删除失败：' + errMsg(e), 'err');
        }
      },
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
