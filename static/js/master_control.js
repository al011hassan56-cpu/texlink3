// TEXLINK Master Control Center — Integrated Financial-Market Style Admin UI (DEMO ONLY)
// Strictly accessible to Primary Master Admin (texlink108@gmail.com); enforced server-side on /api/master/*.
window.MasterControl = {
  activeSection: 'overview',

  SECTIONS: [
    { id: 'overview', label: '1. Overview — النظرة التنفيذية' },
    { id: 'orders', label: '2. Order Management — الأوردرات' },
    { id: 'milestones', label: '3. Production Milestones — المراحل' },
    { id: 'market', label: '4. Dynamic Market — السوق' },
    { id: 'pricing', label: '5. Pricing Engine — التسعير' },
    { id: 'wallets', label: '6. Wallet Management — المحافظ' },
    { id: 'trades', label: '7. Trade Management — التداول' },
    { id: 'risks', label: '8. Risk Center — المخاطر' },
    { id: 'ledger', label: '9. Financial Ledger — الدفتر المالي' },
    { id: 'settlements', label: '10. Settlement Center — التسويات' },
    { id: 'simulation', label: '11. Simulation Lab — مختبر المحاكاة' },
    { id: 'users', label: '12. Users & Factories — المستخدمون والمصانع' },
    { id: 'reports', label: '13. Reports — التقارير والتصدير' },
    { id: 'audit', label: '14. Audit Logs — سجل الرقابة' },
    { id: 'settings', label: '15. System Settings — الإعدادات' },
  ],

  demoBadge() {
    return `<span class="badge badge-warning" style="font-size:10px;">DEMO</span>`;
  },

  money(v) {
    return `${UI.fmtMoney(v)} ${this.demoBadge()}`;
  },

  async render(box, section = null) {
    if (!App.user || !App.user.is_master_admin) {
      box.innerHTML = UI.errorState('هذه اللوحة مقصورة على المدير الرئيسي (texlink108@gmail.com) فقط.');
      return;
    }
    if (section) this.activeSection = section;

    const navHtml = this.SECTIONS.map(
      (s) => `
        <button type="button"
          class="btn ${this.activeSection === s.id ? 'btn-primary' : 'btn-outline'} btn-sm"
          style="width:100%;justify-content:flex-start;text-align:right;font-size:12px;"
          onclick="MasterControl.render(document.getElementById('ws-content'), '${s.id}')">
          ${UI.esc(s.label)}
        </button>`
    ).join('');

    box.innerHTML = `
      <div class="panel" style="background:#0F172A;color:#F8FAFC;border-color:#C8A24A;margin-bottom:16px;">
        <div class="panel-body" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
          <div>
            <strong style="font-size:17px;color:#C8A24A;">TEXLINK Master Control Center</strong>
            <div style="font-size:12px;color:#CBD5E1;margin-top:2px;">بيئة محاكاة تجريبية فقط — لا توجد تحويلات أو معاملات مالية حقيقية</div>
          </div>
          <div style="display:flex;gap:8px;align-items:center;">
            <span class="badge badge-gold">DEMO ENVIRONMENT</span>
            <span class="badge badge-info">${UI.esc(App.user.email)}</span>
          </div>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:minmax(220px,250px) 1fr;gap:16px;align-items:start;" class="mc-layout">
        <div class="panel">
          <div class="panel-header"><span class="panel-title" style="font-size:13px;">وحدات التحكم (15)</span></div>
          <div class="panel-body" style="display:grid;gap:6px;">${navHtml}</div>
        </div>
        <div id="mc-section-body">${UI.loading('جاري تحميل بيانات مركز التحكم...')}</div>
      </div>
    `;

    const target = document.getElementById('mc-section-body');
    try {
      const map = {
        overview: () => this.viewOverview(target),
        orders: () => this.viewOrders(target),
        milestones: () => this.viewMilestones(target),
        market: () => this.viewMarket(target),
        pricing: () => this.viewPricing(target),
        wallets: () => this.viewWallets(target),
        trades: () => this.viewTrades(target),
        risks: () => this.viewRisks(target),
        ledger: () => this.viewLedger(target),
        settlements: () => this.viewSettlements(target),
        simulation: () => this.viewSimulation(target),
        users: () => this.viewUsersFactories(target),
        reports: () => this.viewReports(target),
        audit: () => this.viewAudit(target),
        settings: () => this.viewSettings(target),
      };
      await (map[this.activeSection] || map.overview)();
    } catch (err) {
      target.innerHTML = UI.errorState(err.message || 'تعذّر تحميل القسم');
    }
  },

  // 1. OVERVIEW
  async viewOverview(el) {
    const d = await TexlinkAPI.get('/api/master/overview');
    const k = d.kpis;
    const cards = [
      ['إجمالي الأوردرات', k.total_orders],
      ['مفتوحة للتمويل التجريبي', k.open_financing_orders],
      ['التمويل المطلوب (DEMO)', UI.fmtMoney(k.total_financing_requested)],
      ['التمويل المكتمل (DEMO)', UI.fmtMoney(k.total_financing_completed)],
      ['المستخدمون المشاركون', k.participating_users],
      ['إجمالي الوحدات المملوكة', k.total_units_owned],
      ['حجم التداول (DEMO)', UI.fmtMoney(k.trading_volume)],
      ['إجمالي الأرصدة (DEMO)', UI.fmtMoney(k.total_demo_balances)],
      ['صافي الأرباح/الخسائر المحاكية', UI.fmtMoney(k.simulated_pnl)],
      ['أوردرات قيد الإنتاج', k.in_production_orders],
      ['أوردرات متعثرة', k.defaulted_orders],
      ['أوردرات تمت تسويتها', k.settled_orders],
    ];
    el.innerHTML = `
      <div class="kpi-grid" style="margin-bottom:16px;">
        ${cards.map(([label, val]) => `<div class="kpi-card"><div class="kpi-label">${label}</div><div class="kpi-value" style="font-size:19px;">${UI.esc(String(val))}</div></div>`).join('')}
      </div>
      <div class="grid-2" style="gap:16px;">
        ${UI.renderBarChart(d.charts.trading_by_day || [], 'day', 'volume', 'حجم التداول التجريبي اليومي (DEMO)')}
        ${UI.renderBarChart(d.charts.avg_price_by_day || [], 'day', 'avg_price', 'متوسط السعر المحاكي اليومي (DEMO)')}
      </div>
    `;
  },

  // 2. ORDER MANAGEMENT
  async viewOrders(el) {
    const [orders, uf] = await Promise.all([
      TexlinkAPI.get('/api/master/orders'),
      TexlinkAPI.get('/api/master/users-factories'),
    ]);
    const facOpts = (uf.factories || []).map((f) => `<option value="${f.id}">${UI.esc(f.name)}</option>`).join('');
    el.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header"><span class="panel-title">إنشاء أوردر تمويل تجريبي جديد (DEMO)</span></div>
        <div class="panel-body">
          <form id="mc-new-order" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px;align-items:end;">
            <div><label class="label">الرمز (Ticker)</label><input class="input" name="ticker" placeholder="TX-HDY1" required /></div>
            <div><label class="label">العنوان</label><input class="input" name="title" required /></div>
            <div><label class="label">المصنع</label><select class="input" name="factory_org_id"><option value="">غير محدد</option>${facOpts}</select></div>
            <div><label class="label">قيمة التمويل (DEMO)</label><input class="input" name="financing_target" type="number" min="0" step="0.01" required /></div>
            <div><label class="label">عدد الوحدات</label><input class="input" name="total_units" type="number" min="1" value="100" required /></div>
            <div><label class="label">السعر الابتدائي</label><input class="input" name="initial_unit_price" type="number" min="0.01" step="0.01" value="100" required /></div>
            <div><label class="label">السعر المستهدف</label><input class="input" name="target_unit_price" type="number" min="0.01" step="0.01" value="120" required /></div>
            <div><label class="label">التكلفة التقديرية</label><input class="input" name="estimated_cost" type="number" min="0" step="0.01" value="0" /></div>
            <div><label class="label">عمولة المنصة</label><input class="input" name="platform_fee_rate" type="number" min="0" max="0.5" step="0.005" value="0.025" /></div>
            <div><label class="label">تاريخ البداية</label><input class="input" name="start_date" type="date" /></div>
            <div><label class="label">تاريخ النهاية</label><input class="input" name="end_date" type="date" /></div>
            <label style="font-size:12px;display:flex;align-items:center;gap:6px;"><input type="checkbox" name="financing_open" /> فتح التمويل</label>
            <button type="submit" class="btn btn-primary btn-sm">إنشاء الأوردر</button>
          </form>
        </div>
      </div>
      <div class="panel">
        <div class="panel-header"><span class="panel-title">الأوردرات (${orders.length})</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>الرمز</th><th>العنوان</th><th>المصنع</th><th>السعر الحالي</th><th>الوحدات</th><th>الحالة</th><th>الاعتماد</th><th>إجراءات</th></tr></thead>
            <tbody>
              ${orders.length ? orders.map((o) => `
                <tr>
                  <td><strong>${UI.esc(o.ticker)}</strong></td>
                  <td>${UI.esc(o.title)}</td>
                  <td>${UI.esc(o.factory_name || '-')}</td>
                  <td>${this.money(o.current_unit_price)}</td>
                  <td>${o.units_sold}/${o.total_units}</td>
                  <td>${UI.statusBadge(o.order_state)} / ${UI.statusBadge(o.trading_status)}</td>
                  <td>${UI.statusBadge(o.approval_status)}</td>
                  <td style="display:flex;gap:4px;flex-wrap:wrap;">
                    <button class="btn btn-dark btn-sm" onclick="MasterControl.openOrderDetail(${o.id})">تفاصيل</button>
                    <button class="btn btn-outline btn-sm" onclick="MasterControl.approveOrder(${o.id}, 'approved')">اعتماد</button>
                    <button class="btn btn-outline btn-sm" onclick="MasterControl.toggleFin(${o.id}, ${o.financing_open ? 'false' : 'true'})">${o.financing_open ? 'إيقاف التمويل' : 'فتح التمويل'}</button>
                    ${o.is_archived ? '' : `<button class="btn btn-outline btn-sm" onclick="MasterControl.archiveOrder(${o.id})">أرشفة</button>`}
                  </td>
                </tr>`).join('') : `<tr><td colspan="8">${UI.emptyState('لا توجد أوردرات تمويل تجريبي بعد')}</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
    document.getElementById('mc-new-order').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = {
        ticker: fd.get('ticker'),
        title: fd.get('title'),
        factory_org_id: fd.get('factory_org_id') ? Number(fd.get('factory_org_id')) : null,
        financing_target: Number(fd.get('financing_target')),
        total_units: Number(fd.get('total_units')),
        initial_unit_price: Number(fd.get('initial_unit_price')),
        target_unit_price: Number(fd.get('target_unit_price')),
        estimated_cost: Number(fd.get('estimated_cost') || 0),
        platform_fee_rate: Number(fd.get('platform_fee_rate') || 0.025),
        start_date: fd.get('start_date') || '',
        end_date: fd.get('end_date') || '',
        financing_open: e.target.financing_open.checked,
      };
      try {
        await TexlinkAPI.post('/api/master/orders', body);
        UI.toast('تم إنشاء الأوردر التجريبي بنجاح');
        this.render(document.getElementById('ws-content'), 'orders');
      } catch (err) { UI.toast(err.message, true); }
    };
  },

  async openOrderDetail(id) {
    const d = await TexlinkAPI.get(`/api/master/orders/${id}`);
    const o = d.order;
    UI.openModal(`تفاصيل الأوردر ${o.ticker} (DEMO)`, `
      <div style="font-size:13px;margin-bottom:12px;">
        <strong>${UI.esc(o.title)}</strong> • المصنع: ${UI.esc(o.factory_name || '-')} • السعر: ${this.money(o.current_unit_price)} • المستهدف: ${this.money(o.target_unit_price)}
      </div>
      <div style="font-size:12px;color:#475569;margin-bottom:12px;">
        أعلى سعر: ${o.high_price} | أقل سعر: ${o.low_price} | حجم التداول: ${UI.fmtMoney(o.trading_volume)} | المراحل: ${d.milestones.length} | الصفقات: ${d.trades.length}
      </div>
      <h4>مراحل الإنتاج</h4>
      ${d.milestones.length ? d.milestones.map((m) => `<div style="padding:6px 0;border-bottom:1px solid #e2e8f0;">${UI.esc(m.title)} (${m.weight_pct}%) — ${UI.statusBadge(m.status)}</div>`).join('') : UI.emptyState('لا توجد مراحل مضافة')}
      <h4 style="margin-top:12px;">تغيرات السعر الأخيرة</h4>
      ${d.price_changes.length ? d.price_changes.map((p) => `<div style="padding:4px 0;font-size:12px;">${p.old_price} → <strong>${p.new_price}</strong> (${p.status}) — ${UI.esc(p.reason)}</div>`).join('') : UI.emptyState('لا توجد تغيرات سعرية بعد')}
    `);
  },

  async approveOrder(id, decision) {
    UI.confirm('تأكيد الاعتماد', 'هل أنت متأكد من اعتماد هذا الأوردر؟', async () => {
      await TexlinkAPI.post(`/api/master/orders/${id}/approve`, { decision, reason: 'اعتماد إداري من Master Control Center' });
      UI.toast('تم حفظ قرار الاعتماد');
      this.render(document.getElementById('ws-content'), 'orders');
    });
  },

  async toggleFin(id, openFlag) {
    await TexlinkAPI.post(`/api/master/orders/${id}/toggle-financing?open_flag=${openFlag}`);
    UI.toast('تم تحديث حالة التمويل التجريبي');
    this.render(document.getElementById('ws-content'), 'orders');
  },

  async archiveOrder(id) {
    UI.confirm('تأكيد الأرشفة', 'سيتم أرشفة الأوردر وإيقاف التداول دون حذف أي سجلات.', async () => {
      await TexlinkAPI.post(`/api/master/orders/${id}/archive`);
      UI.toast('تم أرشفة الأوردر');
      this.render(document.getElementById('ws-content'), 'orders');
    });
  },

  // 3. MILESTONE CONTROL
  async viewMilestones(el) {
    const [orders, ms] = await Promise.all([
      TexlinkAPI.get('/api/master/orders?include_archived=false'),
      TexlinkAPI.get('/api/master/milestones'),
    ]);
    const opts = orders.map((o) => `<option value="${o.id}">${UI.esc(o.ticker)} — ${UI.esc(o.title)}</option>`).join('');
    el.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header"><span class="panel-title">إضافة مرحلة إنتاج جديدة (لا تؤثر على السعر إلا بعد الاعتماد)</span></div>
        <div class="panel-body">
          <form id="mc-new-ms" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px;align-items:end;">
            <div><label class="label">الأوردر</label><select class="input" name="listing_id" required>${opts}</select></div>
            <div><label class="label">اسم المرحلة</label><input class="input" name="title" required /></div>
            <div><label class="label">الوزن النسبي (%)</label><input class="input" name="weight_pct" type="number" min="0" max="100" step="0.5" value="25" required /></div>
            <div><label class="label">الموعد</label><input class="input" name="due_date" type="date" /></div>
            <button class="btn btn-primary btn-sm" type="submit">إضافة المرحلة</button>
          </form>
        </div>
      </div>
      <div class="panel">
        <div class="panel-header"><span class="panel-title">جميع مراحل الإنتاج (${ms.length})</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>الأوردر</th><th>المرحلة</th><th>الوزن</th><th>الحالة</th><th>التأخير</th><th>إجراءات</th></tr></thead>
            <tbody>
              ${ms.length ? ms.map((m) => `
                <tr>
                  <td><strong>${UI.esc(m.ticker)}</strong></td>
                  <td>${UI.esc(m.title)}</td>
                  <td>${m.weight_pct}%</td>
                  <td>${UI.statusBadge(m.status)}</td>
                  <td>${m.is_delayed ? `<span class="badge badge-danger">${m.delay_days} يوم</span>` : '-'}</td>
                  <td style="display:flex;gap:4px;flex-wrap:wrap;">
                    <button class="btn btn-primary btn-sm" onclick="MasterControl.reviewMs(${m.id}, 'approved')">اعتماد</button>
                    <button class="btn btn-outline btn-sm" onclick="MasterControl.reviewMs(${m.id}, 'rejected')">رفض</button>
                    <button class="btn btn-outline btn-sm" onclick="MasterControl.delayMs(${m.id})">تسجيل تأخير</button>
                    <button class="btn btn-outline btn-sm" onclick="MasterControl.reopenMs(${m.id})">إعادة فتح</button>
                  </td>
                </tr>`).join('') : `<tr><td colspan="6">${UI.emptyState('لا توجد مراحل مسجلة')}</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
    document.getElementById('mc-new-ms').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await TexlinkAPI.post('/api/master/milestones', {
          listing_id: Number(fd.get('listing_id')),
          title: fd.get('title'),
          weight_pct: Number(fd.get('weight_pct')),
          due_date: fd.get('due_date') || '',
        });
        UI.toast('تم إضافة المرحلة');
        this.render(document.getElementById('ws-content'), 'milestones');
      } catch (err) { UI.toast(err.message, true); }
    };
  },

  async reviewMs(id, decision) {
    const res = await TexlinkAPI.post(`/api/master/milestones/${id}/review`, { decision, reason: decision === 'approved' ? 'اعتماد إثبات الإنجاز' : 'رفض الإثبات' });
    UI.toast(res.price_effect ? `تم التحديث (${res.price_effect.status})` : 'تم حفظ قرار المراجعة');
    this.render(document.getElementById('ws-content'), 'milestones');
  },
  async delayMs(id) {
    await TexlinkAPI.post(`/api/master/milestones/${id}/delay`, { delay_days: 5, delay_reason: 'تأخير تشغيلي مسجل من الإدارة' });
    UI.toast('تم تسجيل التأخير');
    this.render(document.getElementById('ws-content'), 'milestones');
  },
  async reopenMs(id) {
    await TexlinkAPI.post(`/api/master/milestones/${id}/reopen?reason=${encodeURIComponent('إعادة فتح لمراجعة مستند')}`);
    UI.toast('تم إعادة فتح المرحلة');
    this.render(document.getElementById('ws-content'), 'milestones');
  },

  // 4. MARKET CONTROL
  async viewMarket(el) {
    const m = await TexlinkAPI.get('/api/master/market');
    el.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-body" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
          <div><strong>حالة السوق التجريبي:</strong> ${m.settings.market_open ? '<span class="badge badge-success">مفتوح</span>' : '<span class="badge badge-danger">متوقف</span>'} • وضع التسعير: <span class="badge badge-gold">${UI.esc(m.settings.pricing_mode)}</span></div>
          <button class="btn ${m.settings.market_open ? 'btn-outline' : 'btn-primary'} btn-sm" onclick="MasterControl.toggleGlobalMarket(${m.settings.market_open ? 'false' : 'true'})">${m.settings.market_open ? 'إيقاف السوق بالكامل' : 'تشغيل السوق التجريبي'}</button>
        </div>
      </div>
      <div class="panel">
        <div class="panel-header"><span class="panel-title">رموز وأسعار التداول (DEMO)</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>الرمز</th><th>الأوردر</th><th>الحالي</th><th>الأعلى/الأدنى</th><th>الحجم</th><th>حالة التداول</th><th>تحكم</th></tr></thead>
            <tbody>
              ${m.listings.map((l) => `
                <tr>
                  <td><strong>${UI.esc(l.ticker)}</strong></td>
                  <td>${UI.esc(l.title)}</td>
                  <td>${this.money(l.current_unit_price)}</td>
                  <td>${l.high_price} / ${l.low_price}</td>
                  <td>${UI.fmtMoney(l.trading_volume)}</td>
                  <td>${UI.statusBadge(l.trading_status)}</td>
                  <td style="display:flex;gap:4px;">
                    <button class="btn btn-primary btn-sm" onclick="MasterControl.setTrading(${l.id}, 'active')">تشغيل</button>
                    <button class="btn btn-outline btn-sm" onclick="MasterControl.setTrading(${l.id}, 'trading_suspended')">Trading Suspended</button>
                  </td>
                </tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async toggleGlobalMarket(open) {
    await TexlinkAPI.put('/api/master/pricing/config', { market_open: open, reason: open ? 'تشغيل السوق التجريبي' : 'إيقاف السوق التجريبي' });
    this.render(document.getElementById('ws-content'), 'market');
  },
  async setTrading(id, status) {
    await TexlinkAPI.post(`/api/master/market/${id}/trading-status`, { trading_status: status, reason: `تغيير حالة التداول إلى ${status}` });
    UI.toast('تم تحديث حالة التداول');
    this.render(document.getElementById('ws-content'), 'market');
  },

  // 5. PRICING ENGINE
  async viewPricing(el) {
    const [cfg, changes, orders] = await Promise.all([
      TexlinkAPI.get('/api/master/pricing/config'),
      TexlinkAPI.get('/api/master/pricing/changes'),
      TexlinkAPI.get('/api/master/orders?include_archived=false'),
    ]);
    el.innerHTML = `
      <div class="grid-2" style="gap:16px;margin-bottom:16px;">
        <div class="panel">
          <div class="panel-header"><span class="panel-title">إعدادات محرك التسعير</span></div>
          <div class="panel-body">
            <form id="mc-pricing-cfg" style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
              <div><label class="label">وضع المحرك</label><select class="input" name="pricing_mode"><option value="manual" ${cfg.pricing_mode === 'manual' ? 'selected' : ''}>Manual Review</option><option value="automatic" ${cfg.pricing_mode === 'automatic' ? 'selected' : ''}>Automatic Simulation</option></select></div>
              <div><label class="label">الحد الأقصى للزيادة (%)</label><input class="input" name="max_upside_pct" type="number" step="0.5" value="${cfg.max_upside_pct}" /></div>
              <div><label class="label">الحد الأقصى للانخفاض (%)</label><input class="input" name="max_downside_pct" type="number" step="0.5" value="${cfg.max_downside_pct}" /></div>
              <div><label class="label">تأثير التأخير (%)</label><input class="input" name="delay_impact_pct" type="number" step="0.5" value="${cfg.delay_impact_pct}" /></div>
              <div><label class="label">تأثير زيادة التكاليف (%)</label><input class="input" name="cost_overrun_impact_pct" type="number" step="0.5" value="${cfg.cost_overrun_impact_pct}" /></div>
              <div><label class="label">مكافأة الإنجاز (%)</label><input class="input" name="completion_bonus_pct" type="number" step="0.5" value="${cfg.completion_bonus_pct}" /></div>
              <button class="btn btn-dark btn-sm" type="submit" style="grid-column:span 2;">حفظ القواعد</button>
            </form>
          </div>
        </div>
        <div class="panel">
          <div class="panel-header"><span class="panel-title">اقتراح / تعديل سعر يدوي (موثق)</span></div>
          <div class="panel-body">
            <form id="mc-price-prop" style="display:grid;gap:8px;">
              <select class="input" name="listing_id">${orders.map((o) => `<option value="${o.id}">${UI.esc(o.ticker)} (${o.current_unit_price})</option>`).join('')}</select>
              <input class="input" name="new_price" type="number" min="0.01" step="0.01" placeholder="السعر الجديد" required />
              <input class="input" name="reason" placeholder="السبب الإداري (إلزامي)" required />
              <button class="btn btn-primary btn-sm" type="submit">إرسال مقترح السعر</button>
            </form>
          </div>
        </div>
      </div>
      <div class="panel">
        <div class="panel-header"><span class="panel-title">سجل تغيرات الأسعار</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>الأوردر</th><th>السابق ← الجديد</th><th>الوضع</th><th>الحالة</th><th>السبب</th><th>إجراء</th></tr></thead>
            <tbody>
              ${changes.map((c) => `
                <tr>
                  <td>${UI.esc(c.ticker)}</td>
                  <td>${c.old_price} ← <strong>${c.new_price}</strong></td>
                  <td>${UI.esc(c.mode)}</td>
                  <td>${UI.statusBadge(c.status)}</td>
                  <td>${UI.esc(c.reason)}</td>
                  <td>${c.status === 'pending_review' ? `<button class="btn btn-primary btn-sm" onclick="MasterControl.decidePrice(${c.id}, 'approved')">اعتماد</button> <button class="btn btn-outline btn-sm" onclick="MasterControl.decidePrice(${c.id}, 'rejected')">رفض</button>` : '-'}</td>
                </tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
    document.getElementById('mc-pricing-cfg').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      await TexlinkAPI.put('/api/master/pricing/config', {
        pricing_mode: fd.get('pricing_mode'),
        max_upside_pct: Number(fd.get('max_upside_pct')),
        max_downside_pct: Number(fd.get('max_downside_pct')),
        delay_impact_pct: Number(fd.get('delay_impact_pct')),
        cost_overrun_impact_pct: Number(fd.get('cost_overrun_impact_pct')),
        completion_bonus_pct: Number(fd.get('completion_bonus_pct')),
        reason: 'تحديث قواعد محرك التسعير',
      });
      UI.toast('تم حفظ إعدادات محرك التسعير');
      this.render(document.getElementById('ws-content'), 'pricing');
    };
    document.getElementById('mc-price-prop').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      await TexlinkAPI.post('/api/master/pricing/propose', {
        listing_id: Number(fd.get('listing_id')),
        new_price: Number(fd.get('new_price')),
        reason: fd.get('reason'),
      });
      UI.toast('تم تسجيل تغير السعر');
      this.render(document.getElementById('ws-content'), 'pricing');
    };
  },
  async decidePrice(id, decision) {
    await TexlinkAPI.post(`/api/master/pricing/changes/${id}/decide`, { decision, reason: 'قرار مراجعة إدارية' });
    this.render(document.getElementById('ws-content'), 'pricing');
  },

  // 6. WALLETS
  async viewWallets(el) {
    const wallets = await TexlinkAPI.get('/api/master/wallets');
    el.innerHTML = `
      <div class="panel">
        <div class="panel-header"><span class="panel-title">محافظ المستخدمين التجريبية (DEMO)</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>المستخدم</th><th>الرصيد النقدي DEMO</th><th>المحجوز</th><th>الوحدات</th><th>قيمة المحفظة</th><th>PnL</th><th>تعديل إداري</th></tr></thead>
            <tbody>
              ${wallets.map((w) => `
                <tr>
                  <td><strong>${UI.esc(w.full_name)}</strong><div style="font-size:11px;color:#64748b;">${UI.esc(w.email)}</div></td>
                  <td>${this.money(w.demo_cash_balance)}</td>
                  <td>${UI.fmtMoney(w.reserved_cash)}</td>
                  <td>${w.owned_units} (محجوز: ${w.reserved_units})</td>
                  <td>${UI.fmtMoney(w.portfolio_value)}</td>
                  <td>${UI.fmtMoney(w.realized_pnl)}</td>
                  <td><button class="btn btn-primary btn-sm" onclick="MasterControl.openWalletAdjust(${w.id}, '${UI.esc(w.email)}')">إصدار / تعديل رصيد</button></td>
                </tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },
  openWalletAdjust(uid, email) {
    UI.openModal(`تعديل المحفظة التجريبية (DEMO): ${email}`, `
      <form id="mc-wal-form" style="display:grid;gap:10px;">
        <select class="input" name="entry_type">
          <option value="opening_grant">إصدار رصيد افتتاحي تجريبي</option>
          <option value="admin_credit">إضافة رصيد إداري</option>
          <option value="admin_debit">خصم رصيد إداري</option>
        </select>
        <input class="input" name="amount" type="number" min="1" step="0.01" placeholder="المبلغ (DEMO)" required />
        <input class="input" name="reason" placeholder="السبب الإداري (يُسجل في Demo Ledger)" required />
        <button class="btn btn-primary btn-sm" type="submit">تنفيذ وتوثيق في Demo Ledger</button>
      </form>
    `);
    document.getElementById('mc-wal-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await TexlinkAPI.post(`/api/master/wallets/${uid}/adjust`, {
          entry_type: fd.get('entry_type'),
          amount: Number(fd.get('amount')),
          reason: fd.get('reason'),
        });
        UI.toast('تم التعديل والتوثيق في Demo Ledger');
        UI.closeModal();
        this.render(document.getElementById('ws-content'), 'wallets');
      } catch (err) { UI.toast(err.message, true); }
    };
  },

  // 7. TRADES
  async viewTrades(el) {
    const trades = await TexlinkAPI.get('/api/master/trades');
    el.innerHTML = `
      <div class="panel">
        <div class="panel-header"><span class="panel-title">سجل الصفقات والطلبات المعلقة (الصفقات المنفذة غير قابلة للتعديل أو الحذف)</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>الكود</th><th>المستخدم</th><th>الرمز</th><th>النوع</th><th>الكمية</th><th>السعر</th><th>العمولة</th><th>الحالة</th><th>تحكم</th></tr></thead>
            <tbody>
              ${trades.length ? trades.map((t) => `
                <tr>
                  <td><strong>${UI.esc(t.trade_code)}</strong></td>
                  <td>${UI.esc(t.user_email)}</td>
                  <td>${UI.esc(t.ticker)}</td>
                  <td>${t.side === 'buy' ? 'شراء' : 'بيع'}</td>
                  <td>${t.quantity}</td>
                  <td>${UI.fmtMoney(t.price)}</td>
                  <td>${UI.fmtMoney(t.fee_amount)}</td>
                  <td>${UI.statusBadge(t.status)}</td>
                  <td>${t.status === 'pending' ? `<button class="btn btn-primary btn-sm" onclick="MasterControl.execTrade(${t.id})">تنفيذ</button> <button class="btn btn-outline btn-sm" onclick="MasterControl.cancelTrade(${t.id})">إلغاء وتحرير</button>` : 'مقفول محاسبياً'}</td>
                </tr>`).join('') : `<tr><td colspan="9">${UI.emptyState('لا توجد صفقات تجريبية مسجلة بعد')}</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },
  async execTrade(id) {
    await TexlinkAPI.post(`/api/master/trades/${id}/execute`);
    UI.toast('تم تنفيذ الصفقة وتحديث الدفتر المالي');
    this.render(document.getElementById('ws-content'), 'trades');
  },
  async cancelTrade(id) {
    await TexlinkAPI.post(`/api/master/trades/${id}/cancel`, { reason: 'إلغاء طلب معلّق بواسطة الإدارة' });
    UI.toast('تم إلغاء الطلب وتحرير الحجز تلقائياً');
    this.render(document.getElementById('ws-content'), 'trades');
  },

  // 8. RISK CENTER
  async viewRisks(el) {
    const r = await TexlinkAPI.get('/api/master/risk-center');
    el.innerHTML = `
      <div class="panel">
        <div class="panel-header"><span class="panel-title">تنبيهات المخاطر والتعثر (${r.alerts.length})</span><span class="badge badge-warning">مراحل غير مكتملة: ${r.incomplete_milestones_count}</span></div>
        <div class="panel-body">
          ${r.alerts.length ? r.alerts.map((a) => `<div style="padding:10px;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:8px;display:flex;justify-content:space-between;"><strong>${UI.esc(a.ticker)} — ${UI.esc(a.message)}</strong><span class="badge badge-danger">${UI.esc(a.severity)}</span></div>`).join('') : UI.emptyState('لا توجد تنبيهات مخاطر نشطة حالياً')}
        </div>
      </div>
    `;
  },

  // 9. FINANCIAL LEDGER
  async viewLedger(el) {
    const l = await TexlinkAPI.get('/api/master/ledger');
    el.innerHTML = `
      <div class="panel">
        <div class="panel-header"><span class="panel-title">Demo Ledger (غير قابل للتعديل أو الحذف)</span><span class="badge badge-gold">إجمالي الرسوم المحاكية: ${UI.fmtMoney(l.total_simulated_fees)}</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>#</th><th>المستخدم</th><th>الرمز</th><th>النوع</th><th>المبلغ</th><th>الوحدات</th><th>الرصيد بعد</th><th>السبب</th><th>التاريخ</th></tr></thead>
            <tbody>
              ${l.entries.length ? l.entries.map((e) => `
                <tr>
                  <td>${e.id}</td>
                  <td>${UI.esc(e.user_email || '-')}</td>
                  <td>${UI.esc(e.ticker || '-')}</td>
                  <td>${UI.esc(e.entry_type)}</td>
                  <td><strong>${UI.fmtMoney(e.amount)}</strong></td>
                  <td>${e.units_delta}</td>
                  <td>${UI.fmtMoney(e.balance_after)}</td>
                  <td>${UI.esc(e.reason)}</td>
                  <td style="font-size:11px;">${UI.esc(e.created_at)}</td>
                </tr>`).join('') : `<tr><td colspan="9">${UI.emptyState('لا توجد قيود مسجلة في الدفتر التجريبي بعد')}</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  // 10. SETTLEMENTS
  async viewSettlements(el) {
    const [orders, stls] = await Promise.all([
      TexlinkAPI.get('/api/master/orders?include_archived=false'),
      TexlinkAPI.get('/api/master/settlements'),
    ]);
    el.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header"><span class="panel-title">معاينة تسوية أوردر</span></div>
        <div class="panel-body" style="display:flex;gap:8px;flex-wrap:wrap;">
          <select class="input" id="mc-stl-order" style="max-width:300px;">${orders.map((o) => `<option value="${o.id}">${UI.esc(o.ticker)} — ${UI.esc(o.title)}</option>`).join('')}</select>
          <button class="btn btn-primary btn-sm" onclick="MasterControl.previewStl()">معاينة التسوية</button>
        </div>
      </div>
      <div class="panel">
        <div class="panel-header"><span class="panel-title">سجل التسويات</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>الرمز</th><th>المحصل</th><th>العمولة</th><th>الصافي</th><th>لكل وحدة</th><th>PnL</th><th>الحالة</th><th>اعتماد</th></tr></thead>
            <tbody>
              ${stls.length ? stls.map((s) => `
                <tr>
                  <td><strong>${UI.esc(s.ticker)}</strong></td>
                  <td>${UI.fmtMoney(s.gross_collected)}</td>
                  <td>${UI.fmtMoney(s.platform_fee)}</td>
                  <td>${UI.fmtMoney(s.net_distributable)}</td>
                  <td>${UI.fmtMoney(s.payout_per_unit)}</td>
                  <td>${UI.fmtMoney(s.simulated_pnl)}</td>
                  <td>${UI.statusBadge(s.status)}</td>
                  <td>${s.status !== 'settled' ? `<button class="btn btn-primary btn-sm" onclick="MasterControl.approveStl(${s.listing_id})">اعتماد الصرف</button>` : 'مكتمل'}</td>
                </tr>`).join('') : `<tr><td colspan="8">${UI.emptyState('لا توجد تسويات بعد')}</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },
  async previewStl() {
    const id = document.getElementById('mc-stl-order').value;
    if (!id) return;
    await TexlinkAPI.post(`/api/master/settlements/${id}/preview`);
    UI.toast('تم حساب معاينة التسوية');
    this.render(document.getElementById('ws-content'), 'settlements');
  },
  async approveStl(id) {
    UI.confirm('اعتماد التسوية النهائية', 'سيتم صرف العوائد التجريبية على محافظ حاملي الوحدات وتوثيقها في Demo Ledger.', async () => {
      await TexlinkAPI.post(`/api/master/settlements/${id}/approve`, { notes: 'اعتماد نهائي من Master Control Center' });
      UI.toast('تم اعتماد التسوية');
      this.render(document.getElementById('ws-content'), 'settlements');
    });
  },

  // 11. SIMULATION LAB
  async viewSimulation(el) {
    const runs = await TexlinkAPI.get('/api/master/simulation-lab');
    el.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header"><span class="panel-title">مختبر المحاكاة المعزول (لا يؤثر على أي أوردر أو محفظة فعلية)</span></div>
        <div class="panel-body">
          <form id="mc-sim-form" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px;align-items:end;">
            <div><label class="label">السيناريو</label>
              <select class="input" name="scenario_key">
                <option value="successful">أوردر ناجح</option>
                <option value="delayed_production">تأخر الإنتاج</option>
                <option value="raw_material_surge">ارتفاع أسعار الخامات</option>
                <option value="lower_margin">انخفاض هامش الربح</option>
                <option value="delivery_failure">فشل التسليم</option>
                <option value="factory_default">تعثر المصنع</option>
                <option value="partial_loss">خسارة جزئية</option>
                <option value="total_loss">خسارة كاملة</option>
              </select>
            </div>
            <div><label class="label">مبلغ التمويل</label><input class="input" name="financing_amount" type="number" value="100000" required /></div>
            <div><label class="label">الإيراد المتوقع</label><input class="input" name="expected_revenue" type="number" value="140000" required /></div>
            <div><label class="label">التكلفة المقدرة</label><input class="input" name="estimated_cost" type="number" value="100000" required /></div>
            <div><label class="label">الوحدات</label><input class="input" name="total_units" type="number" value="100" required /></div>
            <button class="btn btn-primary btn-sm" type="submit">تشغيل السيناريو</button>
          </form>
        </div>
      </div>
      <div class="panel">
        <div class="panel-header"><span class="panel-title">مقارنة نتائج المحاكاة (${runs.length})</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>السيناريو</th><th>الإيراد المحاكي</th><th>التكلفة المحاكية</th><th>الربح/الخسارة</th><th>ROI %</th><th>التأخير</th><th>للوحدة</th></tr></thead>
            <tbody>
              ${runs.map((r) => `<tr><td><strong>${UI.esc(r.label)}</strong></td><td>${UI.fmtMoney(r.results.simulated_revenue)}</td><td>${UI.fmtMoney(r.results.simulated_cost)}</td><td><strong>${UI.fmtMoney(r.results.simulated_pnl)}</strong></td><td>${r.results.roi_pct}%</td><td>${r.results.delay_days} يوم</td><td>${UI.fmtMoney(r.results.payout_per_unit)}</td></tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
    document.getElementById('mc-sim-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      await TexlinkAPI.post('/api/master/simulation-lab', {
        scenario_key: fd.get('scenario_key'),
        financing_amount: Number(fd.get('financing_amount')),
        expected_revenue: Number(fd.get('expected_revenue')),
        estimated_cost: Number(fd.get('estimated_cost')),
        total_units: Number(fd.get('total_units')),
      });
      UI.toast('تم تشغيل السيناريو المعزول');
      this.render(document.getElementById('ws-content'), 'simulation');
    };
  },

  // 12. USERS & FACTORIES
  async viewUsersFactories(el) {
    const d = await TexlinkAPI.get('/api/master/users-factories');
    el.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header"><span class="panel-title">المستخدمون (${d.users.length})</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>الاسم</th><th>البريد</th><th>الدور</th><th>الحالة</th><th>إجراء</th></tr></thead>
            <tbody>
              ${d.users.map((u) => `<tr><td>${UI.esc(u.full_name)}</td><td>${UI.esc(u.email)}</td><td>${UI.esc(u.account_type || u.platform_role)}</td><td>${u.is_active ? '<span class="badge badge-success">نشط</span>' : '<span class="badge badge-danger">موقوف</span>'}</td><td><button class="btn btn-outline btn-sm" onclick="MasterControl.toggleUser(${u.id}, ${u.is_active ? 'false' : 'true'})">${u.is_active ? 'تعليق' : 'تفعيل'}</button></td></tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
      <div class="panel">
        <div class="panel-header"><span class="panel-title">المصانع (${d.factories.length})</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>المصنع</th><th>المحافظة</th><th>الأوردرات المرتبطة</th><th>الحالة</th><th>مراجعة</th></tr></thead>
            <tbody>
              ${d.factories.map((f) => `<tr><td>${UI.esc(f.name)}</td><td>${UI.esc(f.governorate)}</td><td>${f.linked_orders_count}</td><td>${UI.statusBadge(f.verification_status)}</td><td><button class="btn btn-primary btn-sm" onclick="MasterControl.reviewFac(${f.id}, 'verified')">اعتماد</button> <button class="btn btn-outline btn-sm" onclick="MasterControl.reviewFac(${f.id}, 'suspended')">تعليق</button></td></tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },
  async toggleUser(id, active) {
    await TexlinkAPI.post(`/api/master/users/${id}/status`, { is_active: active, reason: 'قرار إداري' });
    this.render(document.getElementById('ws-content'), 'users');
  },
  async reviewFac(id, status) {
    await TexlinkAPI.post(`/api/master/factories/${id}/review`, { verification_status: status, reason: 'مراجعة إدارية' });
    this.render(document.getElementById('ws-content'), 'users');
  },

  // 13. REPORTS
  viewReports(el) {
    const types = [
      ['orders', 'تقارير الأوردرات'],
      ['financing', 'تقارير التمويل التجريبي'],
      ['trades', 'تقارير التداول'],
      ['wallets', 'تقارير المحافظ'],
      ['pnl', 'تقارير الأرباح والخسائر المحاكية'],
      ['risks', 'تقارير المخاطر'],
      ['factories', 'تقارير أداء المصانع'],
      ['settlements', 'تقارير التسويات'],
    ];
    el.innerHTML = `
      <div class="grid-2" style="gap:12px;">
        ${types.map(([k, lbl]) => `
          <div class="panel"><div class="panel-body" style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong>${lbl}</strong>
            <div style="display:flex;gap:6px;">
              <a class="btn btn-primary btn-sm" href="/api/master/reports/${k}?format=csv">CSV</a>
              <a class="btn btn-dark btn-sm" href="/api/master/reports/${k}?format=xls">Excel</a>
            </div>
          </div></div>`).join('')}
      </div>
    `;
  },

  // 14. AUDIT LOGS
  async viewAudit(el) {
    const logs = await TexlinkAPI.get('/api/master/audit-logs');
    el.innerHTML = `
      <div class="panel">
        <div class="panel-header"><span class="panel-title">سجل الرقابة الإدارية (غير قابل للتعديل أو الحذف)</span></div>
        <div class="panel-body" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>المسؤول</th><th>العملية</th><th>الكيان</th><th>قبل</th><th>بعد</th><th>السبب</th><th>التاريخ</th></tr></thead>
            <tbody>
              ${logs.map((l) => `<tr><td>${UI.esc(l.actor_email)}</td><td><strong>${UI.esc(l.action)}</strong></td><td>${UI.esc(l.entity_type)} #${UI.esc(l.entity_id)}</td><td style="font-size:11px;max-width:160px;overflow:hidden;text-overflow:ellipsis;">${UI.esc(l.before_json)}</td><td style="font-size:11px;max-width:160px;overflow:hidden;text-overflow:ellipsis;">${UI.esc(l.after_json)}</td><td>${UI.esc(l.reason)}</td><td style="font-size:11px;">${UI.esc(l.created_at)}</td></tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  // 15. SETTINGS
  async viewSettings(el) {
    const s = await TexlinkAPI.get('/api/master/settings');
    el.innerHTML = `
      <div class="panel">
        <div class="panel-header"><span class="panel-title">إعدادات بيئة المحاكاة العامة (DEMO)</span></div>
        <div class="panel-body">
          <form id="mc-sys-settings" style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
            <div><label class="label">عمولة المنصة الافتراضية</label><input class="input" name="default_platform_fee_rate" type="number" step="0.001" value="${s.default_platform_fee_rate}" /></div>
            <div><label class="label">عمولة التداول التجريبي</label><input class="input" name="default_trading_fee_rate" type="number" step="0.001" value="${s.default_trading_fee_rate}" /></div>
            <div><label class="label">عتبة تنبيه التأخير (أيام)</label><input class="input" name="risk_delay_days" type="number" value="${s.risk_delay_days}" /></div>
            <div><label class="label">عتبة تنبيه انحراف التكلفة (%)</label><input class="input" name="risk_cost_variance_pct" type="number" value="${s.risk_cost_variance_pct}" /></div>
            <button class="btn btn-primary btn-sm" type="submit" style="grid-column:span 2;">حفظ الإعدادات العامة</button>
          </form>
        </div>
      </div>
    `;
    document.getElementById('mc-sys-settings').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      await TexlinkAPI.put('/api/master/settings', {
        default_platform_fee_rate: Number(fd.get('default_platform_fee_rate')),
        default_trading_fee_rate: Number(fd.get('default_trading_fee_rate')),
        risk_delay_days: Number(fd.get('risk_delay_days')),
        risk_cost_variance_pct: Number(fd.get('risk_cost_variance_pct')),
        reason: 'تحديث إعدادات النظام العامة',
      });
      UI.toast('تم حفظ الإعدادات');
    };
  },
};
