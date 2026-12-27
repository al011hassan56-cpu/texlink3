// TEXLINK Enterprise Admin Control Center — Arabic RTL, RBAC-Aware, 100% Real DB Data
window.V4EnterpriseAdmin = {
  section: 'overview',
  subTab: '',
  me: null,
  _charts: [],
  _lastBox: null,

  NAV: [
    { id: 'overview', label: 'لوحة المؤشرات', icon: 'layout-dashboard', perm: 'ent.overview' },
    { id: 'users', label: 'المستخدمون', icon: 'users', perm: 'ent.users.view' },
    { id: 'orgs', label: 'المصانع والموردون', icon: 'factory', perm: 'ent.orgs.view' },
    { id: 'marketplace', label: 'السوق والطلبات', icon: 'shopping-bag', perm: 'ent.marketplace.view' },
    { id: 'content', label: 'المحتوى والمجتمع', icon: 'message-square', perm: 'ent.content.view' },
    { id: 'opportunities', label: 'فرص التعاون', icon: 'handshake', perm: 'ent.opportunities.view' },
    { id: 'admins', label: 'المديرون والصلاحيات', icon: 'shield-check', perm: 'super_admin_only' },
    { id: 'audit', label: 'سجل العمليات', icon: 'scroll-text', perm: 'ent.audit.view' },
    { id: 'settings', label: 'إعدادات المنصة', icon: 'settings', perm: 'ent.overview' },
    { id: 'notifications', label: 'مركز الإشعارات', icon: 'bell', perm: 'ent.notifications.view' },
    { id: 'analytics', label: 'التقارير والتصدير', icon: 'bar-chart-3', perm: 'ent.analytics.view' },
  ],

  ROLE_LABELS: {
    super_admin: 'مدير أعلى (Super Admin)',
    admin: 'مدير عمليات',
    content_manager: 'مدير المحتوى والمجتمع',
    verification_manager: 'مدير التوثيق',
    marketplace_manager: 'مدير السوق والطلبات',
    support_manager: 'مدير الدعم والشكاوى',
    analyst: 'محلل بيانات (قراءة فقط)',
    factory: 'مصنع',
    supplier: 'مورد',
    brand_owner: 'صاحب براند',
    wholesaler: 'تاجر جملة',
    retailer: 'تاجر تجزئة',
    service_provider: 'مقدم خدمة',
    regular_user: 'مستخدم',
  },

  can(perm) {
    if (!this.me) return false;
    if (this.me.is_super_admin) return true;
    if (perm === 'super_admin_only') return false;
    return (this.me.permissions || []).includes(perm);
  },

  destroyCharts() {
    this._charts.forEach((c) => { try { c.destroy(); } catch (_) {} });
    this._charts = [];
  },

  periodBadge(cur, prev) {
    const c = Number(cur || 0);
    const p = Number(prev || 0);
    if (c === 0 && p === 0) return '<span class="ent-delta neutral">0 خلال 7 أيام</span>';
    if (p === 0) return `<span class="ent-delta up">+${c} (آخر 7 أيام)</span>`;
    const pct = Math.round(((c - p) / p) * 100);
    const cls = pct > 0 ? 'up' : pct < 0 ? 'down' : 'neutral';
    return `<span class="ent-delta ${cls}">${pct > 0 ? '+' : ''}${pct}% مقابل الأسبوع السابق</span>`;
  },

  async render(box, section = 'overview') {
    this._lastBox = box;
    this.destroyCharts();
    box.innerHTML = `<div class="v4-card" style="text-align:center;padding:36px;">جاري تحميل مركز التحكم الإداري...</div>`;
    try {
      this.me = await TexlinkAPI.get('/api/admin/enterprise/me');
    } catch (err) {
      box.innerHTML = `<div class="error-banner">${UI.esc(err.message || 'غير مصرح لك بالوصول إلى لوحة الإدارة')}</div>`;
      return;
    }

    const validIds = this.NAV.filter((n) => this.can(n.perm)).map((n) => n.id);
    if (typeof section === 'string' && validIds.includes(section)) {
      this.section = section;
    } else if (!validIds.includes(this.section)) {
      this.section = validIds[0] || 'overview';
    }

    const navHtml = this.NAV.filter((n) => this.can(n.perm)).map((n) => `
      <button type="button" class="ent-nav-btn ${this.section === n.id ? 'active' : ''}" onclick="V4EnterpriseAdmin.go('${n.id}')">
        <i data-lucide="${n.icon}" style="width:16px;height:16px;"></i>
        <span>${n.label}</span>
      </button>
    `).join('');

    box.innerHTML = `
      <div class="ent-shell" dir="rtl">
        <aside class="ent-sidebar" id="ent-sidebar">
          <div class="ent-brand">
            <div class="ent-brand-title">TEXLINK CONTROL</div>
            <div class="ent-brand-sub">${UI.esc(this.ROLE_LABELS[this.me.account_type] || 'إدارة TEXLINK')}</div>
          </div>
          <nav class="ent-nav">${navHtml}</nav>
          <div class="ent-sidebar-foot">
            <button type="button" class="btn btn-outline btn-sm" style="width:100%;" onclick="V4Shell.go('growth_admin','dashboard')">لوحة النمو والتحويل</button>
            <button type="button" class="btn btn-outline btn-sm" style="width:100%;" onclick="V4EnterpriseAdmin.revokeAllSessions()">إنهاء كل جلساتي</button>
          </div>
        </aside>
        <section class="ent-main">
          <div class="ent-topbar">
            <div style="display:flex;align-items:center;gap:8px;">
              <button type="button" class="btn btn-outline btn-sm ent-mobile-menu" onclick="document.getElementById('ent-sidebar').classList.toggle('open')">القائمة</button>
              <strong style="font-size:15px;">${UI.esc((this.NAV.find((x) => x.id === this.section) || {}).label || 'لوحة الإدارة')}</strong>
            </div>
            <div style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--tl-muted);">
              <span>${UI.esc(this.me.full_name)}</span>
              <span class="badge badge-info">${this.me.is_super_admin ? 'Super Admin' : UI.esc(this.me.account_type)}</span>
            </div>
          </div>
          <div id="ent-body"><div class="v4-card" style="padding:28px;text-align:center;">جاري جلب البيانات الحقيقية...</div></div>
        </section>
      </div>
    `;
    if (window.V4Shell) V4Shell.refreshIcons();

    const body = document.getElementById('ent-body');
    try {
      switch (this.section) {
        case 'overview': await this.renderOverview(body); break;
        case 'users': await this.renderUsers(body); break;
        case 'orgs': await this.renderOrgs(body); break;
        case 'marketplace': await this.renderMarketplace(body, this.subTab || 'requests'); break;
        case 'content': await this.renderContent(body, this.subTab || 'posts'); break;
        case 'opportunities': await this.renderOpportunities(body); break;
        case 'admins': await this.renderAdmins(body); break;
        case 'audit': await this.renderAudit(body); break;
        case 'settings': await this.renderSettings(body); break;
        case 'notifications': await this.renderNotifications(body); break;
        case 'analytics': await this.renderAnalytics(body); break;
      }
    } catch (err) {
      body.innerHTML = `<div class="error-banner">${UI.esc(err.message || 'تعذر تحميل القسم')}</div>`;
    }
    if (window.V4Shell) V4Shell.refreshIcons();
  },

  go(section, subTab = '') {
    this.section = section;
    this.subTab = subTab;
    const sb = document.getElementById('ent-sidebar');
    if (sb) sb.classList.remove('open');
    this.render(this._lastBox || document.getElementById('v4-content'), section);
  },

  async revokeAllSessions() {
    if (!confirm('هل تريد تسجيل الخروج من جميع جلساتك النشطة الآن؟')) return;
    await TexlinkAPI.post('/api/admin/enterprise/sessions/revoke-all', {});
    App.user = null;
    UI.toast('تم إنهاء جميع الجلسات النشطة');
    V4Shell.go('feed');
  },

  // ---------- 1. Overview ----------
  async renderOverview(body) {
    const d = await TexlinkAPI.get('/api/admin/enterprise/overview');
    const k = d.kpis;
    const p = d.periods;
    const h = d.health;
    const dbOk = h.database && h.database.persistent;
    const stOk = h.storage && h.storage.persistent;
    const emOk = h.email && h.email.configured;

    body.innerHTML = `
      <div class="ent-health-strip">
        <span class="ent-pill ${dbOk ? 'ok' : 'warn'}">قاعدة البيانات: ${UI.esc((h.database || {}).engine || 'unknown')} ${dbOk ? '(دائمة)' : '(مؤقتة)'}</span>
        <span class="ent-pill ${stOk ? 'ok' : 'warn'}">التخزين: ${UI.esc((h.storage || {}).provider || 'local')} ${stOk ? '(دائم)' : '(مؤقت)'}</span>
        <span class="ent-pill ${emOk ? 'ok' : 'warn'}">البريد: ${UI.esc((h.email || {}).provider || 'unconfigured')}</span>
      </div>
      ${d.alerts.length ? `<div class="ent-alerts">${d.alerts.map((a) => `
        <button type="button" class="ent-alert ${UI.esc(a.level)}" onclick="V4EnterpriseAdmin.go('${UI.esc(a.section)}')">${UI.esc(a.text)} ←</button>
      `).join('')}</div>` : ''}
      <div class="ent-kpi-grid">
        <div class="ent-kpi emerald"><div class="k">إجمالي المستخدمين</div><div class="v">${k.total_users}</div>${this.periodBadge(p.users_last_7d, p.users_prev_7d)}</div>
        <div class="ent-kpi"><div class="k">المستخدمون النشطون</div><div class="v">${k.active_users}</div><div class="s">موثق: ${k.verified_users}</div></div>
        <div class="ent-kpi"><div class="k">المصانع المسجلة</div><div class="v">${k.factories}</div>${this.periodBadge(p.orgs_last_7d, p.orgs_prev_7d)}</div>
        <div class="ent-kpi"><div class="k">الموردون</div><div class="v">${k.suppliers}</div></div>
        <div class="ent-kpi"><div class="k">أصحاب البراندات</div><div class="v">${k.brands}</div></div>
        <div class="ent-kpi"><div class="k">الورش ومقدمو الخدمات</div><div class="v">${k.service_providers}</div></div>
        <div class="ent-kpi"><div class="k">المنتجات والخامات</div><div class="v">${k.products_materials}</div><div class="s">خدمات: ${k.services_listings}</div></div>
        <div class="ent-kpi"><div class="k">الطلبات التجارية / التصنيع</div><div class="v">${k.commercial_orders} / ${k.manufacturing_requests}</div>${this.periodBadge(p.orders_last_7d, p.orders_prev_7d)}</div>
        <div class="ent-kpi"><div class="k">فرص التعاون</div><div class="v">${k.collaboration_opportunities}</div></div>
        <div class="ent-kpi"><div class="k">المنشورات والتفاعلات</div><div class="v">${k.posts_total} / ${k.interactions_total}</div>${this.periodBadge(p.posts_last_7d, p.posts_prev_7d)}</div>
        <div class="ent-kpi ${k.pending_verifications ? 'warn' : ''}"><div class="k">طلبات التوثيق المعلّقة</div><div class="v">${k.pending_verifications}</div></div>
        <div class="ent-kpi ${k.pending_reports ? 'danger' : ''}"><div class="k">البلاغات المفتوحة</div><div class="v">${k.pending_reports}</div></div>
      </div>
      <div class="v4-grid-2">
        <div class="v4-card"><h3 style="margin:0 0 8px;">توزيع المنظومة (بيانات فعلية)</h3><div style="height:220px;"><canvas id="entOverviewChart"></canvas></div></div>
        <div class="v4-card"><h3 style="margin:0 0 8px;">أكثر المحافظات تمثيلاً</h3><div style="height:220px;"><canvas id="entGovChart"></canvas></div></div>
      </div>
      <div class="v4-card">
        <h3 style="margin:0 0 10px;">آخر الأنشطة الإدارية والأمنية</h3>
        <div class="ent-table-wrap">
          <table class="ent-table">
            <thead><tr><th>الوقت</th><th>المنفّذ</th><th>العملية</th><th>العنصر</th><th>التفاصيل</th></tr></thead>
            <tbody>
              ${d.recent_activity.map((a) => `<tr><td dir="ltr">${UI.esc((a.created_at || '').slice(0, 16))}</td><td>${UI.esc(a.actor_name)}</td><td><span class="badge">${UI.esc(a.action)}</span></td><td>${UI.esc(a.entity_type)} #${UI.esc(a.entity_id ?? '-')}</td><td>${UI.esc(a.details || '')}</td></tr>`).join('') || '<tr><td colspan="5">لا توجد أنشطة بعد</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;
    if (window.Chart) {
      const dark = window.V4Shell && V4Shell.theme === 'dark';
      const tc = dark ? '#98A2B3' : '#5C6574';
      const c1 = new Chart(document.getElementById('entOverviewChart'), {
        type: 'bar',
        data: {
          labels: ['مستخدمون', 'مصانع', 'موردون', 'براندات', 'منتجات', 'منشورات', 'طلبات تصنيع'],
          datasets: [{ label: 'العدد الفعلي', data: [k.total_users, k.factories, k.suppliers, k.brands, k.products_materials, k.posts_total, k.manufacturing_requests], backgroundColor: ['#059669', '#B8F135', '#10B981', '#0F172A', '#34D399', '#6EE7B7', '#84CC16'], borderRadius: 6 }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { ticks: { color: tc, font: { family: 'Cairo', size: 11 } }, grid: { display: false } }, y: { beginAtZero: true, ticks: { color: tc, precision: 0 } } } },
      });
      const govs = d.top_governorates || [];
      const c2 = new Chart(document.getElementById('entGovChart'), {
        type: 'doughnut',
        data: {
          labels: govs.length ? govs.map((g) => g.governorate) : ['لا توجد بيانات'],
          datasets: [{ data: govs.length ? govs.map((g) => g.cnt) : [1], backgroundColor: ['#10B981', '#B8F135', '#0F172A', '#34D399', '#64748B', '#84CC16'] }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { color: tc, font: { family: 'Cairo', size: 11 } } } } },
      });
      this._charts.push(c1, c2);
    }
  },

  // ---------- 2. Users ----------
  async renderUsers(body, q = '', role = '', active = '') {
    const qs = new URLSearchParams();
    if (q) qs.set('q', q);
    if (role) qs.set('account_type', role);
    if (active === '0' || active === '1') qs.set('is_active', active);
    const data = await TexlinkAPI.get(`/api/admin/enterprise/users?${qs.toString()}`);
    const canManage = this.can('ent.users.manage');
    body.innerHTML = `
      <div class="v4-card">
        <form class="ent-filter-bar" id="ent-users-filter">
          <input class="input" name="q" value="${UI.esc(q)}" placeholder="بحث بالاسم أو البريد أو الهاتف..." />
          <select class="input" name="account_type">
            <option value="">كل الأنواع</option>
            ${Object.entries(this.ROLE_LABELS).map(([k, v]) => `<option value="${k}" ${role === k ? 'selected' : ''}>${v}</option>`).join('')}
          </select>
          <select class="input" name="is_active">
            <option value="">كل الحالات</option>
            <option value="1" ${active === '1' ? 'selected' : ''}>نشط</option>
            <option value="0" ${active === '0' ? 'selected' : ''}>موقوف</option>
          </select>
          <button class="btn btn-primary btn-sm" type="submit">تصفية</button>
        </form>
        <div class="ent-count">إجمالي النتائج: <strong>${data.total}</strong></div>
        <div class="ent-table-wrap">
          <table class="ent-table">
            <thead><tr><th>#</th><th>الاسم</th><th>البريد / الهاتف</th><th>الدور</th><th>المنشأة</th><th>الحالة</th><th>إجراءات</th></tr></thead>
            <tbody>
              ${data.items.map((u) => `
                <tr>
                  <td>${u.id}</td>
                  <td><strong>${UI.esc(u.full_name)}</strong> ${u.is_verified ? '<span class="badge badge-success">موثق</span>' : ''}</td>
                  <td dir="ltr">${UI.esc(u.email)}<div class="s">${UI.esc(u.phone || '')}</div></td>
                  <td>${UI.esc(this.ROLE_LABELS[u.account_type] || u.account_type)}</td>
                  <td>${UI.esc(u.org_name || '-')}</td>
                  <td>${u.is_active ? '<span class="badge badge-success">نشط</span>' : '<span class="badge badge-danger">موقوف</span>'}</td>
                  <td>
                    <button class="btn btn-outline btn-sm" onclick="V4EnterpriseAdmin.openUserDetail(${u.id})">تفاصيل</button>
                    ${canManage && u.platform_role !== 'admin' ? `<button class="btn btn-outline btn-sm" onclick="V4EnterpriseAdmin.toggleUserActive(${u.id}, ${u.is_active ? 'false' : 'true'})">${u.is_active ? 'تعطيل' : 'تفعيل'}</button>` : ''}
                    ${canManage && !u.is_verified ? `<button class="btn btn-primary btn-sm" onclick="V4EnterpriseAdmin.verifyUser(${u.id})">توثيق</button>` : ''}
                  </td>
                </tr>`).join('') || '<tr><td colspan="7">لا توجد نتائج مطابقة</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;
    document.getElementById('ent-users-filter').onsubmit = (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      this.renderUsers(body, fd.get('q').trim(), fd.get('account_type'), fd.get('is_active'));
    };
  },

  async openUserDetail(id) {
    const d = await TexlinkAPI.get(`/api/admin/enterprise/users/${id}`);
    const u = d.user;
    UI.openModal(`ملف المستخدم #${u.id} — ${u.full_name}`, `
      <div class="ent-detail-grid">
        <div><strong>البريد:</strong> ${UI.esc(u.email)}</div>
        <div><strong>الهاتف:</strong> ${UI.esc(u.phone || '-')}</div>
        <div><strong>المحافظة:</strong> ${UI.esc(u.governorate || '-')}</div>
        <div><strong>النوع:</strong> ${UI.esc(this.ROLE_LABELS[u.account_type] || u.account_type)}</div>
      </div>
      <h4 style="margin:12px 0 6px;">المنشآت المرتبطة (${d.organizations.length})</h4>
      ${d.organizations.map((o) => `<div style="font-size:12.5px;padding:4px 0;">${UI.esc(o.name)} (${UI.esc(o.org_type)}) — ${UI.esc(o.verification_status)}</div>`).join('') || '<div class="s">لا توجد منشآت</div>'}
      <h4 style="margin:12px 0 6px;">آخر الأنشطة (${d.activity.length})</h4>
      ${d.activity.slice(0, 8).map((a) => `<div style="font-size:12px;padding:3px 0;border-bottom:1px solid var(--tl-border);">${UI.esc((a.created_at || '').slice(0, 16))} — <strong>${UI.esc(a.action)}</strong> ${UI.esc(a.details || '')}</div>`).join('') || '<div class="s">لا يوجد سجل</div>'}
    `);
  },

  async toggleUserActive(id, active) {
    await TexlinkAPI.put(`/api/admin/enterprise/users/${id}`, { is_active: active });
    UI.toast(active ? 'تم تفعيل الحساب' : 'تم تعطيل الحساب وإبطال جلساته');
    this.renderUsers(document.getElementById('ent-body'));
  },

  async verifyUser(id) {
    await TexlinkAPI.put(`/api/admin/enterprise/users/${id}`, { is_verified: true });
    UI.toast('تم توثيق الحساب');
    this.renderUsers(document.getElementById('ent-body'));
  },

  // ---------- 3. Factories & Suppliers ----------
  async renderOrgs(body, q = '', type = '', ver = '') {
    const qs = new URLSearchParams();
    if (q) qs.set('q', q);
    if (type) qs.set('org_type', type);
    if (ver) qs.set('verification_status', ver);
    const data = await TexlinkAPI.get(`/api/admin/enterprise/orgs?${qs.toString()}`);
    const canManage = this.can('ent.orgs.manage');
    body.innerHTML = `
      <div class="v4-card">
        <form class="ent-filter-bar" id="ent-orgs-filter">
          <input class="input" name="q" value="${UI.esc(q)}" placeholder="بحث بالاسم أو التخصص أو المحافظة..." />
          <select class="input" name="org_type">
            <option value="">كل التصنيفات</option>
            <option value="factory" ${type === 'factory' ? 'selected' : ''}>مصنع</option>
            <option value="supplier" ${type === 'supplier' ? 'selected' : ''}>مورد خامات</option>
            <option value="brand" ${type === 'brand' ? 'selected' : ''}>براند</option>
            <option value="wholesaler" ${type === 'wholesaler' ? 'selected' : ''}>تاجر جملة</option>
            <option value="service_provider" ${type === 'service_provider' ? 'selected' : ''}>مقدم خدمة</option>
          </select>
          <select class="input" name="verification_status">
            <option value="">كل حالات التوثيق</option>
            <option value="pending" ${ver === 'pending' ? 'selected' : ''}>معلّق</option>
            <option value="verified" ${ver === 'verified' ? 'selected' : ''}>موثّق</option>
            <option value="rejected" ${ver === 'rejected' ? 'selected' : ''}>مرفوض</option>
          </select>
          <button class="btn btn-primary btn-sm" type="submit">تصفية</button>
        </form>
        <div class="ent-count">إجمالي المنشآت: <strong>${data.total}</strong></div>
        <div class="ent-table-wrap">
          <table class="ent-table">
            <thead><tr><th>المنشأة</th><th>النوع</th><th>المحافظة</th><th>المالك</th><th>منتجات/خدمات</th><th>التوثيق</th><th>إجراءات</th></tr></thead>
            <tbody>
              ${data.items.map((o) => `
                <tr>
                  <td><strong>${UI.esc(o.name)}</strong><div class="s">${UI.esc(o.specialties || '')}</div></td>
                  <td>${UI.esc(o.org_type)}</td>
                  <td>${UI.esc(o.governorate)}</td>
                  <td>${UI.esc(o.owner_name || '-')}</td>
                  <td>${o.products_count} / ${o.services_count}</td>
                  <td>${UI.statusBadge(o.verification_status)}</td>
                  <td>
                    <button class="btn btn-outline btn-sm" onclick="V4EnterpriseAdmin.openOrgDetail(${o.id})">تفاصيل</button>
                    ${canManage && o.verification_status !== 'verified' ? `<button class="btn btn-primary btn-sm" onclick="V4EnterpriseAdmin.setOrgVer(${o.id},'verified')">توثيق</button>` : ''}
                    ${canManage ? `<button class="btn btn-outline btn-sm" onclick="V4EnterpriseAdmin.toggleOrgActive(${o.id}, ${o.is_active ? 'false' : 'true'})">${o.is_active ? 'إيقاف' : 'تفعيل'}</button>` : ''}
                  </td>
                </tr>`).join('') || '<tr><td colspan="7">لا توجد منشآت</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;
    document.getElementById('ent-orgs-filter').onsubmit = (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      this.renderOrgs(body, fd.get('q').trim(), fd.get('org_type'), fd.get('verification_status'));
    };
  },

  async openOrgDetail(id) {
    const d = await TexlinkAPI.get(`/api/admin/enterprise/orgs/${id}`);
    const o = d.org;
    const fp = d.factory_profile;
    UI.openModal(`تفاصيل المنشأة — ${o.name}`, `
      <div class="ent-detail-grid">
        <div><strong>النوع:</strong> ${UI.esc(o.org_type)}</div>
        <div><strong>الموقع:</strong> ${UI.esc(o.governorate)} ${UI.esc(o.city || '')}</div>
        <div><strong>الهاتف:</strong> ${UI.esc(o.phone || '-')}</div>
        <div><strong>البريد:</strong> ${UI.esc(o.email || '-')}</div>
      </div>
      ${fp ? `<div class="v4-alert ok" style="margin-top:8px;">خطوط الإنتاج: ${fp.production_lines} • الماكينات: ${fp.total_machines} • الطاقة اليومية: ${fp.daily_capacity_units} قطعة • MOQ: ${fp.min_order_qty}</div>` : ''}
      <h4 style="margin:10px 0 4px;">المنتجات (${d.products.length})</h4>
      ${d.products.slice(0, 6).map((p) => `<div style="font-size:12px;">• ${UI.esc(p.name)} — ${p.reference_price} ج.م/${UI.esc(p.unit)}</div>`).join('') || '<div class="s">لا توجد منتجات</div>'}
      <h4 style="margin:10px 0 4px;">المستندات (${d.documents.length})</h4>
      ${d.documents.slice(0, 5).map((doc) => `<div style="font-size:12px;">• ${UI.esc(doc.original_filename)} (${UI.esc(doc.visibility)})</div>`).join('') || '<div class="s">لا توجد مستندات مرفوعة</div>'}
    `);
  },

  async setOrgVer(id, status) {
    await TexlinkAPI.put(`/api/admin/enterprise/orgs/${id}`, { verification_status: status });
    UI.toast('تم تحديث حالة التوثيق');
    this.renderOrgs(document.getElementById('ent-body'));
  },

  async toggleOrgActive(id, active) {
    await TexlinkAPI.put(`/api/admin/enterprise/orgs/${id}`, { is_active: active });
    UI.toast(active ? 'تم تفعيل المنشأة' : 'تم إيقاف المنشأة');
    this.renderOrgs(document.getElementById('ent-body'));
  },

  // ---------- 4. Marketplace & Orders ----------
  async renderMarketplace(body, tab = 'requests') {
    this.subTab = tab;
    const d = await TexlinkAPI.get(`/api/admin/enterprise/marketplace?tab=${tab}`);
    const canManage = this.can('ent.marketplace.manage');
    const c = d.counts;
    body.innerHTML = `
      <div class="ent-tabs">
        <button class="ent-tab ${tab === 'requests' ? 'active' : ''}" onclick="V4EnterpriseAdmin.renderMarketplace(document.getElementById('ent-body'),'requests')">طلبات التصنيع (${c.requests})</button>
        <button class="ent-tab ${tab === 'orders' ? 'active' : ''}" onclick="V4EnterpriseAdmin.renderMarketplace(document.getElementById('ent-body'),'orders')">الطلبات التجارية (${c.orders})</button>
        <button class="ent-tab ${tab === 'products' ? 'active' : ''}" onclick="V4EnterpriseAdmin.renderMarketplace(document.getElementById('ent-body'),'products')">المنتجات والخامات (${c.products})</button>
        <button class="ent-tab ${tab === 'services' ? 'active' : ''}" onclick="V4EnterpriseAdmin.renderMarketplace(document.getElementById('ent-body'),'services')">الخدمات (${c.services})</button>
      </div>
      <div class="v4-card">
        <div class="ent-table-wrap">
          ${tab === 'requests' ? `
            <table class="ent-table"><thead><tr><th>الرقم</th><th>الطلب</th><th>الكمية</th><th>التسليم</th><th>واتساب (إدارة فقط)</th><th>الحالة</th><th>إجراءات</th></tr></thead><tbody>
              ${d.items.map((r) => `<tr><td>${UI.esc(r.request_number)}</td><td><strong>${UI.esc(r.title)}</strong><div class="s">${UI.esc(r.utm_source || 'direct')} ${r.ab_variant ? '• Var ' + UI.esc(r.ab_variant) : ''}</div></td><td>${UI.esc(r.quantity ?? '-')} ${UI.esc(r.unit || '')}</td><td>${UI.esc(r.expected_timeline || '-')}</td><td dir="ltr">${UI.esc(r.contact_phone || '-')}</td><td>${UI.statusBadge(r.status)}</td><td>${r.attachment_url ? `<a class="btn btn-outline btn-sm" href="${UI.esc(r.attachment_url)}" target="_blank" rel="noopener">مرفق</a>` : ''} ${canManage ? `<button class="btn btn-primary btn-sm" onclick="TexlinkAPI.put('/api/institutional/service-requests/${r.id}/scope',{status:'scoped',scope_summary:'مؤهل من لوحة الإدارة'}).then(()=>V4EnterpriseAdmin.renderMarketplace(document.getElementById('ent-body'),'requests'))">تأهيل</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="7">لا توجد طلبات</td></tr>'}
            </tbody></table>
          ` : tab === 'orders' ? `
            <table class="ent-table"><thead><tr><th>الرقم</th><th>العنوان</th><th>المشتري</th><th>البائع</th><th>الإجمالي</th><th>الحالة</th></tr></thead><tbody>
              ${d.items.map((o) => `<tr><td>${UI.esc(o.order_number)}</td><td>${UI.esc(o.title)}</td><td>${UI.esc(o.buyer_name || '-')}</td><td>${UI.esc(o.seller_name || '-')}</td><td>${o.total_amount}</td><td>${UI.statusBadge(o.status)}</td></tr>`).join('') || '<tr><td colspan="6">لا توجد طلبات تجارية</td></tr>'}
            </tbody></table>
          ` : tab === 'products' ? `
            <table class="ent-table"><thead><tr><th>المنتج</th><th>المنشأة</th><th>السعر</th><th>الحالة</th><th>إجراءات</th></tr></thead><tbody>
              ${d.items.map((p) => `<tr><td><strong>${UI.esc(p.name)}</strong><div class="s">${UI.esc(p.category)}</div></td><td>${UI.esc(p.org_name || '-')}</td><td>${p.reference_price} / ${UI.esc(p.unit)}</td><td>${p.is_public ? '<span class="badge badge-success">منشور</span>' : '<span class="badge badge-danger">مخفي</span>'}</td><td>${canManage ? `<button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/admin/enterprise/marketplace/products/${p.id}',{is_public:${p.is_public ? 'false' : 'true'}}).then(()=>V4EnterpriseAdmin.renderMarketplace(document.getElementById('ent-body'),'products'))">${p.is_public ? 'إخفاء' : 'إظهار'}</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="5">لا توجد منتجات</td></tr>'}
            </tbody></table>
          ` : `
            <table class="ent-table"><thead><tr><th>الخدمة</th><th>النوع</th><th>المنشأة</th><th>المحافظة</th><th>الحالة</th><th>إجراءات</th></tr></thead><tbody>
              ${d.items.map((s) => `<tr><td>${UI.esc(s.service_name)}</td><td>${UI.esc(s.service_type)}</td><td>${UI.esc(s.org_name || '-')}</td><td>${UI.esc(s.governorate)}</td><td>${s.is_active ? '<span class="badge badge-success">نشط</span>' : '<span class="badge badge-danger">معطل</span>'}</td><td>${canManage ? `<button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/admin/enterprise/marketplace/services/${s.id}',{is_active:${s.is_active ? 'false' : 'true'}}).then(()=>V4EnterpriseAdmin.renderMarketplace(document.getElementById('ent-body'),'services'))">${s.is_active ? 'تعطيل' : 'تفعيل'}</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="6">لا توجد خدمات</td></tr>'}
            </tbody></table>
          `}
        </div>
      </div>
    `;
  },

  // ---------- 5. Content & Community ----------
  async renderContent(body, tab = 'posts') {
    this.subTab = tab;
    const d = await TexlinkAPI.get(`/api/admin/enterprise/content?tab=${tab}`);
    const canManage = this.can('ent.content.manage');
    const c = d.counts;
    body.innerHTML = `
      <div class="ent-tabs">
        <button class="ent-tab ${tab === 'posts' ? 'active' : ''}" onclick="V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'posts')">المنشورات (${c.posts})</button>
        <button class="ent-tab ${tab === 'comments' ? 'active' : ''}" onclick="V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'comments')">التعليقات (${c.comments})</button>
        <button class="ent-tab ${tab === 'groups' ? 'active' : ''}" onclick="V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'groups')">المجتمعات (${c.groups})</button>
        <button class="ent-tab ${tab === 'articles' ? 'active' : ''}" onclick="V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'articles')">المقالات (${c.articles})</button>
        <button class="ent-tab ${tab === 'events' ? 'active' : ''}" onclick="V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'events')">الفعاليات (${c.events})</button>
        <button class="ent-tab ${tab === 'reports' ? 'active' : ''}" onclick="V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'reports')">البلاغات (${c.reports})</button>
      </div>
      <div class="v4-card">
        <div class="ent-table-wrap">
          ${tab === 'posts' ? `
            <table class="ent-table"><thead><tr><th>المنشور</th><th>الكاتب</th><th>تفاعل</th><th>الحالة</th><th>إجراءات</th></tr></thead><tbody>
              ${d.items.map((p) => `<tr><td><strong>${UI.esc(p.title || 'منشور')}</strong> ${p.is_pinned ? '<span class="badge badge-info">مثبّت</span>' : ''}<div class="s">${UI.esc((p.content || '').slice(0, 80))}</div></td><td>${UI.esc(p.author_name || '-')}</td><td>${p.reactions_count} / ${p.comments_count}</td><td>${UI.statusBadge(p.status)}</td><td>${canManage ? `<button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/admin/enterprise/content/posts/${p.id}',{is_pinned:${p.is_pinned ? 'false' : 'true'}}).then(()=>V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'posts'))">${p.is_pinned ? 'إلغاء تثبيت' : 'تثبيت'}</button> <button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/admin/enterprise/content/posts/${p.id}',{status:'${p.status === 'published' ? 'hidden' : 'published'}'}).then(()=>V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'posts'))">${p.status === 'published' ? 'إخفاء' : 'نشر'}</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="5">لا توجد منشورات</td></tr>'}
            </tbody></table>
          ` : tab === 'reports' ? `
            <table class="ent-table"><thead><tr><th>#</th><th>الهدف</th><th>السبب</th><th>المبلّغ</th><th>الحالة</th><th>إجراءات</th></tr></thead><tbody>
              ${d.items.map((r) => `<tr><td>${r.id}</td><td>${UI.esc(r.target_type)} #${r.target_id}</td><td>${UI.esc(r.reason)}</td><td>${UI.esc(r.reporter_name || '-')}</td><td>${UI.statusBadge(r.status)}</td><td>${canManage && r.status === 'pending' ? `<button class="btn btn-primary btn-sm" onclick="TexlinkAPI.put('/api/v4/admin/reports/${r.id}',{status:'action_taken',hide_target:true}).then(()=>V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'reports'))">إخفاء</button> <button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/v4/admin/reports/${r.id}',{status:'dismissed',hide_target:false}).then(()=>V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'reports'))">رفض</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="6">لا توجد بلاغات</td></tr>'}
            </tbody></table>
          ` : tab === 'articles' ? `
            <table class="ent-table"><thead><tr><th>المقال</th><th>الكاتب</th><th>المشاهدات</th><th>الحالة</th><th>إجراءات</th></tr></thead><tbody>
              ${d.items.map((a) => `<tr><td>${UI.esc(a.title)}</td><td>${UI.esc(a.author_name || '-')}</td><td>${a.views_count}</td><td>${UI.statusBadge(a.status)}</td><td>${canManage ? `<button class="btn btn-primary btn-sm" onclick="TexlinkAPI.put('/api/v4/media/articles/${a.id}/moderate',{status:'published'}).then(()=>V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'articles'))">نشر</button> <button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/v4/media/articles/${a.id}/moderate',{status:'rejected'}).then(()=>V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'articles'))">رفض</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="5">لا توجد مقالات</td></tr>'}
            </tbody></table>
          ` : tab === 'comments' ? `
            <table class="ent-table"><thead><tr><th>التعليق</th><th>الكاتب</th><th>الحالة</th><th>إجراءات</th></tr></thead><tbody>
              ${d.items.map((c) => `<tr><td>${UI.esc((c.content || '').slice(0, 120))}</td><td>${UI.esc(c.author_name || '-')}</td><td>${UI.statusBadge(c.status)}</td><td>${canManage ? `<button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/admin/enterprise/content/comments/${c.id}',{status:'${c.status === 'published' ? 'removed' : 'published'}'}).then(()=>V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'comments'))">${c.status === 'published' ? 'إزالة' : 'استعادة'}</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="4">لا توجد تعليقات</td></tr>'}
            </tbody></table>
          ` : tab === 'groups' ? `
            <table class="ent-table"><thead><tr><th>المجتمع</th><th>الخصوصية</th><th>الأعضاء</th><th>الحالة</th><th>إجراءات</th></tr></thead><tbody>
              ${d.items.map((g) => `<tr><td>${UI.esc(g.name)}</td><td>${UI.esc(g.privacy)}</td><td>${g.members_count}</td><td>${g.is_active ? '<span class="badge badge-success">نشط</span>' : '<span class="badge badge-danger">موقوف</span>'}</td><td>${canManage ? `<button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/admin/enterprise/content/groups/${g.id}',{is_active:${g.is_active ? 'false' : 'true'}}).then(()=>V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'groups'))">${g.is_active ? 'إيقاف' : 'تفعيل'}</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="5">لا توجد مجتمعات</td></tr>'}
            </tbody></table>
          ` : `
            <table class="ent-table"><thead><tr><th>الفعالية</th><th>المكان</th><th>التسجيل</th><th>الحالة</th><th>إجراءات</th></tr></thead><tbody>
              ${d.items.map((ev) => `<tr><td>${UI.esc(ev.title)}</td><td>${UI.esc(ev.governorate || ev.mode)}</td><td>${ev.registered_count}/${ev.capacity}</td><td>${UI.statusBadge(ev.status)}</td><td>${canManage ? `<button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/admin/enterprise/content/events/${ev.id}',{status:'${ev.status === 'published' ? 'cancelled' : 'published'}'}).then(()=>V4EnterpriseAdmin.renderContent(document.getElementById('ent-body'),'events'))">${ev.status === 'published' ? 'إلغاء' : 'نشر'}</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="5">لا توجد فعاليات</td></tr>'}
            </tbody></table>
          `}
        </div>
      </div>
    `;
  },

  // ---------- 6. Opportunities ----------
  async renderOpportunities(body) {
    const d = await TexlinkAPI.get('/api/admin/enterprise/opportunities');
    body.innerHTML = `
      <div class="v4-card">
        <h3 style="margin:0 0 8px;">استفسارات الأعمال (${d.inquiries.length})</h3>
        <div class="ent-table-wrap"><table class="ent-table"><thead><tr><th>الموضوع</th><th>المرسل</th><th>الشركة المستهدفة</th><th>الحالة</th></tr></thead><tbody>
          ${d.inquiries.map((i) => `<tr><td><strong>${UI.esc(i.subject)}</strong></td><td>${UI.esc(i.sender_name || '-')}</td><td>${UI.esc(i.target_org_name || '-')}</td><td>${UI.statusBadge(i.status)}</td></tr>`).join('') || '<tr><td colspan="4">لا توجد استفسارات</td></tr>'}
        </tbody></table></div>
      </div>
      <div class="v4-grid-2">
        <div class="v4-card"><h3 style="margin:0 0 8px;">طلبات الشراكة والتعاون (${d.collaborations.length})</h3>
          ${d.collaborations.map((c) => `<div style="padding:6px 0;border-bottom:1px solid var(--tl-border);"><strong>${UI.esc(c.subject)}</strong> ${UI.statusBadge(c.status)}<div class="s">${UI.esc(c.sender_name)} ← ${UI.esc(c.target_org_name || '-')}</div></div>`).join('') || UI.emptyState('لا توجد طلبات تعاون')}
        </div>
        <div class="v4-card"><h3 style="margin:0 0 8px;">طلبات عروض الأسعار RFQs (${d.rfqs.length})</h3>
          ${d.rfqs.map((r) => `<div style="padding:6px 0;border-bottom:1px solid var(--tl-border);"><strong>${UI.esc(r.rfq_number)} — ${UI.esc(r.title)}</strong> ${UI.statusBadge(r.status)}<div class="s">${r.quantity} ${UI.esc(r.unit)} • ${UI.esc(r.delivery_governorate)}</div></div>`).join('') || UI.emptyState('لا توجد طلبات RFQ')}
        </div>
      </div>
    `;
  },

  // ---------- 7. Admins & RBAC (Super Admin Only) ----------
  async renderAdmins(body) {
    const [ad, rl] = await Promise.all([
      TexlinkAPI.get('/api/admin/enterprise/admins'),
      TexlinkAPI.get('/api/admin/enterprise/roles'),
    ]);
    body.innerHTML = `
      <div class="v4-card">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px;">
          <h3 style="margin:0;">المديرون الحاليون (${ad.total})</h3>
          <button class="btn btn-primary btn-sm" onclick="V4EnterpriseAdmin.openCreateAdminModal()">+ إضافة مدير جديد</button>
        </div>
        <div class="ent-table-wrap"><table class="ent-table"><thead><tr><th>الاسم</th><th>البريد</th><th>الدور الإداري</th><th>الحالة</th><th>إجراءات</th></tr></thead><tbody>
          ${ad.items.map((a) => `
            <tr>
              <td><strong>${UI.esc(a.full_name)}</strong></td>
              <td dir="ltr">${UI.esc(a.email)}</td>
              <td><select class="input" style="max-width:190px;padding:4px 8px;" onchange="V4EnterpriseAdmin.updateAdminRole(${a.id}, this.value)" ${a.id === this.me.id ? 'disabled' : ''}>
                ${rl.roles.map((r) => `<option value="${r.code}" ${a.account_type === r.code ? 'selected' : ''}>${UI.esc(r.name_ar)}</option>`).join('')}
              </select></td>
              <td>${a.is_active ? '<span class="badge badge-success">نشط</span>' : '<span class="badge badge-danger">موقوف</span>'}</td>
              <td>${a.id !== this.me.id ? `<button class="btn btn-outline btn-sm" onclick="V4EnterpriseAdmin.toggleAdminActive(${a.id}, ${a.is_active ? 'false' : 'true'})">${a.is_active ? 'إيقاف' : 'تفعيل'}</button>` : '<span class="s">حسابك</span>'}</td>
            </tr>`).join('')}
        </tbody></table></div>
      </div>
      <div class="v4-card">
        <h3 style="margin:0 0 10px;">مصفوفة الأدوار والصلاحيات (RBAC)</h3>
        <div class="ent-roles-grid">
          ${rl.roles.map((r) => `<div class="ent-role-card"><strong>${UI.esc(r.name_ar)}</strong><div class="s" style="margin:4px 0 8px;">${UI.esc(r.description)}</div><div class="ent-perm-chips">${r.permissions.map((p) => `<span class="badge">${UI.esc(p)}</span>`).join('')}</div></div>`).join('')}
        </div>
      </div>
    `;
  },

  openCreateAdminModal() {
    UI.openModal('إضافة مدير جديد (RBAC)', `
      <form id="ent-new-admin-form">
        <div class="form-field"><label>الاسم الكامل</label><input class="input" name="full_name" required /></div>
        <div class="form-field"><label>البريد الإلكتروني</label><input class="input" type="email" name="email" required /></div>
        <div class="form-field"><label>كلمة المرور (10+ أحرف)</label><input class="input" type="password" name="password" minlength="10" required /></div>
        <div class="form-field"><label>الدور الإداري</label>
          <select class="input" name="role_code">
            <option value="admin">مدير عمليات</option>
            <option value="content_manager">مدير المحتوى والمجتمع</option>
            <option value="verification_manager">مدير التوثيق</option>
            <option value="marketplace_manager">مدير السوق والطلبات</option>
            <option value="support_manager">مدير الدعم والشكاوى</option>
            <option value="analyst">محلل بيانات (قراءة فقط)</option>
            <option value="super_admin">مدير أعلى (Super Admin)</option>
          </select>
        </div>
        <button class="btn btn-primary" type="submit">إنشاء الحساب</button>
      </form>
    `);
    document.getElementById('ent-new-admin-form').onsubmit = async (e) => {
      e.preventDefault();
      try {
        await TexlinkAPI.post('/api/admin/enterprise/admins', Object.fromEntries(new FormData(e.target).entries()));
        UI.closeModal();
        UI.toast('تم إنشاء حساب المدير بنجاح');
        this.renderAdmins(document.getElementById('ent-body'));
      } catch (err) { UI.toast(err.message, true); }
    };
  },

  async updateAdminRole(id, role_code) {
    try {
      await TexlinkAPI.put(`/api/admin/enterprise/admins/${id}`, { role_code });
      UI.toast('تم تحديث الدور الإداري');
    } catch (err) { UI.toast(err.message, true); }
  },

  async toggleAdminActive(id, is_active) {
    try {
      await TexlinkAPI.put(`/api/admin/enterprise/admins/${id}`, { is_active });
      UI.toast(is_active ? 'تم تفعيل المدير' : 'تم إيقاف المدير');
      this.renderAdmins(document.getElementById('ent-body'));
    } catch (err) { UI.toast(err.message, true); }
  },

  // ---------- 8. Audit Logs ----------
  async renderAudit(body, action = '') {
    const d = await TexlinkAPI.get(`/api/admin/enterprise/audit-logs${action ? `?action=${encodeURIComponent(action)}` : ''}`);
    body.innerHTML = `
      <div class="v4-card">
        <form class="ent-filter-bar" id="ent-audit-filter">
          <input class="input" name="action" value="${UI.esc(action)}" placeholder="بحث باسم العملية (مثال: LOGIN / ENT_ORG)..." />
          <button class="btn btn-primary btn-sm" type="submit">بحث</button>
        </form>
        <div class="ent-count">إجمالي السجلات: <strong>${d.total}</strong></div>
        <div class="ent-table-wrap"><table class="ent-table"><thead><tr><th>التاريخ</th><th>المنفّذ</th><th>العملية</th><th>العنصر</th><th>التفاصيل</th></tr></thead><tbody>
          ${d.items.map((a) => `<tr><td dir="ltr">${UI.esc((a.created_at || '').slice(0, 19))}</td><td>${UI.esc(a.actor_name)}</td><td><span class="badge">${UI.esc(a.action)}</span></td><td>${UI.esc(a.entity_type)} #${UI.esc(a.entity_id ?? '-')}</td><td>${UI.esc(a.details || '')}</td></tr>`).join('') || '<tr><td colspan="5">لا توجد سجلات</td></tr>'}
        </tbody></table></div>
      </div>
    `;
    document.getElementById('ent-audit-filter').onsubmit = (e) => {
      e.preventDefault();
      this.renderAudit(body, e.target.action.value.trim());
    };
  },

  // ---------- 9. Settings ----------
  async renderSettings(body) {
    const d = await TexlinkAPI.get('/api/admin/enterprise/settings');
    const canEdit = this.me.is_super_admin;
    body.innerHTML = `
      <div class="v4-card">
        <h3 style="margin:0 0 10px;">إعدادات المنصة العامة (بدون أي أسرار أو مفاتيح)</h3>
        <form id="ent-settings-form">
          ${d.items.map((s) => `
            <div class="form-field">
              <label>${UI.esc(s.label_ar || s.key)} <span class="s">(${UI.esc(s.key)})</span></label>
              <input class="input" name="${UI.esc(s.key)}" value="${UI.esc(s.value)}" ${canEdit ? '' : 'disabled'} />
            </div>`).join('')}
          ${canEdit ? `<button class="btn btn-primary" type="submit">حفظ الإعدادات</button>` : `<div class="v4-alert warn">تعديل الإعدادات مقصور على Super Admin فقط.</div>`}
        </form>
      </div>
    `;
    if (canEdit) {
      document.getElementById('ent-settings-form').onsubmit = async (e) => {
        e.preventDefault();
        const updates = Object.fromEntries(new FormData(e.target).entries());
        try {
          await TexlinkAPI.put('/api/admin/enterprise/settings', { updates });
          UI.toast('تم حفظ إعدادات المنصة وتسجيلها في سجل العمليات');
        } catch (err) { UI.toast(err.message, true); }
      };
    }
  },

  // ---------- 10. Notifications ----------
  async renderNotifications(body) {
    const d = await TexlinkAPI.get('/api/admin/enterprise/notifications');
    body.innerHTML = `
      <div class="v4-card">
        <h3 style="margin:0 0 10px;">مركز إشعارات الإدارة (${d.total})</h3>
        ${d.items.map((n) => `
          <div class="ent-notif-row" onclick="V4EnterpriseAdmin.go('${UI.esc(n.section)}')">
            <div><span class="badge">${UI.esc(n.type)}</span> <strong>${UI.esc(n.title)}</strong></div>
            <div class="s" dir="ltr">${UI.esc((n.created_at || '').slice(0, 16))}</div>
          </div>`).join('') || UI.emptyState('لا توجد إشعارات حالياً')}
      </div>
    `;
  },

  // ---------- 11. Analytics & Export ----------
  async renderAnalytics(body) {
    const d = await TexlinkAPI.get('/api/admin/enterprise/analytics');
    const canExport = this.can('ent.analytics.export');
    body.innerHTML = `
      <div class="ent-kpi-grid">
        <div class="ent-kpi emerald"><div class="k">نسبة توثيق المستخدمين</div><div class="v">${d.verification_rates.users_pct}%</div></div>
        <div class="ent-kpi"><div class="k">نسبة توثيق المنشآت</div><div class="v">${d.verification_rates.orgs_pct}%</div></div>
      </div>
      ${canExport ? `
      <div class="v4-card">
        <h3 style="margin:0 0 8px;">تصدير التقارير (CSV متوافق مع العربية في Excel)</h3>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          ${[['users', 'المستخدمون'], ['orgs', 'المصانع والموردون'], ['orders', 'طلبات التصنيع'], ['audit', 'سجل العمليات'], ['inquiries', 'الاستفسارات']].map(([k, label]) => `
            <a class="btn btn-outline btn-sm" href="/api/admin/enterprise/analytics/export?report=${k}" target="_blank" rel="noopener">تصدير ${label}</a>
          `).join('')}
        </div>
      </div>` : ''}
      <div class="v4-grid-2">
        <div class="v4-card"><h3 style="margin:0 0 8px;">توزيع الحسابات حسب النوع</h3>${d.by_account_type.map((x) => `<div style="display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid var(--tl-border);"><span>${UI.esc(this.ROLE_LABELS[x.label] || x.label)}</span><strong>${x.cnt}</strong></div>`).join('')}</div>
        <div class="v4-card"><h3 style="margin:0 0 8px;">مصادر التسجيل (Acquisition)</h3>${d.by_acquisition_source.map((x) => `<div style="display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid var(--tl-border);"><span>${UI.esc(x.label)}</span><strong>${x.cnt}</strong></div>`).join('')}</div>
        <div class="v4-card"><h3 style="margin:0 0 8px;">المنشآت حسب التصنيف</h3>${d.by_org_type.map((x) => `<div style="display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid var(--tl-border);"><span>${UI.esc(x.label)}</span><strong>${x.cnt}</strong></div>`).join('')}</div>
        <div class="v4-card"><h3 style="margin:0 0 8px;">أكثر المحافظات نشاطاً</h3>${d.by_governorate.map((x) => `<div style="display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid var(--tl-border);"><span>${UI.esc(x.label)}</span><strong>${x.cnt}</strong></div>`).join('')}</div>
      </div>
    `;
  },
};
