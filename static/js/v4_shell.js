// TEXLINK 4.0 Mobile-First Industrial App Shell (Matches Reference Design & Real Backend APIs)
window.V4Shell = {
  activeView: 'feed',
  lang: localStorage.getItem('texlink_lang') || 'ar',
  theme: localStorage.getItem('texlink_theme') || 'light',
  unreadDms: 0,
  unreadNotifs: 0,

  logoSvg(size = 20) {
    return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M4 6H20M12 6V19M7 13H17" stroke="#B8F135" stroke-width="2.4" stroke-linecap="round"/>
      <circle cx="17.5" cy="17.5" r="2.5" fill="#10B981"/>
    </svg>`;
  },

  refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      try { window.lucide.createIcons(); } catch (_) {}
    }
  },

  t(ar, en) {
    return this.lang === 'en' ? en : ar;
  },

  setLang(lang) {
    this.lang = lang === 'en' ? 'en' : 'ar';
    localStorage.setItem('texlink_lang', this.lang);
    document.documentElement.lang = this.lang;
    document.documentElement.dir = this.lang === 'en' ? 'ltr' : 'rtl';
  },

  toggleLang() {
    this.setLang(this.lang === 'ar' ? 'en' : 'ar');
    if (this.activeView === 'landing' || !App.user) this.renderLanding();
    else this.go(this.activeView);
    if (window.V4Conversion) V4Conversion.applyHeroCopy();
  },

  setTheme(theme) {
    this.theme = theme === 'dark' ? 'dark' : 'light';
    localStorage.setItem('texlink_theme', this.theme);
    document.body.setAttribute('data-app-theme', this.theme);
    document.documentElement.setAttribute('data-app-theme', this.theme);
  },

  toggleTheme() {
    this.setTheme(this.theme === 'light' ? 'dark' : 'light');
    UI.toast(this.theme === 'dark' ? 'تم تفعيل الوضع الداكن' : 'تم تفعيل الوضع الفاتح');
    this.refreshIcons();
  },

  initials(name) {
    const parts = String(name || 'T').trim().split(/\s+/);
    if (parts.length >= 2) return (parts[0][0] + ' ' + parts[1][0]).toUpperCase();
    return String(name || 'TX').trim().slice(0, 2).toUpperCase();
  },

  verifiedIcon() {
    return `<span class="v4-verified-icon" title="${this.t('موثّق', 'Verified')}"><i data-lucide="badge-check" style="width:15px;height:15px;"></i></span>`;
  },

  verifiedBadge(isVerified, label = '') {
    if (!isVerified) return '';
    if (!label) return this.verifiedIcon();
    return `<span class="v4-verified"><i data-lucide="badge-check" style="width:12px;height:12px;"></i>${UI.esc(label)}</span>`;
  },

  async refreshCounters() {
    if (!App.user) {
      this.unreadDms = 0;
      this.unreadNotifs = 0;
      return;
    }
    try {
      const [dm, nf] = await Promise.all([
        TexlinkAPI.get('/api/v4/messages/unread-count').catch(() => ({ unread_count: 0 })),
        TexlinkAPI.get('/api/notifications').catch(() => ({ unread_count: 0 })),
      ]);
      this.unreadDms = Number(dm.unread_count || 0);
      this.unreadNotifs = Number(nf.unread_count || 0);
    } catch (_) {}
  },

  renderShellChrome(activeView, contentHtml = '') {
    const u = App.user;
    const isAdmin = u && (u.platform_role === 'admin' || ['super_admin', 'admin'].includes(u.account_type));
    const desktopLinks = [
      { id: 'feed', icon: 'home', label: this.t('الموجز', 'Feed') },
      { id: 'directory', icon: 'building-2', label: this.t('الدليل', 'Directory') },
      { id: 'market', icon: 'package-search', label: this.t('السوق', 'Market') },
      { id: 'more', icon: 'layout-grid', label: this.t('المزيد', 'More'), isMore: true },
    ];

    const bottomTabs = [
      { id: 'feed', icon: 'home', label: this.t('الموجز', 'Feed') },
      { id: 'directory', icon: 'building-2', label: this.t('الدليل', 'Directory') },
      { id: 'market', icon: 'package-search', label: this.t('السوق', 'Market') },
      { id: 'more', icon: 'layout-grid', label: this.t('المزيد', 'More') },
    ];

    const showFab = activeView === 'feed';

    document.getElementById('app-root').innerHTML = `
      <header class="v4-topbar">
        <div class="v4-topbar-inner">
          <button type="button" class="v4-brand-btn" onclick="V4Shell.go('feed')">
            <span class="tl-logo-box">${this.logoSvg(19)}</span>
            <span class="tl-wordmark">TEXLINK</span>
          </button>

          <form class="v4-search-pill" onsubmit="event.preventDefault();V4Shell.quickSearch(this.q.value);">
            <i data-lucide="search" style="width:14px;height:14px;flex-shrink:0;"></i>
            <input name="q" placeholder="${this.t('ابحث عن مصنع، قماش...', 'Search factory, fabric...')}" aria-label="Search" />
          </form>

          <div class="v4-icon-actions">
            <button type="button" class="v4-icon-btn ${activeView === 'ai' ? 'ai-active' : 'ai-idle'}" onclick="V4Shell.go('ai')" title="TEXLINK Intelligence">
              <i data-lucide="sparkles" style="width:17px;height:17px;"></i>
            </button>
            <button type="button" class="v4-icon-btn ${activeView === 'notifications' ? 'is-active' : ''}" onclick="V4Shell.go('notifications')" title="${this.t('الإشعارات', 'Notifications')}">
              <i data-lucide="bell" style="width:17px;height:17px;"></i>
              ${this.unreadNotifs > 0 ? `<span class="v4-badge-dot red">${this.unreadNotifs}</span>` : ''}
            </button>
            <button type="button" class="v4-icon-btn ${activeView === 'messages' ? 'is-active' : ''}" onclick="V4Shell.go('messages')" title="${this.t('الرسائل', 'Messages')}">
              <i data-lucide="message-square" style="width:17px;height:17px;"></i>
              ${this.unreadDms > 0 ? `<span class="v4-badge-dot emerald">${this.unreadDms}</span>` : ''}
            </button>
          </div>
        </div>
        <nav class="v4-desktop-nav" aria-label="Desktop Navigation">
          <div class="v4-desktop-nav-inner no-scrollbar">
            ${desktopLinks.map((n) => `
              <button type="button" class="v4-nav-btn ${activeView === n.id ? 'active' : ''}" onclick="${n.isMore ? 'V4Shell.openMoreMenu()' : `V4Shell.go('${n.id}')`}">
                <i data-lucide="${n.icon}" style="width:14px;height:14px;"></i>
                <span>${n.label}</span>
              </button>
            `).join('')}
            <div style="flex:1;"></div>
            <button type="button" class="v4-lang-btn" onclick="V4Shell.toggleTheme()" title="Theme">${this.theme === 'light' ? '🌙' : '☀️'}</button>
            <button type="button" class="v4-lang-btn" onclick="V4Shell.toggleLang()">${this.lang === 'ar' ? 'EN' : 'AR'}</button>
            ${u
              ? `<button type="button" class="v4-avatar sm" style="border:0;cursor:pointer;" onclick="V4Shell.go('profile')" title="${UI.esc(u.full_name)}">${this.initials(u.full_name)}</button>`
              : `<button type="button" class="btn btn-lime btn-sm" style="padding:6px 12px;" onclick="V4Shell.openAuth('login')">${this.t('دخول', 'Login')}</button>`}
          </div>
        </nav>
      </header>

      <main class="v4-page-wrap" id="v4-content">${contentHtml}</main>

      ${showFab ? `<button type="button" class="v4-fab" onclick="V4Social.openComposerSheet()" aria-label="${this.t('منشور جديد', 'New Post')}"><i data-lucide="plus" style="width:26px;height:26px;stroke-width:2.6;"></i></button>` : ''}

      <nav class="v4-mobile-bottom-nav" aria-label="Mobile Navigation">
        ${bottomTabs.map((tab) => {
          const isMore = tab.id === 'more';
          const active = !isMore && activeView === tab.id;
          return `
            <button type="button" class="${active ? 'active' : ''}" onclick="${isMore ? 'V4Shell.openMoreMenu()' : `V4Shell.go('${tab.id}')`}">
              <span class="tab-pill"><i data-lucide="${tab.icon}" style="width:19px;height:19px;"></i></span>
              <span>${tab.label}</span>
            </button>
          `;
        }).join('')}
      </nav>
    `;
    this.refreshIcons();
  },

  openMoreMenu() {
    const u = App.user;
    const isAdmin = u && (u.platform_role === 'admin' || ['super_admin', 'admin'].includes(u.account_type));
    const items = [
      { id: 'groups', icon: 'layers', label: this.t('المجتمعات المهنية', 'Groups') },
      { id: 'network', icon: 'users', label: this.t('شبكتي المهنية', 'My Network') },
      { id: 'messages', icon: 'message-square', label: this.t('المراسلات الآمنة', 'Messages') },
      { id: 'media', icon: 'newspaper', label: this.t('أخبار الصناعة', 'Industry News') },
      { id: 'academy', icon: 'graduation-cap', label: this.t('أكاديمية تيكسلينك', 'Academy') },
      { id: 'events', icon: 'calendar-days', label: this.t('الفعاليات والمعارض', 'Events') },
      { id: 'ai', icon: 'bot', label: this.t('المساعد الذكي AI', 'AI Discovery') },
      { id: 'search', icon: 'search', label: this.t('البحث الموحد', 'Unified Search') },
      ...(u ? [
        { id: 'profile', icon: 'user-circle', label: this.t('الملف الشخصي', 'My Profile') },
        { id: 'growth', icon: 'rocket', label: this.t('التفعيل والدعوات', 'Growth & Invites') },
        ...(u.active_org ? [{ id: 'company_dash', icon: 'briefcase', label: this.t('لوحة الشركة', 'Company Dash') }] : []),
        { id: 'inquiries', icon: 'send', label: this.t('استفسارات الأعمال', 'Inquiries') },
        { id: 'notifications', icon: 'bell', label: this.t('مركز الإشعارات', 'Notifications') },
        { id: 'verification', icon: 'badge-check', label: this.t('مركز التوثيق', 'Verification') },
        { id: 'ads', icon: 'megaphone', label: this.t('الإعلانات', 'Ads') },
        { id: 'analytics', icon: 'bar-chart-3', label: this.t('تحليلاتي', 'Analytics') },
        { id: 'settings', icon: 'settings', label: this.t('الإعدادات والأمان', 'Settings') },
      ] : []),
      ...(isAdmin ? [{ id: 'growth_admin', icon: 'trending-up', label: 'Growth HQ' }, { id: 'admin4', icon: 'shield-alert', label: 'TEXLINK Control' }] : []),
    ];

    UI.openModal(this.t('كل أقسام TEXLINK 4.0', 'All TEXLINK 4.0 Pages'), `
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px;">
        <button type="button" class="btn btn-outline btn-sm" style="display:flex;align-items:center;justify-content:center;gap:6px;" onclick="V4Shell.toggleLang();UI.closeModal();">
          <i data-lucide="languages" style="width:14px;height:14px;color:var(--tl-emerald);"></i>
          ${this.lang === 'ar' ? 'English (LTR)' : 'العربية (RTL)'}
        </button>
        <button type="button" class="btn btn-outline btn-sm" style="display:flex;align-items:center;justify-content:center;gap:6px;" onclick="V4Shell.toggleTheme();UI.closeModal();">
          <i data-lucide="${this.theme === 'light' ? 'moon' : 'sun'}" style="width:14px;height:14px;color:var(--tl-emerald);"></i>
          ${this.theme === 'light' ? this.t('الوضع الداكن', 'Dark') : this.t('الوضع الفاتح', 'Light')}
        </button>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px;">
        ${items.map((it) => `
          <button type="button" onclick="UI.closeModal();V4Shell.go('${it.id}')"
            style="display:flex;align-items:center;gap:8px;padding:10px 12px;border-radius:14px;border:1px solid ${this.activeView === it.id ? 'var(--tl-emerald)' : 'var(--tl-border)'};background:${this.activeView === it.id ? 'var(--tl-emerald-soft)' : 'var(--tl-surface-subtle)'};color:${this.activeView === it.id ? 'var(--tl-emerald)' : 'var(--tl-text)'};font-family:inherit;font-size:12px;font-weight:700;cursor:pointer;text-align:start;">
            <i data-lucide="${it.icon}" style="width:15px;height:15px;flex-shrink:0;"></i>
            <span>${it.label}</span>
          </button>
        `).join('')}
      </div>
      ${u
        ? `<button type="button" class="btn btn-charcoal btn-sm" style="width:100%;padding:11px;" onclick="UI.closeModal();App.logout()">${this.t('تسجيل الخروج', 'Sign Out')}</button>`
        : `<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
             <button type="button" class="btn btn-charcoal btn-sm" style="padding:11px;" onclick="UI.closeModal();V4Shell.openAuth('login')">${this.t('دخول', 'Login')}</button>
             <button type="button" class="btn btn-lime btn-sm" style="padding:11px;" onclick="UI.closeModal();V4Shell.openAuth('signup')">${this.t('انضم الآن', 'Join')}</button>
           </div>`}
    `);
    this.refreshIcons();
  },

  quickSearch(q) {
    const query = (q || '').trim();
    if (!query) { this.go('search'); return; }
    V4Extra.lastSearchQuery = query;
    this.go('search');
  },

  async go(view, param = null) {
    const authRequired = new Set(['network', 'messages', 'notifications', 'inquiries', 'company_dash', 'verification', 'ads', 'analytics', 'settings', 'growth', 'growth_admin', 'admin4']);
    if (authRequired.has(view) && !App.user) {
      UI.toast(this.t('يرجى تسجيل الدخول للوصول إلى هذا القسم', 'Please log in to continue'), true);
      this.openAuth('login');
      return;
    }
    this.activeView = view;
    await this.refreshCounters();
    this.renderShellChrome(view, UI.loading(this.t('جاري التحميل...', 'Loading...')));
    const box = document.getElementById('v4-content');
    try {
      if (view === 'feed') await V4Social.renderFeed(box, param);
      else if (view === 'profile') await V4Social.renderProfile(box, param);
      else if (view === 'company') await V4Social.renderCompany(box, param);
      else if (view === 'network') await V4Social.renderConnections(box);
      else if (view === 'messages') await V4Social.renderMessages(box, param);
      else if (view === 'directory') await V4Modules.renderDirectory(box);
      else if (view === 'market') await V4Modules.renderMarket(box);
      else if (view === 'groups') await V4Modules.renderGroups(box, param);
      else if (view === 'media') await V4Modules.renderMedia(box, param);
      else if (view === 'academy') await V4Modules.renderAcademy(box, param);
      else if (view === 'events') await V4Extra.renderEvents(box, param);
      else if (view === 'search') await V4Extra.renderSearch(box);
      else if (view === 'notifications') await V4Extra.renderNotifications(box);
      else if (view === 'inquiries') await V4Extra.renderInquiries(box);
      else if (view === 'company_dash') await V4Extra.renderCompanyDashboard(box);
      else if (view === 'settings') await V4Extra.renderSettings(box);
      else if (view === 'ai') await V4Modules.renderAI(box);
      else if (view === 'verification') await V4Modules.renderVerification(box);
      else if (view === 'ads') await V4Modules.renderAds(box);
      else if (view === 'analytics') await V4Modules.renderMyAnalytics(box);
      else if (view === 'join') await V4Growth.renderAudienceLanding(box, param);
      else if (view === 'growth') await V4Growth.renderGrowthHub(box);
      else if (view === 'growth_admin') await V4Growth.renderAdminGrowth(box, param);
      else if (view === 'admin4') await V4Modules.renderAdmin(box);
      else await V4Social.renderFeed(box);
    } catch (err) {
      box.innerHTML = UI.errorState(err.message || this.t('تعذر تحميل الصفحة', 'Failed to load page'));
    }
    this.refreshIcons();
    try { window.location.hash = param ? `#${view}/${param}` : `#${view}`; } catch (_) {}
  },

  async renderLanding() {
    this.activeView = 'landing';
    const copy = (window.V4Conversion && V4Conversion.getHeroCopy)
      ? V4Conversion.getHeroCopy()
      : {
          headline: this.t('عندك طلبية ملابس ومش لاقي مصنع؟', 'Have a clothing order and cannot find a factory?'),
          description: this.t('ابعت نوع القطعة والكمية وميعاد التسليم، وهنراجع طلبك ونرشحلك المناسب على واتساب.', 'Send the garment type, quantity, and delivery date. We review your request and share suitable options on WhatsApp.'),
          cta: this.t('ابعت طلبيتك مجاناً', 'Send Your Order Free'),
          secondary: this.t('عندك مصنع أو بتورّد خامات؟ سجّل هنا', 'Own a factory or supply fabrics? Register here'),
        };

    document.getElementById('app-root').innerHTML = `
      <header class="v4-topbar">
        <div class="v4-topbar-inner">
          <button type="button" class="v4-brand-btn" onclick="V4Shell.renderLanding()">
            <span class="tl-logo-box">${this.logoSvg(19)}</span>
            <span class="tl-wordmark">TEXLINK</span>
          </button>
          <div class="v4-icon-actions">
            <button type="button" class="v4-lang-btn" onclick="V4Shell.toggleLang()">${this.lang === 'ar' ? 'EN' : 'AR'}</button>
            <button type="button" class="btn btn-nav-ghost btn-sm" onclick="V4Shell.openAuth('login')">${this.t('دخول', 'Login')}</button>
            <button type="button" class="btn btn-lime btn-sm" style="padding:7px 14px;" onclick="window.V4Conversion ? V4Conversion.openOrderModal('topbar') : V4Shell.openAuth('signup')">${this.t('ابعت طلبيتك', 'Send Order')}</button>
          </div>
        </div>
        <nav class="v4-desktop-nav" aria-label="Primary Navigation">
          <div class="v4-desktop-nav-inner no-scrollbar">
            <button type="button" class="v4-nav-btn" onclick="V4Shell.go('feed')"><span>${this.t('الموجز', 'Feed')}</span></button>
            <button type="button" class="v4-nav-btn" onclick="V4Shell.go('directory')"><span>${this.t('الدليل', 'Directory')}</span></button>
            <button type="button" class="v4-nav-btn" onclick="V4Shell.go('market')"><span>${this.t('السوق', 'Market')}</span></button>
            <button type="button" class="v4-nav-btn" onclick="V4Shell.openMoreMenu()"><span>${this.t('المزيد', 'More')}</span></button>
          </div>
        </nav>
      </header>
      <section class="v4-hero">
        <div class="container v4-hero-conversion">
          <span class="hero-badge">${this.t('TEXLINK • شبكة تشغيل صناعة الملابس والمنسوجات', 'TEXLINK • Apparel & Textile Operations Network')}</span>
          <h1 class="v4-hero-title" id="tl-hero-title">${UI.esc(copy.headline)}</h1>
          <p class="v4-hero-sub" id="tl-hero-desc">${UI.esc(copy.description)}</p>
          <div class="v4-hero-cta">
            <button type="button" id="tl-hero-cta" class="btn btn-lime" style="padding:13px 26px;font-size:15px;font-weight:900;" onclick="V4Conversion.openOrderModal('hero')">${UI.esc(copy.cta)}</button>
            <button type="button" class="btn btn-nav-ghost" style="padding:12px 18px;background:rgba(255,255,255,0.08)!important;color:#fff!important;border-color:rgba(255,255,255,0.22)!important;" onclick="V4Modules.dirFilter.org_type='factory';V4Shell.go('directory')">${this.t('تصفح المصانع', 'Browse Factories')}</button>
          </div>
          <div style="margin-top:14px;">
            <a href="#signup" id="tl-hero-secondary" style="color:#B8F135;font-size:13px;font-weight:700;text-decoration:underline;" onclick="V4Shell.openAuth('signup');return false;">${UI.esc(copy.secondary)}</a>
          </div>
        </div>
      </section>
      <section class="container section-pad">
        <h2 style="font-size:20px;font-weight:900;margin:0 0 14px;">${this.t('إزاي بنشتغل؟', 'How It Works')}</h2>
        <div class="v4-how-grid">
          <article class="v4-feature-card"><div class="v4-step-num">1</div><h3>${this.t('ابعت طلبك', 'Send Your Request')}</h3><p>${this.t('حدد نوع القطعة والكمية وميعاد التسليم المطلوب بدون الحاجة لإنشاء حساب.', 'Share the garment type, quantity, and target delivery date without creating an account.')}</p></article>
          <article class="v4-feature-card"><div class="v4-step-num">2</div><h3>${this.t('بنراجع احتياجاتك', 'We Review Your Needs')}</h3><p>${this.t('نفهم مواصفات التصنيع والكميات المناسبة لطلبيتك.', 'We understand your manufacturing specifications and requirements.')}</p></article>
          <article class="v4-feature-card"><div class="v4-step-num">3</div><h3>${this.t('نرشحلك وانت تقرر', 'We Recommend, You Decide')}</h3><p>${this.t('تتعرف على الخيارات المناسبة وتتواصل وتختار بنفسك.', 'Explore suitable options and choose the right partner yourself.')}</p></article>
        </div>
      </section>
    `;
    this.refreshIcons();
  },

  openAuth(mode = 'login', afterView = 'feed') {
    if (mode === 'login') {
      UI.openModal(this.t('تسجيل الدخول — TEXLINK 4.0', 'Login — TEXLINK 4.0'), `
        <div id="v4-auth-err"></div>
        <form id="v4-login-form">
          <div class="form-field"><label>${this.t('اسم المستخدم أو البريد الإلكتروني', 'Username or Email')}</label><input class="input" type="text" name="email" autocomplete="username" placeholder="mohamed" required /></div>
          <div class="form-field"><label>${this.t('كلمة المرور', 'Password')}</label><input class="input" type="password" name="password" autocomplete="current-password" required /></div>
          <button class="btn btn-lime" style="width:100%;padding:12px;" type="submit">${this.t('دخول إلى المنصة', 'Sign In')}</button>
        </form>
        <div style="margin-top:12px;display:flex;justify-content:space-between;align-items:center;font-size:12.5px;flex-wrap:wrap;gap:8px;">
          <a href="#" onclick="V4Shell.openAuth('forgot');return false;" style="color:var(--tl-muted);">${this.t('نسيت كلمة المرور؟', 'Forgot password?')}</a>
          <a href="#" onclick="V4Shell.openAuth('signup');return false;" style="font-weight:800;color:var(--tl-emerald);">${this.t('إنشاء حساب جديد', 'Create new account')}</a>
        </div>
      `);
      document.getElementById('v4-login-form').onsubmit = async (e) => {
        e.preventDefault();
        try {
          const res = await TexlinkAPI.post('/api/auth/login', Object.fromEntries(new FormData(e.target).entries()));
          TexlinkAPI.setToken(res.access_token);
          await App.loadUser();
          UI.closeModal();
          V4Shell.go(afterView || 'feed');
        } catch (err) {
          document.getElementById('v4-auth-err').innerHTML = `<div class="error-banner">${UI.esc(err.message)}</div>`;
        }
      };
    } else if (mode === 'forgot') {
      UI.openModal(this.t('استعادة كلمة المرور', 'Reset Password'), `
        <div id="v4-auth-err"></div>
        <p style="font-size:12.5px;color:var(--tl-muted);margin:0 0 12px;">${this.t('أدخل بريدك الإلكتروني لإرسال رمز الاستعادة. إذا لم يصل الرمز تلقائياً (بيئة بدون SMTP)، تواصل مع إدارة المنصة.', 'Enter your email to request a password reset token. If email delivery is unavailable, contact platform support.')}</p>
        <form id="v4-forgot-form">
          <div class="form-field"><label>${this.t('البريد الإلكتروني', 'Email')}</label><input class="input" type="email" name="email" required /></div>
          <button class="btn btn-lime" style="width:100%;padding:11px;" type="submit">${this.t('طلب رمز الاستعادة', 'Request Reset Token')}</button>
        </form>
        <hr style="margin:14px 0;border:0;border-top:1px solid var(--tl-border);" />
        <form id="v4-reset-confirm-form">
          <div class="form-field"><label>${this.t('رمز الاستعادة', 'Reset Token')}</label><input class="input" type="text" name="token" required /></div>
          <div class="form-field"><label>${this.t('كلمة المرور الجديدة (8+)', 'New Password (8+)')}</label><input class="input" type="password" name="new_password" minlength="8" required /></div>
          <button class="btn btn-charcoal" style="width:100%;padding:11px;" type="submit">${this.t('تعيين كلمة المرور الجديدة', 'Set New Password')}</button>
        </form>
        <div style="margin-top:10px;text-align:center;font-size:12.5px;">
          <a href="#" onclick="V4Shell.openAuth('login');return false;" style="font-weight:700;color:var(--tl-emerald);">${this.t('العودة لتسجيل الدخول', 'Back to Login')}</a>
        </div>
      `);
      document.getElementById('v4-forgot-form').onsubmit = async (e) => {
        e.preventDefault();
        try {
          const res = await TexlinkAPI.post('/api/auth/password-reset/request', { email: e.target.email.value.trim() });
          UI.toast(res.message || this.t('تم إرسال الطلب', 'Request sent'));
          document.getElementById('v4-auth-err').innerHTML = `<div class="v4-alert ok">${UI.esc(res.message)}</div>`;
        } catch (err) {
          document.getElementById('v4-auth-err').innerHTML = `<div class="error-banner">${UI.esc(err.message)}</div>`;
        }
      };
      document.getElementById('v4-reset-confirm-form').onsubmit = async (e) => {
        e.preventDefault();
        try {
          const res = await TexlinkAPI.post('/api/auth/password-reset/confirm', Object.fromEntries(new FormData(e.target).entries()));
          UI.toast(res.message);
          V4Shell.openAuth('login');
        } catch (err) {
          document.getElementById('v4-auth-err').innerHTML = `<div class="error-banner">${UI.esc(err.message)}</div>`;
        }
      };
    } else {
      UI.openModal(this.t('انضم لشبكة الصناعة', 'Join TEXLINK 4.0'), `
        <div id="v4-auth-err"></div>
        <form id="v4-signup-form">
          <div class="form-grid">
            <div class="form-field"><label>${this.t('الاسم الكامل', 'Full Name')}</label><input class="input" name="full_name" required /></div>
            <div class="form-field"><label>${this.t('الهاتف', 'Phone')}</label><input class="input" name="phone" /></div>
            <div class="form-field"><label>${this.t('البريد الإلكتروني', 'Email')}</label><input class="input" type="email" name="email" required /></div>
            <div class="form-field"><label>${this.t('كلمة المرور (8+)', 'Password (8+)')}</label><input class="input" type="password" name="password" minlength="8" required /></div>
            <div class="form-field"><label>${this.t('نوع الحساب / الدور', 'Account Role')}</label>
              <select class="input" name="account_type" id="v4-signup-role">
                <option value="regular_user">${this.t('مصمم / خبير / محترف مستقل', 'Designer / Professional (Individual)')}</option>
                <option value="factory">${this.t('صاحب مصنع / ورشة', 'Factory / Workshop Owner')}</option>
                <option value="supplier">${this.t('مورد أقمشة وخامات', 'Fabric & Material Supplier')}</option>
                <option value="brand_owner">${this.t('صاحب براند ملابس', 'Clothing Brand Owner')}</option>
                <option value="wholesaler">${this.t('تاجر جملة / توزيع', 'Wholesaler / Trader')}</option>
                <option value="service_provider">${this.t('مقدم خدمة صناعية', 'Service Provider')}</option>
              </select>
            </div>
            <div class="form-field"><label>${this.t('المحافظة', 'Governorate')}</label><input class="input" name="governorate" value="القاهرة" /></div>
            <div class="form-field"><label>${this.t('اسم الشركة (اختياري للأفراد)', 'Company Name (optional for individuals)')}</label><input class="input" name="org_name" placeholder="${this.t('مثال: مصنع النيل للملابس', 'e.g. Nile Garments')}" /></div>
            <div class="form-field"><label>${this.t('تصنيف المنشأة (عند إضافة شركة)', 'Company Category')}</label>
              <select class="input" name="org_type">
                <option value="">${this.t('بدون منشأة الآن (حساب فردي)', 'No company yet (Individual)')}</option>
                <option value="brand">براند / علامة تجارية</option>
                <option value="factory">مصنع ملابس</option>
                <option value="supplier">مورد أقمشة وخامات</option>
                <option value="buyer">تاجر / مشتري</option>
                <option value="wholesaler">تاجر جملة</option>
                <option value="retailer">تاجر تجزئة</option>
                <option value="carrier">شحن ولوجيستيات</option>
                <option value="service_provider">خدمات مساندة</option>
              </select>
            </div>
          </div>
          <button class="btn btn-lime" style="width:100%;padding:12px;margin-top:8px;" type="submit">${this.t('إنشاء الحساب والمتابعة', 'Create Account')}</button>
        </form>
        <div style="margin-top:12px;text-align:center;font-size:12.5px;">
          <a href="#" onclick="V4Shell.openAuth('login');return false;" style="font-weight:800;color:var(--tl-emerald);">${this.t('لديك حساب بالفعل؟ تسجيل الدخول', 'Already have an account? Sign In')}</a>
        </div>
      `);
      document.getElementById('v4-signup-form').onsubmit = async (e) => {
        e.preventDefault();
        try {
          const payload = Object.fromEntries(new FormData(e.target).entries());
          if (!payload.org_name || !payload.org_name.trim() || !payload.org_type) {
            delete payload.org_name;
            delete payload.org_type;
          }
          if (window.V4Growth) Object.assign(payload, V4Growth.getAttributionPayload());
          const res = await TexlinkAPI.post('/api/auth/signup', payload);
          if (window.V4Growth) V4Growth.clearAttribution();
          TexlinkAPI.setToken(res.access_token);
          await App.loadUser();
          UI.closeModal();
          V4Extra.openOnboardingModal();
        } catch (err) {
          document.getElementById('v4-auth-err').innerHTML = `<div class="error-banner">${UI.esc(err.message)}</div>`;
        }
      };
    }
    this.refreshIcons();
  },

  async boot() {
    this.setLang(this.lang);
    this.setTheme(this.theme);
    try {
      await Promise.race([
        App.loadUser(),
        new Promise((resolve) => setTimeout(resolve, 4000)),
      ]);
    } catch (_) {}

    if (window.location.pathname.startsWith('/admin')) {
      if (App.user) this.go('admin4');
      else {
        this.renderLanding();
        this.openAuth('login', 'admin4');
      }
      return;
    }
    const rawHash = (window.location.hash || '').replace(/^#/, '');
    if (rawHash) {
      const [view, param] = rawHash.split('/');
      const known = new Set(['feed', 'profile', 'company', 'network', 'messages', 'directory', 'market', 'groups', 'media', 'academy', 'events', 'search', 'notifications', 'inquiries', 'company_dash', 'settings', 'ai', 'verification', 'ads', 'analytics', 'join', 'growth', 'growth_admin', 'admin4']);
      if (known.has(view)) {
        this.go(view, param ? Number(param) || param : null);
        return;
      }
    }
    if (App.user) this.go('feed');
    else this.renderLanding();
  },
};
