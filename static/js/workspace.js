// TEXLINK 3.0 Role-Based Enterprise & Institutional Workspace
window.Workspace = {
  activeTab: 'dashboard',

  navItemsForUser(user) {
    const isAdmin = user.platform_role === 'admin';
    const otype = user.active_org ? user.active_org.org_type : 'buyer';
    const items = [{ id: 'dashboard', label: 'لوحة التحكم', group: 'الرئيسية' }];

    if (isAdmin) {
      if (user.is_master_admin) {
        items.push({ id: 'master_control', label: 'Master Control Center', group: 'التحكم الرئيسي' });
      }
      items.push(
        { id: 'admin_hub', label: 'لوحة الإدارة الشاملة (KPIs)', group: 'الإدارة المركزية' },
        { id: 'admin', label: 'التحليلات وشركاء التشغيل', group: 'الإدارة المركزية' },
        { id: 'network', label: 'شبكة الأعمال والشركات', group: 'المنظومة' },
        { id: 'marketplace', label: 'سوق المنتجات والطلبات', group: 'المنظومة' },
        { id: 'financing', label: 'تمويل الطلبات (Financing)', group: 'المنظومة' },
        { id: 'digital', label: 'الأدوات الرقمية والباترونات', group: 'المنظومة' },
        { id: 'affiliate', label: 'المسوقون بالعمولة', group: 'المنظومة' },
        { id: 'community', label: 'المجتمع المهني', group: 'المنظومة' },
        { id: 'service_requests', label: 'طلبات الخدمات والعروض', group: 'العمليات المؤسسية' },
        { id: 'contracts', label: 'العقود والاتفاقات', group: 'العمليات المؤسسية' },
        { id: 'internal_tasks', label: 'المهام والموافقات', group: 'العمليات المؤسسية' },
        { id: 'procurement', label: 'المشتريات الداخلية (RFQ)', group: 'التنفيذ' },
        { id: 'manufacturing', label: 'عمليات التصنيع والمصانع', group: 'التنفيذ' },
        { id: 'demand_pool', label: 'تجميع الطلب الجماعي', group: 'التنفيذ' },
        { id: 'orders', label: 'ملفات التنفيذ والشحن', group: 'التنفيذ' },
        { id: 'finance', label: 'التكاليف والإيرادات', group: 'المالية' },
      );
    } else if (otype === 'carrier') {
      items.push(
        { id: 'orders', label: 'الشحنات والتسليم', group: 'اللوجيستيات' },
        { id: 'network', label: 'شبكة الأعمال', group: 'المنظومة' },
        { id: 'community', label: 'المجتمع المهني', group: 'المنظومة' },
        { id: 'finance', label: 'السجلات المالية', group: 'المالية' },
      );
    } else if (otype === 'factory') {
      items.push(
        { id: 'network', label: 'شبكة الأعمال والشركات', group: 'المنظومة' },
        { id: 'marketplace', label: 'سوق المنتجات والطلبات', group: 'المنظومة' },
        { id: 'manufacturing', label: 'إدارة التصنيع والطاقة', group: 'التصنيع' },
        { id: 'financing', label: 'تمويل الطلبات', group: 'المالية' },
        { id: 'digital', label: 'الحاسبات والباترونات', group: 'الأدوات الرقمية' },
        { id: 'community', label: 'المجتمع المهني', group: 'المجتمع' },
        { id: 'procurement', label: 'طلبات التوريد المسندة', group: 'التنفيذ' },
        { id: 'orders', label: 'ملفات التنفيذ والتسليم', group: 'التنفيذ' },
        { id: 'finance', label: 'السجلات المالية', group: 'المالية' },
      );
    } else {
      const acct = user.account_type || 'regular_user';
      items.push(
        { id: 'network', label: 'شبكة الأعمال والشركات', group: 'المنظومة' },
        { id: 'marketplace', label: 'سوق المنتجات والطلبات', group: 'المنظومة' },
        { id: 'digital', label: 'الحاسبات والباترونات', group: 'الأدوات الرقمية' },
        { id: 'community', label: 'المجتمع المهني', group: 'المجتمع' },
      );
      if (acct === 'investor_financier' || user.active_org) {
        items.push({ id: 'financing', label: 'تمويل الطلبات (Financing)', group: 'التمويل' });
      }
      items.push({ id: 'affiliate', label: 'التسويق بالعمولة', group: 'النمو' });
      if (acct !== 'student_graduate') {
        items.push(
          { id: 'service_requests', label: 'طلباتي والعروض التجارية', group: 'الخدمات المؤسسية' },
          { id: 'contracts', label: 'العقود المعتمدة', group: 'الخدمات المؤسسية' },
          { id: 'procurement', label: 'المشتريات وRFQ', group: 'التنفيذ' },
          { id: 'manufacturing', label: 'التصنيع والعينات', group: 'التنفيذ' },
          { id: 'demand_pool', label: 'تجميع الطلب (Demand Pool)', group: 'التنفيذ' },
          { id: 'orders', label: 'ملفات التنفيذ والشحن', group: 'التنفيذ' },
          { id: 'finance', label: 'السجلات المالية', group: 'المالية' },
        );
      }
    }

    items.push(
      { id: 'texlink2', label: 'مزايا TEXLINK 2.0 المتقدمة', group: 'التطويرات' },
      { id: 'organization', label: 'المنشأة والفريق', group: 'الحساب' },
      { id: 'notifications', label: 'الإشعارات', group: 'الحساب' },
      { id: 'profile', label: 'الملف الشخصي', group: 'الحساب' },
    );
    return items;
  },

  async render(tab = 'dashboard') {
    if (!App.user) {
      App.goPublic('login');
      return;
    }
    this.activeTab = tab;
    const navItems = this.navItemsForUser(App.user);
    const notifData = await TexlinkAPI.get('/api/notifications').catch(() => ({ unread_count: 0, items: [] }));

    let lastGroup = '';
    const navHtml = navItems
      .map((item) => {
        const gHead = item.group !== lastGroup ? `<div class="nav-group-label">${item.group}</div>` : '';
        lastGroup = item.group;
        const badge =
          item.id === 'notifications' && notifData.unread_count > 0
            ? `<span class="badge badge-gold">${notifData.unread_count}</span>`
            : '';
        return `${gHead}<button class="nav-item ${tab === item.id ? 'active' : ''}" onclick="Workspace.render('${item.id}')"><span>${item.label}</span>${badge}</button>`;
      })
      .join('');

    const orgOptions = (App.user.organizations || [])
      .map(
        (o) =>
          `<option value="${o.org_id}" ${App.user.active_org_id === o.org_id ? 'selected' : ''}>${UI.esc(o.org_name)} (${UI.orgTypeLabel(o.org_type)})</option>`
      )
      .join('');

    document.getElementById('app-root').innerHTML = `
      <div class="app-shell">
        <aside class="sidebar" id="ws-sidebar">
          <div class="sidebar-brand">
            <a href="#feed" onclick="if(window.V4Shell){V4Shell.go('feed');}else{App.goPublic('home');}return false;" class="brand-mark" style="font-size:19px;">TEXLINK <span>4.0</span></a>
            <button class="btn btn-outline btn-sm" style="color:#FDE68A;border-color:rgba(200,162,74,0.45);" onclick="if(window.V4Shell){V4Shell.go('feed');}else{App.goPublic('home');}">الشبكة</button>
          </div>
          <div class="sidebar-org">
            <div class="sidebar-org-name">${App.user.active_org ? UI.esc(App.user.active_org.org_name) : 'عميل مؤسسي'}</div>
            <div class="sidebar-org-role">
              ${App.user.platform_role === 'admin' ? 'إدارة عمليات TEXLINK' : App.user.active_org ? UI.orgTypeLabel(App.user.active_org.org_type) + ' • ' + App.user.active_org.role : 'حساب عميل'}
            </div>
          </div>
          <nav class="sidebar-nav">${navHtml}</nav>
          <div style="padding:12px;border-top:1px solid var(--charcoal-800);">
            <button class="btn btn-outline btn-sm" style="width:100%;color:#D1D5DB;border-color:#374151;" onclick="App.logout()">تسجيل الخروج</button>
          </div>
        </aside>
        <div class="main-area">
          <header class="topbar">
            <div class="topbar-right">
              <button class="mobile-menu-btn" onclick="document.getElementById('ws-sidebar').classList.toggle('open')">☰</button>
              <strong style="font-size:15px;">${UI.esc(navItems.find((i) => i.id === tab)?.label || 'لوحة التحكم')}</strong>
            </div>
            <div class="topbar-left">
              ${
                orgOptions
                  ? `<select class="input" style="max-width:240px;padding:6px 10px;" onchange="Workspace.switchOrg(this.value)">${orgOptions}</select>`
                  : ''
              }
              <button class="btn btn-outline btn-sm" onclick="Workspace.render('notifications')">الإشعارات (${notifData.unread_count})</button>
            </div>
          </header>
          <main class="workspace-content" id="ws-content"><p>جاري تحميل البيانات...</p></main>
        </div>
      </div>
    `;

    const box = document.getElementById('ws-content');
    try {
      if (tab === 'dashboard') await this.viewDashboard(box);
      else if (tab === 'master_control') await MasterControl.render(box);
      else if (tab === 'admin_hub') await TexlinkModules.viewAdminHub(box);
      else if (tab === 'network') await TexlinkModules.viewNetwork(box);
      else if (tab === 'marketplace') await TexlinkModules.viewMarketplace(box);
      else if (tab === 'financing') await TexlinkModules.viewFinancing(box);
      else if (tab === 'digital') await TexlinkModules.viewDigital(box);
      else if (tab === 'affiliate') await TexlinkModules.viewAffiliate(box);
      else if (tab === 'community') await TexlinkModules.viewCommunity(box);
      else if (tab === 'texlink2') await TexlinkV2.render(box);
      else if (tab === 'service_requests') await this.viewServiceRequests(box);
      else if (tab === 'contracts') await this.viewContracts(box);
      else if (tab === 'internal_tasks') await this.viewInternalTasks(box);
      else if (tab === 'procurement') await this.viewProcurement(box);
      else if (tab === 'manufacturing') await this.viewManufacturing(box);
      else if (tab === 'demand_pool') await this.viewDemandPool(box);
      else if (tab === 'orders') await this.viewOrders(box);
      else if (tab === 'finance') await this.viewFinance(box);
      else if (tab === 'organization') await this.viewOrganization(box);
      else if (tab === 'notifications') await this.viewNotifications(box);
      else if (tab === 'admin') await this.viewAdmin(box);
      else if (tab === 'profile') await this.viewProfile(box);
    } catch (err) {
      box.innerHTML = `<div class="error-banner">${UI.esc(err.message)}</div>`;
    }
  },

  async switchOrg(orgId) {
    await TexlinkAPI.post(`/api/orgs/${orgId}/switch`);
    await App.loadUser();
    this.render('dashboard');
  },

  async viewDashboard(box) {
    const summary = await TexlinkAPI.get('/api/dashboard/summary');
    const k = summary.kpis || {};
    const rv = summary.role_view;

    const roleTitles = {
      admin: 'لوحة التشغيل المؤسسية — إدارة عمليات TEXLINK',
      buyer: 'بوابة العميل — المشتريات والتوريد',
      wholesaler: 'بوابة العميل — التجارة والتوزيع',
      retailer: 'بوابة العميل — التوريد التجاري',
      brand: 'بوابة العميل — البراندات الخاصة والتصنيع',
      supplier: 'بوابة شريك التشغيل — المورد',
      factory: 'بوابة شريك التشغيل — المصنع',
      carrier: 'بوابة شريك التشغيل — الشحن واللوجيستيات',
    };

    let kpiCards = '';
    if (rv === 'admin') {
      kpiCards = `
        <div class="kpi-cell gold"><div class="kpi-label">إجمالي حجم الأعمال (GMV)</div><div class="kpi-value">${UI.fmtMoney(k.gmv)}</div></div>
        <div class="kpi-cell gold"><div class="kpi-label">إيرادات المؤسسة (الرسوم)</div><div class="kpi-value">${UI.fmtMoney(k.platform_revenue)}</div></div>
        <div class="kpi-cell"><div class="kpi-label">ملفات التنفيذ</div><div class="kpi-value">${k.orders_count}</div></div>
        <div class="kpi-cell"><div class="kpi-label">الشركاء والعملاء النشطون</div><div class="kpi-value">${k.active_businesses}</div></div>
        <div class="kpi-cell"><div class="kpi-label">اعتمادات معلقة</div><div class="kpi-value">${k.pending_verifications}</div></div>
        <div class="kpi-cell"><div class="kpi-label">تحويل الطلبات</div><div class="kpi-value">${k.rfq_conversion_pct}%</div></div>
      `;
    } else if (rv === 'supplier') {
      kpiCards = `
        <div class="kpi-cell gold"><div class="kpi-label">طلبات توريد مطروحة</div><div class="kpi-value">${k.open_market_rfqs}</div></div>
        <div class="kpi-cell"><div class="kpi-label">عروض مقدمة</div><div class="kpi-value">${k.submitted_quotes}</div></div>
        <div class="kpi-cell"><div class="kpi-label">توريدات معتمدة</div><div class="kpi-value">${k.won_quotes}</div></div>
        <div class="kpi-cell"><div class="kpi-label">أوامر قيد التنفيذ</div><div class="kpi-value">${k.active_orders}</div></div>
        <div class="kpi-cell gold"><div class="kpi-label">إجمالي التوريدات</div><div class="kpi-value">${UI.fmtMoney(k.sales_volume)}</div></div>
      `;
    } else if (rv === 'factory') {
      kpiCards = `
        <div class="kpi-cell gold"><div class="kpi-label">الطاقة الإنتاجية المتاحة</div><div class="kpi-value">${k.available_capacity_pct}%</div></div>
        <div class="kpi-cell"><div class="kpi-label">الطاقة اليومية (قطعة)</div><div class="kpi-value">${k.daily_capacity_units}</div></div>
        <div class="kpi-cell"><div class="kpi-label">أوامر تشغيل نشطة</div><div class="kpi-value">${k.active_mfg_jobs}</div></div>
        <div class="kpi-cell"><div class="kpi-label">عينات قيد التجهيز</div><div class="kpi-value">${k.samples_pending}</div></div>
        <div class="kpi-cell"><div class="kpi-label">تشغيلات مكتملة</div><div class="kpi-value">${k.completed_jobs}</div></div>
      `;
    } else if (rv === 'carrier') {
      kpiCards = `
        <div class="kpi-cell gold"><div class="kpi-label">شحنات قيد التوصيل</div><div class="kpi-value">${k.active_shipments}</div></div>
        <div class="kpi-cell"><div class="kpi-label">شحنات مكتملة التسليم</div><div class="kpi-value">${k.delivered_shipments}</div></div>
      `;
    } else {
      kpiCards = `
        <div class="kpi-cell gold"><div class="kpi-label">طلبات التوريد (RFQ)</div><div class="kpi-value">${k.my_rfqs || 0}</div></div>
        <div class="kpi-cell"><div class="kpi-label">العروض المستلمة</div><div class="kpi-value">${k.quotes_received || 0}</div></div>
        <div class="kpi-cell"><div class="kpi-label">ملفات التنفيذ النشطة</div><div class="kpi-value">${k.active_orders || 0}</div></div>
        <div class="kpi-cell gold"><div class="kpi-label">إجمالي التعاقدات</div><div class="kpi-value">${UI.fmtMoney(k.total_spend || 0)}</div></div>
        <div class="kpi-cell"><div class="kpi-label">طلبات التصنيع</div><div class="kpi-value">${k.manufacturing_requests || 0}</div></div>
      `;
    }

    const srs = await TexlinkAPI.get('/api/institutional/service-requests').catch(() => []);
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
        <div>
          <h2 style="font-size:20px;">${roleTitles[rv] || 'بوابة التشغيل'}</h2>
          <p style="color:var(--text-muted);font-size:13px;">حالة الاعتماد: ${App.user.active_org ? UI.statusBadge(App.user.active_org.verification_status) : '-'}</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-primary btn-sm" onclick="Workspace.render('service_requests')">طلبات الخدمات والعروض</button>
          <button class="btn btn-dark btn-sm" onclick="Workspace.render('orders')">ملفات التنفيذ</button>
        </div>
      </div>

      <div class="kpi-strip">${kpiCards}</div>

      <div class="panel">
        <div class="panel-header"><span class="panel-title">أحدث طلبات الخدمات المؤسسية (${srs.length})</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>الرقم المرجعي</th><th>وحدة الأعمال</th><th>العميل</th><th>العنوان</th><th>الحالة</th><th>إجراء</th></tr></thead>
            <tbody>
              ${srs.length ? srs.slice(0, 6).map((s) => `
                <tr>
                  <td><strong>${UI.esc(s.request_number)}</strong></td>
                  <td>${UI.esc(UI.businessUnitLabel(s.business_unit))}</td>
                  <td>${UI.esc(s.contact_name)}</td>
                  <td>${UI.esc(s.title)}</td>
                  <td>${UI.statusBadge(s.status)}</td>
                  <td><button class="btn btn-outline btn-sm" onclick="Workspace.openServiceRequestModal(${s.id})">عرض وإدارة</button></td>
                </tr>
              `).join('') : `<tr><td colspan="6"><div class="empty-state">لا توجد طلبات خدمات حالياً</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async viewServiceRequests(box) {
    const isAdmin = App.user.platform_role === 'admin';
    const list = await TexlinkAPI.get('/api/institutional/service-requests');
    box.innerHTML = `
      <div class="toolbar" style="justify-content:space-between;">
        <h3>${isAdmin ? 'إدارة طلبات الخدمات والعروض التجارية (TEXLINK Operations)' : 'طلباتي والعروض التجارية المقدمة من TEXLINK'}</h3>
        <button class="btn btn-primary" onclick="App.goPublic('request-service')">+ طلب خدمة جديد</button>
      </div>
      <div class="panel">
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>المرجع</th><th>وحدة الأعمال</th><th>العنوان</th><th>العميل / الشركة</th><th>الكمية</th><th>الحالة</th><th>التاريخ</th><th>إدارة</th></tr></thead>
            <tbody>
              ${list.length ? list.map((s) => `
                <tr>
                  <td><strong>${UI.esc(s.request_number)}</strong></td>
                  <td>${UI.esc(UI.businessUnitLabel(s.business_unit))}</td>
                  <td>${UI.esc(s.title)}</td>
                  <td>${UI.esc(s.contact_name)} ${s.company_name ? '— ' + UI.esc(s.company_name) : ''}</td>
                  <td>${s.quantity ? s.quantity + ' ' + UI.esc(s.unit) : '-'}</td>
                  <td>${UI.statusBadge(s.status)}</td>
                  <td>${UI.esc(s.created_at)}</td>
                  <td><button class="btn btn-dark btn-sm" onclick="Workspace.openServiceRequestModal(${s.id})">التفاصيل والعرض</button></td>
                </tr>
              `).join('') : `<tr><td colspan="8"><div class="empty-state">لا توجد طلبات خدمات</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async openServiceRequestModal(reqId) {
    const d = await TexlinkAPI.get(`/api/institutional/service-requests/${reqId}`);
    const sr = d.service_request;
    const isAdmin = App.user.platform_role === 'admin';

    UI.openModal(`ملف طلب الخدمة: ${sr.request_number}`, `
      <div style="margin-bottom:14px;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
          <strong>${UI.esc(sr.title)}</strong>
          ${UI.statusBadge(sr.status)}
        </div>
        <div style="font-size:13px;color:var(--text-muted);">
          وحدة الأعمال: <strong>${UI.esc(UI.businessUnitLabel(sr.business_unit))}</strong> |
          العميل: ${UI.esc(sr.contact_name)} (${UI.esc(sr.contact_email)}) |
          الكمية: ${sr.quantity || '-'} ${UI.esc(sr.unit)}
        </div>
        <p style="margin-top:8px;background:var(--bg-subtle);padding:10px;border-radius:6px;">${UI.esc(sr.specifications)}</p>
        ${sr.scope_summary ? `<div class="notice-banner" style="margin-top:8px;"><strong>نطاق العمل المعتمد:</strong> ${UI.esc(sr.scope_summary)}</div>` : ''}
      </div>

      ${isAdmin ? `
        <form id="sr-scope-form" style="border-top:1px solid var(--border);padding-top:12px;margin-bottom:14px;">
          <h4>مراجعة وتحديد نطاق الخدمة (فريق TEXLINK)</h4>
          <div class="form-grid">
            <div class="form-field"><label>الحالة</label>
              <select class="input" name="status">
                <option value="under_review">قيد المراجعة الفنية</option>
                <option value="scoped" selected>تم تحديد النطاق</option>
                <option value="rejected">مرفوض</option>
              </select>
            </div>
            <div class="form-field"><label>ملخص النطاق</label><input class="input" name="scope_summary" value="${UI.esc(sr.scope_summary || 'تمت مراجعة المواصفات وتحديد خطة التوريد/التصنيع')}" required /></div>
          </div>
          <button class="btn btn-dark btn-sm" type="submit">حفظ النطاق</button>
        </form>

        <form id="sr-prop-form" style="border-top:1px solid var(--border);padding-top:12px;margin-bottom:14px;">
          <h4>إصدار عرض تجاري رسمي للعميل</h4>
          <div class="form-field"><label>نطاق العمل</label><textarea class="input" rows="2" name="scope_of_work" required>تنفيذ متكامل وفق المواصفات المعتمدة وإشراف TEXLINK</textarea></div>
          <div class="form-grid">
            <div class="form-field"><label>المخرجات</label><input class="input" name="deliverables" value="عينة معتمدة + إنتاج نهائي + فحص جودة + تسليم" required /></div>
            <div class="form-field"><label>إجمالي العرض للعميل (ج.م)</label><input class="input" type="number" step="0.01" name="total_amount" required /></div>
            <div class="form-field"><label>التكلفة التشغيلية التقديرية (ج.م)</label><input class="input" type="number" step="0.01" name="estimated_cost" value="0" required /></div>
            <div class="form-field"><label>مدة التنفيذ (أيام)</label><input class="input" type="number" name="lead_time_days" value="14" required /></div>
          </div>
          <button class="btn btn-primary btn-sm" type="submit">إرسال العرض التجاري الرسمي</button>
        </form>
        ${sr.status === 'in_execution' ? `<button class="btn btn-primary" onclick="Workspace.closeServiceExecution(${sr.id})">توثيق التسليم وإغلاق العملية نهائياً</button>` : ''}
      ` : ''}

      <h4 style="margin:14px 0 8px;">العروض التجارية الرسمية (${d.proposals.length})</h4>
      ${d.proposals.length ? d.proposals.map((p) => `
        <div style="border:1px solid var(--border);border-radius:8px;padding:12px;margin-bottom:10px;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>${UI.esc(p.proposal_number)} — ${UI.fmtMoney(p.total_amount)}</strong>
            ${UI.statusBadge(p.status)}
          </div>
          <div style="font-size:12px;color:var(--text-muted);margin:6px 0;">
            المدة: ${p.lead_time_days} يوم | الدفع: ${UI.esc(p.payment_terms)} | المخرجات: ${UI.esc(p.deliverables)}
          </div>
          ${!isAdmin && p.status === 'sent' ? `
            <div style="display:flex;gap:8px;margin-top:8px;">
              <button class="btn btn-primary btn-sm" onclick="Workspace.decideProposal(${p.id}, 'approved')">اعتماد العرض وتوقيع العقد</button>
              <button class="btn btn-outline btn-sm" onclick="Workspace.decideProposal(${p.id}, 'revision_requested')">طلب تعديل</button>
            </div>
          ` : ''}
        </div>
      `).join('') : '<p style="color:var(--text-muted);">لم يصدر عرض تجاري بعد</p>'}

      ${d.contracts.length ? `<div class="notice-banner">العقد المعتمد: <strong>${UI.esc(d.contracts[0].contract_number)}</strong> — القيمة: ${UI.fmtMoney(d.contracts[0].contract_value)}</div>` : ''}
      ${d.linked_order ? `<div class="notice-banner">ملف التنفيذ: <strong>${UI.esc(d.linked_order.order_number)}</strong> (${UI.statusBadge(d.linked_order.status)})</div>` : ''}
    `);

    const sf = document.getElementById('sr-scope-form');
    if (sf) {
      sf.onsubmit = async (e) => {
        e.preventDefault();
        const fd = Object.fromEntries(new FormData(e.target).entries());
        await TexlinkAPI.put(`/api/institutional/service-requests/${reqId}/scope`, fd);
        UI.toast('تم حفظ نطاق الخدمة');
        this.openServiceRequestModal(reqId);
      };
    }
    const pf = document.getElementById('sr-prop-form');
    if (pf) {
      pf.onsubmit = async (e) => {
        e.preventDefault();
        const fd = Object.fromEntries(new FormData(e.target).entries());
        fd.total_amount = Number(fd.total_amount);
        fd.estimated_cost = Number(fd.estimated_cost);
        fd.lead_time_days = Number(fd.lead_time_days);
        await TexlinkAPI.post(`/api/institutional/service-requests/${reqId}/proposals`, fd);
        UI.toast('تم إرسال العرض التجاري للعميل');
        this.openServiceRequestModal(reqId);
      };
    }
  },

  async decideProposal(propId, decision) {
    const res = await TexlinkAPI.post(`/api/institutional/proposals/${propId}/decide`, { decision, client_notes: '' });
    UI.toast(res.message);
    UI.closeModal();
    this.render('service_requests');
  },

  async closeServiceExecution(reqId) {
    const res = await TexlinkAPI.post(`/api/institutional/service-requests/${reqId}/complete`);
    UI.toast(res.message);
    UI.closeModal();
    this.render('service_requests');
  },

  async viewContracts(box) {
    const rows = await TexlinkAPI.get('/api/institutional/contracts');
    box.innerHTML = `
      <div class="panel">
        <div class="panel-header"><span class="panel-title">العقود والاتفاقات (${rows.length})</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>رقم العقد</th><th>رقم الطلب</th><th>العنوان</th><th>العميل</th><th>القيمة</th><th>الحالة</th><th>تاريخ التوقيع</th></tr></thead>
            <tbody>
              ${rows.length ? rows.map((c) => `
                <tr>
                  <td><strong>${UI.esc(c.contract_number)}</strong></td>
                  <td>${UI.esc(c.request_number)}</td>
                  <td>${UI.esc(c.title)}</td>
                  <td>${UI.esc(c.contact_name)}</td>
                  <td><strong>${UI.fmtMoney(c.contract_value)}</strong></td>
                  <td>${UI.statusBadge(c.status)}</td>
                  <td>${UI.esc(c.signed_at || c.created_at)}</td>
                </tr>
              `).join('') : `<tr><td colspan="7"><div class="empty-state">لا توجد عقود مسجلة بعد</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async viewInternalTasks(box) {
    const tasks = await TexlinkAPI.get('/api/institutional/tasks');
    box.innerHTML = `
      <div class="toolbar" style="justify-content:space-between;">
        <h3>إدارة المهام الداخلية والموافقات</h3>
        <button class="btn btn-primary" onclick="Workspace.openNewTaskModal()">+ إضافة مهمة داخلية</button>
      </div>
      <div class="panel">
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>المهمة</th><th>الإدارة</th><th>المرجع</th><th>الحالة</th><th>الاعتماد</th><th>إجراء</th></tr></thead>
            <tbody>
              ${tasks.length ? tasks.map((t) => `
                <tr>
                  <td><strong>${UI.esc(t.title)}</strong></td>
                  <td>${UI.esc(t.department)}</td>
                  <td>${UI.esc(t.request_number || t.order_number || '-')}</td>
                  <td>${UI.statusBadge(t.status)}</td>
                  <td>${t.requires_approval ? UI.statusBadge(t.approval_status) : 'لا يتطلب'}</td>
                  <td><button class="btn btn-dark btn-sm" onclick="Workspace.markTaskDone(${t.id})">إنجاز</button></td>
                </tr>
              `).join('') : `<tr><td colspan="6"><div class="empty-state">لا توجد مهام داخلية</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  openNewTaskModal() {
    UI.openModal('إضافة مهمة داخلية لفرق العمل', `
      <form id="task-form">
        <div class="form-field"><label>عنوان المهمة</label><input class="input" name="title" required /></div>
        <div class="form-grid">
          <div class="form-field"><label>الإدارة المسؤولة</label>
            <select class="input" name="department">
              <option value="sourcing">المشتريات والتوريد</option>
              <option value="manufacturing">إدارة التصنيع</option>
              <option value="wholesale">التجارة والتوزيع</option>
              <option value="private_label">البراندات الخاصة</option>
              <option value="bd">تطوير الأعمال</option>
              <option value="qc">فحص الجودة</option>
              <option value="finance">المالية</option>
            </select>
          </div>
          <div class="form-field"><label>تاريخ الاستحقاق</label><input class="input" type="date" name="due_date" /></div>
        </div>
        <div class="form-field"><label>ملاحظات</label><textarea class="input" rows="2" name="notes"></textarea></div>
        <button class="btn btn-primary" type="submit">حفظ المهمة</button>
      </form>
    `);
    document.getElementById('task-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      await TexlinkAPI.post('/api/institutional/tasks', fd);
      UI.toast('تمت إضافة المهمة');
      UI.closeModal();
      this.render('internal_tasks');
    };
  },

  async markTaskDone(taskId) {
    await TexlinkAPI.put(`/api/institutional/tasks/${taskId}`, { status: 'done', approval_status: 'approved' });
    UI.toast('تم إنجاز المهمة');
    this.render('internal_tasks');
  },

  async viewProcurement(box) {
    const [myRfqs, marketRfqs, prs] = await Promise.all([
      TexlinkAPI.get('/api/procurement/rfqs?scope=mine'),
      TexlinkAPI.get('/api/procurement/rfqs?scope=market'),
      TexlinkAPI.get('/api/procurement/purchase-requests'),
    ]);

    box.innerHTML = `
      <div class="toolbar" style="justify-content:space-between;">
        <div><h3>إدارة المشتريات وطلبات عروض الأسعار (RFQ)</h3></div>
        <button class="btn btn-primary" onclick="Workspace.openNewPRModal()">+ إنشاء طلب شراء / RFQ</button>
      </div>

      <div class="panel">
        <div class="panel-header"><span class="panel-title">طلبات التوريد الخاصة بالمنشأة (${myRfqs.length})</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>رقم RFQ</th><th>العنوان</th><th>الفئة</th><th>الكمية</th><th>العروض</th><th>الموعد النهائي</th><th>الحالة</th><th>إجراءات</th></tr></thead>
            <tbody>
              ${myRfqs.length ? myRfqs.map((r) => `
                <tr>
                  <td><strong>${UI.esc(r.rfq_number)}</strong></td>
                  <td>${UI.esc(r.title)}</td>
                  <td>${UI.esc(r.category)}</td>
                  <td>${r.quantity} ${UI.esc(r.unit)}</td>
                  <td><span class="badge badge-gold">${r.quotes_count} عروض</span></td>
                  <td>${UI.esc(r.deadline_date)}</td>
                  <td>${UI.statusBadge(r.status)}</td>
                  <td><button class="btn btn-dark btn-sm" onclick="Workspace.openRFQModal(${r.id})">مقارنة وترسية</button></td>
                </tr>
              `).join('') : `<tr><td colspan="8"><div class="empty-state">لا توجد طلبات عروض أسعار</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header"><span class="panel-title">طلبات التوريد المتاحة لشركاء التشغيل (${marketRfqs.length})</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>رقم RFQ</th><th>الجهة</th><th>العنوان</th><th>الكمية</th><th>المحافظة</th><th>الموعد</th><th>إجراء</th></tr></thead>
            <tbody>
              ${marketRfqs.length ? marketRfqs.map((r) => `
                <tr>
                  <td><strong>${UI.esc(r.rfq_number)}</strong></td>
                  <td>${UI.esc(r.buyer_org_name)}</td>
                  <td>${UI.esc(r.title)}</td>
                  <td>${r.quantity} ${UI.esc(r.unit)}</td>
                  <td>${UI.esc(r.delivery_governorate)}</td>
                  <td>${UI.esc(r.deadline_date)}</td>
                  <td><button class="btn btn-primary btn-sm" onclick="Workspace.openSubmitQuoteModal(${r.id}, '${UI.esc(r.rfq_number)}', ${r.quantity})">تقديم عرض</button></td>
                </tr>
              `).join('') : `<tr><td colspan="7"><div class="empty-state">لا توجد طلبات متاحة حالياً</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header"><span class="panel-title">سجل طلبات الشراء (${prs.length})</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>رقم الطلب</th><th>العنوان</th><th>الكمية</th><th>السعر المستهدف</th><th>الحالة</th></tr></thead>
            <tbody>
              ${prs.length ? prs.map((p) => `
                <tr><td><strong>${UI.esc(p.pr_number)}</strong></td><td>${UI.esc(p.title)}</td><td>${p.quantity} ${UI.esc(p.unit)}</td><td>${p.target_unit_price ? UI.fmtMoney(p.target_unit_price) : '-'}</td><td>${UI.statusBadge(p.status)}</td></tr>
              `).join('') : `<tr><td colspan="5"><div class="empty-state">لا توجد طلبات شراء</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  openNewPRModal() {
    UI.openModal('إنشاء طلب شراء داخلي / RFQ', `
      <form id="new-pr-form">
        <div class="form-field"><label>عنوان الاحتياج</label><input class="input" name="title" required /></div>
        <div class="form-grid">
          <div class="form-field"><label>الفئة</label><input class="input" name="category" value="أقمشة شتوية" required /></div>
          <div class="form-field"><label>الكمية</label><input class="input" type="number" step="0.01" name="quantity" required /></div>
          <div class="form-field"><label>الوحدة</label><input class="input" name="unit" value="كجم" required /></div>
          <div class="form-field"><label>السعر المستهدف للوحدة</label><input class="input" type="number" step="0.01" name="target_unit_price" /></div>
          <div class="form-field"><label>محافظة التسليم</label><input class="input" name="governorate" value="القاهرة" required /></div>
          <div class="form-field"><label>آخر موعد لتلقي العروض</label><input class="input" type="date" name="deadline_date" value="2026-12-30" required /></div>
        </div>
        <div class="form-field"><label>المواصفات الفنية</label><textarea class="input" rows="3" name="specifications" required></textarea></div>
        <button class="btn btn-primary" type="submit">حفظ ونشر RFQ</button>
      </form>
    `);
    document.getElementById('new-pr-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.quantity = Number(fd.quantity);
      if (fd.target_unit_price) fd.target_unit_price = Number(fd.target_unit_price);
      else delete fd.target_unit_price;
      fd.publish_as_rfq = true;
      try {
        const res = await TexlinkAPI.post('/api/procurement/purchase-requests', fd);
        UI.toast(res.message);
        UI.closeModal();
        this.render('procurement');
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
  },

  openSubmitQuoteModal(rfqId, rfqNumber, qty) {
    UI.openModal(`تقديم عرض توريد على ${rfqNumber}`, `
      <form id="quote-form">
        <div class="form-grid">
          <div class="form-field"><label>سعر الوحدة (ج.م)</label><input class="input" type="number" step="0.01" name="unit_price" required /></div>
          <div class="form-field"><label>الحد الأدنى (MOQ)</label><input class="input" type="number" step="0.01" name="moq" value="${qty}" required /></div>
          <div class="form-field"><label>مدة التوريد (أيام)</label><input class="input" type="number" name="lead_time_days" value="7" required /></div>
        </div>
        <div class="form-field"><label>شروط الدفع</label><input class="input" name="payment_terms" value="50% مقدم و50% عند التسليم" required /></div>
        <div class="form-field"><label>ملاحظات فنية</label><textarea class="input" rows="2" name="notes"></textarea></div>
        <button class="btn btn-primary" type="submit">إرسال العرض</button>
      </form>
    `);
    document.getElementById('quote-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.unit_price = Number(fd.unit_price);
      fd.moq = Number(fd.moq);
      fd.lead_time_days = Number(fd.lead_time_days);
      try {
        const res = await TexlinkAPI.post(`/api/procurement/rfqs/${rfqId}/quotations`, fd);
        UI.toast(res.message);
        UI.closeModal();
        this.render('procurement');
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
  },

  async openRFQModal(rfqId) {
    const data = await TexlinkAPI.get(`/api/procurement/rfqs/${rfqId}`);
    const cmp = await TexlinkAPI.get(`/api/procurement/rfqs/${rfqId}/compare`).catch(() => ({ comparison: data.quotations }));
    const r = data.rfq;
    const quotes = cmp.comparison || [];

    UI.openModal(`مقارنة العروض: ${r.rfq_number}`, `
      <p style="margin-bottom:12px;"><strong>${UI.esc(r.title)}</strong> — الكمية: ${r.quantity} ${UI.esc(r.unit)}</p>
      <div class="table-wrap" style="margin-bottom:18px;">
        <table class="data-table">
          <thead><tr><th>شريك التوريد</th><th>سعر الوحدة</th><th>الإجمالي</th><th>التوريد</th><th>الحالة</th><th>إجراء</th></tr></thead>
          <tbody>
            ${quotes.length ? quotes.map((q) => `
              <tr>
                <td><strong>${UI.esc(q.supplier_name)}</strong> ${q.is_lowest_price ? '<span class="badge badge-success">أفضل سعر</span>' : ''}</td>
                <td>${UI.fmtMoney(q.unit_price)}</td>
                <td><strong>${UI.fmtMoney(q.total_price)}</strong></td>
                <td>${q.lead_time_days} يوم</td>
                <td>${UI.statusBadge(q.status)}</td>
                <td>${r.status !== 'awarded' ? `<button class="btn btn-primary btn-sm" onclick="Workspace.awardQuote(${r.id}, ${q.id})">ترسية وإصدار ملف تنفيذ</button>` : '-'}</td>
              </tr>
            `).join('') : `<tr><td colspan="6"><div class="empty-state">لم تصل عروض بعد</div></td></tr>`}
          </tbody>
        </table>
      </div>
    `);
  },

  async awardQuote(rfqId, quoteId) {
    try {
      const res = await TexlinkAPI.post(`/api/procurement/rfqs/${rfqId}/award/${quoteId}`);
      UI.toast(`${res.message} (${res.order_number})`);
      UI.closeModal();
      this.render('orders');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async viewManufacturing(box) {
    const [factories, reqs] = await Promise.all([
      TexlinkAPI.get('/api/manufacturing/factories'),
      TexlinkAPI.get('/api/manufacturing/requests'),
    ]);
    const isFactory = App.user.active_org?.org_type === 'factory';

    box.innerHTML = `
      <div class="toolbar" style="justify-content:space-between;">
        <h3>عمليات التصنيع وشركاء الإنتاج</h3>
        <div style="display:flex;gap:8px;">
          ${isFactory ? `<button class="btn btn-dark" onclick="Workspace.openFactoryProfileModal()">تحديث الطاقة الإنتاجية</button>` : ''}
          <button class="btn btn-primary" onclick="Workspace.openNewMfgModal()">+ أمر تصنيع جديد</button>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header"><span class="panel-title">أوامر التصنيع (${reqs.length})</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>الكود</th><th>الطلب</th><th>النظام</th><th>العميل</th><th>المصنع المنفذ</th><th>الكمية</th><th>العينة</th><th>التقدم</th><th>إدارة</th></tr></thead>
            <tbody>
              ${reqs.length ? reqs.map((m) => `
                <tr>
                  <td><strong>${UI.esc(m.mfg_number)}</strong></td>
                  <td>${UI.esc(m.title)}</td>
                  <td><span class="badge badge-gold">${UI.esc(m.service_mode || 'FOB')}</span></td>
                  <td>${UI.esc(m.client_name)}</td>
                  <td>${UI.esc(m.factory_name || 'غير مسند')}</td>
                  <td>${m.quantity} قطعة</td>
                  <td>${UI.statusBadge(m.sample_status)}</td>
                  <td>${UI.statusBadge(m.production_stage)} (${m.progress_pct}%)</td>
                  <td><button class="btn btn-dark btn-sm" onclick="Workspace.openMfgModal(${m.id})">إدارة التنفيذ</button></td>
                </tr>
              `).join('') : `<tr><td colspan="9"><div class="empty-state">لا توجد أوامر تصنيع</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header"><span class="panel-title">شركاء التصنيع والطاقة الإنتاجية المتاحة (${factories.length})</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>الشريك</th><th>المحافظة</th><th>الخطوط</th><th>الطاقة اليومية</th><th>المتاح</th><th>MOQ</th><th>التخصص</th></tr></thead>
            <tbody>
              ${factories.map((f) => `
                <tr>
                  <td><strong>${UI.esc(f.name)}</strong> ${UI.statusBadge(f.verification_status)}</td>
                  <td>${UI.esc(f.governorate)}</td>
                  <td>${f.production_lines || '-'}</td>
                  <td>${f.daily_capacity_units || '-'} قطعة</td>
                  <td><span class="badge badge-gold">${f.available_capacity_pct || 0}%</span></td>
                  <td>${f.min_order_qty || '-'}</td>
                  <td>${UI.esc(f.specialties || f.org_specialties)}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  openNewMfgModal() {
    UI.openModal('إنشاء أمر تصنيع', `
      <form id="new-mfg-form">
        <div class="form-field"><label>عنوان الطلب</label><input class="input" name="title" required /></div>
        <div class="form-grid">
          <div class="form-field"><label>نظام التصنيع</label>
            <select class="input" name="service_mode">
              <option value="FOB">FOB (شامل الخامة والتصنيع)</option>
              <option value="CMT">CMT (تشغيل فقط — الخامة من العميل)</option>
            </select>
          </div>
          <div class="form-field"><label>نوع المنتج</label><input class="input" name="garment_type" value="هوديز" required /></div>
          <div class="form-field"><label>الكمية (قطعة)</label><input class="input" type="number" name="quantity" value="300" required /></div>
          <div class="form-field"><label>السعر المستهدف للقطعة</label><input class="input" type="number" step="0.01" name="target_price_per_unit" /></div>
          <div class="form-field"><label>تاريخ التسليم المطلوب</label><input class="input" type="date" name="due_date" value="2027-01-15" /></div>
          <div class="form-field"><label>الألوان المطلوبة</label><input class="input" name="colors_spec" placeholder="مثال: أسود، بيج، كحلي" /></div>
          <div class="form-field"><label>المقاسات المطلوبة</label><input class="input" name="sizes_spec" placeholder="مثال: S, M, L, XL" /></div>
        </div>
        <div class="form-field"><label>مواصفات القماش والخامات</label><textarea class="input" rows="2" name="fabric_spec" required></textarea></div>
        <button class="btn btn-primary" type="submit">حفظ أمر التصنيع</button>
      </form>
    `);
    document.getElementById('new-mfg-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.quantity = Number(fd.quantity);
      fd.target_delivery_date = fd.due_date || null;
      if (fd.target_price_per_unit) fd.target_price_per_unit = Number(fd.target_price_per_unit);
      else delete fd.target_price_per_unit;
      try {
        const res = await TexlinkAPI.post('/api/manufacturing/requests', fd);
        UI.toast(res.message);
        UI.closeModal();
        this.render('manufacturing');
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
  },

  openFactoryProfileModal() {
    UI.openModal('تحديث قدرات المصنع والطاقة الإنتاجية', `
      <form id="fp-form">
        <div class="form-grid">
          <div class="form-field"><label>عدد خطوط الإنتاج</label><input class="input" type="number" name="production_lines" value="6" required /></div>
          <div class="form-field"><label>عدد الماكينات</label><input class="input" type="number" name="total_machines" value="80" required /></div>
          <div class="form-field"><label>الطاقة اليومية (قطعة)</label><input class="input" type="number" name="daily_capacity_units" value="2000" required /></div>
          <div class="form-field"><label>النسبة المتاحة للتشغيل (%)</label><input class="input" type="number" min="0" max="100" name="available_capacity_pct" value="65" required /></div>
          <div class="form-field"><label>الحد الأدنى للطلب (MOQ)</label><input class="input" type="number" name="min_order_qty" value="200" required /></div>
        </div>
        <div class="form-field"><label>التخصصات</label><input class="input" name="specialties" value="هوديز، سويت شيرت، تيشيرت" required /></div>
        <button class="btn btn-primary" type="submit">حفظ البيانات</button>
      </form>
    `);
    document.getElementById('fp-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      ['production_lines', 'total_machines', 'daily_capacity_units', 'available_capacity_pct', 'min_order_qty'].forEach((k) => (fd[k] = Number(fd[k])));
      await TexlinkAPI.put('/api/manufacturing/factory-profile', fd);
      UI.toast('تم تحديث قدرات المصنع');
      UI.closeModal();
      this.render('manufacturing');
    };
  },

  async openMfgModal(reqId) {
    const data = await TexlinkAPI.get(`/api/manufacturing/requests/${reqId}/details`);
    const r = data.request;
    const isFactory = App.user.active_org?.org_type === 'factory';
    const isClient = App.user.active_org_id === r.client_org_id;

    UI.openModal(`إدارة التصنيع: ${r.mfg_number}`, `
      <p style="margin-bottom:10px;"><strong>${UI.esc(r.title)}</strong> (${r.quantity} قطعة) — <span class="badge badge-gold">${UI.esc(r.service_mode || 'FOB')}</span></p>
      <p style="margin-bottom:8px;font-size:13px;color:var(--text-muted);">
        الألوان: ${UI.esc(r.colors_spec || '-')} | المقاسات: ${UI.esc(r.sizes_spec || '-')} | التسليم المستهدف: ${UI.esc(r.target_delivery_date || r.due_date || '-')}
      </p>
      <p style="margin-bottom:14px;">المرحلة: ${UI.statusBadge(r.production_stage)} (${r.progress_pct}%) | العينة: ${UI.statusBadge(r.sample_status)}</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px;">
        ${isFactory && !r.factory_org_id ? `<button class="btn btn-primary btn-sm" onclick="Workspace.assignMfgToMe(${r.id})">قبول وإسناد الطلب</button>` : ''}
        ${isFactory ? `<button class="btn btn-dark btn-sm" onclick="Workspace.submitSample(${r.id})">رفع عينة للاعتماد</button>` : ''}
        ${isClient && r.sample_status === 'submitted' ? `<button class="btn btn-primary btn-sm" onclick="Workspace.reviewSample(${r.id}, 'approved')">اعتماد العينة</button>` : ''}
      </div>
      ${isFactory ? `
        <form id="prod-upd-form" style="border-top:1px solid var(--border);padding-top:12px;margin-bottom:14px;">
          <h4>تحديث تقدم الإنتاج</h4>
          <div class="form-grid">
            <div class="form-field"><label>المرحلة</label>
              <select class="input" name="stage">
                <option value="cutting">القص</option>
                <option value="sewing">الحياكة</option>
                <option value="finishing">التشطيب</option>
                <option value="qc_inspection">فحص الجودة</option>
                <option value="completed">مكتمل</option>
              </select>
            </div>
            <div class="form-field"><label>نسبة الإنجاز (%)</label><input class="input" type="number" min="0" max="100" name="progress_pct" value="50" /></div>
          </div>
          <button class="btn btn-dark btn-sm" type="submit">تسجيل التحديث</button>
        </form>
        <form id="qc-form" style="border-top:1px solid var(--border);padding-top:12px;">
          <h4>تسجيل فحص الجودة (QC)</h4>
          <div class="form-grid">
            <div class="form-field"><label>النتيجة</label><select class="input" name="result"><option value="passed">ناجح (Passed)</option><option value="conditional">مشروط</option><option value="failed">مرفوض</option></select></div>
            <div class="form-field"><label>ملاحظات الفحص</label><input class="input" name="report_notes" value="مطابق للمواصفات القياسية" required /></div>
          </div>
          <button class="btn btn-primary btn-sm" type="submit">حفظ تقرير QC</button>
        </form>
      ` : ''}
    `);

    const pf = document.getElementById('prod-upd-form');
    if (pf) {
      pf.onsubmit = async (e) => {
        e.preventDefault();
        const fd = Object.fromEntries(new FormData(e.target).entries());
        fd.progress_pct = Number(fd.progress_pct);
        await TexlinkAPI.post(`/api/manufacturing/requests/${reqId}/progress`, fd);
        UI.toast('تم تحديث مرحلة الإنتاج');
        UI.closeModal();
        this.render('manufacturing');
      };
    }
    const qf = document.getElementById('qc-form');
    if (qf) {
      qf.onsubmit = async (e) => {
        e.preventDefault();
        const fd = Object.fromEntries(new FormData(e.target).entries());
        await TexlinkAPI.post(`/api/manufacturing/requests/${reqId}/qc`, fd);
        UI.toast('تم تسجيل تقرير فحص الجودة');
        UI.closeModal();
        this.render('manufacturing');
      };
    }
  },

  async assignMfgToMe(reqId) {
    await TexlinkAPI.post(`/api/manufacturing/requests/${reqId}/assign/${App.user.active_org_id}`);
    UI.toast('تم إسناد الطلب للمصنع');
    UI.closeModal();
    this.render('manufacturing');
  },
  async submitSample(reqId) {
    await TexlinkAPI.post(`/api/manufacturing/requests/${reqId}/samples`, { factory_notes: 'عينة جاهزة للمراجعة' });
    UI.toast('تم إرسال العينة للاعتماد');
    UI.closeModal();
    this.render('manufacturing');
  },
  async reviewSample(reqId, decision) {
    await TexlinkAPI.post(`/api/manufacturing/requests/${reqId}/samples/review`, { decision, client_feedback: 'معتمدة للتشغيل' });
    UI.toast('تم اعتماد العينة');
    UI.closeModal();
    this.render('manufacturing');
  },

  async viewDemandPool(box) {
    const pools = await TexlinkAPI.get('/api/demand-pools');
    box.innerHTML = `
      <div class="toolbar" style="justify-content:space-between;">
        <h3>تجمعات الطلب المؤسسي (Demand Pool)</h3>
        <button class="btn btn-primary" onclick="Workspace.openNewPoolModal()">+ إنشاء تجمع جديد</button>
      </div>
      <div class="panel">
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>الكود</th><th>العنوان</th><th>النوع</th><th>الكمية المجمعة</th><th>السعر التقديري</th><th>الأعضاء</th><th>الحالة</th><th>إجراء</th></tr></thead>
            <tbody>
              ${pools.length ? pools.map((p) => {
                const pct = Math.min(100, Math.round((p.current_quantity / p.target_quantity) * 100));
                return `
                  <tr>
                    <td><strong>${UI.esc(p.pool_code)}</strong></td>
                    <td>${UI.esc(p.title)}</td>
                    <td>${p.pool_type === 'group_purchasing' ? 'شراء جماعي' : 'تصنيع جماعي'}</td>
                    <td style="min-width:160px;">
                      <div style="font-size:12px;">${p.current_quantity} / ${p.target_quantity} ${UI.esc(p.unit)} (${pct}%)</div>
                      <div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div>
                    </td>
                    <td>${UI.fmtMoney(p.estimated_unit_price)}</td>
                    <td>${p.members_count}</td>
                    <td>${UI.statusBadge(p.status)}</td>
                    <td><button class="btn btn-dark btn-sm" onclick="Workspace.joinPoolPrompt(${p.id})">انضمام بكمية</button></td>
                  </tr>
                `;
              }).join('') : `<tr><td colspan="8"><div class="empty-state">لا توجد تجمعات حالياً</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  openNewPoolModal() {
    UI.openModal('إنشاء تجمع طلب جماعي', `
      <form id="pool-form">
        <div class="form-field"><label>العنوان</label><input class="input" name="title" required /></div>
        <div class="form-grid">
          <div class="form-field"><label>النوع</label><select class="input" name="pool_type"><option value="group_purchasing">شراء جماعي</option><option value="group_manufacturing">تصنيع جماعي</option></select></div>
          <div class="form-field"><label>الفئة</label><input class="input" name="category" value="أقمشة شتوية" required /></div>
          <div class="form-field"><label>الكمية المستهدفة</label><input class="input" type="number" name="target_quantity" value="1000" required /></div>
          <div class="form-field"><label>مساهمتك المبدئية</label><input class="input" type="number" name="initial_commitment" value="250" required /></div>
          <div class="form-field"><label>السعر التقديري</label><input class="input" type="number" name="estimated_unit_price" value="250" required /></div>
          <div class="form-field"><label>الموعد النهائي</label><input class="input" type="date" name="deadline_date" value="2026-12-30" required /></div>
        </div>
        <div class="form-field"><label>المواصفات</label><textarea class="input" rows="2" name="specifications" required></textarea></div>
        <button class="btn btn-primary" type="submit">إنشاء التجمع</button>
      </form>
    `);
    document.getElementById('pool-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.target_quantity = Number(fd.target_quantity);
      fd.initial_commitment = Number(fd.initial_commitment);
      fd.estimated_unit_price = Number(fd.estimated_unit_price);
      const res = await TexlinkAPI.post('/api/demand-pools', fd);
      UI.toast(res.message);
      UI.closeModal();
      this.render('demand_pool');
    };
  },

  joinPoolPrompt(poolId) {
    UI.openModal('الانضمام إلى التجمع الجماعي', `
      <form id="join-pool-form">
        <div class="form-field"><label>الكمية المطلوبة</label><input class="input" type="number" step="0.01" name="committed_quantity" required /></div>
        <div class="form-field"><label>ملاحظات</label><input class="input" name="notes" /></div>
        <button class="btn btn-primary" type="submit">تأكيد الانضمام</button>
      </form>
    `);
    document.getElementById('join-pool-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.committed_quantity = Number(fd.committed_quantity);
      const res = await TexlinkAPI.post(`/api/demand-pools/${poolId}/join`, fd);
      UI.toast(res.message);
      UI.closeModal();
      this.render('demand_pool');
    };
  },

  async viewOrders(box) {
    const orders = await TexlinkAPI.get('/api/orders');
    box.innerHTML = `
      <div class="panel">
        <div class="panel-header"><span class="panel-title">ملفات التنفيذ والشحن والتسليم (${orders.length})</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>رقم الملف</th><th>العنوان</th><th>العميل</th><th>شريك التنفيذ</th><th>الناقل</th><th>القيمة</th><th>الحالة</th><th>إدارة</th></tr></thead>
            <tbody>
              ${orders.length ? orders.map((o) => `
                <tr>
                  <td><strong>${UI.esc(o.order_number)}</strong></td>
                  <td>${UI.esc(o.title)}</td>
                  <td>${UI.esc(o.buyer_name)}</td>
                  <td>${UI.esc(o.seller_name)}</td>
                  <td>${UI.esc(o.carrier_name || '-')}</td>
                  <td><strong>${UI.fmtMoney(o.total_amount)}</strong></td>
                  <td>${UI.statusBadge(o.status)}</td>
                  <td>
                    <button class="btn btn-dark btn-sm" onclick="Workspace.openOrderModal(${o.id})">التفاصيل والتتبع</button>
                    <button class="btn btn-primary btn-sm" onclick="TexlinkModules.openOrderWorkflowModal(${o.id})">دورة الطلب</button>
                  </td>
                </tr>
              `).join('') : `<tr><td colspan="8"><div class="empty-state">لا توجد ملفات تنفيذ حالياً</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async openOrderModal(orderId) {
    const [d, carriers] = await Promise.all([
      TexlinkAPI.get(`/api/orders/${orderId}`),
      TexlinkAPI.get('/api/public/directory?org_type=carrier'),
    ]);
    const o = d.order;
    const myOrgId = App.user.active_org_id;
    const isBuyer = myOrgId === o.buyer_org_id;
    const isCarrier = myOrgId === o.carrier_org_id;

    UI.openModal(`ملف التنفيذ ${o.order_number}`, `
      <div style="margin-bottom:14px;">
        <strong>${UI.esc(o.title)}</strong> | الإجمالي: <strong>${UI.fmtMoney(o.total_amount)}</strong> | الحالة: ${UI.statusBadge(o.status)}
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px;">
        <button class="btn btn-outline btn-sm" onclick="TexlinkV2.openOrderChatModal(${o.id})">محادثة الطلب (رسائل مباشرة)</button>
        ${o.status === 'confirmed' ? `<button class="btn btn-dark btn-sm" onclick="Workspace.setOrderStatus(${o.id}, 'in_production')">بدء التشغيل</button>` : ''}
        ${isBuyer && ['shipped', 'delivered'].includes(o.status) ? `<button class="btn btn-primary btn-sm" onclick="Workspace.confirmDelivery(${o.id})">تأكيد الاستلام</button>` : ''}
        ${isCarrier && d.shipment && d.shipment.status !== 'delivered' ? `<button class="btn btn-primary btn-sm" onclick="Workspace.markShipDelivered(${o.id})">تسجيل تم التسليم</button>` : ''}
      </div>

      ${!d.shipment && (myOrgId === o.seller_org_id || myOrgId === o.buyer_org_id || App.user.platform_role === 'admin') ? `
        <form id="ship-assign-form" style="border-top:1px solid var(--border);padding-top:12px;margin-bottom:14px;">
          <h4>إسناد شريك الشحن</h4>
          <div class="form-grid">
            <div class="form-field"><label>شركة الشحن</label>
              <select class="input" name="carrier_org_id">
                ${carriers.map((c) => `<option value="${c.id}">${UI.esc(c.name)}</option>`).join('')}
              </select>
            </div>
            <div class="form-field"><label>اسم السائق</label><input class="input" name="driver_name" value="محمود سعيد" /></div>
          </div>
          <button class="btn btn-dark btn-sm" type="submit">إصدار بوليصة الشحن</button>
        </form>
      ` : ''}

      ${d.shipment ? `<div class="notice-banner">الشحنة: <strong>${UI.esc(d.shipment.tracking_number)}</strong> | الحالة: ${UI.statusBadge(d.shipment.status)}</div>` : ''}

      <h4 style="margin:12px 0 8px;">السجل الزمني للتنفيذ</h4>
      <div class="timeline">
        ${d.events.map((ev) => `<div class="timeline-item"><strong>${UI.esc(ev.event_type)}</strong><div style="font-size:12px;color:var(--text-muted);">${UI.esc(ev.description)} — ${UI.esc(ev.created_at)}</div></div>`).join('')}
      </div>
    `);

    const sf = document.getElementById('ship-assign-form');
    if (sf) {
      sf.onsubmit = async (e) => {
        e.preventDefault();
        const fd = Object.fromEntries(new FormData(e.target).entries());
        fd.carrier_org_id = Number(fd.carrier_org_id);
        await TexlinkAPI.post(`/api/orders/${orderId}/shipment`, fd);
        UI.toast('تم إسناد الشحنة');
        UI.closeModal();
        this.render('orders');
      };
    }
  },

  async setOrderStatus(orderId, statusVal) {
    await TexlinkAPI.post(`/api/orders/${orderId}/status`, { status: statusVal });
    UI.toast('تم تحديث الحالة');
    UI.closeModal();
    this.render('orders');
  },
  async markShipDelivered(orderId) {
    await TexlinkAPI.put(`/api/orders/${orderId}/shipment`, { status: 'delivered', delivery_notes: 'تم التسليم' });
    UI.toast('تم تسجيل تسليم الشحنة');
    UI.closeModal();
    this.render('orders');
  },
  async confirmDelivery(orderId) {
    await TexlinkAPI.post(`/api/orders/${orderId}/confirm-delivery`);
    UI.toast('تم تأكيد الاستلام وإتمام العملية');
    UI.closeModal();
    this.render('orders');
  },

  async viewFinance(box) {
    const [data, sum] = await Promise.all([
      TexlinkAPI.get('/api/finance/records'),
      TexlinkAPI.get('/api/finance/summary'),
    ]);
    box.innerHTML = `
      <div class="notice-banner">${UI.esc(data.custody_notice)}</div>
      <div class="kpi-strip">
        <div class="kpi-cell gold"><div class="kpi-label">إجمالي الإيرادات التعاقدية</div><div class="kpi-value">${UI.fmtMoney(sum.total_gmv)}</div></div>
        <div class="kpi-cell"><div class="kpi-label">الرسوم الإدارية المرجعية</div><div class="kpi-value">${UI.fmtMoney(sum.total_fees)}</div></div>
        <div class="kpi-cell"><div class="kpi-label">المبالغ المسوّاة</div><div class="kpi-value">${UI.fmtMoney(sum.settled_fees)}</div></div>
      </div>
      <div class="panel">
        <div class="panel-header"><span class="panel-title">سجل التكاليف والإيرادات والفواتير المرجعية</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>رقم السجل</th><th>الفاتورة</th><th>ملف التنفيذ</th><th>الإيراد</th><th>التكلفة المباشرة</th><th>الهامش التشغيلي</th><th>رسوم المؤسسة</th><th>الحالة</th></tr></thead>
            <tbody>
              ${data.records.length ? data.records.map((r) => `
                <tr>
                  <td><strong>${UI.esc(r.record_number)}</strong></td>
                  <td>${UI.esc(r.invoice_reference)}</td>
                  <td>${UI.esc(r.order_number)}</td>
                  <td>${UI.fmtMoney(r.gross_amount)}</td>
                  <td>${UI.fmtMoney(r.direct_cost || 0)}</td>
                  <td><strong>${UI.fmtMoney(r.operational_margin || 0)}</strong></td>
                  <td>${UI.fmtMoney(r.platform_fee_amount)}</td>
                  <td>${UI.statusBadge(r.payment_status)}</td>
                </tr>
              `).join('') : `<tr><td colspan="8"><div class="empty-state">لا توجد سجلات مالية</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async viewOrganization(box) {
    const orgId = App.user.active_org_id;
    if (!orgId) {
      box.innerHTML = `<div class="empty-state">لا توجد منشأة مرتبطة بحسابك حالياً</div>`;
      return;
    }
    const [org, members, catalog] = await Promise.all([
      TexlinkAPI.get(`/api/orgs/${orgId}`),
      TexlinkAPI.get(`/api/orgs/${orgId}/members`),
      TexlinkAPI.get('/api/orgs/catalog/mine'),
    ]);

    box.innerHTML = `
      <div class="panel">
        <div class="panel-header"><span class="panel-title">بيانات المنشأة: ${UI.esc(org.name)}</span>${UI.statusBadge(org.verification_status)}</div>
        <div class="panel-body">
          <p>التصنيف: <strong>${UI.orgTypeLabel(org.org_type)}</strong> | المحافظة: <strong>${UI.esc(org.governorate)}</strong></p>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header">
          <span class="panel-title">الأصناف والخامات الداخلية (${catalog.length})</span>
          <button class="btn btn-primary btn-sm" onclick="Workspace.openAddCatalogModal()">+ إضافة صنف</button>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>SKU</th><th>الاسم</th><th>الفئة</th><th>MOQ</th><th>السعر المرجعي</th></tr></thead>
            <tbody>
              ${catalog.length ? catalog.map((c) => `
                <tr><td><strong>${UI.esc(c.sku)}</strong></td><td>${UI.esc(c.name)}</td><td>${UI.esc(c.category)}</td><td>${c.moq} ${UI.esc(c.unit)}</td><td>${UI.fmtMoney(c.reference_price)}</td></tr>
              `).join('') : `<tr><td colspan="5"><div class="empty-state">لا توجد أصناف مسجلة</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header">
          <span class="panel-title">فريق العمل والصلاحيات (${members.length})</span>
          <button class="btn btn-dark btn-sm" onclick="Workspace.openInviteModal(${orgId})">+ دعوة عضو</button>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>الاسم</th><th>البريد</th><th>الصلاحية</th><th>الحالة</th></tr></thead>
            <tbody>
              ${members.map((m) => `<tr><td>${UI.esc(m.full_name)}</td><td>${UI.esc(m.email)}</td><td><span class="badge badge-gold">${UI.esc(m.role)}</span></td><td>${UI.esc(m.status)}</td></tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  openAddCatalogModal() {
    UI.openModal('إضافة صنف داخلي', `
      <form id="cat-form">
        <div class="form-grid">
          <div class="form-field"><label>كود الصنف (SKU)</label><input class="input" name="sku" required /></div>
          <div class="form-field"><label>اسم الخامة / المنتج</label><input class="input" name="name" required /></div>
          <div class="form-field"><label>الفئة</label><input class="input" name="category" value="أقمشة شتوية" required /></div>
          <div class="form-field"><label>MOQ</label><input class="input" type="number" name="moq" value="50" required /></div>
          <div class="form-field"><label>السعر المرجعي</label><input class="input" type="number" name="reference_price" value="250" required /></div>
        </div>
        <button class="btn btn-primary" type="submit">إضافة</button>
      </form>
    `);
    document.getElementById('cat-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.moq = Number(fd.moq);
      fd.reference_price = Number(fd.reference_price);
      await TexlinkAPI.post('/api/orgs/catalog', fd);
      UI.toast('تمت إضافة الصنف');
      UI.closeModal();
      this.render('organization');
    };
  },

  openInviteModal(orgId) {
    UI.openModal('دعوة عضو للفريق', `
      <form id="inv-form">
        <div class="form-field"><label>البريد الإلكتروني</label><input class="input" type="email" name="email" required /></div>
        <div class="form-field"><label>الصلاحية</label><select class="input" name="role"><option value="manager">مدير</option><option value="operator">مشغل</option><option value="viewer">مشاهد</option></select></div>
        <button class="btn btn-primary" type="submit">إرسال الدعوة</button>
      </form>
    `);
    document.getElementById('inv-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      const res = await TexlinkAPI.post(`/api/orgs/${orgId}/invitations`, fd);
      UI.toast(`${res.message} (رمز: ${res.token})`);
      UI.closeModal();
    };
  },

  async viewNotifications(box) {
    const data = await TexlinkAPI.get('/api/notifications');
    box.innerHTML = `
      <div class="panel">
        <div class="panel-header">
          <span class="panel-title">مركز الإشعارات</span>
          <button class="btn btn-outline btn-sm" onclick="Workspace.markAllRead()">تعليم الكل كمقروء</button>
        </div>
        <div class="panel-body">
          ${data.items.length ? data.items.map((n) => `
            <div style="padding:10px 0;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;">
              <div>
                <strong>${UI.esc(n.title)}</strong> ${!n.is_read ? '<span class="badge badge-gold">جديد</span>' : ''}
                <div style="font-size:13px;color:var(--text-muted);">${UI.esc(n.message)}</div>
              </div>
              <span style="font-size:11px;color:var(--text-light);">${UI.esc(n.created_at)}</span>
            </div>
          `).join('') : `<div class="empty-state">لا توجد إشعارات</div>`}
        </div>
      </div>
    `;
  },

  async markAllRead() {
    await TexlinkAPI.post('/api/notifications/read-all');
    this.render('notifications');
  },

  async viewAdmin(box) {
    const [analytics, orgs, disputes, logs] = await Promise.all([
      TexlinkAPI.get('/api/admin/analytics'),
      TexlinkAPI.get('/api/admin/organizations'),
      TexlinkAPI.get('/api/admin/disputes'),
      TexlinkAPI.get('/api/admin/audit-logs'),
    ]);

    box.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-cell gold"><div class="kpi-label">GMV الإجمالي</div><div class="kpi-value">${UI.fmtMoney(analytics.gmv)}</div></div>
        <div class="kpi-cell gold"><div class="kpi-label">إيرادات المؤسسة</div><div class="kpi-value">${UI.fmtMoney(analytics.platform_revenue)}</div></div>
        <div class="kpi-cell"><div class="kpi-label">نسبة تحويل الطلبات</div><div class="kpi-value">${analytics.rfq_conversion_pct}%</div></div>
        <div class="kpi-cell"><div class="kpi-label">الاحتفاظ بالعملاء</div><div class="kpi-value">${analytics.customer_retention_pct}%</div></div>
      </div>

      ${UI.renderBarChart(analytics.supplier_performance, 'name', 'total_sales', 'أداء شركاء التوريد الداخليين')}

      <div class="panel">
        <div class="panel-header"><span class="panel-title">العملاء وشركاء التشغيل المعتمدون (${orgs.length})</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>الكيان</th><th>التصنيف</th><th>المحافظة</th><th>الحالة</th><th>اعتماد</th></tr></thead>
            <tbody>
              ${orgs.map((o) => `
                <tr>
                  <td><strong>${UI.esc(o.name)}</strong></td>
                  <td>${UI.orgTypeLabel(o.org_type)}</td>
                  <td>${UI.esc(o.governorate)}</td>
                  <td>${UI.statusBadge(o.verification_status)}</td>
                  <td>
                    <button class="btn btn-primary btn-sm" onclick="Workspace.verifyOrg(${o.id}, 'verified')">اعتماد</button>
                    <button class="btn btn-outline btn-sm" onclick="Workspace.verifyOrg(${o.id}, 'suspended')">إيقاف</button>
                  </td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header"><span class="panel-title">النزاعات (${disputes.length})</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>الرقم</th><th>الملف</th><th>السبب</th><th>الحالة</th></tr></thead>
            <tbody>
              ${disputes.length ? disputes.map((d) => `<tr><td>${UI.esc(d.dispute_number)}</td><td>${UI.esc(d.order_number)}</td><td>${UI.esc(d.reason)}</td><td>${UI.statusBadge(d.status)}</td></tr>`).join('') : `<tr><td colspan="4"><div class="empty-state">لا توجد نزاعات</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header"><span class="panel-title">سجل العمليات والتغييرات (Audit Logs)</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>الوقت</th><th>المستخدم</th><th>الإجراء</th><th>الكيان</th><th>التفاصيل</th></tr></thead>
            <tbody>
              ${logs.slice(0, 15).map((l) => `<tr><td>${UI.esc(l.created_at)}</td><td>${UI.esc(l.actor_email || '-')}</td><td><code>${UI.esc(l.action)}</code></td><td>${UI.esc(l.entity_type)}</td><td>${UI.esc(l.details)}</td></tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async verifyOrg(orgId, statusVal) {
    await TexlinkAPI.put(`/api/admin/organizations/${orgId}/verify`, { verification_status: statusVal });
    UI.toast('تم تحديث حالة الاعتماد');
    this.render('admin');
  },

  async viewProfile(box) {
    const u = App.user;
    box.innerHTML = `
      <div class="panel" style="max-width:640px;">
        <div class="panel-header"><span class="panel-title">الملف الشخصي</span></div>
        <div class="panel-body">
          <form id="prof-form">
            <div class="form-field"><label>الاسم الكامل</label><input class="input" name="full_name" value="${UI.esc(u.full_name)}" required /></div>
            <div class="form-field"><label>البريد الإلكتروني</label><input class="input" value="${UI.esc(u.email)}" disabled /></div>
            <div class="form-field"><label>الهاتف</label><input class="input" name="phone" value="${UI.esc(u.phone || '')}" /></div>
            <button class="btn btn-primary" type="submit">حفظ التعديلات</button>
          </form>
        </div>
      </div>
    `;
    document.getElementById('prof-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      await TexlinkAPI.put('/api/auth/profile', fd);
      UI.toast('تم تحديث الملف الشخصي');
      await App.loadUser();
      this.render('profile');
    };
  },
};

// App Controller
window.App = {
  user: null,
  async loadUser() {
    if (!TexlinkAPI.getToken()) {
      this.user = null;
      return null;
    }
    try {
      this.user = await TexlinkAPI.get('/api/auth/me');
    } catch (_) {
      TexlinkAPI.setToken('');
      this.user = null;
    }
    return this.user;
  },
  goPublic(page = 'home') {
    PublicViews.render(page);
  },
  goWorkspace(tab = 'dashboard') {
    Workspace.render(tab);
  },
  async logout() {
    await TexlinkAPI.post('/api/auth/logout').catch(() => {});
    TexlinkAPI.setToken('');
    this.user = null;
    this.goPublic('home');
  },
  async init() {
    await this.loadUser();
    if (window.location.pathname.startsWith('/app') && this.user) {
      this.goWorkspace('dashboard');
    } else {
      this.goPublic('home');
    }
  },
};

document.addEventListener('DOMContentLoaded', () => App.init());
