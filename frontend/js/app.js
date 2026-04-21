/* global API */
(function () {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const STATUS_TEXT = {
    pending: '排队中',
    analyzing: '正在解读设计需求…',
    generating: '正在生成高清方案…',
    completed: '已完成',
    failed: '失败',
  };

  function statusPill(status) {
    const cls = `status-pill status-${status || 'pending'}`;
    return `<span class="${cls}">${STATUS_TEXT[status] || status}</span>`;
  }

  function fmtDate(s) {
    try { return new Date(s).toLocaleString('zh-CN', { hour12: false }); }
    catch (_) { return s; }
  }

  // ---------------- Auth UI ----------------
  const authModal = $('#authModal');
  const authForm = $('#authForm');
  const authFullName = $('#authFullName');
  const authMsg = $('#authMsg');
  let authMode = 'login';

  function showAuth(mode) {
    authMode = mode || 'login';
    $$('.tab-btn', authModal).forEach(b => {
      const on = b.dataset.tab === authMode;
      b.classList.toggle('bg-brand-600', on);
      b.classList.toggle('text-white', on);
      b.classList.toggle('bg-slate-100', !on);
      b.classList.toggle('text-slate-600', !on);
    });
    authFullName.classList.toggle('hidden', authMode !== 'register');
    authMsg.textContent = '';
    authForm.reset();
    authModal.classList.add('show');
  }
  function hideAuth() { authModal.classList.remove('show'); }

  $$('.tab-btn', authModal).forEach(b => b.addEventListener('click', () => showAuth(b.dataset.tab)));
  $('#authClose').addEventListener('click', hideAuth);
  authModal.addEventListener('click', (e) => { if (e.target === authModal) hideAuth(); });

  authForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(authForm);
    const payload = {
      email: fd.get('email'),
      password: fd.get('password'),
      full_name: fd.get('full_name') || '',
    };
    authMsg.textContent = '';
    try {
      if (authMode === 'register') await API.register(payload);
      else await API.login(payload);
      hideAuth();
      refreshAuthUI();
      loadProjects();
    } catch (err) {
      authMsg.textContent = err.message || '操作失败';
    }
  });

  $('#navLogin').addEventListener('click', () => showAuth('login'));
  $('#navRegister').addEventListener('click', () => showAuth('register'));
  $('#navLogout').addEventListener('click', () => {
    API.TokenStore.clear();
    refreshAuthUI();
    $('#projectList').innerHTML = '<div class="col-span-full text-sm text-slate-500">请先登录以查看您的项目。</div>';
  });
  $('#ctaStart').addEventListener('click', () => {
    if (!API.TokenStore.get()) return showAuth('register');
    document.getElementById('submit').scrollIntoView({ behavior: 'smooth' });
  });

  function refreshAuthUI() {
    const user = API.TokenStore.getUser();
    const logged = !!(user && API.TokenStore.get());
    $('#navLogin').classList.toggle('hidden', logged);
    $('#navRegister').classList.toggle('hidden', logged);
    const userBox = $('#navUser');
    userBox.classList.toggle('hidden', !logged);
    userBox.classList.toggle('flex', logged);
    $('#navUserEmail').textContent = logged ? (user.full_name ? user.full_name + ' · ' : '') + user.email : '';
  }

  // ---------------- Upload UI ----------------
  function wireDrop(boxId, inputName) {
    const box = document.getElementById(boxId);
    const input = box.querySelector('input[type=file]');
    const placeholder = box.querySelector('[data-placeholder]');
    const origText = placeholder.textContent;

    function setText(t, color) {
      placeholder.textContent = t;
      placeholder.style.color = color || '';
    }
    input.addEventListener('change', () => {
      if (input.files && input.files[0]) setText('已选择：' + input.files[0].name, '#2c54b0');
      else setText(origText, '');
    });
    ['dragenter', 'dragover'].forEach(ev => box.addEventListener(ev, (e) => {
      e.preventDefault(); box.classList.add('drop-hover');
    }));
    ['dragleave', 'drop'].forEach(ev => box.addEventListener(ev, (e) => {
      e.preventDefault(); box.classList.remove('drop-hover');
    }));
    box.addEventListener('drop', (e) => {
      if (e.dataTransfer.files && e.dataTransfer.files[0]) {
        input.files = e.dataTransfer.files;
        input.dispatchEvent(new Event('change'));
      }
    });
  }
  wireDrop('dropFloor', 'floorplan');
  wireDrop('dropPdf', 'brief_pdf');

  // ---------------- Submit project ----------------
  const form = $('#projectForm');
  const formMsg = $('#formMsg');
  const submitBtn = $('#submitBtn');

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!API.TokenStore.get()) return showAuth('login');
    formMsg.textContent = '';

    const fd = new FormData(form);
    if (!fd.get('floorplan') || !(fd.get('floorplan').size > 0)) {
      formMsg.innerHTML = '<span class="text-rose-500">请上传原始平面图</span>'; return;
    }
    if (!fd.get('brief_pdf') || !(fd.get('brief_pdf').size > 0)) {
      formMsg.innerHTML = '<span class="text-rose-500">请上传 PDF 设计需求</span>'; return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = '提交中…';
    try {
      const p = await API.createProject(fd);
      formMsg.innerHTML = `<span class="text-emerald-600">已提交！项目 #${p.id} 正在由 AI 设计师处理，可在下方「我的项目」查看进度。</span>`;
      form.reset();
      $$('[data-placeholder]').forEach(el => { el.textContent = el.dataset.originalText || el.textContent; el.style.color = ''; });
      await loadProjects();
      setTimeout(() => document.getElementById('myProjects').scrollIntoView({ behavior: 'smooth' }), 300);
    } catch (err) {
      formMsg.innerHTML = `<span class="text-rose-500">提交失败：${err.message}</span>`;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = '提交并开始生成';
    }
  });

  // ---------------- Projects list ----------------
  const listBox = $('#projectList');
  let pollTimer = null;

  async function loadProjects() {
    if (!API.TokenStore.get()) {
      listBox.innerHTML = '<div class="col-span-full text-sm text-slate-500">请先登录以查看您的项目。</div>';
      return;
    }
    try {
      const projects = await API.listProjects();
      renderProjects(projects);
      const active = projects.some(p => ['pending','analyzing','generating'].includes(p.status));
      clearTimeout(pollTimer);
      if (active) pollTimer = setTimeout(loadProjects, 5000);
    } catch (err) {
      if (err.status === 401) {
        API.TokenStore.clear();
        refreshAuthUI();
        listBox.innerHTML = '<div class="col-span-full text-sm text-slate-500">会话已过期，请重新登录。</div>';
      } else {
        listBox.innerHTML = `<div class="col-span-full text-sm text-rose-500">加载失败：${err.message}</div>`;
      }
    }
  }

  function renderProjects(projects) {
    if (!projects.length) {
      listBox.innerHTML = '<div class="col-span-full text-sm text-slate-500">暂无项目，去上方提交一个吧～</div>';
      return;
    }
    listBox.innerHTML = projects.map(p => `
      <div class="project-card rounded-2xl bg-white border border-slate-200 p-5 shadow-sm flex flex-col">
        <div class="flex items-start justify-between gap-3">
          <div class="font-semibold">${escapeHtml(p.title)}</div>
          ${statusPill(p.status)}
        </div>
        <div class="text-xs text-slate-500 mt-1">#${p.id} · 创建于 ${fmtDate(p.created_at)}</div>
        <div class="text-xs text-slate-500 mt-0.5">风格：${escapeHtml(p.style_preference || '未指定')}</div>
        ${p.error_message ? `<div class="mt-2 text-xs text-rose-500 line-clamp-2">${escapeHtml(p.error_message)}</div>` : ''}
        <div class="mt-4 flex gap-2 flex-wrap">
          <button class="btn-view text-sm px-3 py-1.5 rounded-lg bg-brand-600 text-white hover:bg-brand-700" data-id="${p.id}">查看详情</button>
          ${p.status === 'failed' ? `<button class="btn-retry text-sm px-3 py-1.5 rounded-lg border border-slate-300 hover:border-brand-500 hover:text-brand-600" data-id="${p.id}">重试</button>` : ''}
        </div>
      </div>
    `).join('');

    $$('.btn-view', listBox).forEach(b => b.addEventListener('click', () => openDetail(+b.dataset.id)));
    $$('.btn-retry', listBox).forEach(b => b.addEventListener('click', async () => {
      b.disabled = true; b.textContent = '处理中…';
      try { await API.retryProject(+b.dataset.id); await loadProjects(); }
      catch (err) { alert(err.message); b.disabled = false; b.textContent = '重试'; }
    }));
  }

  $('#refreshProjects').addEventListener('click', loadProjects);

  // ---------------- Detail modal ----------------
  const detailModal = $('#detailModal');
  $('#detailClose').addEventListener('click', () => detailModal.classList.remove('show'));
  detailModal.addEventListener('click', (e) => { if (e.target === detailModal) detailModal.classList.remove('show'); });

  async function openDetail(id) {
    detailModal.classList.add('show');
    $('#detailTitle').textContent = '项目 #' + id;
    $('#detailStatus').innerHTML = '';
    $('#detailBody').innerHTML = '<div class="text-sm text-slate-500">加载中…</div>';

    const render = async (p) => {
      $('#detailTitle').textContent = p.title + '  #' + p.id;
      $('#detailStatus').innerHTML = statusPill(p.status) +
        ` <span class="text-slate-400">· ${fmtDate(p.updated_at)}</span>`;

      let resultBlock = '';
      if (p.status === 'completed') {
        try {
          const url = await API.fetchBlobURL('/api/projects/' + p.id + '/result');
          resultBlock = `
            <div>
              <div class="text-sm font-semibold mb-2">AI 生成的平面设计图</div>
              <img src="${url}" class="w-full rounded-xl border border-slate-200 shadow" alt="设计方案" />
              <a href="${url}" download="design_${p.id}.png" class="inline-block mt-2 text-sm text-brand-600 hover:underline">下载原图</a>
            </div>`;
        } catch (_) {
          resultBlock = '<div class="text-sm text-rose-500">设计图加载失败</div>';
        }
      } else if (p.status === 'failed') {
        resultBlock = `<div class="text-sm text-rose-500 whitespace-pre-wrap">${escapeHtml(p.error_message || '未知错误')}</div>`;
      } else {
        resultBlock = '<div class="text-sm text-slate-500">AI 正在处理中，稍候会自动更新…</div>';
      }

      let fpBlock = '';
      try {
        const fpUrl = await API.fetchBlobURL('/api/projects/' + p.id + '/floorplan');
        fpBlock = `<img src="${fpUrl}" class="w-full rounded-xl border border-slate-200" alt="原始平面图" />`;
      } catch (_) { fpBlock = '<div class="text-sm text-slate-500">原图加载失败</div>'; }

      $('#detailBody').innerHTML = `
        <div class="grid md:grid-cols-2 gap-5">
          <div>
            <div class="text-sm font-semibold mb-2">原始平面图</div>
            ${fpBlock}
            <div class="text-xs text-slate-500 mt-1">${escapeHtml(p.floorplan_original_name)}</div>
          </div>
          <div>${resultBlock}</div>
        </div>
        <div class="mt-6 grid md:grid-cols-2 gap-5">
          <div>
            <div class="text-sm font-semibold mb-2">AI 解读的需求摘要</div>
            <pre class="bg-slate-50 border border-slate-200 rounded-xl p-4 text-xs whitespace-pre-wrap">${escapeHtml(p.extracted_requirements || '（尚未生成）')}</pre>
          </div>
          <div>
            <div class="text-sm font-semibold mb-2">AI 生成指令（prompt）</div>
            <pre class="bg-slate-50 border border-slate-200 rounded-xl p-4 text-xs whitespace-pre-wrap">${escapeHtml(p.designer_prompt || '（尚未生成）')}</pre>
          </div>
        </div>
        ${['pending','analyzing','generating'].includes(p.status) ? '<div class="mt-4 text-xs text-slate-400">此弹窗会自动刷新…</div>' : ''}
      `;

      if (['pending','analyzing','generating'].includes(p.status) && detailModal.classList.contains('show')) {
        setTimeout(async () => {
          if (!detailModal.classList.contains('show')) return;
          try { render(await API.getProject(id)); } catch (_) {}
        }, 5000);
      }
    };

    try { render(await API.getProject(id)); }
    catch (err) { $('#detailBody').innerHTML = `<div class="text-sm text-rose-500">${escapeHtml(err.message)}</div>`; }
  }

  function escapeHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  // ---------------- init ----------------
  (async function init() {
    refreshAuthUI();
    if (API.TokenStore.get()) {
      try { const u = await API.me(); API.TokenStore.setUser(u); refreshAuthUI(); }
      catch (_) { API.TokenStore.clear(); refreshAuthUI(); }
      await loadProjects();
    }
  })();
})();
