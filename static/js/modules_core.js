// TEXLINK 3.0 — Modules: Business Network, Public Profiles & Marketplace Commerce
window.TexlinkModules = window.TexlinkModules || {};

Object.assign(window.TexlinkModules, {
  // ======================= 1. BUSINESS NETWORK & PROFILES =======================
  async viewNetwork(el) {
    el.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header">
          <div>
            <div class="panel-title">شبكة الأعمال والصناعة (Business Network)</div>
            <div style="font-size:12px;color:var(--text-muted);">مصانع الملابس، الغزل والنسيج، الورش، تجار الجملة والتجزئة، الموردون، أصحاب البراندات ومقدمو الخدمات</div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            ${App.user ? `<button class="btn btn-outline btn-sm" onclick="TexlinkModules.openRegisterCompanyModal()">+ تسجيل شركة جديدة</button>` : ''}
            ${App.user?.active_org ? `<button class="btn btn-outline btn-sm" onclick="TexlinkModules.viewCollabInquiries()">طلبات التعاون والاستفسارات</button>` : ''}
            ${App.user?.active_org ? `<button class="btn btn-dark btn-sm" onclick="TexlinkModules.openAddServiceModal()">+ إضافة خدمة</button>` : ''}
            ${App.user?.active_org ? `<button class="btn btn-primary btn-sm" onclick="TexlinkModules.openEditMyProfileModal(${App.user.active_org.org_id})">تعديل ملف شركتي</button>` : ''}
          </div>
        </div>
        <div class="panel-body">
          <div style="display:grid;grid-template-columns:2fr 1fr 1fr auto;gap:10px;align-items:end;">
            <div>
              <label class="label">بحث بالاسم أو التخصص</label>
              <input id="net-q" class="input" placeholder="مثال: هوديز، ميلتون، المحلة..." />
            </div>
            <div>
              <label class="label">نوع النشاط</label>
              <select id="net-type" class="input">
                <option value="">الكل</option>
                <option value="factory">مصانع ملابس</option>
                <option value="supplier">موردو خامات</option>
                <option value="wholesaler">تجار جملة</option>
                <option value="retailer">تجار تجزئة</option>
                <option value="brand">أصحاب براندات</option>
                <option value="service_provider">مقدمو خدمات صناعية</option>
                <option value="carrier">شركات شحن</option>
                <option value="buyer">شركات تجارية</option>
              </select>
            </div>
            <div>
              <label class="label">المحافظة</label>
              <select id="net-gov" class="input">
                <option value="">جميع المحافظات</option>
                <option value="القاهرة">القاهرة</option>
                <option value="الجيزة">الجيزة</option>
                <option value="القليوبية">القليوبية</option>
                <option value="الغربية">الغربية</option>
                <option value="الإسكندرية">الإسكندرية</option>
                <option value="الشرقية">الشرقية</option>
                <option value="بورسعيد">بورسعيد</option>
                <option value="دمياط">دمياط</option>
              </select>
            </div>
            <button class="btn btn-dark" onclick="TexlinkModules.loadNetworkGrid()">بحث وتصفية</button>
          </div>
        </div>
      </div>
      <div id="net-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px;">
        <div class="empty-state">جاري تحميل الشركات...</div>
      </div>
    `;
    await this.loadNetworkGrid();
  },

  async loadNetworkGrid() {
    const q = encodeURIComponent((document.getElementById('net-q')?.value || '').trim());
    const t = encodeURIComponent(document.getElementById('net-type')?.value || '');
    const g = encodeURIComponent(document.getElementById('net-gov')?.value || '');
    const params = [];
    if (q) params.push(`q=${q}`);
    if (t) params.push(`org_type=${t}`);
    if (g) params.push(`governorate=${g}`);
    const grid = document.getElementById('net-grid');
    if (!grid) return;
    try {
      const companies = await TexlinkAPI.get(`/api/network/companies${params.length ? '?' + params.join('&') : ''}`);
      if (!companies.length) {
        grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1;">لا توجد شركات مطابقة للفلاتر الحالية</div>`;
        return;
      }
      grid.innerHTML = companies.map((c) => `
        <div class="panel" style="display:flex;flex-direction:column;justify-content:space-between;">
          <div class="panel-body">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-bottom:8px;">
              <div>
                <h3 style="font-size:15px;margin-bottom:2px;">${UI.esc(c.name)}</h3>
                <div style="font-size:12px;color:var(--gold-600);font-weight:600;">${UI.orgTypeLabel(c.org_type)}</div>
              </div>
              ${UI.statusBadge(c.verification_status)}
            </div>
            <div style="font-size:12px;color:var(--text-muted);margin-bottom:8px;">
              ${UI.esc(c.governorate)}${c.city ? ' - ' + UI.esc(c.city) : ''} • ${UI.esc(c.country || 'مصر')}
              ${c.is_demo ? ' <span class="badge badge-neutral">تجريبي</span>' : ''}
            </div>
            <p style="font-size:13px;color:var(--text-main);margin-bottom:10px;min-height:38px;">${UI.esc((c.description || '').slice(0, 110)) || 'ملف شركة معتمد ضمن شبكة TEXLINK 3.0'}</p>
            <div style="display:flex;gap:6px;flex-wrap:wrap;font-size:11px;margin-bottom:12px;">
              <span class="badge badge-neutral">${c.products_count || 0} منتج</span>
              <span class="badge badge-neutral">${c.services_count || 0} خدمة</span>
              ${c.daily_capacity_units ? `<span class="badge badge-gold">طاقة: ${Number(c.daily_capacity_units).toLocaleString('ar-EG')}/يوم</span>` : ''}
              ${(c.moq || c.min_order_qty) ? `<span class="badge badge-info">MOQ: ${c.moq || c.min_order_qty}</span>` : ''}
            </div>
          </div>
          <div style="padding:10px 16px;border-top:1px solid var(--border);display:flex;gap:8px;background:var(--bg-subtle);">
            <button class="btn btn-dark btn-sm" style="flex:1;" onclick="TexlinkModules.openCompanyProfile(${c.id})">عرض الملف الكامل</button>
            <button class="btn btn-primary btn-sm" onclick="TexlinkModules.openInquireModal(${c.id}, '${UI.esc(c.name).replace(/'/g, '')}')">طلب تعاون</button>
          </div>
        </div>
      `).join('');
    } catch (err) {
      grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1;color:var(--danger);">${UI.esc(err.message)}</div>`;
    }
  },

  async openCompanyProfile(orgId) {
    try {
      const data = await TexlinkAPI.get(`/api/network/companies/${orgId}`);
      const c = data.company;
      const fp = data.factory_profile;
      const productsHtml = data.products.length
        ? `<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px;">
            ${data.products.map((p) => `
              <div style="border:1px solid var(--border);border-radius:8px;padding:10px;">
                <div style="font-weight:700;font-size:13px;">${UI.esc(p.name)}</div>
                <div style="font-size:11px;color:var(--text-muted);">${UI.esc(p.category)} • SKU: ${UI.esc(p.sku)}</div>
                <div style="margin-top:6px;font-weight:700;color:var(--gold-600);">${UI.fmtMoney(p.reference_price)} / ${UI.esc(p.unit)}</div>
                <div style="font-size:11px;color:var(--text-muted);">MOQ: ${p.moq} ${UI.esc(p.unit)}</div>
              </div>
            `).join('')}
          </div>`
        : `<p style="color:var(--text-muted);font-size:13px;">لم تُضف منتجات عامة بعد.</p>`;

      const servicesHtml = data.services.length
        ? data.services.map((s) => `<div style="padding:8px 0;border-bottom:1px solid var(--border);"><strong>${UI.esc(s.service_name)}</strong> <span class="badge badge-neutral">${UI.esc(s.service_type)}</span><div style="font-size:12px;color:var(--text-muted);">${UI.esc(s.pricing_model || '')} • ${UI.esc(s.description || '')}</div></div>`).join('')
        : `<p style="color:var(--text-muted);font-size:13px;">لا توجد خدمات مسجلة.</p>`;

      UI.openModal(c.name, `
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:12px;">
          <div>
            <span class="badge badge-gold">${UI.orgTypeLabel(c.org_type)}</span>
            ${UI.statusBadge(c.verification_status)}
            <span class="badge badge-neutral">العضوية: ${UI.esc(c.membership_status || 'standard')}</span>
          </div>
          <div style="font-weight:700;color:var(--gold-600);">التقييم: ${Number(c.rating_avg || 0).toFixed(1)} ★ (${c.rating_count || 0})</div>
        </div>
        <p style="margin-bottom:12px;">${UI.esc(c.description || '-')}</p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:13px;background:var(--bg-subtle);padding:12px;border-radius:8px;margin-bottom:14px;">
          <div><strong>الموقع:</strong> ${UI.esc(c.governorate)} ${UI.esc(c.city || '')} (${UI.esc(c.country || 'مصر')})</div>
          <div><strong>التخصص:</strong> ${UI.esc(c.specialties || '-')}</div>
          <div><strong>الهاتف:</strong> ${UI.esc(c.phone || '-')}</div>
          <div><strong>البريد:</strong> ${UI.esc(c.email || '-')}</div>
          <div><strong>MOQ:</strong> ${c.moq || fp?.min_order_qty || '-'}</div>
          <div><strong>الطاقة الإنتاجية:</strong> ${fp ? `${fp.daily_capacity_units} وحدة/يوم (${fp.available_capacity_pct}% متاح)` : UI.esc(c.production_capacity_text || 'غير منطبق')}</div>
        </div>
        <h4 style="margin:12px 0 8px;">المنتجات (${data.products.length})</h4>
        ${productsHtml}
        <h4 style="margin:14px 0 8px;">الخدمات (${data.services.length})</h4>
        ${servicesHtml}
        <div style="margin-top:16px;display:flex;gap:8px;justify-content:flex-end;">
          <button class="btn btn-primary" onclick="TexlinkModules.openInquireModal(${c.id}, '${UI.esc(c.name).replace(/'/g, '')}')">إرسال طلب تعاون / استفسار</button>
        </div>
      `);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  openInquireModal(orgId, orgName) {
    UI.openModal(`طلب تعاون إلى: ${orgName}`, `
      <form onsubmit="TexlinkModules.submitInquiry(event, ${orgId})">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
          <div><label class="label">الاسم *</label><input name="sender_name" class="input" required value="${UI.esc(App.user?.full_name || '')}" /></div>
          <div><label class="label">البريد الإلكتروني *</label><input name="sender_email" type="email" class="input" required value="${UI.esc(App.user?.email || '')}" /></div>
          <div><label class="label">رقم الهاتف</label><input name="sender_phone" class="input" value="${UI.esc(App.user?.phone || '')}" /></div>
          <div><label class="label">نوع الطلب</label>
            <select name="inquiry_type" class="input">
              <option value="cooperation">طلب تعاون</option>
              <option value="quotation">طلب عرض سعر</option>
              <option value="sample">طلب عينة</option>
              <option value="partnership">شراكة تجارية</option>
              <option value="general">استفسار عام</option>
            </select>
          </div>
        </div>
        <div style="margin-bottom:10px;"><label class="label">عنوان الطلب *</label><input name="subject" class="input" required placeholder="مثال: تصنيع 1000 تيشيرت أوفر سايز" /></div>
        <div style="margin-bottom:14px;"><label class="label">التفاصيل *</label><textarea name="message" class="input" rows="4" required placeholder="اكتب المواصفات، الكميات، أو مقترح التعاون..."></textarea></div>
        <button type="submit" class="btn btn-primary" style="width:100%;">إرسال طلب التعاون</button>
      </form>
    `);
  },

  async submitInquiry(e, orgId) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target).entries());
    try {
      const res = await TexlinkAPI.post(`/api/network/companies/${orgId}/inquire`, body);
      UI.toast(res.message);
      UI.closeModal();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openEditMyProfileModal(orgId) {
    try {
      const data = await TexlinkAPI.get(`/api/network/companies/${orgId}`);
      const c = data.company;
      UI.openModal('تعديل ملف الشركة العام', `
        <form onsubmit="TexlinkModules.saveMyProfile(event, ${orgId})">
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
            <div><label class="label">الاسم التجاري</label><input name="name" class="input" value="${UI.esc(c.name)}" required /></div>
            <div><label class="label">المحافظة</label><input name="governorate" class="input" value="${UI.esc(c.governorate)}" /></div>
            <div><label class="label">المدينة</label><input name="city" class="input" value="${UI.esc(c.city || '')}" /></div>
            <div><label class="label">الدولة</label><input name="country" class="input" value="${UI.esc(c.country || 'مصر')}" /></div>
            <div><label class="label">الهاتف</label><input name="phone" class="input" value="${UI.esc(c.phone || '')}" /></div>
            <div><label class="label">MOQ (الحد الأدنى للطلب)</label><input name="moq" type="number" min="0" class="input" value="${c.moq || 0}" /></div>
            <div><label class="label">الموقع الإلكتروني</label><input name="website" class="input" value="${UI.esc(c.website || '')}" /></div>
            <div><label class="label">الطاقة الإنتاجية</label><input name="production_capacity_text" class="input" value="${UI.esc(c.production_capacity_text || '')}" placeholder="مثال: 2000 قطعة/يوم" /></div>
          </div>
          <div style="margin-bottom:10px;"><label class="label">التخصصات</label><input name="specialties" class="input" value="${UI.esc(c.specialties || '')}" /></div>
          <div style="margin-bottom:12px;"><label class="label">وصف النشاط</label><textarea name="description" class="input" rows="3">${UI.esc(c.description || '')}</textarea></div>
          <button type="submit" class="btn btn-primary" style="width:100%;">حفظ التعديلات</button>
        </form>
        <hr style="margin:16px 0;border:none;border-top:1px solid var(--border);" />
        <h4 style="margin-bottom:8px;">رفع صورة أو ملف لملف الشركة</h4>
        <form onsubmit="TexlinkModules.uploadCompanyMedia(event, ${orgId})" style="display:flex;gap:8px;align-items:center;">
          <input type="file" name="file" class="input" required accept=".png,.jpg,.jpeg,.webp,.pdf" />
          <button type="submit" class="btn btn-dark btn-sm">رفع</button>
        </form>
      `);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async saveMyProfile(e, orgId) {
    e.preventDefault();
    const raw = Object.fromEntries(new FormData(e.target).entries());
    raw.moq = Number(raw.moq || 0);
    try {
      const res = await TexlinkAPI.put(`/api/network/companies/${orgId}/profile`, raw);
      UI.toast(res.message);
      UI.closeModal();
      this.loadNetworkGrid();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async uploadCompanyMedia(e, orgId) {
    e.preventDefault();
    const fd = new FormData(e.target);
    fd.append('entity_type', 'company_media');
    fd.append('entity_id', String(orgId));
    fd.append('visibility', 'public');
    try {
      const res = await TexlinkAPI.upload('/api/documents/upload', fd);
      UI.toast(res.message);
      e.target.reset();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async viewCollabInquiries() {
    try {
      const [incoming, sent] = await Promise.all([
        TexlinkAPI.get('/api/network/inquiries?direction=incoming'),
        TexlinkAPI.get('/api/network/inquiries?direction=sent'),
      ]);
      const rows = (list, isIncoming) => list.length
        ? `<table class="table"><thead><tr><th>الرقم</th><th>الجهة / المرسل</th><th>الموضوع</th><th>الحالة</th>${isIncoming ? '<th>إجراء</th>' : ''}</tr></thead><tbody>
            ${list.map((i) => `<tr>
              <td>${UI.esc(i.request_number)}</td>
              <td>${UI.esc(isIncoming ? i.sender_name : i.target_org_name)}</td>
              <td><strong>${UI.esc(i.subject)}</strong><div style="font-size:11px;color:var(--text-muted);">${UI.esc(i.message)}</div></td>
              <td>${UI.statusBadge(i.status)}</td>
              ${isIncoming ? `<td><button class="btn btn-outline btn-sm" onclick="TexlinkModules.updateInquiryStatus(${i.id}, 'accepted')">قبول</button> <button class="btn btn-outline btn-sm" onclick="TexlinkModules.updateInquiryStatus(${i.id}, 'declined')">اعتذار</button></td>` : ''}
            </tr>`).join('')}
          </tbody></table>`
        : `<p style="color:var(--text-muted);font-size:13px;">لا توجد طلبات حالياً.</p>`;
      UI.openModal('طلبات التعاون والاستفسارات', `
        <h4 style="margin-bottom:8px;">الواردة إلى شركتك (${incoming.length})</h4>
        ${rows(incoming, true)}
        <h4 style="margin:16px 0 8px;">المرسلة منك (${sent.length})</h4>
        ${rows(sent, false)}
      `);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async updateInquiryStatus(id, status) {
    try {
      const res = await TexlinkAPI.put(`/api/network/inquiries/${id}`, { status, reply_notes: status === 'accepted' ? 'تم القبول للتواصل' : 'تم الاعتذار حالياً' });
      UI.toast(res.message);
      this.viewCollabInquiries();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  // ======================= 2. MARKETPLACE & COMMERCE =======================
  async viewMarketplace(el) {
    const cats = await TexlinkAPI.get('/api/marketplace/categories?scope=product').catch(() => []);
    const catOpts = cats.map((c) => `<option value="${UI.esc(c.name_ar)}">${UI.esc(c.name_ar)}</option>`).join('');
    el.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header">
          <div>
            <div class="panel-title">سوق المنتجات والطلبات التجارية (Marketplace & Commerce)</div>
            <div style="font-size:12px;color:var(--text-muted);">تصفح الخامات والمنتجات، إنشاء طلبات شراء تجارية موثقة، ومتابعة دورة الطلب من الإنشاء حتى التحصيل</div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            ${App.user ? `<button class="btn btn-outline btn-sm" id="mp-cart-btn" onclick="TexlinkModules.openCartModal()">سلة المشتريات (0)</button>` : ''}
            ${App.user?.active_org ? `<button class="btn btn-dark btn-sm" onclick="TexlinkModules.openAddProductModal()">+ إضافة منتج</button>` : ''}
            ${App.user?.active_org ? `<button class="btn btn-primary btn-sm" onclick="TexlinkModules.openCreateOrderModal()">+ طلب شراء مباشر</button>` : ''}
          </div>
        </div>
        <div class="panel-body">
          <div style="display:grid;grid-template-columns:2fr 1fr 1fr auto;gap:10px;align-items:end;">
            <div><label class="label">بحث في المنتجات</label><input id="mp-q" class="input" placeholder="اسم المنتج، SKU، أو المورد..." /></div>
            <div><label class="label">التصنيف</label><select id="mp-cat" class="input"><option value="">جميع التصنيفات</option>${catOpts}</select></div>
            <div><label class="label">حالة التوفر</label><select id="mp-stock" class="input"><option value="">الكل</option><option value="in_stock">متوفر بالمخزن</option><option value="made_to_order">تصنيع بالطلب</option></select></div>
            <button class="btn btn-dark" onclick="TexlinkModules.loadMarketplaceGrid()">تصفية</button>
          </div>
        </div>
      </div>
      <div id="mp-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:16px;">
        <div class="empty-state">جاري تحميل المنتجات...</div>
      </div>
    `;
    await this.loadMarketplaceGrid();
  },

  async loadMarketplaceGrid() {
    const q = encodeURIComponent((document.getElementById('mp-q')?.value || '').trim());
    const c = encodeURIComponent(document.getElementById('mp-cat')?.value || '');
    const s = encodeURIComponent(document.getElementById('mp-stock')?.value || '');
    const params = [];
    if (q) params.push(`q=${q}`);
    if (c) params.push(`category=${c}`);
    if (s) params.push(`stock_status=${s}`);
    const grid = document.getElementById('mp-grid');
    if (!grid) return;
    try {
      const items = await TexlinkAPI.get(`/api/marketplace/products${params.length ? '?' + params.join('&') : ''}`);
      if (!items.length) {
        grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1;">لا توجد منتجات مطابقة</div>`;
        return;
      }
      grid.innerHTML = items.map((p) => `
        <div class="panel" style="display:flex;flex-direction:column;justify-content:space-between;">
          <div class="panel-body">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
              <span class="badge badge-neutral">${UI.esc(p.category)}</span>
              <span style="font-size:11px;color:var(--text-muted);">SKU: ${UI.esc(p.sku)}</span>
            </div>
            <h3 style="font-size:14px;margin-bottom:4px;">${UI.esc(p.name)}</h3>
            <div style="font-size:12px;color:var(--text-muted);margin-bottom:8px;">المورد: <strong>${UI.esc(p.supplier_name)}</strong> (${UI.esc(p.supplier_governorate)})</div>
            <div style="font-size:18px;font-weight:800;color:var(--gold-600);margin-bottom:6px;">${UI.fmtMoney(p.reference_price)} <span style="font-size:12px;font-weight:500;color:var(--text-muted);">/ ${UI.esc(p.unit)}</span></div>
            <div style="font-size:12px;color:var(--text-muted);">MOQ: ${p.moq} ${UI.esc(p.unit)} • التسليم: ${p.lead_time_days} أيام</div>
            ${p.affiliate_enabled ? `<div style="margin-top:6px;"><span class="badge badge-gold">عمولة تسويق: ${(Number(p.affiliate_commission_rate || 0.03) * 100).toFixed(1)}%</span></div>` : ''}
          </div>
          <div style="padding:10px 14px;border-top:1px solid var(--border);background:var(--bg-subtle);display:flex;gap:6px;flex-wrap:wrap;">
            <button class="btn btn-outline btn-sm" onclick="TexlinkModules.openProductDetail(${p.id})">التفاصيل</button>
            ${App.user ? `<button class="btn btn-dark btn-sm" onclick="TexlinkModules.addToCart(${p.id}, ${p.moq})">+ للسلة</button>` : ''}
            <button class="btn btn-primary btn-sm" style="flex:1;" onclick='TexlinkModules.openCreateOrderModal(${JSON.stringify({ seller_org_id: p.org_id, catalog_item_id: p.id, item_name: p.name, sku: p.sku, unit: p.unit, unit_price: p.reference_price, moq: p.moq, category: p.category })})'>طلب شراء</button>
          </div>
        </div>
      `).join('');
      if (App.user) this.refreshCartBadge();
    } catch (err) {
      grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1;color:var(--danger);">${UI.esc(err.message)}</div>`;
    }
  },

  openAddProductModal() {
    UI.openModal('إضافة منتج جديد للكتالوج', `
      <form onsubmit="TexlinkModules.saveNewProduct(event)">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
          <div><label class="label">كود الصنف (SKU) *</label><input name="sku" class="input" required placeholder="TX-105" /></div>
          <div><label class="label">اسم المنتج *</label><input name="name" class="input" required /></div>
          <div><label class="label">التصنيف *</label><input name="category" class="input" required value="أقمشة شتوية" /></div>
          <div><label class="label">الوحدة</label><input name="unit" class="input" value="كجم" /></div>
          <div><label class="label">السعر المرجعي (ج.م) *</label><input name="reference_price" type="number" step="0.01" min="0" class="input" required /></div>
          <div><label class="label">الحد الأدنى للطلب (MOQ) *</label><input name="moq" type="number" step="1" min="1" class="input" value="50" required /></div>
          <div><label class="label">مدة التوريد (أيام)</label><input name="lead_time_days" type="number" min="1" class="input" value="7" /></div>
          <div><label class="label">حالة التوفر</label><select name="stock_status" class="input"><option value="in_stock">متوفر</option><option value="made_to_order">تصنيع بالطلب</option><option value="low_stock">مخزون منخفض</option></select></div>
        </div>
        <div style="margin-bottom:12px;"><label class="label">وصف ومواصفات</label><textarea name="description" class="input" rows="3"></textarea></div>
        <button type="submit" class="btn btn-primary" style="width:100%;">إضافة المنتج</button>
      </form>
    `);
  },

  async saveNewProduct(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    d.reference_price = Number(d.reference_price);
    d.moq = Number(d.moq);
    d.lead_time_days = Number(d.lead_time_days);
    try {
      const res = await TexlinkAPI.post('/api/orgs/catalog', d);
      UI.toast(res.message);
      UI.closeModal();
      this.loadMarketplaceGrid();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openCreateOrderModal(prefill = null) {
    const companies = await TexlinkAPI.get('/api/network/companies').catch(() => []);
    const sellerOpts = companies.map((c) => `<option value="${c.id}" ${prefill && prefill.seller_org_id === c.id ? 'selected' : ''}>${UI.esc(c.name)} (${UI.orgTypeLabel(c.org_type)})</option>`).join('');
    UI.openModal('إنشاء طلب شراء تجاري جديد', `
      <form onsubmit="TexlinkModules.submitCommercialOrder(event)">
        <input type="hidden" name="catalog_item_id" value="${prefill?.catalog_item_id || ''}" />
        <input type="hidden" name="idempotency_key" value="ord-${Date.now()}-${Math.random().toString(36).slice(2, 7)}" />
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
          <div><label class="label">المورد / المصنع *</label><select name="seller_org_id" class="input" required>${sellerOpts}</select></div>
          <div><label class="label">محافظة التسليم *</label><input name="delivery_governorate" class="input" value="القاهرة" required /></div>
          <div style="grid-column:1/-1;"><label class="label">عنوان الطلب *</label><input name="title" class="input" required value="${UI.esc(prefill ? 'طلب شراء: ' + prefill.item_name : '')}" /></div>
          <div><label class="label">اسم الصنف *</label><input name="item_name" class="input" required value="${UI.esc(prefill?.item_name || '')}" /></div>
          <div><label class="label">الوحدة</label><input name="unit" class="input" value="${UI.esc(prefill?.unit || 'قطعة')}" /></div>
          <div><label class="label">الكمية *</label><input name="quantity" type="number" step="0.01" min="1" class="input" required value="${prefill?.moq || 100}" /></div>
          <div><label class="label">سعر الوحدة (ج.م) *</label><input name="unit_price" type="number" step="0.01" min="0.01" class="input" required value="${prefill?.unit_price || ''}" /></div>
          <div><label class="label">التصنيف</label><input name="category" class="input" value="${UI.esc(prefill?.category || 'ملابس جاهزة')}" /></div>
          <div><label class="label">كود الإحالة / المسوق (اختياري)</label><input name="affiliate_code" class="input" placeholder="مثال: TEX-A1B2C3" /></div>
        </div>
        <div style="margin-bottom:12px;"><label class="label">ملاحظات ومواصفات إضافية</label><textarea name="notes" class="input" rows="2"></textarea></div>
        <button type="submit" class="btn btn-primary" style="width:100%;">إرسال طلب الشراء</button>
      </form>
    `);
  },

  async submitCommercialOrder(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    const payload = {
      seller_org_id: Number(d.seller_org_id),
      title: d.title,
      category: d.category,
      delivery_governorate: d.delivery_governorate,
      affiliate_code: d.affiliate_code || null,
      notes: d.notes || '',
      idempotency_key: d.idempotency_key,
      items: [{
        catalog_item_id: d.catalog_item_id ? Number(d.catalog_item_id) : null,
        item_name: d.item_name,
        unit: d.unit,
        quantity: Number(d.quantity),
        unit_price: Number(d.unit_price),
      }],
    };
    try {
      const res = await TexlinkAPI.post('/api/marketplace/orders', payload);
      UI.toast(`${res.message} — ${res.order_number}`);
      UI.closeModal();
      Workspace.render('orders');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  // --- Company Registration & Industrial Services ---
  openRegisterCompanyModal() {
    UI.openModal('تسجيل شركة أو مصنع جديد', `
      <form onsubmit="TexlinkModules.submitNewCompany(event)">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
          <div><label class="label">الاسم التجاري *</label><input name="name" class="input" required /></div>
          <div><label class="label">نوع النشاط *</label><select name="org_type" class="input">
            <option value="factory">مصنع ملابس</option>
            <option value="supplier">مورد خامات</option>
            <option value="wholesaler">تاجر جملة</option>
            <option value="retailer">تاجر تجزئة</option>
            <option value="brand">صاحب براند</option>
            <option value="service_provider">مقدم خدمة صناعية</option>
            <option value="buyer">شركة تجارية / مشتري</option>
          </select></div>
          <div><label class="label">المحافظة</label><input name="governorate" class="input" value="القاهرة" /></div>
          <div><label class="label">الهاتف</label><input name="phone" class="input" /></div>
        </div>
        <div style="margin-bottom:10px;"><label class="label">التخصصات</label><input name="specialties" class="input" placeholder="مثال: هوديز، جينز، أقمشة قطن..." /></div>
        <div style="margin-bottom:12px;"><label class="label">وصف النشاط</label><textarea name="description" class="input" rows="3"></textarea></div>
        <button type="submit" class="btn btn-primary" style="width:100%;">تسجيل الشركة</button>
      </form>
    `);
  },

  async submitNewCompany(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    try {
      const res = await TexlinkAPI.post('/api/orgs', d);
      UI.toast(res.message);
      UI.closeModal();
      await App.loadUser();
      this.loadNetworkGrid();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  openAddServiceModal() {
    UI.openModal('إضافة خدمة صناعية إلى ملف شركتك', `
      <form onsubmit="TexlinkModules.submitNewService(event)">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
          <div><label class="label">اسم الخدمة *</label><input name="service_name" class="input" required /></div>
          <div><label class="label">نوع الخدمة</label><select name="service_type" class="input">
            <option value="dyeing">صباغة وتجهيز</option>
            <option value="printing">طباعة</option>
            <option value="embroidery">تطريز</option>
            <option value="pattern_making">باترون ومقاسات</option>
            <option value="qc_inspection">فحص جودة (QC)</option>
            <option value="packaging">تعبئة وتغليف</option>
            <option value="shipping">شحن</option>
            <option value="other">أخرى</option>
          </select></div>
          <div><label class="label">المحافظة</label><input name="governorate" class="input" value="القاهرة" /></div>
          <div><label class="label">مدة التنفيذ (أيام)</label><input name="turnaround_days" type="number" min="1" value="3" class="input" /></div>
          <div style="grid-column:1/-1;"><label class="label">نموذج التسعير</label><input name="pricing_model" class="input" placeholder="مثال: بالكيلو أو بالقطعة" /></div>
        </div>
        <div style="margin-bottom:12px;"><label class="label">الوصف</label><textarea name="description" class="input" rows="3"></textarea></div>
        <button type="submit" class="btn btn-primary" style="width:100%;">حفظ الخدمة</button>
      </form>
    `);
  },

  async submitNewService(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    d.turnaround_days = Number(d.turnaround_days || 3);
    try {
      const res = await TexlinkAPI.post('/api/network/services', d);
      UI.toast(res.message);
      UI.closeModal();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  // --- Product Details & Persistent Shopping Cart ---
  async openProductDetail(itemId) {
    try {
      const p = await TexlinkAPI.get(`/api/marketplace/products/${itemId}`);
      UI.openModal(p.name, `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
          <span class="badge badge-gold">${UI.esc(p.category)}</span>
          ${UI.statusBadge(p.supplier_verified)}
        </div>
        <div style="font-size:20px;font-weight:800;color:var(--gold-600);margin-bottom:10px;">${UI.fmtMoney(p.reference_price)} <span style="font-size:12px;color:var(--text-muted);">/ ${UI.esc(p.unit)}</span></div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;background:var(--bg-subtle);padding:12px;border-radius:8px;font-size:13px;margin-bottom:12px;">
          <div><strong>SKU:</strong> ${UI.esc(p.sku)}</div>
          <div><strong>المورد:</strong> ${UI.esc(p.supplier_name)}</div>
          <div><strong>التركيب:</strong> ${UI.esc(p.material_composition || '-')}</div>
          <div><strong>الوزن / العرض:</strong> ${p.gsm || '-'} جم / ${p.width_cm || '-'} سم</div>
          <div><strong>MOQ:</strong> ${p.moq} ${UI.esc(p.unit)}</div>
          <div><strong>التوفر / التسليم:</strong> ${UI.esc(p.stock_status)} (${p.lead_time_days} أيام)</div>
        </div>
        <p style="font-size:13px;margin-bottom:14px;">${UI.esc(p.description || '')}</p>
        <div style="display:flex;gap:8px;">
          ${App.user ? `<button class="btn btn-dark" style="flex:1;" onclick="TexlinkModules.addToCart(${p.id}, ${p.moq});UI.closeModal();">+ إضافة إلى السلة</button>` : ''}
          <button class="btn btn-outline" onclick="TexlinkModules.openCompanyProfile(${p.org_id})">ملف المورد</button>
        </div>
      `);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async refreshCartBadge() {
    try {
      const cart = await TexlinkAPI.get('/api/marketplace/cart');
      const btn = document.getElementById('mp-cart-btn');
      if (btn) btn.textContent = `سلة المشتريات (${cart.count})`;
    } catch (_) {}
  },

  async addToCart(catalogItemId, defaultQty = 1) {
    try {
      const res = await TexlinkAPI.post('/api/marketplace/cart/items', { catalog_item_id: catalogItemId, quantity: Number(defaultQty) });
      UI.toast(res.message);
      this.refreshCartBadge();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openCartModal() {
    try {
      const cart = await TexlinkAPI.get('/api/marketplace/cart');
      if (!cart.items.length) {
        UI.openModal('سلة المشتريات', `<div class="empty-state">سلة المشتريات فارغة حالياً</div>`);
        return;
      }
      const warnHtml = cart.moq_warnings.length
        ? `<div style="background:var(--warning-bg);color:#92400E;padding:8px 12px;border-radius:8px;font-size:12px;margin-bottom:10px;">${cart.moq_warnings.map((w) => `• ${UI.esc(w)}`).join('<br>')}</div>`
        : '';
      UI.openModal(`سلة المشتريات (${cart.count})`, `
        ${warnHtml}
        <table class="table" style="margin-bottom:12px;">
          <thead><tr><th>المنتج</th><th>المورد</th><th>الكمية</th><th>الإجمالي</th><th></th></tr></thead>
          <tbody>
            ${cart.items.map((it) => `<tr>
              <td><strong>${UI.esc(it.name)}</strong><div style="font-size:11px;color:var(--text-muted);">MOQ: ${it.moq} ${UI.esc(it.unit)}</div></td>
              <td>${UI.esc(it.supplier_name)}</td>
              <td>${it.quantity} ${UI.esc(it.unit)}</td>
              <td><strong>${UI.fmtMoney(it.line_total)}</strong></td>
              <td><button class="btn btn-outline btn-sm" style="color:var(--danger);" onclick="TexlinkModules.removeCartItem(${it.cart_item_id})">حذف</button></td>
            </tr>`).join('')}
          </tbody>
        </table>
        <div style="font-size:16px;font-weight:800;text-align:left;margin-bottom:12px;">الإجمالي المقدر: <span style="color:var(--gold-600);">${UI.fmtMoney(cart.grand_total)}</span></div>
        <form onsubmit="TexlinkModules.submitCartCheckout(event)">
          <input type="hidden" name="idempotency_key" value="cart-${Date.now()}-${Math.random().toString(36).slice(2, 6)}" />
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;">
            <div><label class="label">محافظة التسليم *</label><input name="delivery_governorate" class="input" value="القاهرة" required /></div>
            <div><label class="label">كود إحالة (اختياري)</label><input name="affiliate_code" class="input" placeholder="TEX-..." /></div>
          </div>
          <div style="margin-bottom:12px;"><label class="label">عنوان التسليم وملاحظات</label><input name="delivery_address" class="input" /></div>
          <button type="submit" class="btn btn-primary" style="width:100%;">إتمام الطلب وإنشاء أوامر شراء فعلية</button>
        </form>
      `);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async removeCartItem(cartItemId) {
    try {
      await TexlinkAPI.del(`/api/marketplace/cart/items/${cartItemId}`);
      this.refreshCartBadge();
      this.openCartModal();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async submitCartCheckout(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    try {
      const res = await TexlinkAPI.post('/api/marketplace/cart/checkout', {
        delivery_governorate: d.delivery_governorate,
        delivery_address: d.delivery_address || '',
        affiliate_code: d.affiliate_code || null,
        idempotency_key: d.idempotency_key,
      });
      UI.toast(res.message);
      UI.closeModal();
      this.refreshCartBadge();
      Workspace.render('orders');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  // --- 9-Stage Order Workflow Controls (Stage / Deliver / Collect / Cancel / Reject) ---
  async openOrderWorkflowModal(orderId) {
    try {
      const data = await TexlinkAPI.get(`/api/orders/${orderId}`);
      const o = data.order;
      const isAdmin = App.user?.platform_role === 'admin';
      const stages = ['new', 'under_review', 'quotation', 'approved', 'processing', 'shipped', 'delivered', 'collected', 'completed'];
      const stageLabels = {
        new: 'جديد', under_review: 'مراجعة', quotation: 'عرض سعر', approved: 'معتمد',
        processing: 'تجهيز', shipped: 'شحن', delivered: 'تسليم', collected: 'تحصيل', completed: 'مكتمل',
      };
      const curIdx = stages.indexOf(o.commercial_stage || 'new');
      const stepperHtml = stages.map((st, idx) => `
        <span class="badge ${idx < curIdx ? 'badge-success' : idx === curIdx ? 'badge-gold' : 'badge-neutral'}" style="font-size:11px;">${stageLabels[st]}</span>
      `).join(' → ');

      const reasonBanner = (o.cancel_reason || o.reject_reason)
        ? `<div style="background:var(--danger-bg);color:var(--danger);padding:10px;border-radius:8px;margin-bottom:10px;font-size:12px;">
            <strong>${o.reject_reason ? 'سبب الرفض' : 'سبب الإلغاء'}:</strong> ${UI.esc(o.reject_reason || o.cancel_reason)}
          </div>`
        : '';

      UI.openModal(`دورة الطلب: ${o.order_number}`, `
        <div style="margin-bottom:10px;display:flex;gap:6px;flex-wrap:wrap;align-items:center;">${stepperHtml}</div>
        ${reasonBanner}
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;background:var(--bg-subtle);padding:10px;border-radius:8px;font-size:13px;margin-bottom:12px;">
          <div><strong>الإجمالي:</strong> ${UI.fmtMoney(o.total_amount)}</div>
          <div><strong>المحصّل:</strong> ${UI.fmtMoney(o.collected_amount || 0)} (${UI.statusBadge(o.payment_status)})</div>
          <div><strong>المشتري:</strong> ${UI.esc(o.buyer_name)}</div>
          <div><strong>المورد:</strong> ${UI.esc(o.seller_name)}</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
          <select id="owf-stage" class="input" style="max-width:190px;">${stages.map((s) => `<option value="${s}" ${o.commercial_stage === s ? 'selected' : ''}>${stageLabels[s]} (${s})</option>`).join('')}</select>
          <button class="btn btn-dark btn-sm" onclick="TexlinkModules.setCommercialStage(${o.id})">تحديث المرحلة</button>
          <button class="btn btn-outline btn-sm" onclick="TexlinkModules.recordDeliveryPrompt(${o.id})">توثيق التسليم</button>
          ${isAdmin ? `<button class="btn btn-primary btn-sm" onclick="TexlinkModules.recordCollectPrompt(${o.id}, ${o.total_amount})">تسجيل التحصيل</button>` : ''}
        </div>
        <div style="display:flex;gap:8px;margin-bottom:14px;">
          <button class="btn btn-outline btn-sm" style="color:var(--danger);border-color:var(--danger);" onclick="TexlinkModules.cancelOrderPrompt(${o.id})">إلغاء الطلب (بسبب)</button>
          <button class="btn btn-outline btn-sm" style="color:var(--warning);border-color:var(--warning);" onclick="TexlinkModules.rejectOrderPrompt(${o.id})">رفض الطلب (بسبب)</button>
        </div>
        <h4 style="margin-bottom:6px;">سجل الأحداث (${data.events.length})</h4>
        <div style="max-height:180px;overflow-y:auto;font-size:12px;">
          ${data.events.map((ev) => `<div style="padding:6px 0;border-bottom:1px solid var(--border);"><strong>${UI.esc(ev.event_type)}</strong>: ${UI.esc(ev.description)} <span style="color:var(--text-muted);">(${UI.esc((ev.created_at || '').slice(0, 16))})</span></div>`).join('')}
        </div>
      `);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async setCommercialStage(orderId) {
    const commercial_stage = document.getElementById('owf-stage').value;
    try {
      const res = await TexlinkAPI.put(`/api/marketplace/orders/${orderId}/stage`, { commercial_stage });
      UI.toast(res.message);
      this.openOrderWorkflowModal(orderId);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async recordDeliveryPrompt(orderId) {
    const received_by_name = prompt('اسم المستلم:', '');
    if (received_by_name === null) return;
    const delivery_record_notes = prompt('ملاحظات التسليم:', 'تم التسليم ومطابقة الكميات');
    if (!delivery_record_notes) return;
    try {
      const res = await TexlinkAPI.post(`/api/marketplace/orders/${orderId}/deliver`, { received_by_name, delivery_record_notes });
      UI.toast(res.message);
      this.openOrderWorkflowModal(orderId);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async recordCollectPrompt(orderId, totalAmt) {
    const val = prompt('أدخل المبلغ المحصل (ج.م):', String(totalAmt));
    if (!val) return;
    try {
      const res = await TexlinkAPI.post(`/api/marketplace/orders/${orderId}/collect`, { collected_amount: Number(val), mark_completed: true });
      UI.toast(res.message);
      this.openOrderWorkflowModal(orderId);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  cancelOrderPrompt(orderId) {
    UI.openModal('إلغاء الطلب — سبب إلزامي', `
      <form onsubmit="TexlinkModules.submitOrderReason(event, ${orderId}, 'cancel')">
        <div style="margin-bottom:12px;">
          <label class="label">سبب الإلغاء (5 أحرف على الأقل) *</label>
          <textarea name="reason" class="input" rows="3" minlength="5" required placeholder="مثال: تم تأجيل خطة الإنتاج..."></textarea>
        </div>
        <div style="display:flex;gap:8px;justify-content:flex-end;">
          <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkModules.openOrderWorkflowModal(${orderId})">رجوع</button>
          <button type="submit" class="btn btn-dark btn-sm" style="background:var(--danger);">تأكيد الإلغاء</button>
        </div>
      </form>
    `);
  },

  rejectOrderPrompt(orderId) {
    UI.openModal('رفض الطلب — سبب إلزامي', `
      <form onsubmit="TexlinkModules.submitOrderReason(event, ${orderId}, 'reject')">
        <div style="margin-bottom:12px;">
          <label class="label">سبب الرفض (5 أحرف على الأقل) *</label>
          <textarea name="reason" class="input" rows="3" minlength="5" required placeholder="مثال: نفاد الكمية المطلوبة من هذا اللون..."></textarea>
        </div>
        <div style="display:flex;gap:8px;justify-content:flex-end;">
          <button type="button" class="btn btn-outline btn-sm" onclick="TexlinkModules.openOrderWorkflowModal(${orderId})">رجوع</button>
          <button type="submit" class="btn btn-dark btn-sm" style="background:var(--warning);">تأكيد الرفض</button>
        </div>
      </form>
    `);
  },

  async submitOrderReason(e, orderId, action) {
    e.preventDefault();
    const reason = new FormData(e.target).get('reason');
    try {
      const res = await TexlinkAPI.post(`/api/marketplace/orders/${orderId}/${action}`, { reason });
      UI.toast(res.message);
      this.openOrderWorkflowModal(orderId);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },
});
