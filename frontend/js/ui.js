/* 渲染辅助：纯 DOM，无框架。所有用户可见文案中文。 */
(function () {
  'use strict';

  const SVG = {
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"></circle><line x1="20" y1="20" x2="16.65" y2="16.65"></line></svg>',
    logout: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path><polyline points="16 17 21 12 16 7"></polyline><line x1="21" y1="12" x2="9" y2="12"></line></svg>',
    paperclip: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"></path></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>',
    edit: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path></svg>',
    trash: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6l-2 14a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2L5 6"></path><path d="M10 11v6"></path><path d="M14 11v6"></path></svg>',
    lock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>',
    eye: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>',
    book: '<svg viewBox="0 0 200 100" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M30 30 Q50 25 70 30 L70 75 Q50 70 30 75 Z"/><line x1="50" y1="30" x2="50" y2="72"/><path d="M70 35 Q90 30 110 35 L110 80 Q90 75 70 80 Z"/><line x1="90" y1="35" x2="90" y2="77"/><line x1="75" y1="42" x2="105" y2="40"/><line x1="75" y1="48" x2="105" y2="46"/><line x1="75" y1="54" x2="100" y2="52"/><circle cx="18" cy="20" r="2" fill="currentColor" stroke="none"/><circle cx="125" cy="22" r="1.5" fill="currentColor" stroke="none"/><circle cx="120" cy="58" r="2" fill="currentColor" stroke="none"/><circle cx="22" cy="58" r="1.5" fill="currentColor" stroke="none"/><line x1="15" y1="40" x2="22" y2="38"/><line x1="130" y1="68" x2="138" y2="70"/><line x1="115" y1="78" x2="122" y2="80"/></svg>',
    cursor: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M5.5 3.21V20.8c0 .45.54.67.85.35l4.86-4.86a.5.5 0 0 1 .35-.15h6.87c.45 0 .67-.54.35-.85L6.35 2.85a.5.5 0 0 0-.85.36z"/></svg>',
    eyeoff: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"></path><line x1="1" y1="1" x2="23" y2="23"></line></svg>',
  };

  function esc(s) {
    if (s == null) return '';
    return String(s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function linkify(text) {
    if (!text) return '';
    const urlRe = /(https?:\/\/[^\s<>"\')]]+)/g;
    return esc(text).replace(urlRe, function (m) {
      return '<a href="' + m + '" target="_blank" rel="noopener noreferrer">' + m + '</a>';
    });
  }

  function fmtTime(iso) {
    if (!iso) return '';
    const d = new Date(iso.endsWith('Z') ? iso : (iso + 'Z'));
    if (isNaN(d.getTime())) return '';
    const now = new Date();
    const diff = (now - d) / 1000;
    if (diff < 60) return '刚刚';
    if (diff < 3600) return Math.floor(diff / 60) + ' 分钟前';
    if (diff < 86400) return Math.floor(diff / 3600) + ' 小时前';
    if (diff < 86400 * 7) return Math.floor(diff / 86400) + ' 天前';
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return y + '-' + m + '-' + day;
  }

  function categoryByName(categories, name) {
    if (!categories) return null;
    for (let i = 0; i < categories.length; i++) {
      if (categories[i].name === name) return categories[i];
    }
    return null;
  }

  function renderCard(item, categories) {
    const cat = categoryByName(categories, item.category) || { name: item.category, label: item.category };
    const isVault = !!item.is_vault;

    const locked = !!item.locked;
    const text = item.text_content || '';
    const preview = item.preview || '';
    const aiSummary = item.llm_summary || '';
    const aiStatus = item.llm_status || '';
    let textHtml = '';
    if (isVault && locked) {
      textHtml =
        '<div class="card-text redacted" data-role="body">' +
        esc(preview) +
        ' <span class="card-hint">已锁定 · 解锁后查看</span>' +
        '</div>';
    } else {
      textHtml = '<div class="card-text" data-role="body">' + linkify(text) + '</div>';
    }

    // M4: AI 摘要行
    let aiHtml = '';
    if (aiStatus === 'pending' || aiStatus === 'running') {
      aiHtml = '<div class="card-ai pending"><span class="dot"></span>AI 分析中…</div>';
    } else if (aiStatus === 'failed') {
      aiHtml = '<div class="card-ai failed">AI 分析失败'+ '<button class="ai-retry-btn" data-action="ai-retry">重试</button>'+ '</div>';
    } else if (aiStatus === 'done' && aiSummary) {
      aiHtml = '<div class="card-ai done"><span class="badge-ai">AI</span>' + esc(aiSummary) + '</div>';
    }

    const imageAsset = (item.assets || []).find(function (a) { return a.kind === 'image' && a.thumb_url; });
    const thumb = imageAsset
      ? '<div class="card-thumb"><img src="' + esc(imageAsset.thumb_url) + '" alt="" loading="lazy"></div>'
      : '';

    return (
      '<article class="card' + (isVault ? ' vault' : '') + '" data-id="' + item.id + '" data-cat="' + esc(cat.name) + '">' +
        thumb +
        '<div class="card-main">' +
          '<div class="card-head">' +
            '<span class="badge" data-cat="' + esc(cat.name) + '"><span class="dot"></span>' + esc(cat.label) + '</span>' +
            (isVault ? '<span class="badge" data-cat="vault" title="凭据">' + SVG.lock + '</span>' : '') +
            '<span class="card-time">' + esc(fmtTime(item.created_at)) + '</span>' +
            '<span class="card-actions">' +
              '<button class="icon-btn" data-action="edit" title="修改分类">' + SVG.edit + '</button>' +
              '<button class="icon-btn" data-action="delete" title="删除">' + SVG.trash + '</button>' +
            '</span>' +
          '</div>' +
          textHtml +
          aiHtml +
        '</div>' +
      '</article>'
    );
  }

  function renderTabs(categories) {
    let html = '<button class="tab" data-cat="all"><span class="dot"></span>全部</button>';
    for (let i = 0; i < categories.length; i++) {
      const c = categories[i];
      html += '<button class="tab" data-cat="' + esc(c.name) + '"><span class="dot"></span>' + esc(c.label) + '</button>';
    }
    return html;
  }

  let _toastTimer = null;
  function showToast(msg, kind) {
    let el = document.querySelector('.toast');
    if (!el) {
      el = document.createElement('div');
      el.className = 'toast';
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.toggle('err', kind === 'err');
    el.classList.add('show');
    if (_toastTimer) clearTimeout(_toastTimer);
    _toastTimer = setTimeout(function () { el.classList.remove('show'); }, 2200);
  }

  function showModal(opts) {
    closeModal();
    const back = document.createElement('div');
    back.className = 'modal-backdrop';
    back.innerHTML =
      '<div class="modal" role="dialog" aria-modal="true">' +
        '<h2>' + esc(opts.title || '') + '</h2>' +
        (opts.bodyHtml ? '<p>' + opts.bodyHtml + '</p>' : '') +
        (opts.selectHtml ? opts.selectHtml : '') +
        '<div class="modal-row">' +
          '<button class="btn" data-modal="cancel">' + esc(opts.cancelLabel || '取消') + '</button>' +
          '<button class="btn ' + (opts.danger ? 'danger' : 'primary') + '" data-modal="confirm">' + esc(opts.confirmLabel || '确定') + '</button>' +
        '</div>' +
      '</div>';
    document.body.appendChild(back);
    back.addEventListener('click', function (e) {
      if (e.target === back) closeModal();
      const t = e.target.closest('[data-modal]');
      if (!t) return;
      if (t.dataset.modal === 'cancel') { closeModal(); return; }
      if (t.dataset.modal === 'confirm') {
        if (opts.onConfirm) opts.onConfirm(back);
      }
    });
    return back;
  }

  function closeModal() {
    const el = document.querySelector('.modal-backdrop');
    if (el) el.remove();
  }

  window.ui = {
    SVG: SVG,
    esc: esc,
    linkify: linkify,
    fmtTime: fmtTime,
    renderCard: renderCard,
    renderTabs: renderTabs,
    showToast: showToast,
    showModal: showModal,
    closeModal: closeModal,
    categoryByName: categoryByName,
  };
})();
