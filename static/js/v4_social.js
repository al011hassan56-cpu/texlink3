// TEXLINK 4.0 Social Networking Views (Feed, Profiles, Companies, Connections, Direct Messaging)
window.V4Social = {
  feedMode: 'for_you',
  activeConvId: null,

  postTypeLabel(t) {
    const map = {
      update: 'تحديث',
      article: 'مقال',
      showcase: 'عرض منتج',
      job: 'وظيفة',
      rfq: 'طلب تشغيل/توريد',
      insight: 'خبرة صناعية',
      question: 'سؤال مهني',
      event: 'فعالية',
    };
    return map[t] || t;
  },

  async renderFeed(box, groupId = null) {
    const [feedRes, adsRes, suggRes] = await Promise.all([
      TexlinkAPI.get(`/api/v4/social/feed?mode=${this.feedMode}${groupId ? `&group_id=${groupId}` : ''}`),
      TexlinkAPI.get('/api/v4/ads/serve?placement=feed&limit=2').catch(() => ({ items: [] })),
      App.user ? TexlinkAPI.get('/api/v4/connections').catch(() => ({ suggestions: [], incoming: [] })) : Promise.resolve({ suggestions: [], incoming: [] }),
    ]);
    const items = feedRes.items || [];
    const ads = adsRes.items || [];
    const u = App.user;

    const leftCol = u
      ? `
        <div class="v4-card flat-shadow">
          <div style="text-align:center;">
            <div class="v4-avatar lg" style="margin:0 auto 8px;">${V4Shell.initials(u.full_name)}</div>
            <div style="font-weight:800;font-size:14.5px;display:flex;align-items:center;justify-content:center;gap:4px;">${UI.esc(u.full_name)} ${V4Shell.verifiedBadge(u.is_verified, '')}</div>
            <div style="font-size:11.5px;color:var(--tl-muted);margin:4px 0;">${UI.esc(u.active_org ? u.active_org.org_name : UI.accountTypeLabel(u.account_type))}</div>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:12px;">
            <button class="btn btn-outline btn-sm" onclick="V4Shell.go('profile')">ملفي المهني</button>
            <button class="btn btn-outline btn-sm" onclick="V4Shell.go('inquiries')">استفسارات الأعمال</button>
            <button class="btn btn-outline btn-sm" onclick="V4Shell.go('analytics')">إحصائياتي</button>
            <button class="btn btn-outline btn-sm" onclick="V4Shell.go('verification')">مركز التوثيق</button>
            <button class="btn btn-outline btn-sm" onclick="V4Shell.go('settings')">الإعدادات والأمان</button>
            ${u.active_org ? `<button class="btn btn-lime btn-sm" style="padding:8px;" onclick="V4Shell.go('company_dash')">لوحة شركتي</button>` : ''}
          </div>
        </div>
      `
      : `
        <div class="v4-card flat-shadow">
          <h3 style="margin:0 0 8px;font-size:15px;">انضم إلى TEXLINK 4.0</h3>
          <p style="font-size:12.5px;color:var(--tl-muted);margin-bottom:12px;">تواصل مع المصانع والموردين والبراندات والخبراء في صناعة الملابس.</p>
          <button class="btn btn-lime btn-sm" style="width:100%;padding:9px;margin-bottom:6px;" onclick="V4Shell.openAuth('signup')">إنشاء حساب مجاني</button>
          <button class="btn btn-outline btn-sm" style="width:100%;padding:9px;" onclick="V4Shell.openAuth('login')">تسجيل الدخول</button>
        </div>
      `;

    const modes = [
      ['for_you', 'لك'],
      ['following', 'المتابعون'],
      ['latest', 'الأحدث'],
      ['trending', 'موجز الصناعة'],
      ...(u ? [['saved', 'المحفوظات']] : []),
    ];
    const modeBar = `<div class="v4-chip-strip">${modes.map(([k, lbl]) => `<button type="button" class="v4-chip ${this.feedMode === k ? 'active' : ''}" onclick="V4Social.feedMode='${k}';V4Shell.go('feed', ${groupId || 'null'})">${lbl}</button>`).join('')}</div>`;

    const composerStrip = `
      <button type="button" class="v4-composer-strip" onclick="V4Social.openComposerSheet(${groupId || 'null'})">
        <span class="v4-avatar circle">${V4Shell.initials(u ? u.full_name : 'TX')}</span>
        <span style="flex:1;font-size:12.5px;color:var(--tl-muted);line-height:1.45;">شارك تحديثاً، سؤالاً فنياً، أو عرض منتج مع الصناعة...</span>
        <span class="v4-composer-pill">نشر</span>
      </button>
    `;

    const postsHtml = items.length
      ? items.map((p) => this.renderPostCard(p)).join('')
      : `<div class="v4-card">${UI.emptyState('لا توجد منشورات في هذا التصنيف حالياً')}</div>`;

    const adsHtml = ads
      .map(
        (ad) => `
        <div class="v4-ad-card">
          <div class="v4-ad-label">محتوى مموّل • ${UI.esc(ad.org_name || ad.title)}</div>
          <div style="font-weight:800;font-size:13.5px;color:var(--tl-text);">${UI.esc(ad.headline)}</div>
          ${ad.body_text ? `<div style="font-size:12px;color:var(--tl-muted);margin:4px 0 8px;">${UI.esc(ad.body_text)}</div>` : ''}
          <button class="btn btn-charcoal btn-sm" style="padding:7px 14px;" onclick="V4Modules.clickAd(${ad.id}, '${UI.esc(ad.target_url || '')}')">${UI.esc(ad.cta_label || 'عرض التفاصيل')}</button>
        </div>
      `
      )
      .join('');

    const rightCol = `
      ${adsHtml}
      ${
        u && suggRes.incoming && suggRes.incoming.length
          ? `<div class="v4-card flat-shadow">
              <div style="font-weight:800;font-size:13px;margin-bottom:8px;">طلبات تواصل واردة (${suggRes.incoming.length})</div>
              <button class="btn btn-lime btn-sm" style="width:100%;padding:8px;" onclick="V4Shell.go('network')">عرض وإدارة الطلبات</button>
            </div>`
          : ''
      }
      <div class="v4-card flat-shadow">
        <div style="font-weight:800;font-size:13.5px;margin-bottom:10px;">أشخاص قد تعرفهم</div>
        ${
          (suggRes.suggestions || []).slice(0, 5).map(
            (s) => `
            <div style="display:flex;gap:8px;align-items:center;justify-content:space-between;margin-bottom:10px;">
              <div style="display:flex;gap:8px;align-items:center;cursor:pointer;min-width:0;" onclick="V4Shell.go('profile', ${s.id})">
                <div class="v4-avatar sm">${V4Shell.initials(s.full_name)}</div>
                <div style="min-width:0;">
                  <div style="font-size:12px;font-weight:800;display:flex;align-items:center;gap:3px;">${UI.esc(s.full_name)} ${V4Shell.verifiedBadge(s.is_verified, '')}</div>
                  <div style="font-size:10.5px;color:var(--tl-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${UI.esc(s.headline || s.governorate || '')}</div>
                </div>
              </div>
              <button class="btn btn-outline btn-sm" style="padding:4px 9px;font-size:10.5px;" onclick="V4Social.connect(${s.id})">تواصل</button>
            </div>
          `
          ).join('') || `<div style="font-size:12px;color:var(--tl-muted);">استكشف الدليل الصناعي للتواصل مع الخبراء والشركات</div>`
        }
        <button class="btn btn-outline btn-sm" style="width:100%;margin-top:6px;padding:8px;" onclick="V4Shell.go('directory')">تصفح الدليل الكامل</button>
      </div>
    `;

    box.innerHTML = `
      <div class="v4-feed-grid">
        <aside class="v4-side-col">${leftCol}</aside>
        <section>${modeBar}${composerStrip}${postsHtml}</section>
        <aside class="v4-side-col">${rightCol}</aside>
      </div>
    `;

    items.filter((p) => p.post_type === 'poll').forEach((p) => {
      if (window.V4Extra) V4Extra.loadPollIntoPost(p.id);
    });
    V4Shell.refreshIcons();
  },

  openComposerSheet(groupId = null) {
    if (!App.user) { V4Shell.openAuth('login'); return; }
    UI.openModal('إنشاء منشور مهني جديد', `
      <form id="v4-sheet-post-form" style="display:flex;flex-direction:column;gap:10px;">
        <select class="input" name="post_type" style="font-weight:700;">
          <option value="update">نقاش صناعي / سؤال فني</option>
          <option value="showcase">عرض منتج أو خامة</option>
          <option value="insight">تحديث شركة / مصنع</option>
          <option value="rfq">استفسار تصنيع أو توريد</option>
          <option value="job">فرصة عمل أو تدريب</option>
        </select>
        <input class="input" name="title" placeholder="عنوان مختصر (اختياري)" />
        <textarea class="input" name="content" rows="4" placeholder="اكتب منشوراً ذا قيمة لصناعة الملابس والمنسوجات..." required></textarea>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          <input class="input" name="tags" placeholder="وسوم: قطن,CMT,العاشر" />
          <input class="input" name="media_url" placeholder="رابط صورة (اختياري)" />
        </div>
        <button class="btn btn-lime" style="width:100%;padding:13px;font-size:13.5px;" type="submit">نشر في الموجز الآن</button>
        <button class="btn btn-outline btn-sm" type="button" style="width:100%;padding:9px;" onclick="UI.closeModal();V4Extra.createPollModal();">📊 أو إنشاء استطلاع رأي مهني</button>
      </form>
    `);
    document.getElementById('v4-sheet-post-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      if (groupId) fd.group_id = Number(groupId);
      try {
        await TexlinkAPI.post('/api/v4/social/posts', fd);
        UI.closeModal();
        UI.toast('تم نشر منشورك في الموجز');
        V4Shell.go('feed', groupId);
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
    V4Shell.refreshIcons();
  },

  renderPostCard(p) {
    const canEdit = App.user && (App.user.id === p.author_user_id || App.user.platform_role === 'admin');
    const tags = (p.tags || '').split(',').map((t) => t.trim()).filter(Boolean);
    const reasonText = p.is_pinned ? 'مقترح لك لأنك تتابع قطاع التصنيع والقطنيات' : (p.group_name ? `من مجتمع ${p.group_name}` : 'تحديث مهني من شبكة TEXLINK');
    const views = Number(p.views_count || 0);
    return `
      <article class="v4-card flat-shadow" id="post-card-${p.id}">
        <div class="v4-post-reason">
          <span style="display:inline-flex;align-items:center;gap:5px;"><i data-lucide="sparkles" style="width:13px;height:13px;color:var(--tl-emerald);"></i> ${UI.esc(reasonText)}</span>
          ${p.is_pinned ? `<span class="v4-post-pinned">مثبت</span>` : ''}
        </div>
        <div class="v4-post-header">
          <div style="display:flex;gap:10px;align-items:center;cursor:pointer;min-width:0;" onclick="V4Shell.go('profile', ${p.author_user_id})">
            <div class="v4-avatar">${V4Shell.initials(p.author_name)}</div>
            <div style="min-width:0;">
              <div class="v4-post-author">${UI.esc(p.author_name)} ${V4Shell.verifiedBadge(p.author_verified, '')}</div>
              <div class="v4-post-meta">
                ${UI.esc(p.author_headline || p.author_org_name || UI.accountTypeLabel(p.author_role))}
                • ${UI.esc(p.created_at ? p.created_at.slice(0, 16) : '')}
              </div>
            </div>
          </div>
          <div style="display:flex;gap:4px;align-items:center;">
            <button type="button" class="v4-follow-pill not-following" onclick="V4Social.toggleFollow('user', ${p.author_user_id})">متابعة</button>
            ${canEdit ? `<button type="button" class="v4-follow-pill" title="حذف" onclick="V4Social.deletePost(${p.id})">✕</button>` : ''}
          </div>
        </div>
        ${p.title && p.title !== p.content.slice(0, p.title.length) ? `<div class="v4-post-title">${UI.esc(p.title)}</div>` : ''}
        <div class="v4-post-body">${UI.esc(p.content)}</div>
        <div id="poll-box-${p.id}"></div>
        ${p.media_url ? `<img src="${UI.esc(p.media_url)}" alt="" class="v4-post-media" loading="lazy" />` : ''}
        ${
          p.orig_content
            ? `<div style="border:1px solid var(--tl-border);border-radius:12px;padding:10px;background:var(--tl-surface-subtle);margin-bottom:10px;">
                 <div style="font-size:11px;color:var(--tl-muted);">إعادة نشر من <strong>${UI.esc(p.orig_author_name || '')}</strong></div>
                 <div style="font-size:12.5px;margin-top:4px;">${UI.esc(p.orig_content)}</div>
               </div>`
            : ''
        }
        ${tags.length ? `<div class="v4-post-tags">${tags.map((t) => `<span class="v4-tag">${UI.esc(t)}</span>`).join('')}</div>` : ''}
        <div class="v4-post-metrics">
          <span>${p.reactions_count ?? p.likes_count ?? 0} تفاعل مهني • ${p.comments_count || 0} تعليق</span>
          <span>${views ? `${views} مشاهدة` : `${p.shares_count || 0} مشاركة`}</span>
        </div>
        <div class="v4-post-actions">
          <button type="button" class="v4-action-btn ${p.my_reaction ? 'active-emerald' : ''}" onclick="V4Social.react(${p.id})"><i data-lucide="thumbs-up" style="width:14px;height:14px;"></i> تفاعل</button>
          <button type="button" class="v4-action-btn" onclick="V4Social.openComments(${p.id})"><i data-lucide="message-circle" style="width:14px;height:14px;"></i> تعليق</button>
          <button type="button" class="v4-action-btn ${p.is_saved ? 'active-lime' : ''}" onclick="V4Social.toggleSave(${p.id})"><i data-lucide="bookmark" style="width:14px;height:14px;"></i> ${p.is_saved ? 'محفوظ' : 'حفظ'}</button>
          <button type="button" class="v4-action-btn" onclick="V4Social.repost(${p.id})"><i data-lucide="share-2" style="width:14px;height:14px;"></i> مشاركة</button>
        </div>
        <div id="comments-box-${p.id}" style="margin-top:8px;"></div>
      </article>
    `;
  },

  async react(postId) {
    if (!App.user) return V4Shell.openAuth('login');
    await TexlinkAPI.post(`/api/v4/social/posts/${postId}/react`, { reaction_type: 'like' });
    V4Shell.go('feed');
  },

  async toggleSave(postId) {
    if (!App.user) return V4Shell.openAuth('login');
    const r = await TexlinkAPI.post(`/api/v4/social/posts/${postId}/save`, {});
    UI.toast(r.is_saved ? 'تم حفظ المنشور' : 'تمت إزالة المنشور من المحفوظات');
    V4Shell.go('feed');
  },

  async repost(postId) {
    if (!App.user) return V4Shell.openAuth('login');
    try {
      await TexlinkAPI.post('/api/v4/social/posts', { post_type: 'update', content: 'مشاركة مفيدة مع الشبكة المهنية.', original_post_id: postId });
      UI.toast('تمت إعادة نشر المنشور');
      V4Shell.go('feed');
    } catch (err) { UI.toast(err.message, true); }
  },

  async deletePost(postId) {
    UI.confirm('حذف المنشور', 'هل أنت متأكد من حذف هذا المنشور؟', async () => {
      await TexlinkAPI.del(`/api/v4/social/posts/${postId}`);
      UI.toast('تم حذف المنشور');
      V4Shell.go('feed');
    }, 'حذف');
  },

  async openComments(postId) {
    const holder = document.getElementById(`comments-box-${postId}`);
    if (!holder) return;
    const rows = await TexlinkAPI.get(`/api/v4/social/posts/${postId}/comments`);
    holder.innerHTML = `
      <div style="border-top:1px solid #E2E8F0;padding-top:10px;">
        ${rows.map((c) => `
          <div style="background:#F8FAFC;border-radius:8px;padding:8px 10px;margin-bottom:6px;font-size:13px;">
            <strong>${UI.esc(c.author_name)}</strong> ${V4Shell.verifiedBadge(c.author_verified, '')}
            <div style="margin-top:2px;">${UI.esc(c.content)}</div>
          </div>
        `).join('') || `<div style="font-size:12px;color:#64748B;margin-bottom:6px;">كن أول من يعلّق</div>`}
        ${App.user ? `
          <form style="display:flex;gap:6px;" onsubmit="event.preventDefault();V4Social.submitComment(${postId}, this);">
            <input class="input" name="content" placeholder="اكتب تعليقاً..." required />
            <button class="btn btn-primary btn-sm" type="submit">إرسال</button>
          </form>
        ` : ''}
      </div>
    `;
  },

  async submitComment(postId, form) {
    const content = form.content.value.trim();
    if (!content) return;
    await TexlinkAPI.post(`/api/v4/social/posts/${postId}/comments`, { content });
    form.reset();
    this.openComments(postId);
  },

  // ---------- Profiles ----------
  async renderProfile(box, userId = null) {
    const isMe = !userId || (App.user && Number(userId) === Number(App.user.id));
    if (isMe && !App.user) return V4Shell.openAuth('login');
    const p = await TexlinkAPI.get(isMe ? '/api/v4/profiles/me' : `/api/v4/profiles/${userId}`);
    const posts = await TexlinkAPI.get(`/api/v4/social/feed?author_id=${p.id}`);

    const actionBtns = isMe
      ? `<button class="btn btn-primary btn-sm" onclick="V4Social.editProfileModal()">تعديل الملف المهني</button>
         <button class="btn btn-outline btn-sm" onclick="V4Shell.go('verification')">طلب التوثيق</button>`
      : `
         ${p.connection_status === 'connected'
           ? `<span class="badge badge-success">متصل ✓</span>`
           : p.connection_status === 'pending_sent'
             ? `<span class="badge badge-warning">طلب معلّق</span>`
             : p.connection_status === 'pending_received'
               ? `<button class="btn btn-primary btn-sm" onclick="V4Social.respondConn(${p.connection_id}, 'accept')">قبول التواصل</button>`
               : `<button class="btn btn-primary btn-sm" onclick="V4Social.connect(${p.id})">+ تواصل مهني</button>`}
         <button class="btn btn-outline btn-sm" onclick="V4Social.toggleFollow('user', ${p.id})">${p.is_following ? 'إلغاء المتابعة' : 'متابعة'}</button>
         <button class="btn btn-dark btn-sm" onclick="V4Social.startChat(${p.id})">رسالة مباشرة</button>
        `;

    box.innerHTML = `
      <div class="v4-card" style="padding:0;overflow:hidden;">
        <div class="v4-profile-cover"></div>
        <div style="padding:0 20px 20px;margin-top:-36px;">
          <div style="display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:12px;">
            <div class="v4-avatar lg" style="border:4px solid #fff;">${V4Shell.initials(p.full_name)}</div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;padding-top:42px;">${actionBtns}</div>
          </div>
          <h2 style="margin:10px 0 4px;">${UI.esc(p.full_name)} ${V4Shell.verifiedBadge(p.is_verified)}</h2>
          <div style="font-size:14px;color:#334155;">${UI.esc(p.headline || UI.accountTypeLabel(p.account_type))}</div>
          <div style="font-size:12.5px;color:#64748B;margin-top:4px;">${UI.esc(p.company_name || '')} ${p.location || p.governorate ? `• ${UI.esc(p.location || p.governorate)}` : ''}</div>
          <div style="display:flex;gap:16px;flex-wrap:wrap;margin-top:12px;font-size:13px;">
            <span><strong>${p.connections_count || 0}</strong> اتصال مهني</span>
            <span><strong>${p.followers_count || 0}</strong> متابع</span>
            <span><strong>${p.posts_count || 0}</strong> منشور</span>
          </div>
        </div>
      </div>
      <div class="v4-grid-2">
        <div class="v4-card">
          <h3 style="margin:0 0 8px;">نبذة مهنية</h3>
          <p style="font-size:13.5px;line-height:1.7;color:#334155;">${UI.esc(p.bio || 'لم تُضف نبذة بعد.')}</p>
          ${p.skills ? `<div class="v4-post-tags" style="margin-top:10px;">${p.skills.split(',').map((s) => `<span class="v4-tag">${UI.esc(s.trim())}</span>`).join('')}</div>` : ''}
          ${p.portfolio_url ? `<div style="margin-top:8px;"><a href="${UI.esc(p.portfolio_url)}" target="_blank" rel="noopener">معرض الأعمال / الموقع ↗</a></div>` : ''}
        </div>
        <div class="v4-card">
          <h3 style="margin:0 0 8px;">الشركات والمنشآت المرتبطة</h3>
          ${(p.organizations || []).map((o) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid #F1F5F9;">
              <div><strong>${UI.esc(o.name)}</strong> ${V4Shell.verifiedBadge(o.verification_status === 'verified', '')}<div style="font-size:12px;color:#64748B;">${UI.orgTypeLabel(o.org_type)} • ${UI.esc(o.governorate)}</div></div>
              <button class="btn btn-outline btn-sm" onclick="V4Shell.go('company', ${o.id})">عرض</button>
            </div>
          `).join('') || `<div style="font-size:13px;color:#64748B;">لا توجد منشآت مرتبطة حالياً</div>`}
        </div>
      </div>
      <h3 style="margin:14px 0 8px;">المنشورات (${(posts.items || []).length})</h3>
      ${(posts.items || []).map((x) => this.renderPostCard(x)).join('') || `<div class="v4-card">${UI.emptyState('لا توجد منشورات بعد')}</div>`}
    `;
  },

  async editProfileModal() {
    const p = await TexlinkAPI.get('/api/v4/profiles/me');
    UI.openModal('تعديل الملف المهني', `
      <form id="v4-prof-edit-form">
        <div class="form-grid">
          <div class="form-field"><label>الاسم الكامل</label><input class="input" name="full_name" value="${UI.esc(p.full_name)}" required /></div>
          <div class="form-field"><label>المحافظة</label><input class="input" name="governorate" value="${UI.esc(p.governorate || '')}" /></div>
          <div class="form-field"><label>العنوان المهني (Headline)</label><input class="input" name="headline" value="${UI.esc(p.headline || '')}" /></div>
          <div class="form-field"><label>المسمى الوظيفي</label><input class="input" name="job_title" value="${UI.esc(p.job_title || '')}" /></div>
          <div class="form-field"><label>الشركة / المصنع</label><input class="input" name="company_name" value="${UI.esc(p.company_name || '')}" /></div>
          <div class="form-field"><label>المهارات (مفصولة بفاصلة)</label><input class="input" name="skills" value="${UI.esc(p.skills || '')}" /></div>
          <div class="form-field"><label>رابط معرض الأعمال</label><input class="input" name="portfolio_url" value="${UI.esc(p.portfolio_url || '')}" /></div>
          <div class="form-field"><label>الخصوصية</label>
            <select class="input" name="visibility">
              <option value="public" ${p.visibility === 'public' ? 'selected' : ''}>عام</option>
              <option value="authenticated" ${p.visibility === 'authenticated' ? 'selected' : ''}>للأعضاء فقط</option>
              <option value="private" ${p.visibility === 'private' ? 'selected' : ''}>خاص</option>
            </select>
          </div>
        </div>
        <div class="form-field"><label>نبذة مهنية</label><textarea class="input" name="bio" rows="3">${UI.esc(p.bio || '')}</textarea></div>
        <button class="btn btn-primary" type="submit">حفظ التغييرات</button>
      </form>
    `);
    document.getElementById('v4-prof-edit-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      await TexlinkAPI.put('/api/v4/profiles/me', fd);
      await App.loadUser();
      UI.closeModal();
      UI.toast('تم تحديث الملف المهني');
      V4Shell.go('profile');
    };
  },

  async renderCompany(box, orgId) {
    const data = await TexlinkAPI.get(`/api/network/companies/${orgId}`);
    const c = data.company || data;
    const products = data.catalog || data.products || [];
    const services = data.services || [];
    box.innerHTML = `
      <div class="v4-card" style="padding:0;overflow:hidden;">
        <div class="v4-profile-cover"></div>
        <div style="padding:18px 20px;">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
            <div>
              <h2 style="margin:0;">${UI.esc(c.name)} ${V4Shell.verifiedBadge(c.verification_status === 'verified', 'شركة موثّقة')}</h2>
              <div style="color:#64748B;font-size:13px;margin-top:4px;">${UI.orgTypeLabel(c.org_type)} • ${UI.esc(c.governorate || '')} ${c.city ? `- ${UI.esc(c.city)}` : ''}</div>
            </div>
            <div style="display:flex;gap:8px;">
              <button class="btn btn-primary btn-sm" onclick="V4Social.toggleFollow('org', ${c.id})">متابعة الشركة</button>
              <button class="btn btn-dark btn-sm" onclick="V4Extra.inquiryModal(${c.id}, '${UI.esc(c.name)}', 'company')">إرسال استفسار أعمال</button>
              <button class="btn btn-outline btn-sm" onclick="V4Extra.reportModal('company', ${c.id})">إبلاغ</button>
            </div>
          </div>
          <p style="margin-top:12px;font-size:14px;color:#334155;">${UI.esc(c.description || '')}</p>
          ${c.specialties ? `<div class="v4-post-tags">${c.specialties.split(',').map((s) => `<span class="v4-tag">${UI.esc(s.trim())}</span>`).join('')}</div>` : ''}
        </div>
      </div>
      <div class="v4-grid-2">
        <div class="v4-card">
          <h3>المنتجات والخامات (${products.length})</h3>
          ${products.map((p) => `<div style="padding:8px 0;border-bottom:1px solid #F1F5F9;"><strong>${UI.esc(p.name)}</strong><div style="font-size:12px;color:#64748B;">${UI.fmtMoney(p.reference_price)} / ${UI.esc(p.unit)} • MOQ: ${p.moq}</div></div>`).join('') || UI.emptyState('لا توجد منتجات معروضة')}
        </div>
        <div class="v4-card">
          <h3>الخدمات المساندة (${services.length})</h3>
          ${services.map((s) => `<div style="padding:8px 0;border-bottom:1px solid #F1F5F9;"><strong>${UI.esc(s.service_name)}</strong><div style="font-size:12px;color:#64748B;">${UI.esc(s.governorate)}</div></div>`).join('') || UI.emptyState('لا توجد خدمات مسجلة')}
        </div>
      </div>
    `;
  },

  // ---------- Connections ----------
  async renderConnections(box) {
    const data = await TexlinkAPI.get('/api/v4/connections');
    box.innerHTML = `
      <h2 style="margin:0 0 14px;">شبكة التواصل المهني</h2>
      <div class="v4-kpi-row">
        <div class="v4-kpi-card gold"><div class="k">اتصالاتي المهنية</div><div class="v">${data.connections.length}</div></div>
        <div class="v4-kpi-card"><div class="k">طلبات واردة</div><div class="v">${data.incoming.length}</div></div>
        <div class="v4-kpi-card"><div class="k">طلبات مرسلة</div><div class="v">${data.outgoing.length}</div></div>
        <div class="v4-kpi-card"><div class="k">شركات أتابعها</div><div class="v">${data.followed_orgs.length}</div></div>
      </div>
      ${data.incoming.length ? `
        <div class="v4-card">
          <h3>طلبات التواصل الواردة</h3>
          ${data.incoming.map((r) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-bottom:1px solid #F1F5F9;flex-wrap:wrap;gap:8px;">
              <div><strong>${UI.esc(r.full_name)}</strong> ${V4Shell.verifiedBadge(r.is_verified, '')}<div style="font-size:12px;color:#64748B;">${UI.esc(r.headline || r.governorate || '')}</div></div>
              <div style="display:flex;gap:6px;">
                <button class="btn btn-primary btn-sm" onclick="V4Social.respondConn(${r.connection_id}, 'accept')">قبول</button>
                <button class="btn btn-outline btn-sm" onclick="V4Social.respondConn(${r.connection_id}, 'decline')">رفض</button>
              </div>
            </div>
          `).join('')}
        </div>
      ` : ''}
      <div class="v4-grid-2">
        <div class="v4-card">
          <h3>اتصالاتي الحالية (${data.connections.length})</h3>
          ${data.connections.map((c) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid #F1F5F9;">
              <div style="cursor:pointer;" onclick="V4Shell.go('profile', ${c.id})"><strong>${UI.esc(c.full_name)}</strong> ${V4Shell.verifiedBadge(c.is_verified, '')}<div style="font-size:12px;color:#64748B;">${UI.esc(c.headline || '')}</div></div>
              <button class="btn btn-dark btn-sm" onclick="V4Social.startChat(${c.id})">مراسلة</button>
            </div>
          `).join('') || UI.emptyState('ابدأ بإرسال طلبات تواصل للخبراء أدناه')}
        </div>
        <div class="v4-card">
          <h3>مقترحات للتواصل</h3>
          ${data.suggestions.map((s) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid #F1F5F9;">
              <div style="cursor:pointer;" onclick="V4Shell.go('profile', ${s.id})"><strong>${UI.esc(s.full_name)}</strong> ${V4Shell.verifiedBadge(s.is_verified, '')}<div style="font-size:12px;color:#64748B;">${UI.esc(s.headline || s.governorate || '')}</div></div>
              <button class="btn btn-primary btn-sm" onclick="V4Social.connect(${s.id})">+ تواصل</button>
            </div>
          `).join('') || UI.emptyState('لا توجد مقترحات جديدة')}
        </div>
      </div>
    `;
  },

  async connect(recipientId) {
    if (!App.user) return V4Shell.openAuth('login');
    try {
      await TexlinkAPI.post('/api/v4/connections/request', { recipient_id: recipientId });
      UI.toast('تم إرسال طلب التواصل');
      if (V4Shell.activeView === 'network') V4Shell.go('network');
      else if (V4Shell.activeView === 'profile') V4Shell.go('profile', recipientId);
    } catch (err) { UI.toast(err.message, true); }
  },

  async respondConn(connId, action) {
    await TexlinkAPI.post(`/api/v4/connections/${connId}/respond`, { action });
    UI.toast(action === 'accept' ? 'تم قبول طلب التواصل' : 'تم رفض الطلب');
    V4Shell.go('network');
  },

  async toggleFollow(targetType, targetId) {
    if (!App.user) return V4Shell.openAuth('login');
    const r = await TexlinkAPI.post('/api/v4/follows/toggle', { target_type: targetType, target_id: targetId });
    UI.toast(r.is_following ? 'تمت المتابعة' : 'تم إلغاء المتابعة');
    if (V4Shell.activeView === 'profile') V4Shell.go('profile', targetId);
  },

  // ---------- Direct Messaging ----------
  async startChat(peerId) {
    if (!App.user) return V4Shell.openAuth('login');
    const r = await TexlinkAPI.post('/api/v4/messages/conversations', { recipient_id: peerId });
    this.activeConvId = r.conversation_id;
    V4Shell.go('messages', r.conversation_id);
  },

  async renderMessages(box, convId = null) {
    const convs = await TexlinkAPI.get('/api/v4/messages/conversations');
    if (convId) this.activeConvId = Number(convId);
    else if (!this.activeConvId && convs.length) this.activeConvId = convs[0].id;

    let messagesHtml = UI.emptyState('اختر محادثة أو ابدأ مراسلة عضو من الدليل الصناعي');
    let activePeer = null;
    if (this.activeConvId) {
      activePeer = convs.find((c) => c.id === this.activeConvId);
      const res = await TexlinkAPI.get(`/api/v4/messages/conversations/${this.activeConvId}`);
      messagesHtml = (res.messages || []).map((m) => `
        <div class="v4-bubble ${m.sender_user_id === App.user.id ? 'mine' : 'theirs'}">
          <div>${UI.esc(m.body)}</div>
          <div style="font-size:10px;opacity:0.7;margin-top:3px;">${UI.esc((m.created_at || '').slice(11, 16))}</div>
        </div>
      `).join('') || UI.emptyState('لا توجد رسائل بعد. ابدأ التحية!');
    }

    box.innerHTML = `
      <h2 style="margin:0 0 12px;">الرسائل المباشرة</h2>
      <div class="v4-msg-grid">
        <div class="v4-card" style="padding:10px;">
          ${convs.map((c) => `
            <div class="v4-conv-item ${c.id === this.activeConvId ? 'active' : ''}" onclick="V4Social.renderMessages(document.getElementById('v4-content'), ${c.id})">
              <div class="v4-avatar sm">${V4Shell.initials(c.peer_name)}</div>
              <div style="flex:1;min-width:0;">
                <div style="font-weight:700;font-size:13px;">${UI.esc(c.peer_name)} ${c.unread_count ? `<span class="v4-nav-badge">${c.unread_count}</span>` : ''}</div>
                <div style="font-size:11.5px;color:#64748B;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${UI.esc(c.last_message_preview || 'محادثة جديدة')}</div>
              </div>
            </div>
          `).join('') || UI.emptyState('لا توجد محادثات بعد')}
        </div>
        <div class="v4-card v4-chat-box">
          ${activePeer ? `<div style="padding-bottom:8px;border-bottom:1px solid #E2E8F0;font-weight:700;">${UI.esc(activePeer.peer_name)} ${V4Shell.verifiedBadge(activePeer.peer_verified, '')}</div>` : ''}
          <div class="v4-chat-scroll" id="v4-chat-scroll">${messagesHtml}</div>
          ${this.activeConvId ? `
            <form id="v4-dm-form" style="display:flex;gap:8px;padding-top:10px;border-top:1px solid #E2E8F0;">
              <input class="input" name="body" placeholder="اكتب رسالتك..." required autocomplete="off" />
              <button class="btn btn-primary btn-sm" type="submit">إرسال</button>
            </form>
          ` : ''}
        </div>
      </div>
    `;
    const sc = document.getElementById('v4-chat-scroll');
    if (sc) sc.scrollTop = sc.scrollHeight;
    const dmForm = document.getElementById('v4-dm-form');
    if (dmForm) {
      dmForm.onsubmit = async (e) => {
        e.preventDefault();
        const body = e.target.body.value.trim();
        if (!body) return;
        await TexlinkAPI.post(`/api/v4/messages/conversations/${this.activeConvId}`, { body });
        this.renderMessages(box, this.activeConvId);
      };
    }
  },
};
