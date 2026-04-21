/* global API */
(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  const STATUS = {
    pending:'排队中', analyzing:'解读需求', generating:'生成中', completed:'已完成', failed:'失败'
  };
  const fmt = (s) => { try { return new Date(s).toLocaleString('zh-CN', { hour12:false }); } catch(_) { return s; } };
  const esc = (s) => String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  const pill = (s) => `<span class="status-pill status-${s}">${STATUS[s] || s}</span>`;

  async function ensureAdmin() {
    const token = API.TokenStore.get();
    if (!token) return false;
    try {
      const u = await API.me();
      if (!u.is_admin) return false;
      API.TokenStore.setUser(u);
      return u;
    } catch (_) { return false; }
  }

  async function bootstrap() {
    const u = await ensureAdmin();
    if (!u) {
      $('#loginSection').classList.remove('hidden');
      $('#adminMain').classList.add('hidden');
      return;
    }
    $('#loginSection').classList.add('hidden');
    $('#adminMain').classList.remove('hidden');
    $('#adminEmail').textContent = u.email;
    await Promise.all([loadStats(), loadProjects(), loadUsers()]);
  }

  $('#adminLoginForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const msg = $('#adminLoginMsg'); msg.textContent = '';
    try {
      const data = await API.login({ email: fd.get('email'), password: fd.get('password') });
      if (!data.user.is_admin) { msg.textContent = '此账号不是管理员'; API.TokenStore.clear(); return; }
      bootstrap();
    } catch (err) { msg.textContent = err.message; }
  });

  $('#adminLogout').addEventListener('click', () => { API.TokenStore.clear(); bootstrap(); });
  $('#refreshAll').addEventListener('click', () => Promise.all([loadStats(), loadProjects()]));

  $$('.admin-tab').forEach(b => b.addEventListener('click', () => {
    $$('.admin-tab').forEach(x => {
      const on = x === b;
      x.classList.toggle('bg-brand-600', on); x.classList.toggle('text-white', on);
      x.classList.toggle('bg-slate-200', !on); x.classList.toggle('text-slate-600', !on);
    });
    $('#tabProjects').classList.toggle('hidden', b.dataset.tab !== 'projects');
    $('#tabUsers').classList.toggle('hidden', b.dataset.tab !== 'users');
  }));

  async function loadStats() {
    try {
      const s = await API.adminStats();
      $('#statsCards').innerHTML = [
        ['用户总数', s.total_users, 'bg-brand-50 text-brand-700'],
        ['项目总数', s.total_projects, 'bg-white'],
        ['进行中', s.in_progress_projects, 'bg-amber-50 text-amber-700'],
        ['已完成', s.completed_projects, 'bg-emerald-50 text-emerald-700'],
        ['失败', s.failed_projects, 'bg-rose-50 text-rose-700'],
      ].map(([k,v,c]) => `
        <div class="rounded-2xl border border-slate-200 p-4 ${c}">
          <div class="text-xs">${k}</div>
          <div class="text-2xl font-bold mt-1">${v}</div>
        </div>`).join('');
    } catch (_) { /* ignore */ }
  }

  async function loadProjects() {
    try {
      const rows = await API.adminProjects();
      $('#projectsBody').innerHTML = rows.map(p => `
        <tr class="border-t hover:bg-slate-50">
          <td class="px-4 py-2">#${p.id}</td>
          <td class="px-4 py-2">${esc(p.title)}</td>
          <td class="px-4 py-2 text-slate-500">${esc(p.owner_email || '')}</td>
          <td class="px-4 py-2">${pill(p.status)}</td>
          <td class="px-4 py-2 text-slate-500">${fmt(p.updated_at)}</td>
          <td class="px-4 py-2">
            <button class="text-brand-600 hover:underline mr-3" data-action="view" data-id="${p.id}">查看</button>
            <button class="text-slate-600 hover:underline mr-3" data-action="retry" data-id="${p.id}">重试</button>
            <button class="text-rose-600 hover:underline" data-action="delete" data-id="${p.id}">删除</button>
          </td>
        </tr>`).join('') || '<tr><td colspan="6" class="px-4 py-6 text-center text-slate-400">暂无项目</td></tr>';

      $$('#projectsBody button').forEach(b => b.addEventListener('click', async () => {
        const id = +b.dataset.id, action = b.dataset.action;
        if (action === 'view') return openDetail(id);
        if (action === 'retry') { await API.adminRetry(id); loadProjects(); loadStats(); return; }
        if (action === 'delete') {
          if (!confirm('确定删除该项目及其文件？')) return;
          await API.adminDeleteProject(id); loadProjects(); loadStats();
        }
      }));

      const active = rows.some(r => ['pending','analyzing','generating'].includes(r.status));
      if (active) setTimeout(() => { loadProjects(); loadStats(); }, 5000);
    } catch (err) {
      $('#projectsBody').innerHTML = `<tr><td colspan="6" class="px-4 py-6 text-center text-rose-500">${esc(err.message)}</td></tr>`;
    }
  }

  async function loadUsers() {
    try {
      const rows = await API.adminUsers();
      $('#usersBody').innerHTML = rows.map(u => `
        <tr class="border-t hover:bg-slate-50">
          <td class="px-4 py-2">#${u.id}</td>
          <td class="px-4 py-2">${esc(u.email)}</td>
          <td class="px-4 py-2 text-slate-500">${esc(u.full_name || '')}</td>
          <td class="px-4 py-2">${u.is_admin ? '✅' : '—'}</td>
          <td class="px-4 py-2">${u.is_active ? '✅' : '❌'}</td>
          <td class="px-4 py-2 text-slate-500">${fmt(u.created_at)}</td>
          <td class="px-4 py-2">
            <button class="text-slate-600 hover:underline mr-3" data-action="toggle-active" data-id="${u.id}" data-val="${!u.is_active}">${u.is_active ? '禁用' : '启用'}</button>
            <button class="text-slate-600 hover:underline mr-3" data-action="toggle-admin" data-id="${u.id}" data-val="${!u.is_admin}">${u.is_admin ? '取消管理员' : '设为管理员'}</button>
            <button class="text-rose-600 hover:underline" data-action="delete" data-id="${u.id}">删除</button>
          </td>
        </tr>`).join('') || '<tr><td colspan="7" class="px-4 py-6 text-center text-slate-400">暂无用户</td></tr>';

      $$('#usersBody button').forEach(b => b.addEventListener('click', async () => {
        const id = +b.dataset.id, action = b.dataset.action, val = b.dataset.val === 'true';
        try {
          if (action === 'toggle-active') await API.adminUpdateUser(id, { is_active: val });
          else if (action === 'toggle-admin') await API.adminUpdateUser(id, { is_admin: val });
          else if (action === 'delete') {
            if (!confirm('删除该用户（及其全部项目）？')) return;
            await API.adminDeleteUser(id);
          }
          loadUsers(); loadStats();
        } catch (err) { alert(err.message); }
      }));
    } catch (err) {
      $('#usersBody').innerHTML = `<tr><td colspan="7" class="px-4 py-6 text-center text-rose-500">${esc(err.message)}</td></tr>`;
    }
  }

  const detailModal = $('#detailModal');
  $('#detailClose').addEventListener('click', () => detailModal.classList.remove('show'));
  detailModal.addEventListener('click', (e) => { if (e.target === detailModal) detailModal.classList.remove('show'); });

  async function openDetail(id) {
    detailModal.classList.add('show');
    $('#detailTitle').textContent = '项目 #' + id;
    $('#detailBody').innerHTML = '<div class="text-sm text-slate-500">加载中…</div>';
    try {
      const p = await API.adminGetProject(id);
      let resultHtml = '';
      if (p.status === 'completed') {
        const url = await API.fetchBlobURL('/api/projects/' + id + '/result');
        resultHtml = `<img src="${url}" class="w-full rounded-xl border" alt="" /><a href="${url}" download class="inline-block text-sm text-brand-600 hover:underline mt-2">下载原图</a>`;
      } else if (p.status === 'failed') {
        resultHtml = `<div class="text-sm text-rose-500 whitespace-pre-wrap">${esc(p.error_message)}</div>`;
      } else {
        resultHtml = '<div class="text-sm text-slate-500">正在处理中…</div>';
      }
      const fpUrl = await API.fetchBlobURL('/api/projects/' + id + '/floorplan').catch(() => '');

      $('#detailTitle').textContent = `${p.title}  #${p.id}  ${pillText(p.status)}`;
      $('#detailBody').innerHTML = `
        <div class="grid md:grid-cols-2 gap-5">
          <div>
            <div class="text-sm font-semibold mb-2">原始平面图</div>
            ${fpUrl ? `<img src="${fpUrl}" class="w-full rounded-xl border" alt="">` : '<div class="text-sm text-slate-500">加载失败</div>'}
            <div class="text-xs text-slate-500 mt-1">${esc(p.floorplan_original_name)}</div>
          </div>
          <div>
            <div class="text-sm font-semibold mb-2">AI 生成方案</div>
            ${resultHtml}
          </div>
        </div>
        <div class="mt-6 grid md:grid-cols-2 gap-5">
          <div>
            <div class="text-sm font-semibold mb-2">需求摘要</div>
            <pre class="bg-slate-50 border rounded-xl p-4 text-xs whitespace-pre-wrap">${esc(p.extracted_requirements || '（空）')}</pre>
          </div>
          <div>
            <div class="text-sm font-semibold mb-2">生成指令 (prompt)</div>
            <pre class="bg-slate-50 border rounded-xl p-4 text-xs whitespace-pre-wrap">${esc(p.designer_prompt || '（空）')}</pre>
          </div>
        </div>`;
    } catch (err) {
      $('#detailBody').innerHTML = `<div class="text-sm text-rose-500">${esc(err.message)}</div>`;
    }
  }

  function pillText(s) { return pill(s); }

  bootstrap();
})();
