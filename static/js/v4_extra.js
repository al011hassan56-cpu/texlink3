// TEXLINK 4.0 Extended Modules: Events, Unified Search, Notifications, Inquiries, Company Dashboard, Settings, Onboarding, Polls & Reports
window.V4Extra = {
  lastSearchQuery: '',

  // ---------- 1. Events ----------
  async renderEvents(box, eventId = null) {
    if (eventId) {
      const ev = await TexlinkAPI.get(`/api/v4/events/${eventId}`);
      box.innerHTML = `
        <button class="btn btn-outline btn-sm" style="margin-bottom:10px;" onclick="V4Shell.go('events')">← ${V4Shell.t('العودة للفعاليات', 'Back to Events')}</button>
        <div class="v4-card">
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px;">
            <span class="badge badge-info">${UI.esc(ev.event_type)}</span>
            <span class="badge badge-gold">${UI.esc(ev.mode)}</span>
            ${ev.is_featured ? '<span class="badge badge-success">مميز</span>' : ''}
          </div>
          <h1 style="margin:6px 0 8px;">${UI.esc(ev.title)}</h1>
          <div style="font-size:13px;color:var(--tx-muted);margin-bottom:12px;">
            📅 ${UI.esc(ev.start_datetime)} • 📍 ${UI.esc(ev.location || ev.governorate)} • 👥 ${ev.registered_count}/${ev.capacity}
          </div>
          <p style="font-size:14.5px;line-height:1.8;white-space:pre-wrap;">${UI.esc(ev.description)}</p>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px;">
            ${ev.is_registered
              ? `<button class="btn btn-outline btn-sm" onclick="V4Extra.unregisterEvent(${ev.id})">إلغاء التسجيل</button>`
              : `<button class="btn btn-primary btn-sm" onclick="V4Extra.registerEvent(${ev.id})">تأكيد الحضور / التسجيل</button>`}
            ${ev.meeting_url ? `<a class="btn btn-dark btn-sm" href="${UI.esc(ev.meeting_url)}" target="_blank" rel="noopener">رابط البث ↗</a>` : ''}
            <button class="btn btn-outline btn-sm" onclick="V4Extra.reportModal('event', ${ev.id})">إبلاغ</button>
          </div>
        </div>
      `;
      return;
    }

    const events = await TexlinkAPI.get('/api/v4/events');
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px;">
        <h2 style="margin:0;">${V4Shell.t('فعاليات ومعارض الصناعة', 'Industry Events & Exhibitions')}</h2>
        ${App.user ? `<button class="btn btn-primary btn-sm" onclick="V4Extra.createEventModal()">+ إنشاء فعالية</button>` : ''}
      </div>
      <div class="v4-grid-2">
        ${events.map((e) => `
          <div class="v4-card">
            <div style="display:flex;gap:6px;margin-bottom:6px;">
              <span class="badge badge-info">${UI.esc(e.event_type)}</span>
              <span class="badge badge-gold">${UI.esc(e.mode)}</span>
            </div>
            <h3 style="margin:4px 0 6px;">${UI.esc(e.title)}</h3>
            <div style="font-size:12px;color:var(--tx-muted);margin-bottom:8px;">📅 ${UI.esc(e.start_datetime)} • 📍 ${UI.esc(e.location || e.governorate)}</div>
            <p style="font-size:13px;color:#475569;">${UI.esc((e.description || '').slice(0, 120))}</p>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;">
              <span style="font-size:12px;color:var(--tx-muted);">مسجّلون: ${e.registered_count}/${e.capacity}</span>
              <button class="btn btn-primary btn-sm" onclick="V4Shell.go('events', ${e.id})">${e.is_registered ? 'مسجّل ✓' : 'التفاصيل والتسجيل'}</button>
            </div>
          </div>
        `).join('') || UI.emptyState('لا توجد فعاليات قادمة حالياً')}
      </div>
    `;
  },

  createEventModal() {
    UI.openModal('إنشاء فعالية صناعية', `
      <form id="v4-ev-form">
        <div class="form-field"><label>اسم الفعالية</label><input class="input" name="title" required /></div>
        <div class="form-grid">
          <div class="form-field"><label>النوع</label><select class="input" name="event_type"><option value="networking">لقاء تواصل</option><option value="exhibition">معرض</option><option value="workshop">ورشة عمل</option><option value="webinar">ندوة أونلاين</option><option value="training">تدريب</option><option value="conference">مؤتمر</option></select></div>
          <div class="form-field"><label>النمط</label><select class="input" name="mode"><option value="offline">حضوري</option><option value="online">أونلاين</option><option value="hybrid">هجين</option></select></div>
          <div class="form-field"><label>التاريخ والوقت</label><input class="input" name="start_datetime" placeholder="2027-02-15 18:00" required /></div>
          <div class="form-field"><label>المحافظة</label><input class="input" name="governorate" value="القاهرة" /></div>
          <div class="form-field"><label>المكان</label><input class="input" name="location" /></div>
          <div class="form-field"><label>السعة</label><input class="input" type="number" name="capacity" value="100" min="1" /></div>
        </div>
        <div class="form-field"><label>الوصف</label><textarea class="input" name="description" rows="3"></textarea></div>
        <button class="btn btn-primary" type="submit">نشر الفعالية</button>
      </form>
    `);
    document.getElementById('v4-ev-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.capacity = Number(fd.capacity || 100);
      await TexlinkAPI.post('/api/v4/events', fd);
      UI.closeModal();
      UI.toast('تم نشر الفعالية');
      V4Shell.go('events');
    };
  },

  async registerEvent(id) {
    if (!App.user) return V4Shell.openAuth('login');
    const r = await TexlinkAPI.post(`/api/v4/events/${id}/register`, {});
    UI.toast(r.message);
    V4Shell.go('events', id);
  },

  async unregisterEvent(id) {
    await TexlinkAPI.del(`/api/v4/events/${id}/register`);
    UI.toast('تم إلغاء التسجيل');
    V4Shell.go('events', id);
  },

  // ---------- 2. Unified Search ----------
  async renderSearch(box) {
    const q = this.lastSearchQuery || '';
    box.innerHTML = `
      <div class="v4-card">
        <h2 style="margin:0 0 8px;">${V4Shell.t('البحث الموحد في TEXLINK', 'Unified TEXLINK Search')}</h2>
        <form id="v4-usearch-form" style="display:flex;gap:8px;flex-wrap:wrap;">
          <input class="input" name="q" value="${UI.esc(q)}" placeholder="${V4Shell.t('ابحث في الأشخاص، الشركات، المنتجات، الخدمات، المنشورات، الفعاليات...', 'Search people, companies, products, services, posts, events...')}" style="flex:1;min-width:220px;" required />
          <select class="input" name="type" style="width:auto;">
            <option value="all">الكل</option>
            <option value="people">أشخاص</option>
            <option value="companies">شركات</option>
            <option value="products">منتجات</option>
            <option value="services">خدمات</option>
            <option value="posts">منشورات</option>
            <option value="groups">مجموعات</option>
            <option value="articles">مقالات</option>
            <option value="courses">دورات</option>
            <option value="events">فعاليات</option>
          </select>
          <button class="btn btn-primary btn-sm" type="submit">بحث</button>
          <button class="btn btn-outline btn-sm" type="button" onclick="V4Modules.lastAiQuery=document.querySelector('#v4-usearch-form input').value;V4Shell.go('ai')">بحث ذكي AI</button>
        </form>
      </div>
      <div id="v4-usearch-out"></div>
    `;
    const run = async (query, type = 'all') => {
      if (!query) return;
      const outEl = document.getElementById('v4-usearch-out');
      outEl.innerHTML = UI.loading('جاري البحث...');
      const res = await TexlinkAPI.get(`/api/v4/search?q=${encodeURIComponent(query)}&type=${type}`);
      const r = res.results || {};
      const section = (title, items, renderItem) =>
        items && items.length
          ? `<div class="v4-card"><h3 style="margin:0 0 8px;">${title} (${items.length})</h3>${items.map(renderItem).join('')}</div>`
          : '';
      outEl.innerHTML = `
        <div class="v4-alert info">نتائج البحث عن "<strong>${UI.esc(query)}</strong>": <strong>${res.total}</strong> نتيجة</div>
        ${section('الأشخاص', r.people, (p) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;display:flex;justify-content:space-between;"><span><strong>${UI.esc(p.full_name)}</strong> ${V4Shell.verifiedBadge(p.is_verified, '')} — ${UI.esc(p.headline || p.governorate || '')}</span><button class="btn btn-outline btn-sm" onclick="V4Shell.go('profile', ${p.id})">عرض</button></div>`)}
        ${section('الشركات', r.companies, (c) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;display:flex;justify-content:space-between;"><span><strong>${UI.esc(c.name)}</strong> — ${UI.orgTypeLabel(c.org_type)} (${UI.esc(c.governorate)})</span><button class="btn btn-outline btn-sm" onclick="V4Shell.go('company', ${c.id})">عرض</button></div>`)}
        ${section('المنتجات', r.products, (p) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;display:flex;justify-content:space-between;"><span><strong>${UI.esc(p.name)}</strong> — ${UI.esc(p.org_name)}</span><button class="btn btn-outline btn-sm" onclick="V4Shell.go('company', ${p.org_id})">المورد</button></div>`)}
        ${section('الخدمات', r.services, (s) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;display:flex;justify-content:space-between;"><span><strong>${UI.esc(s.service_name)}</strong> — ${UI.esc(s.org_name)}</span><button class="btn btn-outline btn-sm" onclick="V4Shell.go('company', ${s.org_id})">الشركة</button></div>`)}
        ${section('المنشورات', r.posts, (p) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;"><strong>${UI.esc(p.title || '')}</strong> — ${UI.esc((p.content || '').slice(0, 90))}</div>`)}
        ${section('المجموعات', r.groups, (g) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;display:flex;justify-content:space-between;"><span><strong>${UI.esc(g.name)}</strong> (${g.members_count} عضو)</span><button class="btn btn-outline btn-sm" onclick="V4Shell.go('groups', ${g.id})">دخول</button></div>`)}
        ${section('المقالات', r.articles, (a) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;display:flex;justify-content:space-between;"><span><strong>${UI.esc(a.title)}</strong></span><button class="btn btn-outline btn-sm" onclick="V4Shell.go('media', ${a.id})">قراءة</button></div>`)}
        ${section('الدورات', r.courses, (c) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;display:flex;justify-content:space-between;"><span><strong>${UI.esc(c.title)}</strong></span><button class="btn btn-outline btn-sm" onclick="V4Shell.go('academy', ${c.id})">عرض</button></div>`)}
        ${section('الفعاليات', r.events, (e) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;display:flex;justify-content:space-between;"><span><strong>${UI.esc(e.title)}</strong> — ${UI.esc(e.start_datetime)}</span><button class="btn btn-outline btn-sm" onclick="V4Shell.go('events', ${e.id})">عرض</button></div>`)}
        ${res.total === 0 ? `<div class="v4-card">${UI.emptyState('لا توجد نتائج مطابقة. جرّب البحث الذكي (AI Discovery).')}</div>` : ''}
      `;
    };
    document.getElementById('v4-usearch-form').onsubmit = (e) => {
      e.preventDefault();
      this.lastSearchQuery = e.target.q.value.trim();
      run(this.lastSearchQuery, e.target.type.value);
    };
    if (q) run(q, 'all');
  },

  // ---------- 3. Notifications Center ----------
  async renderNotifications(box) {
    const data = await TexlinkAPI.get('/api/notifications');
    const items = data.items || [];
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
        <h2 style="margin:0;">${V4Shell.t('مركز الإشعارات', 'Notifications Center')} (${data.unread_count || 0})</h2>
        ${data.unread_count ? `<button class="btn btn-primary btn-sm" onclick="TexlinkAPI.post('/api/notifications/read-all',{}).then(()=>V4Shell.go('notifications'))">تحديد الكل كمقروء</button>` : ''}
      </div>
      <div class="v4-card">
        ${items.map((n) => `
          <div style="padding:10px;border-bottom:1px solid #F1F5F9;background:${n.is_read ? '#fff' : 'var(--tx-emerald-soft)'};border-radius:8px;margin-bottom:4px;display:flex;justify-content:space-between;gap:10px;align-items:center;">
            <div>
              <strong>${UI.esc(n.title)}</strong>
              <div style="font-size:12.5px;color:#475569;">${UI.esc(n.message)}</div>
              <div style="font-size:11px;color:var(--tx-muted);">${UI.esc((n.created_at || '').slice(0, 16))}</div>
            </div>
            ${!n.is_read ? `<button class="btn btn-outline btn-sm" onclick="TexlinkAPI.post('/api/notifications/${n.id}/read',{}).then(()=>V4Shell.go('notifications'))">مقروء</button>` : ''}
          </div>
        `).join('') || UI.emptyState('لا توجد إشعارات حالياً')}
      </div>
    `;
  },

  // ---------- 4. Business Inquiries (Discovery Only) ----------
  inquiryModal(orgId, orgName, listingType = 'company', listingId = null) {
    if (!App.user) return V4Shell.openAuth('login');
    UI.openModal(`إرسال استفسار أعمال إلى ${orgName}`, `
      <form id="v4-inq-form">
        <div class="form-field"><label>الموضوع</label><input class="input" name="subject" required placeholder="مثال: استفسار عن توفر أقمشة أو خدمات" /></div>
        <div class="form-field"><label>الرسالة</label><textarea class="input" name="message" rows="4" required></textarea></div>
        <div class="form-grid">
          <div class="form-field"><label>بريد التواصل</label><input class="input" name="contact_email" value="${UI.esc(App.user.email || '')}" /></div>
          <div class="form-field"><label>رقم الهاتف</label><input class="input" name="contact_phone" value="${UI.esc(App.user.phone || '')}" /></div>
        </div>
        <button class="btn btn-primary" type="submit">إرسال الاستفسار</button>
      </form>
    `);
    document.getElementById('v4-inq-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.target_org_id = orgId;
      fd.listing_type = listingType;
      if (listingId) fd.listing_id = listingId;
      await TexlinkAPI.post('/api/v4/inquiries', fd);
      UI.closeModal();
      UI.toast('تم إرسال استفسارك بنجاح');
    };
  },

  async renderInquiries(box) {
    const [sent, inbox] = await Promise.all([
      TexlinkAPI.get('/api/v4/inquiries/sent'),
      TexlinkAPI.get('/api/v4/inquiries/inbox'),
    ]);
    box.innerHTML = `
      <h2 style="margin:0 0 12px;">استفسارات الأعمال</h2>
      <div class="v4-grid-2">
        <div class="v4-card">
          <h3>الاستفسارات الواردة لشركتي (${inbox.length})</h3>
          ${inbox.map((i) => `
            <div style="padding:10px 0;border-bottom:1px solid #F1F5F9;">
              <strong>${UI.esc(i.subject)}</strong> ${UI.statusBadge(i.status)}
              <div style="font-size:12px;color:var(--tx-muted);">من: ${UI.esc(i.sender_name)} • ${UI.esc(i.contact_phone || i.contact_email || '')}</div>
              <p style="font-size:13px;margin:4px 0;">${UI.esc(i.message)}</p>
              ${i.reply_text ? `<div class="v4-alert ok" style="padding:6px 10px;">ردك: ${UI.esc(i.reply_text)}</div>` : `<button class="btn btn-primary btn-sm" onclick="V4Extra.replyInquiryModal(${i.id})">رد</button>`}
            </div>
          `).join('') || UI.emptyState('لا توجد استفسارات واردة')}
        </div>
        <div class="v4-card">
          <h3>الاستفسارات المرسلة (${sent.length})</h3>
          ${sent.map((i) => `
            <div style="padding:10px 0;border-bottom:1px solid #F1F5F9;">
              <strong>${UI.esc(i.subject)}</strong> ${UI.statusBadge(i.status)}
              <div style="font-size:12px;color:var(--tx-muted);">إلى: ${UI.esc(i.org_name)}</div>
              <p style="font-size:13px;margin:4px 0;">${UI.esc(i.message)}</p>
              ${i.reply_text ? `<div class="v4-alert ok" style="padding:6px 10px;">رد الشركة: ${UI.esc(i.reply_text)}</div>` : ''}
            </div>
          `).join('') || UI.emptyState('لم ترسل استفسارات بعد')}
        </div>
      </div>
    `;
  },

  replyInquiryModal(id) {
    UI.openModal('الرد على استفسار الأعمال', `
      <form id="v4-inq-reply">
        <div class="form-field"><label>نص الرد</label><textarea class="input" name="reply_text" rows="3" required></textarea></div>
        <button class="btn btn-primary" type="submit">إرسال الرد</button>
      </form>
    `);
    document.getElementById('v4-inq-reply').onsubmit = async (e) => {
      e.preventDefault();
      await TexlinkAPI.put(`/api/v4/inquiries/${id}/reply`, { status: 'replied', reply_text: e.target.reply_text.value });
      UI.closeModal();
      UI.toast('تم إرسال الرد');
      V4Shell.go('inquiries');
    };
  },

  // ---------- 5. Company Dashboard (Identity, Listings, Team & Inquiries Only) ----------
  async renderCompanyDashboard(box) {
    const data = await TexlinkAPI.get('/api/v4/company/dashboard');
    if (!data.has_company) {
      box.innerHTML = `<div class="v4-card">${UI.emptyState('حسابك غير مرتبط بشركة حالياً.')}</div>`;
      return;
    }
    const c = data.company;
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
        <div>
          <h2 style="margin:0;">لوحة الشركة: ${UI.esc(c.name)} ${V4Shell.verifiedBadge(c.verification_status === 'verified', 'شركة موثّقة')}</h2>
          <div style="font-size:12.5px;color:var(--tx-muted);">${UI.orgTypeLabel(c.org_type)} • ${UI.esc(c.governorate)} • ${data.followers_count} متابع</div>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button class="btn btn-primary btn-sm" onclick="V4Extra.addProductModal()">+ إضافة منتج</button>
          <button class="btn btn-dark btn-sm" onclick="V4Extra.addServiceModal()">+ إضافة خدمة</button>
          <button class="btn btn-outline btn-sm" onclick="V4Shell.go('company', ${c.id})">الصفحة العامة</button>
        </div>
      </div>
      <div class="v4-kpi-row">
        <div class="v4-kpi-card emerald"><div class="k">المتابعون</div><div class="v">${data.followers_count}</div></div>
        <div class="v4-kpi-card"><div class="k">المنتجات المعروضة</div><div class="v">${data.products.length}</div></div>
        <div class="v4-kpi-card"><div class="k">الخدمات</div><div class="v">${data.services.length}</div></div>
        <div class="v4-kpi-card"><div class="k">الاستفسارات</div><div class="v">${data.inquiries.length}</div></div>
      </div>
      <div class="v4-grid-2">
        <div class="v4-card"><h3>منتجات الشركة (${data.products.length})</h3>${data.products.map((p) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;"><strong>${UI.esc(p.name)}</strong> — ${UI.esc(p.category)}</div>`).join('') || UI.emptyState('أضف أول منتج لعرضه في الدليل والسوق')}</div>
        <div class="v4-card"><h3>خدمات الشركة (${data.services.length})</h3>${data.services.map((s) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;"><strong>${UI.esc(s.service_name)}</strong> — ${UI.esc(s.service_type)}</div>`).join('') || UI.emptyState('أضف خدماتك المساندة')}</div>
      </div>
      <div class="v4-card">
        <h3>فريق الشركة (${data.members.length})</h3>
        ${data.members.map((m) => `<div style="padding:6px 0;border-bottom:1px solid #F1F5F9;"><strong>${UI.esc(m.full_name)}</strong> (${UI.esc(m.email)}) — <span class="badge badge-info">${UI.esc(m.role)}</span></div>`).join('')}
      </div>
    `;
  },

  addProductModal() {
    UI.openModal('إضافة منتج إلى كتالوج الشركة', `
      <form id="v4-prod-form">
        <div class="form-grid">
          <div class="form-field"><label>كود الصنف (SKU)</label><input class="input" name="sku" required /></div>
          <div class="form-field"><label>اسم المنتج</label><input class="input" name="name" required /></div>
          <div class="form-field"><label>التصنيف</label><input class="input" name="category" value="أقمشة" required /></div>
          <div class="form-field"><label>الوحدة</label><input class="input" name="unit" value="كجم" /></div>
          <div class="form-field"><label>السعر الاسترشادي (اختياري)</label><input class="input" type="number" name="reference_price" value="0" min="0" /></div>
          <div class="form-field"><label>الحد الأدنى MOQ</label><input class="input" type="number" name="moq" value="50" min="1" /></div>
        </div>
        <div class="form-field"><label>الوصف والمواصفات</label><textarea class="input" name="description" rows="2"></textarea></div>
        <button class="btn btn-primary" type="submit">حفظ المنتج</button>
      </form>
    `);
    document.getElementById('v4-prod-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.reference_price = Number(fd.reference_price || 0);
      fd.moq = Number(fd.moq || 1);
      await TexlinkAPI.post('/api/orgs/catalog', fd);
      UI.closeModal();
      UI.toast('تمت إضافة المنتج');
      V4Shell.go('company_dash');
    };
  },

  addServiceModal() {
    UI.openModal('إضافة خدمة صناعية للشركة', `
      <form id="v4-srv-form">
        <div class="form-field"><label>اسم الخدمة</label><input class="input" name="service_name" required /></div>
        <div class="form-grid">
          <div class="form-field"><label>النوع</label><select class="input" name="service_type"><option value="dyeing">صباغة</option><option value="printing">طباعة</option><option value="embroidery">تطريز</option><option value="pattern_making">باترون</option><option value="qc_inspection">فحص جودة QC</option><option value="packaging">تغليف</option><option value="shipping">شحن</option><option value="other">أخرى</option></select></div>
          <div class="form-field"><label>المحافظة</label><input class="input" name="governorate" value="القاهرة" /></div>
        </div>
        <div class="form-field"><label>الوصف</label><textarea class="input" name="description" rows="2"></textarea></div>
        <button class="btn btn-primary" type="submit">حفظ الخدمة</button>
      </form>
    `);
    document.getElementById('v4-srv-form').onsubmit = async (e) => {
      e.preventDefault();
      await TexlinkAPI.post('/api/v4/services', Object.fromEntries(new FormData(e.target).entries()));
      UI.closeModal();
      UI.toast('تمت إضافة الخدمة');
      V4Shell.go('company_dash');
    };
  },

  // ---------- 6. Settings, Privacy & Blocks ----------
  async renderSettings(box) {
    const [prefs, blocks] = await Promise.all([
      TexlinkAPI.get('/api/v4/settings/preferences'),
      TexlinkAPI.get('/api/v4/blocks'),
    ]);
    box.innerHTML = `
      <h2 style="margin:0 0 12px;">الإعدادات والخصوصية والأمان</h2>
      <div class="v4-grid-2">
        <div class="v4-card">
          <h3>تفضيلات الحساب والخصوصية</h3>
          <form id="v4-prefs-form">
            <div class="form-field"><label>اللغة المفضلة</label><select class="input" name="language"><option value="ar" ${prefs.language === 'ar' ? 'selected' : ''}>العربية (RTL)</option><option value="en" ${prefs.language === 'en' ? 'selected' : ''}>English (LTR)</option></select></div>
            <div class="form-field"><label>المظهر الصناعي</label><button type="button" class="btn btn-outline btn-sm" style="width:100%;" onclick="V4Shell.toggleTheme()">${V4Shell.theme === 'light' ? 'فاتح ⇄ التبديل إلى الداكن' : 'داكن ⇄ التبديل إلى الفاتح'}</button></div>
            <div class="form-field"><label>ظهور الملف الشخصي</label><select class="input" name="profile_visibility"><option value="public" ${prefs.profile_visibility === 'public' ? 'selected' : ''}>عام</option><option value="authenticated" ${prefs.profile_visibility === 'authenticated' ? 'selected' : ''}>لأعضاء المنصة فقط</option><option value="private" ${prefs.profile_visibility === 'private' ? 'selected' : ''}>خاص</option></select></div>
            <div class="form-field"><label>من يمكنه مراسلتي</label><select class="input" name="allow_dm_from"><option value="everyone" ${prefs.allow_dm_from === 'everyone' ? 'selected' : ''}>الجميع</option><option value="connections" ${prefs.allow_dm_from === 'connections' ? 'selected' : ''}>الاتصالات المهنية فقط</option></select></div>
            <button class="btn btn-primary btn-sm" type="submit">حفظ الإعدادات</button>
          </form>
          <hr style="margin:16px 0;border:0;border-top:1px solid var(--tx-border);" />
          <h4 style="margin:0 0 8px;">تغيير كلمة المرور</h4>
          <form id="v4-pw-change-form">
            <div class="form-field"><label>كلمة المرور الحالية</label><input class="input" type="password" name="current_password" required /></div>
            <div class="form-field"><label>كلمة المرور الجديدة (8+)</label><input class="input" type="password" name="new_password" minlength="8" required /></div>
            <button class="btn btn-charcoal btn-sm" type="submit">تحديث كلمة المرور</button>
          </form>
          <hr style="margin:16px 0;border:0;border-top:1px solid var(--tx-border);" />
          <button class="btn btn-outline btn-sm" style="color:var(--tx-danger);border-color:#FCA5A5;" onclick="V4Extra.requestDeleteAccount()">طلب حذف الحساب</button>
        </div>
        <div class="v4-card">
          <h3>الحسابات المحظورة (${blocks.length})</h3>
          ${blocks.map((b) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid #F1F5F9;"><span>${UI.esc(b.full_name)}</span><button class="btn btn-outline btn-sm" onclick="TexlinkAPI.del('/api/v4/blocks/${b.blocked_user_id}').then(()=>V4Shell.go('settings'))">إلغاء الحظر</button></div>`).join('') || UI.emptyState('لا توجد حسابات محظورة')}
        </div>
      </div>
    `;
    document.getElementById('v4-prefs-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      await TexlinkAPI.put('/api/v4/settings/preferences', fd);
      V4Shell.setLang(fd.language);
      UI.toast('تم حفظ الإعدادات');
      V4Shell.go('settings');
    };
    const pwForm = document.getElementById('v4-pw-change-form');
    if (pwForm) {
      pwForm.onsubmit = async (e) => {
        e.preventDefault();
        try {
          const fd = Object.fromEntries(new FormData(e.target).entries());
          const res = await TexlinkAPI.post('/api/auth/change-password', fd);
          if (res.access_token) TexlinkAPI.setToken(res.access_token);
          e.target.reset();
          UI.toast(res.message || 'تم تغيير كلمة المرور');
        } catch (err) {
          UI.toast(err.message, true);
        }
      };
    }
  },

  requestDeleteAccount() {
    UI.confirm('طلب حذف الحساب', 'هل أنت متأكد من تقديم طلب لحذف حسابك؟ ستتم مراجعة الطلب من الإدارة.', async () => {
      const r = await TexlinkAPI.post('/api/v4/settings/request-deletion', {});
      UI.toast(r.message);
    }, 'تأكيد الطلب');
  },

  // ---------- 7. Polls, Reports, Onboarding ----------
  createPollModal() {
    UI.openModal('إنشاء استطلاع رأي مهني', `
      <form id="v4-poll-form">
        <div class="form-field"><label>السؤال</label><input class="input" name="question" required placeholder="مثال: ما أبرز تحدي يواجه مصنعك هذا الموسم؟" /></div>
        <div class="form-field"><label>الخيار 1</label><input class="input" name="opt1" required /></div>
        <div class="form-field"><label>الخيار 2</label><input class="input" name="opt2" required /></div>
        <div class="form-field"><label>الخيار 3 (اختياري)</label><input class="input" name="opt3" /></div>
        <div class="form-field"><label>الخيار 4 (اختياري)</label><input class="input" name="opt4" /></div>
        <button class="btn btn-primary" type="submit">نشر الاستطلاع</button>
      </form>
    `);
    document.getElementById('v4-poll-form').onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target;
      const options = [f.opt1.value, f.opt2.value, f.opt3.value, f.opt4.value].filter((x) => x.trim());
      await TexlinkAPI.post('/api/v4/polls', { question: f.question.value, options });
      UI.closeModal();
      UI.toast('تم نشر الاستطلاع');
      V4Shell.go('feed');
    };
  },

  async loadPollIntoPost(postId) {
    const holder = document.getElementById(`poll-box-${postId}`);
    if (!holder) return;
    const data = await TexlinkAPI.get(`/api/v4/social/posts/${postId}/poll`).catch(() => ({ has_poll: false }));
    if (!data.has_poll) return;
    holder.innerHTML = `
      <div class="v4-poll-box">
        <div style="font-weight:700;font-size:13.5px;margin-bottom:8px;">📊 ${UI.esc(data.poll.question)} (${data.poll.total_votes} صوت)</div>
        ${data.options.map((o) => `
          <button type="button" class="v4-poll-opt" onclick="V4Extra.votePoll(${data.poll.id}, ${o.id}, ${postId})">
            <div class="v4-poll-fill" style="width:${data.my_vote_option_id ? o.pct : 0}%;"></div>
            <span>${UI.esc(o.option_text)} ${data.my_vote_option_id === o.id ? '✓' : ''}</span>
            <span><strong>${data.my_vote_option_id ? `${o.pct}%` : ''}</strong></span>
          </button>
        `).join('')}
      </div>
    `;
  },

  async votePoll(pollId, optionId, postId) {
    if (!App.user) return V4Shell.openAuth('login');
    try {
      await TexlinkAPI.post(`/api/v4/polls/${pollId}/vote`, { option_id: optionId });
      UI.toast('تم تسجيل صوتك');
      this.loadPollIntoPost(postId);
    } catch (err) { UI.toast(err.message, true); }
  },

  reportModal(targetType, targetId) {
    if (!App.user) return V4Shell.openAuth('login');
    UI.openModal('إرسال بلاغ لفريق الإشراف', `
      <form id="v4-rep-form">
        <div class="form-field"><label>السبب</label>
          <select class="input" name="reason">
            <option value="محتوى مضلل أو غير صحيح">محتوى مضلل أو غير صحيح</option>
            <option value="رسائل مزعجة (Spam)">رسائل مزعجة (Spam)</option>
            <option value="انتحال شخصية أو شركة">انتحال شخصية أو شركة</option>
            <option value="سلوك غير مهني">سلوك غير مهني</option>
          </select>
        </div>
        <div class="form-field"><label>تفاصيل إضافية</label><textarea class="input" name="details" rows="3"></textarea></div>
        <button class="btn btn-primary" type="submit">إرسال البلاغ</button>
      </form>
    `);
    document.getElementById('v4-rep-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.target_type = targetType;
      fd.target_id = targetId;
      const r = await TexlinkAPI.post('/api/v4/reports', fd);
      UI.closeModal();
      UI.toast(r.message);
    };
  },

  openOnboardingModal() {
    UI.openModal('مرحباً بك في TEXLINK 4.0 — خصص تجربتك', `
      <form id="v4-onb-form">
        <div class="form-field"><label>اختر اهتماماتك الصناعية (اضغط للتحديد)</label>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:6px;">
            ${['التصنيع', 'الأقمشة والخامات', 'البراندات الخاصة', 'الجودة QC', 'التصدير', 'الطباعة والتطريز', 'اللوجيستيات', 'التوظيف والتدريب'].map((t) => `
              <label style="border:1px solid #CBD5E1;border-radius:999px;padding:4px 12px;font-size:12.5px;cursor:pointer;">
                <input type="checkbox" name="interests" value="${t}" /> ${t}
              </label>
            `).join('')}
          </div>
        </div>
        <div class="form-field"><label>اللغة المفضلة</label><select class="input" name="language"><option value="ar">العربية (RTL)</option><option value="en">English (LTR)</option></select></div>
        <button class="btn btn-primary" style="width:100%;" type="submit">حفظ والانتقال إلى الشبكة</button>
      </form>
    `);
    document.getElementById('v4-onb-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const interests = fd.getAll('interests');
      const language = fd.get('language');
      await TexlinkAPI.put('/api/v4/settings/preferences', { interests, language, onboarding_completed: true });
      V4Shell.setLang(language);
      UI.closeModal();
      UI.toast('تم تخصيص حسابك بنجاح');
      V4Shell.go('feed');
    };
  },
};
