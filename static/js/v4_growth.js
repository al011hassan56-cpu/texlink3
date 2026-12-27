// TEXLINK 4.0 Community Seeding, Real Acquisition, Referral & Growth Engine UI
// Strictly ethical: zero fake metrics, zero fake users, zero fake engagement.
window.V4Growth = {
  adminTab: 'dashboard',
  dashboardFilters: { days: 30, account_type: '', source: '', exclude_test: true },

  captureUrlAttribution() {
    try {
      const sp = new URLSearchParams(window.location.search || '');
      const ref = (sp.get('ref') || '').trim().toUpperCase();
      const camp = (sp.get('campaign') || sp.get('utm_campaign') || '').trim();
      const src = (sp.get('utm_source') || sp.get('src') || '').trim();
      if (ref) sessionStorage.setItem('tl_ref_code', ref);
      if (camp) sessionStorage.setItem('tl_campaign_code', camp);
      if (src) sessionStorage.setItem('tl_acq_source', src);
    } catch (_) {}
  },

  getAttributionPayload() {
    const out = {};
    try {
      const ref = sessionStorage.getItem('tl_ref_code');
      const camp = sessionStorage.getItem('tl_campaign_code');
      const src = sessionStorage.getItem('tl_acq_source');
      if (ref) out.referral_code = ref;
      if (camp) out.campaign_code = camp;
      if (src) out.acquisition_source = src;
    } catch (_) {}
    return out;
  },

  clearAttribution() {
    try {
      sessionStorage.removeItem('tl_ref_code');
      sessionStorage.removeItem('tl_campaign_code');
      sessionStorage.removeItem('tl_acq_source');
    } catch (_) {}
  },

  copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(() => UI.toast('تم نسخ الرابط بنجاح')).catch(() => UI.toast(text));
    } else {
      UI.toast(text);
    }
  },

  // ---------- 1. Public Audience Acquisition Landing (#join/{slug}) ----------
  async renderAudienceLanding(box, slug = null) {
    if (!slug) {
      const res = await TexlinkAPI.get('/api/v4/growth/audiences');
      box.innerHTML = `
        <div class="v4-card flat-shadow">
          <h2 style="margin:0 0 6px;">بوابات الانضمام المتخصصة — TEXLINK 4.0</h2>
          <p style="font-size:13px;color:var(--tl-muted);margin:0;">اختر دورك في صناعة الملابس والمنسوجات لعرض المزايا، المجتمعات المقترحة، والشركات الحقيقية ذات الصلة.</p>
        </div>
        <div class="v4-grid-3">
          ${(res.items || []).map((a) => `
            <div class="v4-card flat-shadow">
              <h3 style="margin:0 0 6px;font-size:14.5px;">${UI.esc(V4Shell.lang === 'en' ? a.name_en : a.name_ar)}</h3>
              <p style="font-size:12.5px;color:var(--tl-muted);line-height:1.6;">${UI.esc(V4Shell.lang === 'en' ? a.value_prop_en : a.value_prop_ar)}</p>
              <button class="btn btn-lime btn-sm" style="width:100%;" onclick="V4Shell.go('join', '${UI.esc(a.slug)}')">استكشاف والانضمام</button>
            </div>
          `).join('')}
        </div>
      `;
      return;
    }

    const data = await TexlinkAPI.get(`/api/v4/growth/audiences/${encodeURIComponent(slug)}`);
    const a = data.audience;
    try {
      sessionStorage.setItem('tl_campaign_code', a.code);
      sessionStorage.setItem('tl_acq_source', `landing:${a.slug}`);
    } catch (_) {}

    box.innerHTML = `
      <div class="v4-card" style="background:linear-gradient(135deg,#0F1115,#1C2029);color:#fff;padding:24px;">
        <span class="hero-badge">TEXLINK 4.0 • ${UI.esc(a.name_en)}</span>
        <h1 style="margin:10px 0 8px;font-size:24px;">${UI.esc(V4Shell.lang === 'en' ? a.name_en : a.name_ar)}</h1>
        <p style="font-size:14.5px;color:#E2E8F0;line-height:1.75;max-width:700px;">${UI.esc(V4Shell.lang === 'en' ? a.value_prop_en : a.value_prop_ar)}</p>
        <div style="font-size:12.5px;color:#B8F135;margin-bottom:14px;">أول خطوة بعد التسجيل: ${UI.esc(a.first_action_prompt)}</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-lime" style="padding:11px 20px;" onclick="V4Shell.openAuth('signup')">إنشاء حساب مجاني</button>
          <button class="btn btn-nav-ghost" style="padding:11px 18px;background:rgba(255,255,255,0.08)!important;color:#fff!important;" onclick="V4Shell.go('join')">عرض كل الشرائح</button>
        </div>
      </div>

      <div class="v4-grid-3">
        <div class="v4-card flat-shadow">
          <h3 style="margin:0 0 8px;">مجموعات مقترحة</h3>
          ${(data.recommended_groups || []).map((g) => `
            <div style="padding:8px 0;border-bottom:1px solid var(--tl-border);display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <div><strong>${UI.esc(g.name)}</strong><div style="font-size:11.5px;color:var(--tl-muted);">${g.members_count} عضو</div></div>
              <button class="btn btn-outline btn-sm" onclick="V4Shell.go('groups', ${g.id})">دخول</button>
            </div>
          `).join('') || UI.emptyState('لا توجد مجموعات حالياً')}
        </div>
        <div class="v4-card flat-shadow">
          <h3 style="margin:0 0 8px;">شركات مرتبطة</h3>
          ${(data.recommended_companies || []).map((c) => `
            <div style="padding:8px 0;border-bottom:1px solid var(--tl-border);display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <div><strong>${UI.esc(c.name)}</strong> ${V4Shell.verifiedBadge(c.verification_status === 'verified', '')}<div style="font-size:11.5px;color:var(--tl-muted);">${UI.esc(c.governorate)}</div></div>
              <button class="btn btn-outline btn-sm" onclick="V4Shell.go('company', ${c.id})">عرض</button>
            </div>
          `).join('') || UI.emptyState('سجّل أول شركة في هذا القطاع')}
        </div>
        <div class="v4-card flat-shadow">
          <h3 style="margin:0 0 8px;">محترفون وخبراء</h3>
          ${(data.recommended_professionals || []).map((p) => `
            <div style="padding:8px 0;border-bottom:1px solid var(--tl-border);display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <div><strong>${UI.esc(p.full_name)}</strong> ${V4Shell.verifiedBadge(p.is_verified, '')}<div style="font-size:11.5px;color:var(--tl-muted);">${UI.esc(p.headline || p.governorate || '')}</div></div>
              <button class="btn btn-outline btn-sm" onclick="V4Shell.go('profile', ${p.id})">عرض</button>
            </div>
          `).join('') || UI.emptyState('انضم كأول خبير في هذه الشريحة')}
        </div>
      </div>
    `;
    V4Shell.refreshIcons();
  },

  // ---------- 2. Member Growth Hub: Activation Checklist, Invites & Leaderboard (#growth) ----------
  async renderGrowthHub(box) {
    if (!App.user) { V4Shell.openAuth('login', 'growth'); return; }
    const [act, inv, lb] = await Promise.all([
      TexlinkAPI.get('/api/v4/growth/activation'),
      TexlinkAPI.get('/api/v4/growth/invitations/mine'),
      TexlinkAPI.get('/api/v4/growth/leaderboard'),
    ]);
    const origin = window.location.origin;
    const primaryInv = (inv.invitations && inv.invitations[0]) || null;
    const shareUrl = primaryInv ? `${origin}${primaryInv.invite_path}` : origin;

    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
        <div>
          <h2 style="margin:0;">التفعيل والدعوات المهنية</h2>
          <div style="font-size:12px;color:var(--tl-muted);">أكمل خطوات البداية وادعُ زملاء حقيقيين من صناعة الملابس والنسيج.</div>
        </div>
        ${App.user.platform_role === 'admin' ? `<button class="btn btn-charcoal btn-sm" onclick="V4Shell.go('growth_admin')">لوحة نمو الإدارة</button>` : ''}
      </div>

      <div class="v4-card flat-shadow">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:6px;">
          <strong>قائمة تفعيل حسابك (${act.completed_count}/${act.total_steps})</strong>
          <span class="badge ${act.is_activated ? 'badge-success' : 'badge-gold'}">${act.completion_pct}%</span>
        </div>
        <div class="progress-track" style="margin-bottom:12px;"><div class="progress-fill" style="width:${act.completion_pct}%;"></div></div>
        <div class="v4-grid-2">
          ${act.steps.map((s) => `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px;border:1px solid var(--tl-border);border-radius:12px;background:${s.completed ? 'var(--tl-emerald-soft)' : 'var(--tl-surface-subtle)'};">
              <div style="font-size:12.5px;">
                <strong>${s.completed ? '✓ ' : '○ '}${UI.esc(s.label)}</strong>
                <div style="font-size:11px;color:var(--tl-muted);">${s.current} / ${s.target}</div>
              </div>
              ${!s.completed ? `<button class="btn btn-outline btn-sm" onclick="V4Shell.go('${s.link}')">ابدأ</button>` : '<span class="badge badge-success">مكتمل</span>'}
            </div>
          `).join('')}
        </div>
      </div>

      <div class="v4-grid-2">
        <div class="v4-card flat-shadow">
          <h3 style="margin:0 0 8px;">رابط الدعوة الشخصي</h3>
          <p style="font-size:12px;color:var(--tl-muted);margin:0 0 10px;">تُحتسب الدعوات في لوحة الشرف بعد توثيق البريد/الحساب فقط لمنع التلاعب.</p>
          <div style="display:flex;gap:6px;margin-bottom:10px;">
            <input class="input" value="${UI.esc(shareUrl)}" readonly />
            <button class="btn btn-lime btn-sm" data-url="${UI.esc(shareUrl)}" onclick="V4Growth.copyText(this.dataset.url)">نسخ</button>
          </div>
          <div class="v4-kpi-row" style="grid-template-columns:repeat(3,1fr);">
            <div class="v4-kpi-card emerald"><div class="k">موثّقة</div><div class="v">${inv.stats.verified}</div></div>
            <div class="v4-kpi-card"><div class="k">قيد التحقق</div><div class="v">${inv.stats.pending}</div></div>
            <div class="v4-kpi-card"><div class="k">مرفوضة</div><div class="v">${inv.stats.rejected_abuse}</div></div>
          </div>
          ${App.user.active_org ? `<button class="btn btn-outline btn-sm" style="width:100%;" onclick="V4Growth.createCompanyInvite()">+ إنشاء رابط دعوة باسم شركتي</button>` : ''}
        </div>

        <div class="v4-card flat-shadow">
          <h3 style="margin:0 0 8px;">لوحة الداعمين (التسجيلات الموثّقة فقط)</h3>
          ${(lb.items || []).map((r, i) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid var(--tl-border);">
              <span><strong>#${i + 1} ${UI.esc(r.full_name)}</strong> ${V4Shell.verifiedBadge(r.is_verified, '')}</span>
              <span class="badge badge-success">${r.verified_referrals} دعوة موثّقة</span>
            </div>
          `).join('') || UI.emptyState('لا توجد دعوات موثّقة بعد — كن الأول!')}
        </div>
      </div>

      <div class="v4-grid-3">
        <div class="v4-card flat-shadow">
          <h3 style="margin:0 0 8px;">محترفون مقترحون</h3>
          ${(act.recommendations.professionals || []).map((p) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid var(--tl-border);">
              <span style="cursor:pointer;font-size:12.5px;" onclick="V4Shell.go('profile', ${p.id})"><strong>${UI.esc(p.full_name)}</strong></span>
              <button class="btn btn-outline btn-sm" onclick="V4Social.toggleFollow('user', ${p.id}, this)">متابعة</button>
            </div>
          `).join('') || UI.emptyState('تابعت أغلب المحترفين المتاحين')}
        </div>
        <div class="v4-card flat-shadow">
          <h3 style="margin:0 0 8px;">شركات مقترحة</h3>
          ${(act.recommendations.companies || []).map((c) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid var(--tl-border);">
              <span style="cursor:pointer;font-size:12.5px;" onclick="V4Shell.go('company', ${c.id})"><strong>${UI.esc(c.name)}</strong></span>
              <button class="btn btn-outline btn-sm" onclick="V4Social.toggleFollow('org', ${c.id}, this)">متابعة</button>
            </div>
          `).join('') || UI.emptyState('لا توجد شركات جديدة للمتابعة')}
        </div>
        <div class="v4-card flat-shadow">
          <h3 style="margin:0 0 8px;">مجموعات مقترحة</h3>
          ${(act.recommendations.groups || []).map((g) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid var(--tl-border);">
              <span style="font-size:12.5px;"><strong>${UI.esc(g.name)}</strong></span>
              <button class="btn btn-outline btn-sm" onclick="V4Shell.go('groups', ${g.id})">انضمام</button>
            </div>
          `).join('') || UI.emptyState('أنت عضو في كل المجموعات المتاحة')}
        </div>
      </div>
    `;
    V4Shell.refreshIcons();
  },

  async createCompanyInvite() {
    try {
      const r = await TexlinkAPI.post('/api/v4/growth/invitations', { invite_type: 'company', label: 'دعوة عملاء وفريق الشركة' });
      this.copyText(`${window.location.origin}${r.invite_path}`);
      V4Shell.go('growth');
    } catch (err) { UI.toast(err.message, true); }
  },

  // ---------- 3. Admin Growth Control Center & Community Manager Workspace (#growth_admin) ----------
  async renderAdminGrowth(box, tab = null) {
    if (tab) this.adminTab = tab;
    const tabs = [
      ['dashboard', 'لوحة النمو'],
      ['seeding', 'جدولة المحتوى الرسمي'],
      ['calendar', 'تقويم 30 يوماً'],
      ['community', 'إدارة المجتمع والخبراء'],
      ['experiments', 'التجارب'],
      ['audiences', 'صفحات الشرائح (12)'],
    ];
    const tabBar = `<div class="v4-chip-strip" style="margin-bottom:12px;">${tabs.map(([k, lbl]) => `<button type="button" class="v4-chip ${this.adminTab === k ? 'active' : ''}" onclick="V4Growth.renderAdminGrowth(document.getElementById('v4-content'), '${k}')">${lbl}</button>`).join('')}</div>`;
    let bodyHtml = '';

    if (this.adminTab === 'dashboard') {
      const f = this.dashboardFilters;
      const qs = new URLSearchParams({ days: String(f.days), exclude_test: String(f.exclude_test) });
      if (f.account_type) qs.set('account_type', f.account_type);
      if (f.source) qs.set('source', f.source);
      const d = await TexlinkAPI.get(`/api/v4/growth/admin/dashboard?${qs.toString()}`);
      const m = d.metrics;
      bodyHtml = `
        <div class="v4-alert ok">${UI.esc(d.ethics_notice)}</div>
        <div class="v4-kpi-row">
          <div class="v4-kpi-card emerald"><div class="k">إجمالي المستخدمين</div><div class="v">${m.total_users} (${m.verified_users} موثق)</div></div>
          <div class="v4-kpi-card"><div class="k">الشركات المسجّلة</div><div class="v">${m.registered_companies}</div></div>
          <div class="v4-kpi-card"><div class="k">DAU / WAU / MAU</div><div class="v">${m.dau} / ${m.wau} / ${m.mau}</div></div>
          <div class="v4-kpi-card"><div class="k">تسجيلات (${f.days} ي)</div><div class="v">${m.new_registrations}</div></div>
          <div class="v4-kpi-card"><div class="k">إكمال الملف الشخصي</div><div class="v">${m.profile_completion_rate}%</div></div>
          <div class="v4-kpi-card"><div class="k">معدل التفعيل</div><div class="v">${m.activation_rate}%</div></div>
          <div class="v4-kpi-card"><div class="k">الاحتفاظ (7 أيام)</div><div class="v">${m.retention_7d_rate}%</div></div>
          <div class="v4-kpi-card"><div class="k">منشورات (عضو / رسمي)</div><div class="v">${m.organic_member_posts} / ${m.official_editorial_posts}</div></div>
          <div class="v4-kpi-card"><div class="k">تعليقات / تفاعلات حقيقية</div><div class="v">${m.real_comments} / ${m.real_reactions}</div></div>
          <div class="v4-kpi-card"><div class="k">اتصالات / عضويات مجموعات</div><div class="v">${m.new_connections} / ${m.group_memberships}</div></div>
          <div class="v4-kpi-card"><div class="k">دعوات (موثّق/معلق/مرفوض)</div><div class="v">${m.referrals_verified}/${m.referrals_pending}/${m.referrals_rejected_abuse}</div></div>
          <div class="v4-kpi-card"><div class="k">أسئلة بدون إجابة</div><div class="v">${m.unanswered_questions}</div></div>
        </div>
        <div class="v4-grid-3">
          <div class="v4-card flat-shadow"><h3>حسب مصدر الاستحواذ</h3>${(d.breakdowns.by_source || []).map((r) => `<div style="display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid var(--tl-border);"><span>${UI.esc(r.source)}</span><strong>${r.count}</strong></div>`).join('') || UI.emptyState('لا توجد بيانات')}</div>
          <div class="v4-card flat-shadow"><h3>حسب الحملة</h3>${(d.breakdowns.by_campaign || []).map((r) => `<div style="display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid var(--tl-border);"><span>${UI.esc(r.campaign)}</span><strong>${r.count}</strong></div>`).join('') || UI.emptyState('لا توجد بيانات')}</div>
          <div class="v4-card flat-shadow"><h3>حسب الدور / الهوية</h3>${(d.breakdowns.by_role || []).map((r) => `<div style="display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid var(--tl-border);"><span>${UI.esc(r.role)}</span><strong>${r.count}</strong></div>`).join('') || UI.emptyState('لا توجد بيانات')}</div>
        </div>
      `;
    } else if (this.adminTab === 'seeding') {
      const items = await TexlinkAPI.get('/api/v4/growth/admin/scheduled-posts');
      bodyHtml = `
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
          <button class="btn btn-lime btn-sm" onclick="V4Growth.newScheduledPostModal()">+ جدولة منشور رسمي</button>
          <button class="btn btn-outline btn-sm" onclick="TexlinkAPI.post('/api/v4/growth/admin/scheduled-posts/seed-prompts',{}).then(r=>{UI.toast(r.message);V4Growth.renderAdminGrowth(document.getElementById('v4-content'),'seeding');})">تحميل 5 مسودات نقاش صناعي</button>
          <button class="btn btn-charcoal btn-sm" onclick="TexlinkAPI.post('/api/v4/growth/admin/scheduled-posts/publish-due',{}).then(r=>{UI.toast('تم نشر '+r.published_count+' منشور مستحق');V4Growth.renderAdminGrowth(document.getElementById('v4-content'),'seeding');})">نشر المستحق الآن</button>
        </div>
        <div class="v4-card flat-shadow">
          ${items.map((it) => `
            <div style="padding:10px 0;border-bottom:1px solid var(--tl-border);">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                <strong>${UI.esc(it.title || it.content.slice(0, 60))}</strong>
                <div style="display:flex;gap:6px;align-items:center;">
                  <span class="badge badge-info">${UI.esc(it.editorial_type)}</span>
                  ${UI.statusBadge(it.status)}
                  ${it.status !== 'published' ? `<button class="btn btn-primary btn-sm" onclick="TexlinkAPI.post('/api/v4/growth/admin/scheduled-posts/${it.id}/publish',{}).then(r=>{UI.toast(r.message);V4Growth.renderAdminGrowth(document.getElementById('v4-content'),'seeding');})">نشر الآن</button>` : ''}
                </div>
              </div>
              <div style="font-size:12px;color:var(--tl-muted);margin-top:4px;">الجمهور: ${UI.esc(it.target_audience)} • الحملة: ${UI.esc(it.campaign_code || '-')} • الموعد: ${UI.esc(it.scheduled_for || '-')}</div>
              <p style="font-size:12.5px;margin:6px 0 0;">${UI.esc(it.content.slice(0, 180))}</p>
            </div>
          `).join('') || UI.emptyState('لا توجد منشورات مجدولة. ابدأ بتحميل مسودات النقاش أو إنشاء منشور رسمي.')}
        </div>
      `;
    } else if (this.adminTab === 'calendar') {
      const items = await TexlinkAPI.get('/api/v4/growth/admin/calendar');
      bodyHtml = `
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
          <button class="btn btn-lime btn-sm" onclick="TexlinkAPI.post('/api/v4/growth/admin/calendar/load-30-day',{}).then(r=>{UI.toast(r.message);V4Growth.renderAdminGrowth(document.getElementById('v4-content'),'calendar');})">تحميل تقويم 30 يوماً (5 ركائز)</button>
        </div>
        <div class="v4-card flat-shadow">
          ${items.map((c) => `
            <div style="padding:10px 0;border-bottom:1px solid var(--tl-border);">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                <strong>اليوم ${c.day_number} (الأسبوع ${c.week_number}): ${UI.esc(c.hook)}</strong>
                <div style="display:flex;gap:6px;">
                  <span class="badge badge-gold">${UI.esc(c.pillar)}</span>
                  ${UI.statusBadge(c.status)}
                  <button class="btn btn-outline btn-sm" onclick="TexlinkAPI.put('/api/v4/growth/admin/calendar/${c.id}',{status:'published'}).then(()=>V4Growth.renderAdminGrowth(document.getElementById('v4-content'),'calendar'))">تم النشر</button>
                </div>
              </div>
              <div style="font-size:12px;color:var(--tl-muted);margin-top:4px;">${UI.esc(c.platform)} • ${UI.esc(c.target_audience)} • الحملة: ${UI.esc(c.campaign_code)}</div>
              <div style="font-size:12.5px;margin-top:4px;">${UI.esc(c.caption)}</div>
            </div>
          `).join('') || UI.emptyState('اضغط الزر أعلاه لتحميل خطة المحتوى الكاملة لـ 30 يوماً')}
        </div>
      `;
    } else if (this.adminTab === 'community') {
      const [unans, outreach] = await Promise.all([
        TexlinkAPI.get('/api/v4/growth/admin/unanswered-questions'),
        TexlinkAPI.get('/api/v4/growth/admin/outreach'),
      ]);
      bodyHtml = `
        <div class="v4-grid-2">
          <div class="v4-card flat-shadow">
            <h3 style="margin:0 0 8px;">أسئلة بدون إجابة (${unans.length})</h3>
            ${unans.map((q) => `<div style="padding:8px 0;border-bottom:1px solid var(--tl-border);"><strong>${UI.esc(q.title || q.content.slice(0, 60))}</strong><div style="font-size:11.5px;color:var(--tl-muted);">${UI.esc(q.author_name)} • ${UI.esc((q.created_at || '').slice(0, 16))}</div></div>`).join('') || UI.emptyState('رائع! لا توجد أسئلة بلا رد حالياً')}
          </div>
          <div class="v4-card flat-shadow">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <h3 style="margin:0;">متابعة الخبراء والمؤثرين (${outreach.length})</h3>
              <button class="btn btn-lime btn-sm" onclick="V4Growth.newOutreachModal()">+ إضافة</button>
            </div>
            ${outreach.map((o) => `
              <div style="padding:8px 0;border-bottom:1px solid var(--tl-border);display:flex;justify-content:space-between;align-items:center;gap:6px;">
                <div><strong>${UI.esc(o.contact_name)}</strong><div style="font-size:11.5px;color:var(--tl-muted);">${UI.esc(o.role_title)} • ${UI.esc(o.org_name)}</div></div>
                ${UI.statusBadge(o.status)}
              </div>
            `).join('') || UI.emptyState('أضف أول خبير أو مؤسس مصنع للتواصل معه')}
          </div>
        </div>
      `;
    } else if (this.adminTab === 'experiments') {
      const exps = await TexlinkAPI.get('/api/v4/growth/admin/experiments');
      bodyHtml = `
        <button class="btn btn-lime btn-sm" style="margin-bottom:12px;" onclick="V4Growth.newExperimentModal()">+ تجربة نمو جديدة</button>
        <div class="v4-card flat-shadow">
          ${exps.map((e) => `
            <div style="padding:10px 0;border-bottom:1px solid var(--tl-border);">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                <strong>${UI.esc(e.title)}</strong>
                <div>${UI.statusBadge(e.status)} <span class="badge badge-info">${UI.esc(e.decision)}</span></div>
              </div>
              <div style="font-size:12.5px;margin:4px 0;">${UI.esc(e.hypothesis)}</div>
              <div style="font-size:11.5px;color:var(--tl-muted);">القناة: ${UI.esc(e.channel)} • الميزانية: ${e.budget_egp} ج.م • KPI: ${UI.esc(e.primary_kpi)} • النتيجة: ${UI.esc(e.actual_result || '-')}</div>
            </div>
          `).join('') || UI.emptyState('لا توجد تجارب نمو مسجلة بعد')}
        </div>
      `;
    } else {
      const aud = await TexlinkAPI.get('/api/v4/growth/audiences');
      const origin = window.location.origin;
      bodyHtml = `
        <div class="v4-grid-3">
          ${(aud.items || []).map((a) => `
            <div class="v4-card flat-shadow">
              <h3 style="margin:0 0 6px;font-size:14px;">${UI.esc(a.name_ar)}</h3>
              <div style="font-size:11.5px;color:var(--tl-muted);margin-bottom:8px;">كود الحملة: <code>${UI.esc(a.code)}</code></div>
              <div style="display:flex;gap:6px;">
                <button class="btn btn-outline btn-sm" onclick="V4Shell.go('join','${UI.esc(a.slug)}')">فتح الصفحة</button>
                <button class="btn btn-lime btn-sm" data-url="${UI.esc(`${origin}/#join/${a.slug}`)}" onclick="V4Growth.copyText(this.dataset.url)">نسخ الرابط</button>
              </div>
            </div>
          `).join('')}
        </div>
      `;
    }

    box.innerHTML = `<h2 style="margin:0 0 10px;">مركز قيادة النمو والمجتمع — TEXLINK 4.0</h2>${tabBar}${bodyHtml}`;
    V4Shell.refreshIcons();
  },

  newScheduledPostModal() {
    UI.openModal('جدولة منشور رسمي / نقاش صناعي', `
      <form id="v4-sched-form">
        <div class="form-grid">
          <div class="form-field"><label>النوع التحريري</label><select class="input" name="editorial_type"><option value="discussion">نقاش صناعي</option><option value="question">سؤال مجتمعي</option><option value="education">تعليمي</option><option value="market_observation">ملاحظة سوق</option><option value="poll">استطلاع رأي</option><option value="announcement">إعلان رسمي</option><option value="founder_update">تحديث مؤسس</option><option value="challenge">تحدي أسبوعي</option><option value="interview">حوار خبير</option><option value="company_intro">تعريف شركة</option><option value="product_discovery">اكتشاف منتج</option></select></div>
          <div class="form-field"><label>الجمهور المستهدف</label><input class="input" name="target_audience" value="all" /></div>
          <div class="form-field"><label>كود الحملة</label><input class="input" name="campaign_code" placeholder="launch_w1" /></div>
          <div class="form-field"><label>موعد النشر (UTC)</label><input class="input" name="scheduled_for" placeholder="2026-12-27 10:00:00" /></div>
        </div>
        <div class="form-field"><label>العنوان</label><input class="input" name="title" required /></div>
        <div class="form-field"><label>المحتوى</label><textarea class="input" name="content" rows="4" required></textarea></div>
        <div class="form-field"><label>خيارات الاستطلاع (اختياري، مفصولة بفاصلة)</label><input class="input" name="poll_options_raw" placeholder="خيار 1, خيار 2, خيار 3" /></div>
        <div class="form-field"><label>وسوم</label><input class="input" name="tags" placeholder="تصنيع,خامات" /></div>
        <button class="btn btn-lime" type="submit" style="width:100%;padding:11px;">حفظ في الجدول</button>
      </form>
    `);
    document.getElementById('v4-sched-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.poll_options = (fd.poll_options_raw || '').split(',').map((s) => s.trim()).filter(Boolean);
      delete fd.poll_options_raw;
      fd.is_official = true;
      await TexlinkAPI.post('/api/v4/growth/admin/scheduled-posts', fd);
      UI.closeModal();
      UI.toast('تمت جدولة المنشور الرسمي');
      this.renderAdminGrowth(document.getElementById('v4-content'), 'seeding');
    };
  },

  newOutreachModal() {
    UI.openModal('إضافة خبير / جهة للمتابعة', `
      <form id="v4-outreach-form">
        <div class="form-grid">
          <div class="form-field"><label>الاسم</label><input class="input" name="contact_name" required /></div>
          <div class="form-field"><label>المنصب</label><input class="input" name="role_title" /></div>
          <div class="form-field"><label>الشركة / المصنع</label><input class="input" name="org_name" /></div>
          <div class="form-field"><label>القناة</label><select class="input" name="channel"><option value="linkedin">LinkedIn</option><option value="whatsapp">WhatsApp</option><option value="facebook">Facebook</option><option value="event">فعالية / مباشر</option><option value="email">Email</option></select></div>
        </div>
        <div class="form-field"><label>ملاحظات</label><textarea class="input" name="notes" rows="2"></textarea></div>
        <button class="btn btn-lime" type="submit" style="width:100%;padding:10px;">حفظ</button>
      </form>
    `);
    document.getElementById('v4-outreach-form').onsubmit = async (e) => {
      e.preventDefault();
      await TexlinkAPI.post('/api/v4/growth/admin/outreach', Object.fromEntries(new FormData(e.target).entries()));
      UI.closeModal();
      UI.toast('تمت الإضافة');
      this.renderAdminGrowth(document.getElementById('v4-content'), 'community');
    };
  },

  newExperimentModal() {
    UI.openModal('إضافة تجربة نمو جديدة', `
      <form id="v4-exp-form">
        <div class="form-field"><label>عنوان التجربة</label><input class="input" name="title" required /></div>
        <div class="form-field"><label>الفرضية</label><textarea class="input" name="hypothesis" rows="2" required></textarea></div>
        <div class="form-grid">
          <div class="form-field"><label>الشريحة المستهدفة</label><input class="input" name="target_segment" value="factory-owners" /></div>
          <div class="form-field"><label>القناة</label><input class="input" name="channel" value="whatsapp_groups" /></div>
          <div class="form-field"><label>الميزانية (ج.م)</label><input class="input" type="number" name="budget_egp" value="0" min="0" /></div>
          <div class="form-field"><label>المدة (أيام)</label><input class="input" type="number" name="duration_days" value="14" min="1" /></div>
        </div>
        <div class="form-field"><label>المؤشر الأساسي (KPI)</label><input class="input" name="primary_kpi" value="verified_registrations" /></div>
        <button class="btn btn-lime" type="submit" style="width:100%;padding:10px;">حفظ التجربة</button>
      </form>
    `);
    document.getElementById('v4-exp-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      fd.budget_egp = Number(fd.budget_egp || 0);
      fd.duration_days = Number(fd.duration_days || 14);
      await TexlinkAPI.post('/api/v4/growth/admin/experiments', fd);
      UI.closeModal();
      UI.toast('تمت إضافة التجربة');
      this.renderAdminGrowth(document.getElementById('v4-content'), 'experiments');
    };
  },
};
