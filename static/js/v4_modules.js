// TEXLINK 4.0 Ecosystem, Intelligence, Trust, Advertising & Admin Control Views
window.V4Modules = {
  lastAiQuery: '',

  // ---------- 1. Unified Industry Directory (Matches Screenshot 3) ----------
  dirFilter: { q: '', org_type: '', governorate: '', verified_only: false },

  async renderDirectory(box) {
    const qs = new URLSearchParams();
    if (this.dirFilter.q) qs.set('q', this.dirFilter.q);
    if (this.dirFilter.org_type) qs.set('org_type', this.dirFilter.org_type);
    if (this.dirFilter.governorate) qs.set('governorate', this.dirFilter.governorate);
    if (this.dirFilter.verified_only) qs.set('verified_only', 'true');
    const [data, adsRes] = await Promise.all([
      TexlinkAPI.get(`/api/v4/directory?${qs.toString()}`),
      TexlinkAPI.get('/api/v4/ads/serve?placement=directory&limit=1').catch(() => ({ items: [] })),
    ]);
    this._paintDirectory(box, data, adsRes.items || []);
  },

  _paintDirectory(box, data, ads = []) {
    const f = this.dirFilter;
    const catChips = [
      ['', 'الكل'],
      ['factory', 'مصانع ملابس'],
      ['supplier', 'موردو أقمشة'],
      ['service_provider', 'خدمات تطريز وطباعة'],
      ['brand', 'براندات ملابس'],
      ['wholesaler', 'تجارة جملة'],
      ['carrier', 'شحن ولوجيستيات'],
    ];
    const govs = ['', ...((data.governorates && data.governorates.length) ? data.governorates : ['القاهرة', 'الشرقية', 'الإسكندرية', 'الغربية'])];
    const adHtml = ads.map((a) => `<div class="v4-ad-card"><div class="v4-ad-label">راعي الدليل • ${UI.esc(a.org_name || a.title)}</div><strong>${UI.esc(a.headline)}</strong> <button class="btn btn-charcoal btn-sm" style="margin-inline-start:8px;padding:6px 12px;" data-ad-id="${a.id}" data-ad-url="${UI.esc(UI.safeUrl(a.target_url))}" onclick="V4Modules.clickAd(Number(this.dataset.adId), this.dataset.adUrl)">${UI.esc(a.cta_label)}</button></div>`).join('');

    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:10px;">
        <div>
          <h2 style="margin:0;font-size:18px;font-weight:900;">دليل الصناعة الذكي</h2>
          <div style="font-size:11.5px;color:var(--tl-muted);">بحث بالقطاع والمحافظة والتخصص وحالة التوثيق</div>
        </div>
        <button type="button" class="v4-chip ${f.verified_only ? 'gov-active' : ''}" onclick="V4Modules.dirFilter.verified_only=!V4Modules.dirFilter.verified_only;V4Modules.renderDirectory(document.getElementById('v4-content'));">موثق فقط</button>
      </div>

      <form onsubmit="event.preventDefault();V4Modules.dirFilter.q=this.q.value.trim();V4Modules.renderDirectory(document.getElementById('v4-content'));" style="margin-bottom:10px;">
        <input class="input" name="q" value="${UI.esc(f.q)}" placeholder="ابحث باسم المصنع، المدينة، أو القدرة الإنتاجية..." />
      </form>

      <div class="v4-chip-strip">
        ${catChips.map(([val, lbl]) => `<button type="button" class="v4-chip ${f.org_type === val ? 'active' : ''}" onclick="V4Modules.dirFilter.org_type='${val}';V4Modules.renderDirectory(document.getElementById('v4-content'));">${lbl}</button>`).join('')}
      </div>

      <div class="v4-chip-strip" style="padding-top:0;">
        <span style="font-size:11px;font-weight:700;color:var(--tl-muted);flex-shrink:0;">المحافظة:</span>
        ${govs.map((g) => `<button type="button" class="v4-chip subtle ${f.governorate === g ? 'gov-active' : ''}" data-gov="${UI.esc(g)}" onclick="V4Modules.dirFilter.governorate=this.dataset.gov;V4Modules.renderDirectory(document.getElementById('v4-content'));">${g ? UI.esc(g) : 'الكل'}</button>`).join('')}
      </div>

      ${adHtml}

      <div class="v4-grid-2" style="margin-bottom:18px;">
        ${data.companies.map((c) => {
          const caps = (c.specialties || '').split(/[,،]/).map((s) => s.trim()).filter(Boolean).slice(0, 3);
          return `
            <div class="v4-card flat-shadow">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-bottom:6px;">
                <div style="min-width:0;">
                  <div style="font-weight:800;font-size:14.5px;display:flex;align-items:center;gap:4px;">
                    ${UI.esc(c.name)} ${V4Shell.verifiedBadge(c.verification_status === 'verified', '')}
                  </div>
                  <div style="font-size:11.5px;color:var(--tl-muted);">${UI.orgTypeLabel(c.org_type)} • ${UI.esc(c.city ? `${c.city}، ` : '')}${UI.esc(c.governorate)}</div>
                </div>
                ${c.moq ? `<span class="v4-moq-pill">${UI.esc(c.moq)} قطعة / موديل</span>` : ''}
              </div>
              <p style="font-size:12.5px;color:var(--tl-muted);line-height:1.65;margin:6px 0 10px;">${UI.esc((c.description || c.specialties || '').slice(0, 140))}</p>
              ${caps.length ? `<div class="v4-post-tags">${caps.map((cap) => `<span class="v4-tag cap">${UI.esc(cap)}</span>`).join('')}</div>` : ''}
              <div class="v4-dir-card-actions">
                <button type="button" class="btn-charcoal" onclick="V4Shell.go('company', ${c.id})">الملف</button>
                <button type="button" class="btn-lime" data-org-id="${c.id}" data-org-name="${UI.esc(c.name)}" onclick="V4Extra.inquiryModal(Number(this.dataset.orgId), this.dataset.orgName, 'company')">استفسار</button>
                <button type="button" style="background:var(--tl-surface-subtle);color:var(--tl-text);" onclick="V4Social.toggleFollow('org', ${c.id}, this)">${c.is_following ? 'متابَع' : 'متابعة'}</button>
              </div>
            </div>
          `;
        }).join('') || `<div class="v4-card">${UI.emptyState('لا توجد شركات مطابقة للفلاتر المحددة')}</div>`}
      </div>

      ${data.professionals.length ? `
        <h3 style="margin:6px 0 10px;font-size:14.5px;">المحترفون والخبراء (${data.professionals.length})</h3>
        <div class="v4-grid-3">
          ${data.professionals.map((p) => `
            <div class="v4-card flat-shadow">
              <div style="display:flex;gap:10px;align-items:center;margin-bottom:10px;">
                <div class="v4-avatar sm">${V4Shell.initials(p.full_name)}</div>
                <div style="min-width:0;">
                  <div style="font-weight:800;font-size:13px;display:flex;align-items:center;gap:4px;">${UI.esc(p.full_name)} ${V4Shell.verifiedBadge(p.is_verified, '')}</div>
                  <div style="font-size:11px;color:var(--tl-muted);">${UI.esc(p.headline || p.governorate || '')}</div>
                </div>
              </div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">
                <button class="btn btn-charcoal btn-sm" style="padding:8px;" onclick="V4Shell.go('profile', ${p.id})">الملف</button>
                <button class="btn btn-lime btn-sm" style="padding:8px;" onclick="V4Social.connect(${p.id})">تواصل</button>
              </div>
            </div>
          `).join('')}
        </div>
      ` : ''}
    `;
    V4Shell.refreshIcons();
  },

  // ---------- 2. Market Discovery (Products & Services Only — No Deal Execution) ----------
  async renderMarket(box) {
    const [data, services, adsRes] = await Promise.all([
      TexlinkAPI.get('/api/v4/market/discover'),
      TexlinkAPI.get('/api/v4/services').catch(() => []),
      TexlinkAPI.get('/api/v4/ads/serve?placement=market&limit=1').catch(() => ({ items: [] })),
    ]);
    const adHtml = (adsRes.items || []).map((a) => `<div class="v4-ad-card"><div class="v4-ad-label">محتوى مموّل • ${UI.esc(a.org_name || a.title)}</div><strong>${UI.esc(a.headline)}</strong> <button class="btn btn-dark btn-sm" style="margin-inline-start:8px;" data-ad-id="${a.id}" data-ad-url="${UI.esc(UI.safeUrl(a.target_url))}" onclick="V4Modules.clickAd(Number(this.dataset.adId), this.dataset.adUrl)">${UI.esc(a.cta_label)}</button></div>`).join('');
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px;">
        <h2 style="margin:0;">اكتشاف المنتجات والخدمات</h2>
        ${App.user ? `<button class="btn btn-outline btn-sm" onclick="V4Shell.go('inquiries')">استفساراتي</button>` : ''}
      </div>
      ${adHtml}
      <h3>المنتجات والخامات (${data.products.length})</h3>
      <div class="v4-grid-3" style="margin-bottom:20px;">
        ${data.products.map((p) => `
          <div class="v4-card">
            <span class="badge badge-gold">${UI.esc(p.category)}</span>
            <div style="font-weight:800;margin:6px 0 4px;">${UI.esc(p.name)}</div>
            <div style="font-size:12px;color:#64748B;">${UI.esc(p.org_name)} • ${UI.esc(p.governorate)}</div>
            ${p.reference_price ? `<div style="font-size:14.5px;font-weight:800;color:#111315;margin:8px 0;">${UI.fmtMoney(p.reference_price)} / ${UI.esc(p.unit)}</div>` : ''}
            <div style="display:flex;gap:6px;margin-top:8px;">
              <button class="btn btn-primary btn-sm" data-org-id="${p.org_id}" data-org-name="${UI.esc(p.org_name)}" onclick="V4Extra.inquiryModal(Number(this.dataset.orgId), this.dataset.orgName, 'product', ${p.id})">استفسار</button>
              <button class="btn btn-outline btn-sm" onclick="V4Shell.go('company', ${p.org_id})">المورد</button>
            </div>
          </div>
        `).join('') || UI.emptyState('لا توجد منتجات متاحة')}
      </div>
      <h3>الخدمات الصناعية والمساندة (${services.length})</h3>
      <div class="v4-grid-3">
        ${services.map((s) => `
          <div class="v4-card">
            <span class="badge badge-info">${UI.esc(s.service_type)}</span>
            <div style="font-weight:800;margin:6px 0 4px;">${UI.esc(s.service_name)}</div>
            <div style="font-size:12px;color:#64748B;">${UI.esc(s.org_name)} • ${UI.esc(s.governorate)}</div>
            <div style="display:flex;gap:6px;margin-top:8px;">
              <button class="btn btn-primary btn-sm" data-org-id="${s.org_id}" data-org-name="${UI.esc(s.org_name)}" onclick="V4Extra.inquiryModal(Number(this.dataset.orgId), this.dataset.orgName, 'service', ${s.id})">استفسار</button>
              <button class="btn btn-outline btn-sm" onclick="V4Shell.go('company', ${s.org_id})">الشركة</button>
            </div>
          </div>
        `).join('') || UI.emptyState('لا توجد خدمات مسجلة حالياً')}
      </div>
    `;
  },

  // ---------- 3. Professional Groups ----------
  async renderGroups(box, groupId = null) {
    if (groupId) {
      const [g, feed] = await Promise.all([
        TexlinkAPI.get(`/api/v4/groups/${groupId}`),
        TexlinkAPI.get(`/api/v4/social/feed?group_id=${groupId}`),
      ]);
      const joined = g.my_membership && g.my_membership.status === 'active';
      box.innerHTML = `
        <button class="btn btn-outline btn-sm" style="margin-bottom:10px;" onclick="V4Shell.go('groups')">← كل المجموعات</button>
        <div class="v4-card">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
            <div><h2 style="margin:0;">${UI.esc(g.name)}</h2><div style="font-size:12.5px;color:#64748B;">${UI.esc(g.category)} • ${g.members_count} عضو • ${g.posts_count} منشور</div></div>
            ${joined
              ? `<button class="btn btn-outline btn-sm" onclick="V4Modules.leaveGroup(${g.id})">مغادرة</button>`
              : `<button class="btn btn-primary btn-sm" onclick="V4Modules.joinGroup(${g.id})">انضمام للمجموعة</button>`}
          </div>
          <p style="margin-top:10px;font-size:13.5px;color:#334155;">${UI.esc(g.description)}</p>
        </div>
        ${(feed.items || []).map((p) => V4Social.renderPostCard(p)).join('') || `<div class="v4-card">${UI.emptyState('لا توجد منشورات في المجموعة بعد')}</div>`}
      `;
      return;
    }

    const groups = await TexlinkAPI.get('/api/v4/groups');
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px;">
        <h2 style="margin:0;">المجموعات المهنية</h2>
        ${App.user ? `<button class="btn btn-primary btn-sm" onclick="V4Modules.createGroupModal()">+ إنشاء مجموعة</button>` : ''}
      </div>
      <div class="v4-grid-3">
        ${groups.map((g) => `
          <div class="v4-card">
            <span class="badge badge-info">${UI.esc(g.category)}</span>
            <h3 style="margin:8px 0 4px;">${UI.esc(g.name)}</h3>
            <p style="font-size:12.5px;color:#475569;">${UI.esc((g.description || '').slice(0, 110))}</p>
            <div style="font-size:11.5px;color:#64748B;margin:8px 0;">${g.members_count} عضو • ${g.posts_count} منشور</div>
            <div style="display:flex;gap:6px;">
              <button class="btn btn-dark btn-sm" onclick="V4Shell.go('groups', ${g.id})">دخول</button>
              ${g.my_membership ? `<span class="badge badge-success">عضو ✓</span>` : `<button class="btn btn-primary btn-sm" onclick="V4Modules.joinGroup(${g.id})">انضمام</button>`}
            </div>
          </div>
        `).join('') || UI.emptyState('لا توجد مجموعات حالياً')}
      </div>
    `;
  },

  createGroupModal() {
    UI.openModal('إنشاء مجموعة مهنية جديدة', `
      <form id="v4-grp-form">
        <div class="form-field"><label>اسم المجموعة</label><input class="input" name="name" required /></div>
        <div class="form-field"><label>التخصص</label><select class="input" name="category"><option value="manufacturing">التصنيع</option><option value="sourcing">الخامات والأقمشة</option><option value="brands">البراندات</option><option value="quality">الجودة QC</option><option value="logistics">اللوجيستيات</option></select></div>
        <div class="form-field"><label>الخصوصية</label><select class="input" name="privacy"><option value="public">عامة</option><option value="private">خاصة (بموافقة المشرف)</option></select></div>
        <div class="form-field"><label>الوصف</label><textarea class="input" name="description" rows="3"></textarea></div>
        <button class="btn btn-primary" type="submit">إنشاء</button>
      </form>
    `);
    document.getElementById('v4-grp-form').onsubmit = async (e) => {
      e.preventDefault();
      await TexlinkAPI.post('/api/v4/groups', Object.fromEntries(new FormData(e.target).entries()));
      UI.closeModal();
      UI.toast('تم إنشاء المجموعة');
      V4Shell.go('groups');
    };
  },

  async joinGroup(gid) {
    if (!App.user) return V4Shell.openAuth('login');
    const r = await TexlinkAPI.post(`/api/v4/groups/${gid}/join`, {});
    UI.toast(r.message);
    V4Shell.go('groups', gid);
  },

  async leaveGroup(gid) {
    await TexlinkAPI.post(`/api/v4/groups/${gid}/leave`, {});
    UI.toast('تمت مغادرة المجموعة');
    V4Shell.go('groups');
  },

  // ---------- 4. Industry Media ----------
  async renderMedia(box, articleId = null) {
    if (articleId) {
      const a = await TexlinkAPI.get(`/api/v4/media/articles/${articleId}`);
      box.innerHTML = `
        <button class="btn btn-outline btn-sm" style="margin-bottom:10px;" onclick="V4Shell.go('media')">← كل المقالات والتقارير</button>
        <article class="v4-card" style="max-width:860px;">
          <span class="badge badge-gold">${UI.esc(a.category)}</span>
          <h1 style="margin:10px 0 6px;font-size:24px;">${UI.esc(a.title)}</h1>
          <div style="font-size:12.5px;color:#64748B;margin-bottom:16px;">بقلم: ${UI.esc(a.author_name)} • 👁 ${a.views_count} مشاهدة • ❤️ ${a.likes_count} إعجاب</div>
          <div style="font-size:15px;line-height:1.9;white-space:pre-wrap;color:#1E293B;">${UI.esc(a.content)}</div>
          <div style="display:flex;gap:8px;margin-top:16px;">
            <button class="btn btn-primary btn-sm" onclick="V4Modules.toggleArticle(${a.id}, 'like')">❤️ إعجاب (${a.likes_count})</button>
            <button class="btn btn-outline btn-sm" onclick="V4Modules.toggleArticle(${a.id}, 'bookmark')">${a.is_bookmarked ? '★ محفوظ' : '☆ حفظ'}</button>
          </div>
        </article>
      `;
      return;
    }
    const articles = await TexlinkAPI.get('/api/v4/media/articles');
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px;">
        <h2 style="margin:0;">الإعلام الصناعي وتقارير السوق</h2>
        ${App.user ? `<button class="btn btn-primary btn-sm" onclick="V4Modules.createArticleModal()">+ نشر مقال / تقرير</button>` : ''}
      </div>
      <div class="v4-grid-2">
        ${articles.map((a) => `
          <article class="v4-card" style="cursor:pointer;" onclick="V4Shell.go('media', ${a.id})">
            <span class="badge badge-gold">${UI.esc(a.category)}</span> ${a.is_featured ? '<span class="badge badge-success">مميز</span>' : ''}
            <h3 style="margin:8px 0 6px;">${UI.esc(a.title)}</h3>
            <p style="font-size:13px;color:#475569;line-height:1.6;">${UI.esc(a.summary)}</p>
            <div style="font-size:11.5px;color:#64748B;">${UI.esc(a.author_name)} • 👁 ${a.views_count} • ❤️ ${a.likes_count}</div>
          </article>
        `).join('') || UI.emptyState('لا توجد مقالات منشورة')}
      </div>
    `;
  },

  async toggleArticle(id, kind) {
    if (!App.user) return V4Shell.openAuth('login');
    await TexlinkAPI.post(`/api/v4/media/articles/${id}/toggle?kind=${kind}`, {});
    V4Shell.go('media', id);
  },

  createArticleModal() {
    UI.openModal('نشر مقال أو تقرير صناعي', `
      <form id="v4-art-form">
        <div class="form-field"><label>العنوان</label><input class="input" name="title" required /></div>
        <div class="form-field"><label>التصنيف</label><select class="input" name="category"><option value="news">خبر</option><option value="report">تقرير سوق</option><option value="trend">اتجاه صناعي</option><option value="case_study">دراسة حالة</option><option value="interview">حوار</option></select></div>
        <div class="form-field"><label>ملخص قصير</label><input class="input" name="summary" /></div>
        <div class="form-field"><label>المحتوى</label><textarea class="input" name="content" rows="5" required></textarea></div>
        <div class="form-field"><label>وسوم</label><input class="input" name="tags" placeholder="تصدير,أقمشة" /></div>
        <button class="btn btn-primary" type="submit">إرسال</button>
      </form>
    `);
    document.getElementById('v4-art-form').onsubmit = async (e) => {
      e.preventDefault();
      const r = await TexlinkAPI.post('/api/v4/media/articles', Object.fromEntries(new FormData(e.target).entries()));
      UI.closeModal();
      UI.toast(r.message);
      V4Shell.go('media');
    };
  },

  // ---------- 5. TEXLINK Academy ----------
  async renderAcademy(box, courseId = null) {
    if (courseId) {
      const c = await TexlinkAPI.get(`/api/v4/academy/courses/${courseId}`);
      const enr = c.my_enrollment;
      box.innerHTML = `
        <button class="btn btn-outline btn-sm" style="margin-bottom:10px;" onclick="V4Shell.go('academy')">← كل الدورات</button>
        <div class="v4-card">
          <span class="badge badge-info">${UI.esc(c.level)}</span>
          <h2 style="margin:8px 0 4px;">${UI.esc(c.title)}</h2>
          <div style="font-size:12.5px;color:#64748B;">المحاضر: ${UI.esc(c.instructor_name)} • المدة: ${c.duration_minutes} دقيقة • ${c.enrollments_count} متدرب</div>
          <p style="margin-top:10px;font-size:14px;color:#334155;">${UI.esc(c.description || c.summary)}</p>
          ${enr
            ? `<div class="v4-alert ok">التقدم: <strong>${enr.progress_pct}%</strong> ${enr.certificate_code ? `• 🎉 كود الشهادة: <strong>${UI.esc(enr.certificate_code)}</strong>` : ''}</div>`
            : `<button class="btn btn-primary btn-sm" onclick="V4Modules.enroll(${c.id})">التسجيل المجاني في الدورة</button>`}
        </div>
        <h3>الدروس (${c.lessons.length})</h3>
        ${c.lessons.map((l, idx) => `
          <div class="v4-card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;">
              <div><strong>${idx + 1}. ${UI.esc(l.title)}</strong> <span style="font-size:11.5px;color:#64748B;">(${l.duration_minutes} د)</span></div>
              ${l.is_completed
                ? `<span class="badge badge-success">مكتمل ✓</span>`
                : enr ? `<button class="btn btn-primary btn-sm" onclick="V4Modules.completeLesson(${c.id}, ${l.id})">إتمام الدرس</button>` : ''}
            </div>
            <p style="font-size:13.5px;color:#334155;margin-top:8px;line-height:1.7;">${UI.esc(l.content)}</p>
          </div>
        `).join('')}
      `;
      return;
    }
    const courses = await TexlinkAPI.get('/api/v4/academy/courses');
    const certs = App.user ? await TexlinkAPI.get('/api/v4/academy/my-certificates').catch(() => []) : [];
    const earned = certs.filter((c) => c.certificate_code);
    box.innerHTML = `
      <h2 style="margin:0 0 12px;">أكاديمية TEXLINK للتدريب والشهادات</h2>
      ${earned.length ? `<div class="v4-alert ok">شهاداتك المعتمدة (${earned.length}): ${earned.map((c) => `<strong>${UI.esc(c.course_title)} (${UI.esc(c.certificate_code)})</strong>`).join(' • ')}</div>` : ''}
      <div class="v4-grid-2">
        ${courses.map((c) => `
          <div class="v4-card">
            <span class="badge badge-gold">${UI.esc(c.category)}</span> <span class="badge badge-info">${UI.esc(c.level)}</span>
            <h3 style="margin:8px 0 4px;">${UI.esc(c.title)}</h3>
            <p style="font-size:13px;color:#475569;">${UI.esc(c.summary)}</p>
            <div style="font-size:12px;color:#64748B;margin:8px 0;">${c.lessons_count} دروس • ${c.duration_minutes} دقيقة • ${c.enrollments_count} متدرب</div>
            ${c.my_enrollment ? `<div class="v4-alert info" style="padding:6px 10px;">تقدمك: ${c.my_enrollment.progress_pct}%</div>` : ''}
            <button class="btn btn-primary btn-sm" onclick="V4Shell.go('academy', ${c.id})">${c.my_enrollment ? 'متابعة التعلم' : 'عرض الدورة'}</button>
          </div>
        `).join('') || UI.emptyState('لا توجد دورات حالياً')}
      </div>
    `;
  },

  async enroll(courseId) {
    if (!App.user) return V4Shell.openAuth('login');
    await TexlinkAPI.post(`/api/v4/academy/courses/${courseId}/enroll`, {});
    UI.toast('تم التسجيل في الدورة');
    V4Shell.go('academy', courseId);
  },

  async completeLesson(courseId, lessonId) {
    const r = await TexlinkAPI.post(`/api/v4/academy/courses/${courseId}/lessons/${lessonId}/complete`, {});
    UI.toast(r.certificate_code ? `مبروك! صدرت شهادتك: ${r.certificate_code}` : `تم إتمام الدرس (${r.progress_pct}%)`);
    V4Shell.go('academy', courseId);
  },

  // ---------- 6. TEXLINK Intelligence AI Chat (Matches Screenshot 4) ----------
  aiHistory: [
    {
      role: 'assistant',
      text: 'أهلاً بك في TEXLINK Intelligence. اسألني بالعربية أو الإنجليزية عن الموردين، المصانع، الخدمات، أو أخبار الصناعة. جميع النتائج المؤكدة تُجلب مباشرة من قاعدة بيانات الدليل دون اختلاق أي شركة.',
      results: [],
    },
  ],

  async renderAI(box) {
    const chips = [
      'عايز مورد أقمشة قطنية في القاهرة',
      'بدور على مصنع متخصص في الملابس',
      'محتاج خدمات تطريز أو صباغة',
      'ما أهم أخبار صناعة النسيج؟',
    ];
    const renderStream = () => {
      const el = document.getElementById('v4-ai-stream');
      if (!el) return;
      el.innerHTML = this.aiHistory.map((m) => `
        <div class="v4-ai-bubble ${m.role}">
          <div>${UI.esc(m.text)}</div>
          ${m.results && m.results.length ? `
            <div style="margin-top:10px;padding-top:8px;border-top:1px solid var(--tl-border);display:flex;flex-direction:column;gap:6px;">
              <div style="font-size:10.5px;font-weight:800;color:var(--tl-emerald);">● نتائج مؤكدة من قاعدة بيانات TEXLINK (${m.results.length}):</div>
              ${m.results.map((r) => `
                <button type="button" onclick="V4Modules.openDiscoveryResult('${r.type}', ${r.id})"
                  style="width:100%;text-align:start;background:var(--tl-surface-subtle);border:1px solid var(--tl-border);border-radius:12px;padding:9px 11px;cursor:pointer;font-family:inherit;color:var(--tl-text);">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                    <strong style="font-size:12.5px;">${UI.esc(r.title)} ${V4Shell.verifiedBadge(r.verified, '')}</strong>
                    <span class="v4-score-pill">${r.score}%</span>
                  </div>
                  <div style="font-size:11px;color:var(--tl-muted);margin-top:2px;">${UI.esc(r.subtitle)}</div>
                </button>
              `).join('')}
            </div>
          ` : ''}
        </div>
      `).join('');
      window.scrollTo(0, document.body.scrollHeight);
      V4Shell.refreshIcons();
    };

    box.innerHTML = `
      <div class="v4-ai-wrap" style="max-width:680px;margin:0 auto;">
        <div class="v4-ai-header">
          <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;">
            <span class="v4-avatar" style="width:40px;height:40px;border-radius:12px;"><i data-lucide="bot" style="width:20px;height:20px;"></i></span>
            <div>
              <div style="font-weight:900;font-size:14.5px;line-height:1.2;">TEXLINK Intelligence</div>
              <div style="font-size:11.5px;font-weight:700;color:var(--tl-emerald);">بحث طبيعي مرتبط بقاعدة البيانات فقط</div>
            </div>
          </div>
          <div class="v4-chip-strip" style="padding:0;">
            ${chips.map((c) => `<button type="button" class="v4-chip subtle" style="border:1px solid var(--tl-border);background:var(--tl-surface-subtle);font-size:11.5px;padding:6px 12px;" data-query="${UI.esc(c)}" onclick="V4Modules.sendAiQuery(this.dataset.query)">${UI.esc(c)}</button>`).join('')}
          </div>
        </div>
        <div class="v4-ai-stream" id="v4-ai-stream"></div>
      </div>
      <div class="v4-ai-input-bar">
        <form class="v4-ai-input-inner" onsubmit="event.preventDefault();V4Modules.sendAiQuery(this.q.value);this.q.value='';">
          <input name="q" value="${UI.esc(this.lastAiQuery || '')}" placeholder="اسأل عن مورد، مصنع، أو خدمة..." autocomplete="off" />
          <button type="submit" class="v4-ai-submit">بحث</button>
        </form>
      </div>
    `;
    renderStream();
    if (this.lastAiQuery) {
      const q = this.lastAiQuery;
      this.lastAiQuery = '';
      this.sendAiQuery(q);
    }
    V4Shell.refreshIcons();
  },

  async sendAiQuery(query) {
    const q = (query || '').trim();
    if (!q || q.length < 2) return;
    this.aiHistory.push({ role: 'user', text: q, results: [] });
    const stream = document.getElementById('v4-ai-stream');
    if (stream) {
      stream.innerHTML += `<div class="v4-ai-bubble user">${UI.esc(q)}</div>`;
      stream.innerHTML += `<div class="v4-ai-bubble assistant" id="ai-thinking">جاري البحث في قاعدة بيانات TEXLINK...</div>`;
    }
    try {
      const res = await TexlinkAPI.get(`/api/v4/ai/discover?q=${encodeURIComponent(q)}&scope=all`);
      const reply = res.total > 0
        ? `وجدت ${res.total} نتيجة مؤكدة داخل قاعدة بيانات TEXLINK تطابق طلبك (${res.intent_detected}):`
        : 'لم أجد نتائج مطابقة تماماً داخل قاعدة البيانات الحالية (ولا أقوم باختلاق أي شركات أو موردين غير مسجلين).';
      this.aiHistory.push({ role: 'assistant', text: reply, results: (res.results || []).slice(0, 8) });
    } catch (err) {
      this.aiHistory.push({ role: 'assistant', text: err.message || 'تعذر تنفيذ البحث حالياً.', results: [] });
    }
    const content = document.getElementById('v4-content');
    if (content && V4Shell.activeView === 'ai') this.renderAI(content);
  },

  openDiscoveryResult(type, id) {
    if (type === 'company') V4Shell.go('company', id);
    else if (type === 'professional') V4Shell.go('profile', id);
    else if (type === 'group') V4Shell.go('groups', id);
    else if (type === 'article') V4Shell.go('media', id);
    else if (type === 'course') V4Shell.go('academy', id);
    else V4Shell.go('market');
  },

  // ---------- 7. Verification Center ----------
  async renderVerification(box) {
    const mine = await TexlinkAPI.get('/api/v4/verification/mine');
    box.innerHTML = `
      <h2 style="margin:0 0 12px;">مركز التوثيق والثقة</h2>
      <div class="v4-grid-2">
        <div class="v4-card">
          <h3>تقديم طلب توثيق جديد</h3>
          <form id="v4-ver-form">
            <div class="form-field"><label>نوع التوثيق</label>
              <select class="input" name="subject_type">
                <option value="user">توثيق حسابي الشخصي</option>
                ${App.user.active_org ? `<option value="org">توثيق منشأتي: ${UI.esc(App.user.active_org.org_name)}</option>` : ''}
              </select>
            </div>
            <div class="form-field"><label>الفئة</label><select class="input" name="tier"><option value="standard">قياسي</option><option value="business">أعمال</option><option value="enterprise">مؤسسي</option></select></div>
            <div class="form-field"><label>ملاحظات ومستندات الإثبات (رقم سجل تجاري / بطاقة ضريبية / خبرة)</label><textarea class="input" name="notes" rows="3" required></textarea></div>
            <button class="btn btn-primary btn-sm" type="submit">إرسال طلب التوثيق</button>
          </form>
        </div>
        <div class="v4-card">
          <h3>طلباتي السابقة (${mine.length})</h3>
          ${mine.map((r) => `<div style="padding:8px 0;border-bottom:1px solid #F1F5F9;"><strong>#${r.id} • ${r.subject_type === 'org' ? 'منشأة' : 'حساب شخصي'}</strong> ${UI.statusBadge(r.status)}<div style="font-size:12px;color:#64748B;">${UI.esc(r.notes)} ${r.reviewer_notes ? `<br/>ملاحظة الإدارة: ${UI.esc(r.reviewer_notes)}` : ''}</div></div>`).join('') || UI.emptyState('لا توجد طلبات توثيق سابقة')}
        </div>
      </div>
    `;
    document.getElementById('v4-ver-form').onsubmit = async (e) => {
      e.preventDefault();
      try {
        const res = await TexlinkAPI.post('/api/v4/verification/requests', Object.fromEntries(new FormData(e.target).entries()));
        UI.toast(res.message);
        V4Shell.go('verification');
      } catch (err) { UI.toast(err.message, true); }
    };
  },

  // ---------- 8. Advertising System ----------
  async renderAds(box) {
    const ads = await TexlinkAPI.get('/api/v4/ads/mine');
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
        <h2 style="margin:0;">إدارة الحملات الإعلانية</h2>
        <button class="btn btn-primary btn-sm" onclick="V4Modules.createAdModal()">+ حملة جديدة</button>
      </div>
      <div class="v4-alert warn">ملاحظة شفافة: فوترة الإعلانات تتم مباشرة خارج المنصة حالياً (لا توجد بوابة دفع إلكترونية مفعّلة).</div>
      <div class="v4-grid-2">
        ${ads.map((a) => `
          <div class="v4-card">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>${UI.esc(a.title)}</strong>
              ${UI.statusBadge(a.status)}
            </div>
            <div style="font-size:13px;margin:6px 0;">${UI.esc(a.headline)}</div>
            <div style="font-size:12px;color:#64748B;">المكان: ${UI.esc(a.placement)} • ظهور: ${a.impressions_count} • نقرات: ${a.clicks_count} • CTR: ${a.ctr_pct}%</div>
          </div>
        `).join('') || UI.emptyState('لا توجد حملات إعلانية بعد')}
      </div>
    `;
  },

  createAdModal() {
    UI.openModal('إنشاء حملة إعلانية جديدة', `
      <form id="v4-ad-form">
        <div class="form-field"><label>اسم الحملة</label><input class="input" name="title" required /></div>
        <div class="form-field"><label>العنوان الإعلاني</label><input class="input" name="headline" required /></div>
        <div class="form-field"><label>النص المختصر</label><textarea class="input" name="body_text" rows="2"></textarea></div>
        <div class="form-grid">
          <div class="form-field"><label>موضع الظهور</label><select class="input" name="placement"><option value="feed">الشبكة الرئيسية</option><option value="directory">الدليل الصناعي</option><option value="market">سوق B2B</option></select></div>
          <div class="form-field"><label>الميزانية التقديرية (ج.م)</label><input class="input" type="number" name="budget_egp" min="0" value="1000" /></div>
        </div>
        <div class="form-field"><label>رابط الوجهة (اختياري)</label><input class="input" name="target_url" placeholder="https://..." /></div>
        <button class="btn btn-primary" type="submit">إرسال الحملة</button>
      </form>
    `);
    document.getElementById('v4-ad-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.budget_egp = Number(fd.budget_egp || 0);
      const r = await TexlinkAPI.post('/api/v4/ads', fd);
      UI.closeModal();
      UI.toast(r.message);
      V4Shell.go('ads');
    };
  },

  async clickAd(campaignId, url) {
    await TexlinkAPI.post(`/api/v4/ads/${campaignId}/click`, {}).catch(() => {});
    if (url && (url.startsWith('https://') || url.startsWith('http://'))) window.open(url, '_blank', 'noopener');
    else V4Shell.go('market');
  },

  // ---------- 9. My Analytics ----------
  async renderMyAnalytics(box) {
    const a = await TexlinkAPI.get('/api/v4/analytics/me');
    box.innerHTML = `
      <h2 style="margin:0 0 12px;">تحليلات حسابي ونشاطي</h2>
      <div class="v4-kpi-row">
        <div class="v4-kpi-card gold"><div class="k">المنشورات</div><div class="v">${a.posts_count}</div></div>
        <div class="v4-kpi-card"><div class="k">الإعجابات</div><div class="v">${a.total_likes}</div></div>
        <div class="v4-kpi-card"><div class="k">التعليقات</div><div class="v">${a.total_comments}</div></div>
        <div class="v4-kpi-card"><div class="k">المشاركات</div><div class="v">${a.total_shares}</div></div>
        <div class="v4-kpi-card"><div class="k">الاتصالات</div><div class="v">${a.connections_count}</div></div>
        <div class="v4-kpi-card"><div class="k">المتابعون</div><div class="v">${a.followers_count}</div></div>
        <div class="v4-kpi-card"><div class="k">الشهادات</div><div class="v">${a.certificates_count}</div></div>
        <div class="v4-kpi-card"><div class="k">ظهور الإعلانات</div><div class="v">${a.ad_impressions}</div></div>
      </div>
    `;
  },

  // ---------- 10. TEXLINK 4.0 Independent Admin Control Center ----------
  async renderAdmin(box, userSearch = '') {
    const [ov, vers, ads, reps, users, articles, mfgOrders] = await Promise.all([
      TexlinkAPI.get('/api/v4/admin/overview'),
      TexlinkAPI.get('/api/v4/verification/admin/requests'),
      TexlinkAPI.get('/api/v4/ads/mine'),
      TexlinkAPI.get('/api/v4/admin/reports').catch(() => []),
      TexlinkAPI.get(`/api/v4/admin/users${userSearch ? `?q=${encodeURIComponent(userSearch)}` : ''}`).catch(() => []),
      TexlinkAPI.get('/api/v4/media/articles?include_all=true').catch(() => []),
      TexlinkAPI.get('/api/institutional/service-requests?business_unit=manufacturing_ops').catch(() => []),
    ]);
    const pendingArts = (articles || []).filter((a) => a.status === 'pending_review');
    const ordersList = Array.isArray(mfgOrders) ? mfgOrders : [];
    const m = ov.metrics;
    const h = ov.system_health;
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
        <h2 style="margin:0;">TEXLINK CONTROL — لوحة الإدارة المستقلة</h2>
      </div>
      ${h.db_ephemeral_warning ? `<div class="v4-alert warn">تحذير: قاعدة البيانات تعمل على قرص مؤقت (/tmp). يُرجى ربط PostgreSQL دائم للإنتاج الفعلي.</div>` : `<div class="v4-alert ok">حالة النظام: ${UI.esc(h.env)} • قاعدة البيانات: ${UI.esc(h.db_path)} • مستقلة 100% ✓</div>`}
      <div class="v4-kpi-row">
        <div class="v4-kpi-card emerald"><div class="k">المستخدمون</div><div class="v">${m.users_total} (${m.users_verified} موثق)</div></div>
        <div class="v4-kpi-card"><div class="k">الشركات</div><div class="v">${m.organizations_total}</div></div>
        <div class="v4-kpi-card"><div class="k">المنشورات</div><div class="v">${m.posts_published}</div></div>
        <div class="v4-kpi-card"><div class="k">الاتصالات</div><div class="v">${m.connections_accepted}</div></div>
        <div class="v4-kpi-card"><div class="k">الرسائل</div><div class="v">${m.messages_total}</div></div>
        <div class="v4-kpi-card"><div class="k">المجموعات</div><div class="v">${m.groups_active}</div></div>
        <div class="v4-kpi-card"><div class="k">الدورات / الشهادات</div><div class="v">${m.academy_courses} / ${m.academy_certificates}</div></div>
        <div class="v4-kpi-card"><div class="k">بلاغات مفتوحة</div><div class="v">${reps.filter((r) => r.status === 'pending').length}</div></div>
      </div>
      <div class="v4-card flat-shadow">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
          <h3 style="margin:0;">طلبات التصنيع الواردة (خاص بالإدارة فقط) (${ordersList.length})</h3>
          <button class="btn btn-outline btn-sm" onclick="V4Shell.go('growth_admin','dashboard')">إحصائيات التحويل</button>
        </div>
        ${ordersList.map((ord) => `
          <div style="padding:10px 0;border-bottom:1px solid var(--tl-border);">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
              <strong>${UI.esc(ord.request_number)} — ${UI.esc(ord.title)}</strong>
              <div style="display:flex;gap:6px;align-items:center;">
                ${ord.ab_variant ? `<span class="badge badge-info">Variant ${UI.esc(ord.ab_variant)}</span>` : ''}
                ${UI.statusBadge(ord.status)}
              </div>
            </div>
            <div style="font-size:12px;color:var(--tl-muted);margin-top:4px;line-height:1.6;">
              الكمية: <strong>${UI.esc(ord.quantity ?? '-')} ${UI.esc(ord.unit || 'قطعة')}</strong> •
              التسليم: <strong>${UI.esc(ord.expected_timeline || '-')}</strong> •
              واتساب: <strong dir="ltr">${UI.esc(ord.contact_phone || '-')}</strong> •
              المصدر: ${UI.esc(ord.utm_source || 'direct')}${ord.utm_campaign ? ` / ${UI.esc(ord.utm_campaign)}` : ''} •
              التاريخ: ${UI.esc((ord.created_at || '').slice(0, 16))}
            </div>
            ${ord.specifications ? `<div style="font-size:12px;margin-top:4px;white-space:pre-wrap;color:var(--tl-text);">${UI.esc(ord.specifications)}</div>` : ''}
            <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;">
              ${ord.attachment_url ? `<a class="btn btn-outline btn-sm" href="${UI.esc(ord.attachment_url)}" target="_blank" rel="noopener">عرض المرفق (Admin Only)</a>` : ''}
              <button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/institutional/service-requests/${ord.id}/scope',{status:'under_review',scope_summary:'قيد مراجعة فريق TEXLINK'}).then(()=>V4Shell.go('admin4'))">قيد المراجعة</button>
              <button class="btn btn-primary btn-sm" onclick="TexlinkAPI.put('/api/institutional/service-requests/${ord.id}/scope',{status:'scoped',scope_summary:'تم تأكيد جدية الطلب وجاري الترشيح'}).then(()=>V4Shell.go('admin4'))">تأهيل الطلب</button>
            </div>
          </div>
        `).join('') || UI.emptyState('لا توجد طلبات تصنيع واردة حالياً')}
      </div>
      <div class="v4-card flat-shadow">
        <h3 style="margin:0 0 8px;font-size:13.5px;">ملخص نشاط المنظومة (بيانات قاعدة البيانات الحقيقية)</h3>
        <div style="position:relative;height:210px;"><canvas id="v4AdminMetricsChart"></canvas></div>
      </div>
      <div class="v4-grid-2">
        <div class="v4-card">
          <h3>طلبات التوثيق (${vers.length})</h3>
          ${vers.map((v) => `
            <div style="padding:8px 0;border-bottom:1px solid #F1F5F9;">
              <strong>#${v.id} ${UI.esc(v.subject_type === 'org' ? (v.org_name || 'منشأة') : v.requester_name)}</strong> ${UI.statusBadge(v.status)}
              <div style="font-size:12px;color:#64748B;">${UI.esc(v.notes)}</div>
              ${v.status === 'pending' ? `
                <div style="display:flex;gap:6px;margin-top:6px;">
                  <button class="btn btn-primary btn-sm" onclick="V4Modules.reviewVer(${v.id}, 'approved')">اعتماد</button>
                  <button class="btn btn-outline btn-sm" onclick="V4Modules.reviewVer(${v.id}, 'rejected')">رفض</button>
                </div>` : ''}
            </div>
          `).join('') || UI.emptyState('لا توجد طلبات توثيق')}
        </div>
        <div class="v4-card">
          <h3>البلاغات والإشراف (${reps.length})</h3>
          ${reps.map((r) => `
            <div style="padding:8px 0;border-bottom:1px solid #F1F5F9;">
              <strong>#${r.id} [${UI.esc(r.target_type)} #${r.target_id}]</strong> ${UI.statusBadge(r.status)}
              <div style="font-size:12px;color:#64748B;">${UI.esc(r.reason)} — ${UI.esc(r.reporter_name)}</div>
              ${r.status === 'pending' ? `
                <div style="display:flex;gap:6px;margin-top:6px;">
                  <button class="btn btn-primary btn-sm" onclick="TexlinkAPI.put('/api/v4/admin/reports/${r.id}',{status:'action_taken',hide_target:true}).then(()=>V4Shell.go('admin4'))">إخفاء المحتوى</button>
                  <button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/v4/admin/reports/${r.id}',{status:'dismissed',hide_target:false}).then(()=>V4Shell.go('admin4'))">رفض البلاغ</button>
                </div>` : ''}
            </div>
          `).join('') || UI.emptyState('لا توجد بلاغات')}
        </div>
        <div class="v4-card">
          <h3>إدارة المستخدمين (${users.length})</h3>
          <form style="display:flex;gap:6px;margin-bottom:10px;" onsubmit="event.preventDefault();V4Modules.renderAdmin(document.getElementById('v4-content'), this.q.value.trim());">
            <input class="input" name="q" value="${UI.esc(userSearch)}" placeholder="ابحث بالاسم أو البريد..." />
            <button class="btn btn-primary btn-sm" type="submit">بحث</button>
          </form>
          ${users.slice(0, 30).map((u) => `
            <div style="padding:6px 0;border-bottom:1px solid var(--tl-border);display:flex;justify-content:space-between;align-items:center;gap:8px;">
              <div><strong>${UI.esc(u.full_name)}</strong> ${V4Shell.verifiedBadge(u.is_verified, '')}<div style="font-size:11.5px;color:var(--tl-muted);">${UI.esc(u.email)}</div></div>
              ${u.platform_role !== 'admin' ? `<button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/v4/admin/users/${u.id}/status',{is_active:${u.is_active ? 'false' : 'true'}}).then(()=>V4Shell.go('admin4'))">${u.is_active ? 'تعليق' : 'تفعيل'}</button>` : '<span class="badge badge-info">Admin</span>'}
            </div>
          `).join('')}
        </div>
        <div class="v4-card">
          <h3>مراجعة المقالات المعلّقة (${pendingArts.length})</h3>
          ${pendingArts.map((a) => `
            <div style="padding:8px 0;border-bottom:1px solid var(--tl-border);">
              <strong>${UI.esc(a.title)}</strong>
              <div style="font-size:11.5px;color:var(--tl-muted);">${UI.esc(a.author_name)} • ${UI.esc(a.category)}</div>
              <div style="display:flex;gap:6px;margin-top:6px;">
                <button class="btn btn-primary btn-sm" onclick="TexlinkAPI.put('/api/v4/media/articles/${a.id}/moderate',{status:'published'}).then(()=>V4Shell.go('admin4'))">نشر</button>
                <button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/v4/media/articles/${a.id}/moderate',{status:'rejected'}).then(()=>V4Shell.go('admin4'))">رفض</button>
              </div>
            </div>
          `).join('') || UI.emptyState('لا توجد مقالات بانتظار المراجعة')}
        </div>
        <div class="v4-card">
          <h3>الحملات الإعلانية (${ads.length}) • CTR: ${ov.ads_summary.ctr_pct}%</h3>
          ${ads.map((a) => `
            <div style="padding:8px 0;border-bottom:1px solid #F1F5F9;">
              <strong>${UI.esc(a.title)}</strong> ${UI.statusBadge(a.status)}
              <div style="font-size:12px;color:#64748B;">ظهور: ${a.impressions_count} • نقرات: ${a.clicks_count}</div>
              <div style="display:flex;gap:6px;margin-top:6px;">
                <button class="btn btn-primary btn-sm" onclick="V4Modules.setAdStatus(${a.id}, 'active')">تفعيل</button>
                <button class="btn btn-outline btn-sm" onclick="V4Modules.setAdStatus(${a.id}, 'paused')">إيقاف</button>
              </div>
            </div>
          `).join('') || UI.emptyState('لا توجد حملات')}
        </div>
      </div>
    `;
    const canvas = document.getElementById('v4AdminMetricsChart');
    if (canvas && window.Chart) {
      const isDark = V4Shell.theme === 'dark';
      const txtCol = isDark ? '#98A2B3' : '#5C6574';
      new Chart(canvas, {
        type: 'bar',
        data: {
          labels: ['المستخدمون', 'الشركات', 'المنشورات', 'الاتصالات', 'الرسائل', 'المجموعات', 'الشهادات'],
          datasets: [{
            label: 'إجمالي السجلات الفعلية',
            data: [m.users_total, m.organizations_total, m.posts_published, m.connections_accepted, m.messages_total, m.groups_active, m.academy_certificates],
            backgroundColor: ['#059669', '#B8F135', '#10B981', '#0F172A', '#34D399', '#6EE7B7', '#84CC16'],
            borderRadius: 8,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: txtCol, font: { size: 11, family: 'Cairo' } }, grid: { display: false } },
            y: { beginAtZero: true, ticks: { color: txtCol, precision: 0 }, grid: { color: isDark ? 'rgba(255,255,255,0.06)' : 'rgba(0,0,0,0.05)' } },
          },
        },
      });
    }
    V4Shell.refreshIcons();
  },

  async reviewVer(id, status) {
    await TexlinkAPI.put(`/api/v4/verification/admin/requests/${id}`, { status, reviewer_notes: status === 'approved' ? 'تم التحقق والاعتماد' : 'مرفوض لعدم اكتمال البيانات' });
    UI.toast('تم تحديث طلب التوثيق');
    V4Shell.go('admin4');
  },

  async setAdStatus(id, status) {
    await TexlinkAPI.put(`/api/v4/ads/${id}/status`, { status });
    UI.toast('تم تحديث حالة الحملة');
    V4Shell.go('admin4');
  },
};
