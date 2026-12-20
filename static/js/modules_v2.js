// TEXLINK 2.0 — Layer B Frontend Module wired to /api/v2/*
window.TexlinkV2 = {
  subTab: 'marketplace',
  compareProductIds: [],
  compareSupplierIds: [],

  async render(box, subTab = null) {
    if (subTab) this.subTab = subTab;
    const unread = await TexlinkAPI.get('/api/v2/communication/unread-count').catch(() => ({ unread_messages: 0 }));
    const isAdmin = App.user && App.user.platform_role === 'admin';
    const tabs = [
      { id: 'marketplace', label: 'البحث والمحفوظات والمقارنة' },
      { id: 'wholesale', label: 'شرائح الجملة والتفاوض' },
      { id: 'verification', label: isAdmin ? 'مراجعة توثيق الشركات' : 'توثيق الشركة' },
      { id: 'messaging', label: `محادثات الطلبات${unread.unread_messages ? ` (${unread.unread_messages})` : ''}` },
      { id: 'preferences', label: 'تفضيلات الإشعارات وواتساب' },
      { id: 'monetization', label: 'الباقات والاشتراكات' },
    ];

    const navHtml = tabs
      .map(
        (t) => `<button type="button" class="btn ${this.subTab === t.id ? 'btn-primary' : 'btn-outline'} btn-sm" onclick="TexlinkV2.render(document.getElementById('ws-content'), '${t.id}')">${UI.esc(t.label)}</button>`
      )
      .join('');

    box.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header" style="flex-wrap:wrap;gap:8px;">
          <span class="panel-title">مزايا TEXLINK 2.0 المتقدمة</span>
          <span class="badge badge-gold">متصل بمسارات /api/v2/*</span>
        </div>
        <div class="panel-body" style="display:flex;flex-wrap:wrap;gap:8px;">${navHtml}</div>
      </div>
      <div id="v2-subview">${UI.loading('جاري تحميل القسم...')}</div>
    `;

    const sub = document.getElementById('v2-subview');
    try {
      if (this.subTab === 'marketplace') await this.viewMarketplace(sub);
      else if (this.subTab === 'wholesale') await this.viewWholesale(sub);
      else if (this.subTab === 'verification') await this.viewVerification(sub);
      else if (this.subTab === 'messaging') await this.viewMessaging(sub);
      else if (this.subTab === 'preferences') await this.viewPreferences(sub);
      else if (this.subTab === 'monetization') await this.viewMonetization(sub);
    } catch (err) {
      sub.innerHTML = UI.errorState(err.message || 'تعذّر تحميل بيانات القسم');
    }
  },

  // ======================== 1. ADVANCED MARKETPLACE ========================
  async viewMarketplace(sub) {
    const [searchRes, featured, savedProd, savedBiz, recent] = await Promise.all([
      TexlinkAPI.get('/api/v2/marketplace/search?limit=30'),
      TexlinkAPI.get('/api/v2/marketplace/featured'),
      TexlinkAPI.get('/api/v2/marketplace/saved-products').catch(() => []),
      TexlinkAPI.get('/api/v2/marketplace/saved-businesses').catch(() => []),
      TexlinkAPI.get('/api/v2/marketplace/recently-viewed').catch(() => []),
    ]);

    const savedProdIds = new Set((savedProd || []).map((p) => p.id));
    const savedBizIds = new Set((savedBiz || []).map((b) => b.id));

    sub.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header"><span class="panel-title">البحث الذكي بالمرادفات العربية والتصفية المتعددة</span></div>
        <div class="panel-body">
          <form id="v2-search-form" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;align-items:end;">
            <div>
              <label class="label">كلمة البحث (مثال: هودي، ميلتون، تيشيرت)</label>
              <input class="input" name="q" placeholder="ابحث بالاسم أو الخامة أو SKU..." />
            </div>
            <div>
              <label class="label">المحافظة</label>
              <input class="input" name="governorate" placeholder="مثال: القاهرة، المحلة..." />
            </div>
            <div>
              <label class="label">أقل سعر (ج.م)</label>
              <input class="input" name="min_price" type="number" min="0" step="any" />
            </div>
            <div>
              <label class="label">أعلى سعر (ج.م)</label>
              <input class="input" name="max_price" type="number" min="0" step="any" />
            </div>
            <div>
              <label class="label">GSM من</label>
              <input class="input" name="min_gsm" type="number" min="0" step="any" />
            </div>
            <div>
              <label class="label">حالة التوفر</label>
              <select class="input" name="stock_status">
                <option value="">الكل</option>
                <option value="available">متوفر</option>
                <option value="low_stock">كمية محدودة</option>
                <option value="made_to_order">حسب الطلب</option>
              </select>
            </div>
            <div style="display:flex;gap:8px;align-items:center;">
              <label style="font-size:13px;display:flex;align-items:center;gap:6px;cursor:pointer;">
                <input type="checkbox" name="featured_only" value="1" /> مميز فقط
              </label>
              <button type="submit" class="btn btn-primary btn-sm">بحث</button>
            </div>
          </form>
          <div id="v2-expanded-terms" style="margin-top:8px;font-size:12px;color:#475569;"></div>
        </div>
      </div>

      <div id="v2-compare-bar" style="margin-bottom:16px;"></div>

      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header"><span class="panel-title">نتائج البحث</span><span class="badge badge-info" id="v2-search-count">${(searchRes.items || []).length} منتج</span></div>
        <div class="panel-body" id="v2-search-results"></div>
      </div>

      <div class="grid-2" style="gap:16px;margin-bottom:16px;">
        <div class="panel">
          <div class="panel-header"><span class="panel-title">المصانع المعتمدة والمميزة</span></div>
          <div class="panel-body">${this._renderBizList(featured.featured_factories || [], savedBizIds)}</div>
        </div>
        <div class="panel">
          <div class="panel-header"><span class="panel-title">الموردون والتجار المميزون</span></div>
          <div class="panel-body">${this._renderBizList(featured.featured_suppliers || [], savedBizIds)}</div>
        </div>
      </div>

      <div class="grid-3" style="gap:16px;">
        <div class="panel">
          <div class="panel-header"><span class="panel-title">المنتجات المحفوظة (${(savedProd || []).length})</span></div>
          <div class="panel-body">
            ${(savedProd || []).length ? savedProd.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid #e2e8f0;gap:8px;">
              <div><strong>${UI.esc(p.name)}</strong><div style="font-size:12px;color:#64748b;">${UI.esc(p.supplier_name || '')} • ${UI.fmtMoney(p.reference_price)}</div></div>
              <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkV2.toggleSaveProduct(${p.id}, true)">إزالة</button>
            </div>`).join('') : UI.emptyState('لا توجد منتجات محفوظة بعد')}
          </div>
        </div>
        <div class="panel">
          <div class="panel-header"><span class="panel-title">الشركات المحفوظة (${(savedBiz || []).length})</span></div>
          <div class="panel-body">
            ${(savedBiz || []).length ? savedBiz.map((b) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid #e2e8f0;gap:8px;">
              <div><strong>${UI.esc(b.name)}</strong><div style="font-size:12px;color:#64748b;">${UI.orgTypeLabel(b.org_type)} • ${UI.esc(b.governorate || '-')}</div></div>
              <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkV2.toggleSaveBusiness(${b.id}, true)">إزالة</button>
            </div>`).join('') : UI.emptyState('لا توجد شركات محفوظة بعد')}
          </div>
        </div>
        <div class="panel">
          <div class="panel-header"><span class="panel-title">شاهدته مؤخراً (${(recent || []).length})</span></div>
          <div class="panel-body">
            ${(recent || []).length ? recent.map((p) => `<div style="padding:6px 0;border-bottom:1px solid #e2e8f0;">
              <strong>${UI.esc(p.name)}</strong>
              <div style="font-size:12px;color:#64748b;">${UI.esc(p.supplier_name || '')} • ${UI.fmtMoney(p.reference_price)}</div>
            </div>`).join('') : UI.emptyState('لم تشاهد منتجات بعد')}
          </div>
        </div>
      </div>
    `;

    this._renderSearchRows(searchRes.items || [], savedProdIds);
    this._renderCompareBar();

    document.getElementById('v2-search-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const params = new URLSearchParams();
      for (const [k, v] of fd.entries()) {
        if (String(v).trim() !== '') params.set(k, String(v).trim());
      }
      if (e.target.featured_only.checked) params.set('featured_only', 'true');
      else params.delete('featured_only');
      try {
        const res = await TexlinkAPI.get(`/api/v2/marketplace/search?${params.toString()}`);
        const termsEl = document.getElementById('v2-expanded-terms');
        termsEl.textContent = (res.expanded_terms || []).length ? `المرادفات المستخدمة في البحث: ${res.expanded_terms.join('، ')}` : '';
        document.getElementById('v2-search-count').textContent = `${(res.items || []).length} منتج`;
        this._renderSearchRows(res.items || [], savedProdIds);
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
  },

  _renderBizList(list, savedBizIds) {
    if (!list.length) return UI.emptyState('لا توجد منشآت معتمدة ضمن هذه الفئة حالياً');
    return list
      .map((b) => {
        const isSaved = savedBizIds.has(b.id);
        const inCompare = this.compareSupplierIds.includes(b.id);
        return `
          <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid #e2e8f0;gap:8px;flex-wrap:wrap;">
            <div>
              <strong>${UI.esc(b.name)}</strong> ${UI.statusBadge(b.verification_status)}
              <div style="font-size:12px;color:#64748b;">${UI.orgTypeLabel(b.org_type)} • ${UI.esc(b.governorate || '-')} ${b.daily_capacity_units ? `• طاقة: ${b.daily_capacity_units}/يوم` : ''}</div>
            </div>
            <div style="display:flex;gap:6px;">
              <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkV2.toggleSaveBusiness(${b.id}, ${isSaved})">${isSaved ? 'محفوظ' : 'حفظ'}</button>
              <button type="button" class="btn ${inCompare ? 'btn-primary' : 'btn-outline'} btn-sm" onclick="TexlinkV2.toggleCompareSupplier(${b.id})">${inCompare ? 'مُضاف للمقارنة' : 'مقارنة'}</button>
            </div>
          </div>
        `;
      })
      .join('');
  },

  _renderSearchRows(items, savedProdIds) {
    const el = document.getElementById('v2-search-results');
    if (!el) return;
    if (!items.length) {
      el.innerHTML = UI.emptyState('لا توجد منتجات مطابقة لخيارات البحث الحالية');
      return;
    }
    el.innerHTML = `
      <div style="overflow-x:auto;">
        <table class="table">
          <thead>
            <tr>
              <th>المنتج</th><th>المورد</th><th>التصنيف</th><th>السعر المرجعي</th><th>MOQ</th><th>GSM</th><th>إجراءات</th>
            </tr>
          </thead>
          <tbody>
            ${items
              .map((p) => {
                const isSaved = savedProdIds.has(p.id);
                const inCompare = this.compareProductIds.includes(p.id);
                return `
                  <tr>
                    <td><strong>${UI.esc(p.name)}</strong><div style="font-size:11px;color:#64748b;">${UI.esc(p.sku || '')}</div></td>
                    <td>${UI.esc(p.supplier_name || '')} ${p.supplier_verified === 'verified' ? '<span class="badge badge-success">موثق</span>' : ''}</td>
                    <td>${UI.esc(p.category || '-')}</td>
                    <td>${UI.fmtMoney(p.reference_price)} / ${UI.esc(p.unit || 'قطعة')}</td>
                    <td>${p.moq || 1}</td>
                    <td>${p.gsm || '-'}</td>
                    <td style="display:flex;gap:4px;flex-wrap:wrap;">
                      <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkV2.openRelatedModal(${p.id}, '${UI.esc(p.name)}')">عرض ومشابهة</button>
                      <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkV2.toggleSaveProduct(${p.id}, ${isSaved})">${isSaved ? 'إلغاء الحفظ' : 'حفظ'}</button>
                      <button type="button" class="btn ${inCompare ? 'btn-primary' : 'btn-outline'} btn-sm" onclick="TexlinkV2.toggleCompareProduct(${p.id})">${inCompare ? 'بالمقارنة' : 'مقارنة'}</button>
                    </td>
                  </tr>
                `;
              })
              .join('')}
          </tbody>
        </table>
      </div>
    `;
  },

  _renderCompareBar() {
    const bar = document.getElementById('v2-compare-bar');
    if (!bar) return;
    if (!this.compareProductIds.length && !this.compareSupplierIds.length) {
      bar.innerHTML = '';
      return;
    }
    bar.innerHTML = `
      <div class="panel" style="border-color:#C8A24A;">
        <div class="panel-body" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
          <div style="font-size:13px;">
            <strong>شريط المقارنة:</strong>
            ${this.compareProductIds.length} منتجات • ${this.compareSupplierIds.length} شركات
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            ${this.compareProductIds.length ? `<button type="button" class="btn btn-primary btn-sm" onclick="TexlinkV2.openCompareProducts()">مقارنة المنتجات</button>` : ''}
            ${this.compareSupplierIds.length ? `<button type="button" class="btn btn-dark btn-sm" onclick="TexlinkV2.openCompareSuppliers()">مقارنة الموردين</button>` : ''}
            <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkV2.compareProductIds=[];TexlinkV2.compareSupplierIds=[];TexlinkV2.render(document.getElementById('ws-content'),'marketplace')">مسح</button>
          </div>
        </div>
      </div>
    `;
  },

  toggleCompareProduct(id) {
    if (this.compareProductIds.includes(id)) this.compareProductIds = this.compareProductIds.filter((x) => x !== id);
    else if (this.compareProductIds.length >= 5) return UI.toast('الحد الأقصى للمقارنة 5 منتجات', true);
    else this.compareProductIds.push(id);
    this.render(document.getElementById('ws-content'), 'marketplace');
  },

  toggleCompareSupplier(id) {
    if (this.compareSupplierIds.includes(id)) this.compareSupplierIds = this.compareSupplierIds.filter((x) => x !== id);
    else if (this.compareSupplierIds.length >= 5) return UI.toast('الحد الأقصى للمقارنة 5 شركات', true);
    else this.compareSupplierIds.push(id);
    this.render(document.getElementById('ws-content'), 'marketplace');
  },

  async toggleSaveProduct(id, isSaved) {
    try {
      if (isSaved) await TexlinkAPI.del(`/api/v2/marketplace/saved-products/${id}`);
      else await TexlinkAPI.post(`/api/v2/marketplace/saved-products/${id}`);
      UI.toast(isSaved ? 'تم إزالة المنتج من المحفوظات' : 'تم حفظ المنتج');
      this.render(document.getElementById('ws-content'), 'marketplace');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async toggleSaveBusiness(id, isSaved) {
    try {
      if (isSaved) await TexlinkAPI.del(`/api/v2/marketplace/saved-businesses/${id}`);
      else await TexlinkAPI.post(`/api/v2/marketplace/saved-businesses/${id}`);
      UI.toast(isSaved ? 'تم إزالة الشركة من المحفوظات' : 'تم حفظ الشركة');
      this.render(document.getElementById('ws-content'), 'marketplace');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openRelatedModal(itemId, name) {
    try {
      await TexlinkAPI.post(`/api/v2/marketplace/recently-viewed/${itemId}`).catch(() => {});
      const [related, tiers] = await Promise.all([
        TexlinkAPI.get(`/api/v2/marketplace/products/${itemId}/related`),
        TexlinkAPI.get(`/api/v2/wholesale/products/${itemId}/tiers`).catch(() => []),
      ]);
      const tiersHtml = tiers.length
        ? `<h4 style="margin:8px 0;">شرائح أسعار الجملة</h4><ul>${tiers.map((t) => `<li>من ${t.min_qty}${t.max_qty ? ` إلى ${t.max_qty}` : '+'}: <strong>${UI.fmtMoney(t.unit_price)}</strong></li>`).join('')}</ul>`
        : '<p style="font-size:13px;color:#64748b;">لا توجد شرائح أسعار مخصصة لهذا المنتج بعد.</p>';
      const relHtml = related.length
        ? related.map((r) => `<div style="padding:6px 0;border-bottom:1px solid #e2e8f0;"><strong>${UI.esc(r.name)}</strong> — ${UI.fmtMoney(r.reference_price)} (${UI.esc(r.supplier_name || '')})</div>`).join('')
        : UI.emptyState('لا توجد منتجات مشابهة حالياً');
      UI.openModal(`تفاصيل ومنتجات مشابهة: ${name}`, `${tiersHtml}<h4 style="margin:14px 0 8px;">منتجات مشابهة</h4>${relHtml}`);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openCompareProducts() {
    try {
      const res = await TexlinkAPI.get(`/api/v2/marketplace/compare-products?ids=${this.compareProductIds.join(',')}`);
      const items = res.items || [];
      const html = `
        <div style="overflow-x:auto;">
          <table class="table">
            <thead><tr><th>المعيار</th>${items.map((i) => `<th>${UI.esc(i.name)}</th>`).join('')}</tr></thead>
            <tbody>
              <tr><td>المورد</td>${items.map((i) => `<td>${UI.esc(i.supplier_name || '-')}</td>`).join('')}</tr>
              <tr><td>المحافظة</td>${items.map((i) => `<td>${UI.esc(i.supplier_governorate || '-')}</td>`).join('')}</tr>
              <tr><td>السعر المرجعي</td>${items.map((i) => `<td>${UI.fmtMoney(i.reference_price)}</td>`).join('')}</tr>
              <tr><td>الحد الأدنى (MOQ)</td>${items.map((i) => `<td>${i.moq || 1}</td>`).join('')}</tr>
              <tr><td>GSM</td>${items.map((i) => `<td>${i.gsm || '-'}</td>`).join('')}</tr>
              <tr><td>التكوين</td>${items.map((i) => `<td>${UI.esc(i.material_composition || '-')}</td>`).join('')}</tr>
              <tr><td>التوفر</td>${items.map((i) => `<td>${UI.esc(i.stock_status || '-')}</td>`).join('')}</tr>
            </tbody>
          </table>
        </div>
      `;
      UI.openModal('مقارنة المنتجات', html);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openCompareSuppliers() {
    try {
      const res = await TexlinkAPI.get(`/api/v2/marketplace/compare-suppliers?ids=${this.compareSupplierIds.join(',')}`);
      const list = res.suppliers || [];
      const html = `
        <div style="overflow-x:auto;">
          <table class="table">
            <thead><tr><th>المعيار</th>${list.map((s) => `<th>${UI.esc(s.name)}</th>`).join('')}</tr></thead>
            <tbody>
              <tr><td>النوع</td>${list.map((s) => `<td>${UI.orgTypeLabel(s.org_type)}</td>`).join('')}</tr>
              <tr><td>المحافظة</td>${list.map((s) => `<td>${UI.esc(s.governorate || '-')}</td>`).join('')}</tr>
              <tr><td>التوثيق</td>${list.map((s) => `<td>${UI.statusBadge(s.verification_status)}</td>`).join('')}</tr>
              <tr><td>عدد المنتجات</td>${list.map((s) => `<td>${s.products_count || 0}</td>`).join('')}</tr>
              <tr><td>الطاقة اليومية</td>${list.map((s) => `<td>${s.daily_capacity_units || '-'}</td>`).join('')}</tr>
              <tr><td>التقييم</td>${list.map((s) => `<td>${s.rating_avg || 0} (${s.rating_count || 0})</td>`).join('')}</tr>
            </tbody>
          </table>
        </div>
      `;
      UI.openModal('مقارنة الموردين والمصانع', html);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  // ======================== 2. WHOLESALE PRICE TIERS & NEGOTIATION ========================
  async viewWholesale(sub) {
    const [prodRes, rfqs] = await Promise.all([
      TexlinkAPI.get('/api/v2/marketplace/search?limit=50'),
      TexlinkAPI.get('/api/rfqs').catch(() => []),
    ]);
    const items = prodRes.items || [];
    const opts = items.map((p) => `<option value="${p.id}">${UI.esc(p.name)} — ${UI.fmtMoney(p.reference_price)}</option>`).join('');
    const rfqRows = (Array.isArray(rfqs) ? rfqs : rfqs.items || []);

    sub.innerHTML = `
      <div class="grid-2" style="gap:16px;margin-bottom:16px;">
        <div class="panel">
          <div class="panel-header"><span class="panel-title">حاسبة سعر الجملة حسب الكمية وشرائح التسعير</span></div>
          <div class="panel-body">
            <label class="label">اختر المنتج</label>
            <select class="input" id="v2-tier-prod" style="margin-bottom:10px;">${opts}</select>
            <div style="display:flex;gap:8px;align-items:end;margin-bottom:10px;">
              <div style="flex:1;">
                <label class="label">الكمية المطلوبة</label>
                <input class="input" id="v2-tier-qty" type="number" min="1" value="100" />
              </div>
              <button type="button" class="btn btn-primary btn-sm" onclick="TexlinkV2.calcPriceForQty()">احسب السعر</button>
              <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkV2.loadPriceTiers()">عرض الشرائح</button>
            </div>
            <div id="v2-tier-result"></div>
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><span class="panel-title">إضافة شريحة تسعير جملة (للمورد / المالك / الإدارة)</span></div>
          <div class="panel-body">
            <form id="v2-add-tier-form" style="display:grid;gap:8px;">
              <label class="label">المنتج</label>
              <select class="input" name="item_id">${opts}</select>
              <div class="grid-3" style="gap:8px;">
                <div><label class="label">من كمية</label><input class="input" name="min_qty" type="number" min="1" required /></div>
                <div><label class="label">إلى كمية (اختياري)</label><input class="input" name="max_qty" type="number" min="1" /></div>
                <div><label class="label">سعر الوحدة (ج.م)</label><input class="input" name="unit_price" type="number" min="0.01" step="0.01" required /></div>
              </div>
              <button type="submit" class="btn btn-dark btn-sm">حفظ الشريحة</button>
            </form>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header"><span class="panel-title">التفاوض على عروض الأسعار (RFQs / Quotations)</span></div>
        <div class="panel-body">
          ${rfqRows.length ? rfqRows.map((r) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid #e2e8f0;gap:8px;flex-wrap:wrap;">
              <div><strong>${UI.esc(r.title || r.rfq_number || `RFQ #${r.id}`)}</strong> ${UI.statusBadge(r.status)}
                <div style="font-size:12px;color:#64748b;">الكمية: ${r.quantity || '-'}</div>
              </div>
              <button type="button" class="btn btn-primary btn-sm" onclick="TexlinkV2.openRfqNegotiations(${r.id})">عرض العروض والتفاوض</button>
            </div>`).join('') : UI.emptyState('لا توجد طلبات عروض أسعار (RFQ) متاحة لحسابك حالياً')}
        </div>
      </div>
    `;

    document.getElementById('v2-add-tier-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const itemId = fd.get('item_id');
      const body = {
        min_qty: Number(fd.get('min_qty')),
        max_qty: fd.get('max_qty') ? Number(fd.get('max_qty')) : null,
        unit_price: Number(fd.get('unit_price')),
      };
      try {
        await TexlinkAPI.post(`/api/v2/wholesale/products/${itemId}/tiers`, body);
        UI.toast('تم حفظ شريحة التسعير بنجاح');
        document.getElementById('v2-tier-prod').value = itemId;
        this.loadPriceTiers();
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
  },

  async loadPriceTiers() {
    const itemId = document.getElementById('v2-tier-prod').value;
    if (!itemId) return;
    try {
      const tiers = await TexlinkAPI.get(`/api/v2/wholesale/products/${itemId}/tiers`);
      document.getElementById('v2-tier-result').innerHTML = tiers.length
        ? `<table class="table"><thead><tr><th>من</th><th>إلى</th><th>سعر الوحدة</th></tr></thead><tbody>${tiers.map((t) => `<tr><td>${t.min_qty}</td><td>${t.max_qty ?? 'فأكثر'}</td><td><strong>${UI.fmtMoney(t.unit_price)}</strong></td></tr>`).join('')}</tbody></table>`
        : UI.emptyState('لا توجد شرائح مخصصة لهذا المنتج');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async calcPriceForQty() {
    const itemId = document.getElementById('v2-tier-prod').value;
    const qty = Number(document.getElementById('v2-tier-qty').value || 1);
    if (!itemId) return;
    try {
      const r = await TexlinkAPI.get(`/api/v2/wholesale/products/${itemId}/price-for-qty?qty=${qty}`);
      document.getElementById('v2-tier-result').innerHTML = `
        <div class="panel" style="background:#f8fafc;padding:10px;border-radius:8px;">
          <div>سعر الوحدة للكمية (${r.qty}): <strong>${UI.fmtMoney(r.unit_price)}</strong></div>
          <div>الإجمالي: <strong>${UI.fmtMoney(r.total_price)}</strong></div>
          <div style="font-size:12px;color:#64748b;">${r.tier_applied ? `تم تطبيق شريحة (${r.tier_applied.min_qty}+)` : 'تم تطبيق السعر المرجعي الأساسي'}</div>
        </div>
      `;
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openRfqNegotiations(rfqId) {
    try {
      const rfq = await TexlinkAPI.get(`/api/rfqs/${rfqId}`);
      const quotes = rfq.quotations || [];
      if (!quotes.length) return UI.openModal('عروض الأسعار', UI.emptyState('لا توجد عروض أسعار مقدمة على هذا الطلب بعد'));
      const html = quotes
        .map(
          (q) => `
          <div class="panel" style="margin-bottom:10px;">
            <div class="panel-body">
              <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
                <strong>${UI.esc(q.quote_number || `عرض #${q.id}`)} — ${UI.esc(q.supplier_name || '')}</strong>
                <span class="badge badge-gold">${UI.fmtMoney(q.unit_price)} / وحدة</span>
              </div>
              <div style="font-size:12px;color:#64748b;margin:4px 0;">الإجمالي: ${UI.fmtMoney(q.total_price)} • مدة التنفيذ: ${q.lead_time_days || '-'} يوم ${q.expires_at ? `• صالح حتى: ${UI.esc(q.expires_at)}` : ''}</div>
              <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkV2.openQuoteThread(${q.id})">فتح سجل التفاوض</button>
            </div>
          </div>`
        )
        .join('');
      UI.openModal(`عروض أسعار RFQ #${rfqId}`, html);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openQuoteThread(quoteId) {
    try {
      const list = await TexlinkAPI.get(`/api/v2/wholesale/quotations/${quoteId}/negotiations`);
      const myOrgId = App.user ? App.user.active_org_id : null;
      const isAdmin = App.user && App.user.platform_role === 'admin';
      const rowsHtml = list.length
        ? list
            .map(
              (n) => `
              <div style="padding:8px;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:8px;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                  <strong>${UI.esc(n.sender_org_name)}</strong>
                  ${UI.statusBadge(n.status)}
                </div>
                <div style="font-size:13px;">السعر المقترح: <strong>${UI.fmtMoney(n.proposed_unit_price)}</strong> ${n.proposed_lead_time_days ? `• المدة: ${n.proposed_lead_time_days} يوم` : ''}</div>
                ${n.message ? `<div style="font-size:12px;color:#475569;">${UI.esc(n.message)}</div>` : ''}
                ${
                  n.status === 'pending' && (isAdmin || n.sender_org_id !== myOrgId)
                    ? `<div style="display:flex;gap:6px;margin-top:6px;">
                         <button type="button" class="btn btn-primary btn-sm" onclick="TexlinkV2.respondNegotiation(${n.id}, 'accepted', ${quoteId})">قبول وتحديث السعر</button>
                         <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkV2.respondNegotiation(${n.id}, 'rejected', ${quoteId})">رفض</button>
                       </div>`
                    : ''
                }
              </div>`
            )
            .join('')
        : UI.emptyState('لا توجد عروض تفاوض بعد');

      UI.openModal(
        `التفاوض على العرض #${quoteId}`,
        `
          <div style="max-height:280px;overflow-y:auto;margin-bottom:12px;">${rowsHtml}</div>
          <form id="v2-neg-form" style="display:grid;gap:8px;border-top:1px solid #e2e8f0;padding-top:10px;">
            <div class="grid-2" style="gap:8px;">
              <div><label class="label">السعر المقترح للوحدة (ج.م)</label><input class="input" name="proposed_unit_price" type="number" min="0.01" step="0.01" required /></div>
              <div><label class="label">مدة التنفيذ بالأيام (اختياري)</label><input class="input" name="proposed_lead_time_days" type="number" min="1" max="365" /></div>
            </div>
            <input class="input" name="message" placeholder="ملاحظة أو شروط العرض المضاد..." />
            <button type="submit" class="btn btn-primary btn-sm">إرسال عرض تفاوض</button>
          </form>
        `
      );
      document.getElementById('v2-neg-form').onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await TexlinkAPI.post(`/api/v2/wholesale/quotations/${quoteId}/negotiate`, {
            proposed_unit_price: Number(fd.get('proposed_unit_price')),
            proposed_lead_time_days: fd.get('proposed_lead_time_days') ? Number(fd.get('proposed_lead_time_days')) : null,
            message: fd.get('message') || '',
          });
          UI.toast('تم إرسال عرض التفاوض');
          this.openQuoteThread(quoteId);
        } catch (err) {
          UI.toast(err.message, true);
        }
      };
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async respondNegotiation(negId, status, quoteId) {
    try {
      await TexlinkAPI.put(`/api/v2/wholesale/negotiations/${negId}/respond`, { status });
      UI.toast(status === 'accepted' ? 'تم قبول التفاوض وتحديث عرض السعر' : 'تم رفض العرض');
      this.openQuoteThread(quoteId);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  // ======================== 3. VERIFICATION REQUESTS ========================
  async viewVerification(sub) {
    const isAdmin = App.user && App.user.platform_role === 'admin';
    if (isAdmin) {
      const reqs = await TexlinkAPI.get('/api/v2/verification/admin/requests');
      sub.innerHTML = `
        <div class="panel">
          <div class="panel-header"><span class="panel-title">طلبات توثيق الشركات قيد المراجعة</span><span class="badge badge-gold">${reqs.length} طلب</span></div>
          <div class="panel-body">
            ${
              reqs.length
                ? reqs
                    .map(
                      (r) => `
                    <div style="border-bottom:1px solid #e2e8f0;padding:10px 0;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
                      <div>
                        <strong>${UI.esc(r.org_name)}</strong> (${UI.orgTypeLabel(r.org_type)}) ${UI.statusBadge(r.status)}
                        <div style="font-size:12px;color:#475569;">${UI.esc(r.notes || 'بدون ملاحظات')} • المستندات: ${(r.document_ids || []).join(', ') || 'لا يوجد'}</div>
                      </div>
                      <div style="display:flex;gap:6px;">
                        <button type="button" class="btn btn-primary btn-sm" onclick="TexlinkV2.reviewVerification(${r.id}, 'approved')">اعتماد</button>
                        <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkV2.reviewVerification(${r.id}, 'under_review')">قيد الفحص</button>
                        <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkV2.reviewVerification(${r.id}, 'rejected')">رفض</button>
                      </div>
                    </div>`
                    )
                    .join('')
                : UI.emptyState('لا توجد طلبات توثيق حالياً')
            }
          </div>
        </div>
      `;
      return;
    }

    const mine = await TexlinkAPI.get('/api/v2/verification/requests/mine');
    sub.innerHTML = `
      <div class="grid-2" style="gap:16px;">
        <div class="panel">
          <div class="panel-header"><span class="panel-title">تقديم طلب توثيق الشركة الرسمي</span></div>
          <div class="panel-body">
            <form id="v2-ver-form" style="display:grid;gap:10px;">
              <div>
                <label class="label">ملاحظات ومعلومات السجل / البطاقة الضريبية</label>
                <textarea class="input" name="notes" rows="4" placeholder="اذكر بيانات المنشأة وأرقام المستندات المرفوعة..." required></textarea>
              </div>
              <div>
                <label class="label">أرقام المستندات المرفوعة (مفصولة بفاصلة، اختياري)</label>
                <input class="input" name="document_ids" placeholder="مثال: 1, 2" />
              </div>
              <button type="submit" class="btn btn-primary btn-sm">إرسال للمراجعة الإدارية</button>
            </form>
          </div>
        </div>
        <div class="panel">
          <div class="panel-header"><span class="panel-title">طلباتي السابقة</span></div>
          <div class="panel-body">
            ${
              mine.length
                ? mine
                    .map(
                      (r) => `<div style="border-bottom:1px solid #e2e8f0;padding:8px 0;">
                        <div>${UI.statusBadge(r.status)} <span style="font-size:12px;color:#64748b;">#${r.id}</span></div>
                        <div style="font-size:13px;">${UI.esc(r.notes || '')}</div>
                        ${r.review_notes ? `<div style="font-size:12px;color:#C8A24A;">رد الإدارة: ${UI.esc(r.review_notes)}</div>` : ''}
                      </div>`
                    )
                    .join('')
                : UI.emptyState('لم تقدّم أي طلب توثيق بعد')
            }
          </div>
        </div>
      </div>
    `;

    document.getElementById('v2-ver-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const docIds = String(fd.get('document_ids') || '')
        .split(',')
        .map((x) => Number(x.trim()))
        .filter((n) => Number.isInteger(n) && n > 0);
      try {
        await TexlinkAPI.post('/api/v2/verification/requests', { notes: fd.get('notes'), document_ids: docIds });
        UI.toast('تم إرسال طلب توثيق الشركة بنجاح');
        this.render(document.getElementById('ws-content'), 'verification');
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
  },

  async reviewVerification(reqId, decision) {
    try {
      await TexlinkAPI.put(`/api/v2/verification/admin/requests/${reqId}/review`, {
        decision,
        review_notes: decision === 'approved' ? 'تمت المراجعة والاعتماد' : decision === 'rejected' ? 'يرجى استكمال المستندات' : 'جاري فحص المستندات',
      });
      UI.toast('تم تحديث قرار التوثيق');
      this.render(document.getElementById('ws-content'), 'verification');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  // ======================== 4. ORDER MESSAGING ========================
  async viewMessaging(sub) {
    const ordersRes = await TexlinkAPI.get('/api/orders').catch(() => []);
    const orders = Array.isArray(ordersRes) ? ordersRes : ordersRes.items || [];
    if (!orders.length) {
      sub.innerHTML = `<div class="panel"><div class="panel-body">${UI.emptyState('لا توجد طلبات متاحة للمراسلة حالياً')}</div></div>`;
      return;
    }
    const opts = orders.map((o) => `<option value="${o.id}">${UI.esc(o.order_number || `طلب #${o.id}`)} — ${UI.esc(o.status || '')}</option>`).join('');
    sub.innerHTML = `
      <div class="panel">
        <div class="panel-header" style="flex-wrap:wrap;gap:8px;">
          <span class="panel-title">محادثات الطلبات المعزولة (RLS)</span>
          <select class="input" id="v2-msg-order" style="max-width:280px;" onchange="TexlinkV2.loadOrderMessages(this.value)">${opts}</select>
        </div>
        <div class="panel-body">
          <div id="v2-msg-list" style="max-height:320px;overflow-y:auto;margin-bottom:12px;"></div>
          <form id="v2-msg-form" style="display:flex;gap:8px;">
            <input class="input" name="message" placeholder="اكتب رسالتك داخل الطلب..." required style="flex:1;" />
            <button type="submit" class="btn btn-primary btn-sm">إرسال</button>
          </form>
        </div>
      </div>
    `;
    const firstId = orders[0].id;
    await this.loadOrderMessages(firstId);
    document.getElementById('v2-msg-form').onsubmit = async (e) => {
      e.preventDefault();
      const orderId = document.getElementById('v2-msg-order').value;
      const fd = new FormData(e.target);
      try {
        await TexlinkAPI.post(`/api/v2/communication/orders/${orderId}/messages`, { message: fd.get('message') });
        e.target.reset();
        await this.loadOrderMessages(orderId);
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
  },

  async loadOrderMessages(orderId) {
    const listEl = document.getElementById('v2-msg-list');
    if (!listEl) return;
    listEl.innerHTML = UI.loading('جاري تحميل الرسائل...');
    try {
      const msgs = await TexlinkAPI.get(`/api/v2/communication/orders/${orderId}/messages`);
      listEl.innerHTML = msgs.length
        ? msgs
            .map(
              (m) => `
              <div style="padding:8px 10px;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:8px;background:${m.sender_user_id === App.user.id ? '#f8fafc' : '#fff'};">
                <div style="display:flex;justify-content:space-between;font-size:12px;color:#64748b;">
                  <strong>${UI.esc(m.sender_name)} ${m.sender_org_name ? `(${UI.esc(m.sender_org_name)})` : ''}</strong>
                  <span>${UI.esc(m.created_at || '')}</span>
                </div>
                <div style="margin-top:4px;font-size:14px;">${UI.esc(m.message)}</div>
              </div>`
            )
            .join('')
        : UI.emptyState('لا توجد رسائل في هذا الطلب بعد — ابدأ المحادثة الآن');
    } catch (err) {
      listEl.innerHTML = UI.errorState(err.message);
    }
  },

  async openOrderChatModal(orderId) {
    UI.openModal(`محادثة الطلب #${orderId}`, `
      <div id="v2-msg-list" style="max-height:320px;overflow-y:auto;margin-bottom:12px;">${UI.loading('جاري تحميل الرسائل...')}</div>
      <form id="v2-modal-msg-form" style="display:flex;gap:8px;">
        <input class="input" name="message" placeholder="اكتب رسالتك داخل الطلب..." required style="flex:1;" />
        <button type="submit" class="btn btn-primary btn-sm">إرسال</button>
      </form>
    `);
    await this.loadOrderMessages(orderId);
    const form = document.getElementById('v2-modal-msg-form');
    if (form) {
      form.onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await TexlinkAPI.post(`/api/v2/communication/orders/${orderId}/messages`, { message: fd.get('message') });
          e.target.reset();
          await this.loadOrderMessages(orderId);
        } catch (err) {
          UI.toast(err.message, true);
        }
      };
    }
  },

  // ======================== 5. NOTIFICATION PREFS & WHATSAPP STATUS ========================
  async viewPreferences(sub) {
    const [prefs, wa] = await Promise.all([
      TexlinkAPI.get('/api/v2/communication/preferences'),
      TexlinkAPI.get('/api/v2/communication/whatsapp/status'),
    ]);
    const check = (name, label, val) => `
      <label style="display:flex;align-items:center;gap:8px;padding:6px 0;font-size:14px;cursor:pointer;">
        <input type="checkbox" name="${name}" ${val ? 'checked' : ''} /> ${label}
      </label>
    `;
    sub.innerHTML = `
      <div class="grid-2" style="gap:16px;">
        <div class="panel">
          <div class="panel-header"><span class="panel-title">تفضيلات الإشعارات</span></div>
          <div class="panel-body">
            <form id="v2-prefs-form">
              ${check('email_enabled', 'تفعيل إشعارات البريد الإلكتروني', prefs.email_enabled)}
              ${check('order_updates', 'تحديثات حالة الطلبات', prefs.order_updates)}
              ${check('quote_updates', 'تحديثات عروض الأسعار والتفاوض', prefs.quote_updates)}
              ${check('inquiry_updates', 'الاستفسارات وطلبات التعاون', prefs.inquiry_updates)}
              ${check('message_updates', 'رسائل محادثات الطلبات', prefs.message_updates)}
              ${check('whatsapp_enabled', 'إشعارات WhatsApp Business (عند تفعيل الربط الرسمي)', prefs.whatsapp_enabled)}
              <button type="submit" class="btn btn-primary btn-sm" style="margin-top:10px;">حفظ التفضيلات</button>
            </form>
          </div>
        </div>
        <div class="panel">
          <div class="panel-header"><span class="panel-title">حالة تكامل WhatsApp Business API</span></div>
          <div class="panel-body">
            <div style="margin-bottom:10px;">
              الحالة: ${wa.enabled && wa.configured ? '<span class="badge badge-success">مفعّل</span>' : '<span class="badge badge-warning">غير مفعّل</span>'}
            </div>
            <p style="font-size:13px;color:#475569;">${UI.esc(wa.notice || wa.note || wa.reason || 'التكامل غير مفعّل حتى يتم تزويد بيانات الاعتماد الرسمية في متغيرات البيئة.')}</p>
            <div style="font-size:12px;color:#64748b;margin-top:8px;">
              <div>• configured: <code>${String(!!wa.configured)}</code></div>
              <div>• enabled: <code>${String(!!wa.enabled)}</code></div>
            </div>
          </div>
        </div>
      </div>
    `;

    document.getElementById('v2-prefs-form').onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target;
      try {
        await TexlinkAPI.put('/api/v2/communication/preferences', {
          email_enabled: f.email_enabled.checked,
          order_updates: f.order_updates.checked,
          quote_updates: f.quote_updates.checked,
          inquiry_updates: f.inquiry_updates.checked,
          message_updates: f.message_updates.checked,
          whatsapp_enabled: f.whatsapp_enabled.checked,
        });
        UI.toast('تم حفظ تفضيلات الإشعارات بنجاح');
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
  },

  // ======================== 6. MONETIZATION FOUNDATION (DISABLED) ========================
  async viewMonetization(sub) {
    const isAdmin = App.user && App.user.platform_role === 'admin';
    const [plansRes, mine, orgs] = await Promise.all([
      TexlinkAPI.get('/api/v2/monetization/plans'),
      TexlinkAPI.get('/api/v2/monetization/subscription/mine').catch(() => ({ subscription: null, billing_active: false })),
      isAdmin ? TexlinkAPI.get('/api/public/directory').catch(() => []) : Promise.resolve([]),
    ]);
    const plans = plansRes.plans || [];
    sub.innerHTML = `
      <div class="panel" style="margin-bottom:16px;border-color:#C8A24A;">
        <div class="panel-body">
          <strong>تنويه شفاف:</strong> ${UI.esc(plansRes.notice || 'الفوترة والخصم التلقائي غير مفعّلين حالياً.')}
          <span class="badge badge-warning" style="margin-right:8px;">billing_active: false</span>
        </div>
      </div>
      <div class="grid-3" style="gap:16px;margin-bottom:16px;">
        ${plans
          .map(
            (p) => `
            <div class="panel">
              <div class="panel-header"><span class="panel-title">${UI.esc(p.name_ar)}</span><span class="badge badge-neutral">قالب غير مفعّل</span></div>
              <div class="panel-body">
                <div style="font-size:20px;font-weight:700;margin-bottom:8px;">${UI.fmtMoney(p.monthly_price_egp)} <span style="font-size:12px;color:#64748b;">/ شهرياً (استرشادي)</span></div>
                <div style="font-size:12px;color:#475569;margin-bottom:8px;">حد المنتجات: ${p.max_products} • مميز: ${p.featured_slots} • عمولة: ${p.commission_rate}%</div>
                <ul style="font-size:13px;padding-right:18px;">${(p.features || []).map((f) => `<li>${UI.esc(f)}</li>`).join('')}</ul>
              </div>
            </div>`
          )
          .join('')}
      </div>
      <div class="panel" style="margin-bottom:${isAdmin ? '16px' : '0'};">
        <div class="panel-header"><span class="panel-title">حالة باقة المنشأة الحالية</span></div>
        <div class="panel-body">
          ${
            mine.subscription
              ? `<strong>${UI.esc(mine.subscription.name_ar)}</strong> ${UI.statusBadge(mine.subscription.status)} — <span style="font-size:12px;color:#64748b;">الفوترة التلقائية معطّلة</span>`
              : UI.emptyState('لا توجد باقة مسندة لهذه المنشأة حالياً (النظام يعمل بدون رسوم مفعّلة)')
          }
        </div>
      </div>
      ${
        isAdmin && orgs.length
          ? `<div class="panel">
               <div class="panel-header"><span class="panel-title">إدارة وتعيين قوالب الباقات للشركات (للإدارة فقط — بدون فوترة)</span></div>
               <div class="panel-body">
                 <form id="v2-sub-assign-form" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;align-items:end;">
                   <div><label class="label">الشركة</label><select class="input" name="org_id">${orgs.map((o) => `<option value="${o.id}">${UI.esc(o.name)}</option>`).join('')}</select></div>
                   <div><label class="label">الباقة</label><select class="input" name="plan_code">${plans.map((p) => `<option value="${UI.esc(p.code)}">${UI.esc(p.name_ar)}</option>`).join('')}</select></div>
                   <div><label class="label">الحالة</label>
                     <select class="input" name="status">
                       <option value="inactive">غير مفعّل</option>
                       <option value="trial">تجريبي</option>
                       <option value="active">نشط (بدون خصم)</option>
                       <option value="expired">منتهي</option>
                       <option value="cancelled">ملغي</option>
                     </select>
                   </div>
                   <div><label class="label">تاريخ الانتهاء (اختياري)</label><input class="input" type="date" name="ends_at" /></div>
                   <div><label class="label">ملاحظات</label><input class="input" name="notes" placeholder="بدون فوترة تلقائية..." /></div>
                   <button type="submit" class="btn btn-dark btn-sm">حفظ الإعداد</button>
                 </form>
               </div>
             </div>`
          : ''
      }
    `;
    const af = document.getElementById('v2-sub-assign-form');
    if (af) {
      af.onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await TexlinkAPI.put(`/api/v2/monetization/admin/subscriptions/${fd.get('org_id')}`, {
            plan_code: fd.get('plan_code'),
            status: fd.get('status'),
            ends_at: fd.get('ends_at') || '',
            notes: fd.get('notes') || '',
          });
          UI.toast('تم حفظ قالب الباقة للشركة (الفوترة التلقائية معطّلة)');
        } catch (err) {
          UI.toast(err.message, true);
        }
      };
    }
  },
};
