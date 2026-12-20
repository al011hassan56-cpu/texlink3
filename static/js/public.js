// TEXLINK 3.0 — Institutional Business Portal (Enterprise B2B SaaS UI)
window.PublicViews = {
  currentPage: 'home',
  preselectedUnit: 'procurement_sourcing',
  // Update with official WhatsApp business number (country code + number, no +)
  whatsappNumber: '201000000000',

  serviceUnitsOrder: [
    'manufacturing_ops',
    'procurement_sourcing',
    'wholesale_distribution',
    'private_label',
    'business_development',
  ],

  unitMeta: {
    manufacturing_ops: {
      title: 'إدارة التصنيع',
      fullTitle: 'إدارة التصنيع (Manufacturing Operations)',
      icon: 'factory',
      contractBadge: 'ضمان جودة QC',
      subtitle: 'تشغيل وإدارة خطوط الإنتاج عبر شبكة مصانع خاضعة لإشراف TEXLINK الكامل.',
      sla: 'عينة خلال 5–7 أيام',
      scope: [
        'تخصيص خطوط الإنتاج الأنسب لنوع المنتج والكمية.',
        'إدارة دورة العينات الذهبية واعتماد المقاسات قبل التشغيل.',
        'متابعة القص والحياكة والتشطيب مع فحص جودة QC قبل التسليم.',
        'تقارير إنجاز مرحلية موثقة حتى إتمام التعبئة والشحن.',
      ],
      outputs: ['خطة تشغيل وجدول إنتاج', 'عينة معتمدة للتشغيل', 'تقارير متابعة مرحلية', 'تقرير فحص جودة QC'],
    },
    procurement_sourcing: {
      title: 'التوريد والمشتريات',
      fullTitle: 'التوريد والمشتريات (Procurement & Sourcing)',
      icon: 'package-search',
      contractBadge: 'تعاقد مباشر',
      subtitle: 'تأمين الخامات والأقمشة ومستلزمات الإنتاج من شبكة موردين معتمدين داخلياً.',
      sla: 'عرض سعر خلال 48 ساعة',
      scope: [
        'دراسة المواصفات الفنية (التركيب، الجرام، العرض، معدل الفرد).',
        'مقارنة فنية ومالية لعروض الأسعار من الموردين المعتمدين.',
        'الإشراف على الفحص قبل الاستلام وجدولة الشحن لمخزن العميل.',
        'التفاوض التجاري وتثبيت شروط التوريد والحد الأدنى للطلب (MOQ).',
      ],
      outputs: ['دراسة مواصفات وتوريد', 'عرض تجاري موحد من TEXLINK', 'عقد توريد وجدول تسليم', 'تقرير فحص واستلام'],
    },
    wholesale_distribution: {
      title: 'التجارة والتوزيع',
      fullTitle: 'التجارة والتوزيع (Wholesale & Distribution)',
      icon: 'truck',
      contractBadge: 'توريد موثق',
      subtitle: 'إدارة صفقات الجملة وتأمين البضائع الجاهزة بشحن موثق بين المحافظات.',
      sla: 'تجهيز خلال 3–5 أيام',
      scope: [
        'تأمين طلبيات الجملة للمتاجر والموزعين بمواصفات وجودة موحدة.',
        'تسعير مؤسسي وتكلفة وحدة تنافسية عبر الشراء المجمّع.',
        'تنظيم التغليف والشحن والتتبع الكامل حتى الاستلام.',
      ],
      outputs: ['عرض أسعار جملة معتمد', 'جدول تسليم وتوزيع', 'بوليصة شحن وتتبع'],
    },
    private_label: {
      title: 'البراندات الخاصة',
      fullTitle: 'البراندات الخاصة (Private Label)',
      icon: 'sparkles',
      contractBadge: 'تصنيع متكامل',
      subtitle: 'خط إنتاج متكامل لعلامتك التجارية من الفكرة والمواصفات حتى المنتج المغلف.',
      sla: 'إطلاق خلال 18–25 يوم',
      scope: [
        'تحويل فكرة الكولكشن إلى ملف مواصفات فني (Tech Pack).',
        'توريد الأقمشة وتنفيذ الطباعة والتطريز والتيكت والتغليف.',
        'اعتماد العينات وإدارة التشغيل الكامل بضمان الجودة والموعد.',
      ],
      outputs: ['ملف مواصفات الكولكشن', 'عينة براند معتمدة', 'إنتاج كامل مغلف باسم البراند'],
    },
    business_development: {
      title: 'الشراكات التجارية',
      fullTitle: 'الشراكات التجارية (Business Development)',
      icon: 'handshake',
      contractBadge: 'اتفاقية شراكة',
      subtitle: 'هيكلة الشراكات التجارية والمشروعات الصناعية وتطوير فرص التوريد المشترك.',
      sla: 'جلسة هيكلة خلال 48 ساعة',
      scope: [
        'تصميم هياكل الشراكة بين التجار والمصانع والموزعين.',
        'إعداد العقود التشغيلية وتحديد الحوكمة وتوزيع الأدوار.',
        'تطوير الحسابات المؤسسية وخطط التوسع والتصدير.',
      ],
      outputs: ['مذكرة هيكلة الشراكة', 'مسودة اتفاقية تشغيلية', 'خطة تنفيذ ومتابعة مؤشرات'],
    },
  },

  refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      window.lucide.createIcons();
    }
  },

  renderHeader(activePage) {
    const isServicePage =
      activePage === 'services' || Boolean(this.unitMeta[activePage.replace(/-/g, '_')]);
    const dropdownItems = this.serviceUnitsOrder
      .map((id) => {
        const u = this.unitMeta[id];
        return `<button class="pub-dropdown-item" onclick="PublicViews.navigate('${id.replace(/_/g, '-')}')"><i data-lucide="${u.icon}"></i><span>${UI.esc(u.title)}</span></button>`;
      })
      .join('');

    return `
      <header class="pub-header">
        <div class="pub-header-inner">
          <div class="pub-brand-wrap">
            <button class="mobile-menu-btn" aria-label="فتح القائمة" style="color:#fff;border-color:rgba(255,255,255,0.2);" onclick="document.getElementById('pub-nav').classList.toggle('mobile-open')">
              <i data-lucide="menu" style="width:18px;height:18px;"></i>
            </button>
            <a href="#" onclick="PublicViews.navigate('home');return false;" class="brand-mark">TEXLINK <span>3.0</span></a>
          </div>

          <nav class="pub-nav" id="pub-nav" aria-label="التنقل الرئيسي">
            <button class="${activePage === 'home' ? 'active' : ''}" onclick="PublicViews.navigate('home')">الرئيسية</button>
            <button class="${activePage === 'about' ? 'active' : ''}" onclick="PublicViews.navigate('about')">عن TEXLINK</button>
            <div class="pub-dropdown" id="pub-services-dd">
              <button type="button" class="pub-dropdown-trigger ${isServicePage ? 'active' : ''}" aria-haspopup="true" onclick="document.getElementById('pub-services-dd').classList.toggle('open')">
                <span>خدماتنا</span>
                <i data-lucide="chevron-down" style="width:15px;height:15px;"></i>
              </button>
              <div class="pub-dropdown-menu" role="menu">
                ${dropdownItems}
                <div class="pub-dropdown-sep"></div>
                <button class="pub-dropdown-item" onclick="PublicViews.navigate('services')">
                  <i data-lucide="layout-grid"></i><span>عرض جميع الخدمات</span>
                </button>
              </div>
            </div>
            <button class="${activePage === 'contact' ? 'active' : ''}" onclick="PublicViews.navigate('contact')">تواصل معنا</button>
          </nav>

          <div class="pub-actions">
            ${
              App.user
                ? `<button class="btn btn-primary btn-sm" onclick="App.goWorkspace()"><i data-lucide="layout-dashboard"></i><span>بوابة التشغيل</span></button>`
                : `<button class="btn btn-nav-ghost btn-sm" onclick="PublicViews.navigate('login')">دخول العملاء</button>
                   <button class="btn btn-primary btn-sm" onclick="PublicViews.navigate('request-service')"><i data-lucide="file-text"></i><span>اطلب عرض سعر</span></button>`
            }
          </div>
        </div>
      </header>
    `;
  },

  renderFooter() {
    const waText = encodeURIComponent('مرحباً فريق TEXLINK 3.0، أرغب في الاستفسار عن خدمات التصنيع أو التوريد.');
    return `
      <footer class="pub-footer">
        <div class="container">
          <div class="pub-footer-inner">
            <div>
              <div class="brand-mark" style="font-size:20px;margin-bottom:6px;">TEXLINK <span>3.0</span></div>
              <div style="font-size:12.5px;color:#94A3B8;">مؤسسة التشغيل التجاري والصناعي لقطاع الملابس والمنسوجات</div>
            </div>
            <div class="pub-footer-links">
              <a href="#" onclick="PublicViews.navigate('home');return false;">الرئيسية</a>
              <a href="#" onclick="PublicViews.navigate('about');return false;">عن TEXLINK</a>
              <a href="#" onclick="PublicViews.navigate('services');return false;">خدماتنا</a>
              <a href="#" onclick="PublicViews.navigate('request-service');return false;">اطلب عرض سعر</a>
              <a href="#" onclick="PublicViews.navigate('contact');return false;">تواصل معنا</a>
            </div>
          </div>
          <div style="padding-top:16px;font-size:12px;color:#64748B;text-align:center;">
            © ${new Date().getFullYear()} TEXLINK 3.0 — جميع الحقوق محفوظة.
          </div>
        </div>
      </footer>
      <a class="wa-float" href="https://wa.me/${this.whatsappNumber}?text=${waText}" target="_blank" rel="noopener noreferrer" aria-label="تواصل سريع عبر واتساب" title="تواصل سريع عبر واتساب">
        <i data-lucide="message-circle"></i>
      </a>
    `;
  },

  renderServiceCardsGrid(unitsList = null) {
    const ids = unitsList ? unitsList.map((u) => u.id) : this.serviceUnitsOrder;
    return `
      <div class="services-grid">
        ${ids
          .map((id) => {
            const u = this.unitMeta[id];
            if (!u) return '';
            const bullets = u.scope.slice(0, 3);
            return `
              <article class="service-card">
                <div>
                  <div class="service-card-top">
                    <div class="service-icon-box"><i data-lucide="${u.icon}"></i></div>
                    <div class="service-badges">
                      <span class="badge badge-gold">${UI.esc(u.sla)}</span>
                      <span class="badge badge-info">${UI.esc(u.contractBadge)}</span>
                    </div>
                  </div>
                  <h3>${UI.esc(u.title)}</h3>
                  <p class="service-card-desc">${UI.esc(u.subtitle)}</p>
                  <ul class="service-checklist">
                    ${bullets.map((b) => `<li><i data-lucide="check-circle-2"></i><span>${UI.esc(b)}</span></li>`).join('')}
                  </ul>
                </div>
                <div class="service-card-actions">
                  <button class="btn btn-outline btn-sm" onclick="PublicViews.navigate('${id.replace(/_/g, '-')}')">صفحة الوحدة</button>
                  <button class="btn btn-primary btn-sm" onclick="PublicViews.requestUnit('${id}')">اطلب هذه الخدمة</button>
                </div>
              </article>
            `;
          })
          .join('')}
      </div>
    `;
  },

  navigate(page) {
    const nav = document.getElementById('pub-nav');
    if (nav) nav.classList.remove('mobile-open');
    const dd = document.getElementById('pub-services-dd');
    if (dd) dd.classList.remove('open');
    App.goPublic(page);
  },

  requestUnit(unitId) {
    this.preselectedUnit = unitId;
    this.navigate('request-service');
  },

  async render(page) {
    this.currentPage = page;
    const root = document.getElementById('app-root');
    const header = this.renderHeader(page);
    const footer = this.renderFooter();
    root.innerHTML = `${header}<main id="pub-main"><div class="container section-pad">${UI.loading('جاري تحميل الصفحة...')}</div></main>${footer}`;
    const main = document.getElementById('pub-main');
    this.refreshIcons();

    try {
      if (page === 'home') await this.renderHome(main);
      else if (page === 'about') this.renderAbout(main);
      else if (page === 'services') await this.renderServicesOverview(main);
      else if (page === 'request-service') this.renderRequestService(main);
      else if (this.unitMeta[page.replace(/-/g, '_')]) {
        this.renderBusinessUnitPage(main, page.replace(/-/g, '_'));
      } else if (page === 'contact') this.renderContact(main);
      else if (page === 'login') this.renderLogin(main);
      else if (page === 'signup') this.renderSignup(main);
      else if (page === 'recover') this.renderRecover(main);
    } catch (err) {
      main.innerHTML = `<div class="container section-pad">${UI.errorState(err.message)}</div>`;
    }
    this.refreshIcons();
  },

  async renderHome(main) {
    const stats = await TexlinkAPI.get('/api/public/overview');
    main.innerHTML = `
      <section class="hero-section">
        <div class="container hero-grid">
          <div>
            <span class="hero-badge"><i data-lucide="shield-check" style="width:14px;height:14px;"></i> منصة تشغيل B2B معتمدة لقطاع الملابس والنسيج</span>
            <h1 class="hero-title">مؤسسة التشغيل التجاري والصناعي لقطاع الملابس والنسيج</h1>
            <p class="hero-sub">
              TEXLINK تدير لعملائها دورة الأعمال الكاملة: التوريد، التصنيع، تجارة الجملة، تنفيذ البراندات الخاصة، والشراكات التجارية — من إرسال المواصفات حتى الفحص والتسليم الموثق.
            </p>
            <div style="display:flex;gap:12px;flex-wrap:wrap;">
              <button class="btn btn-primary" onclick="PublicViews.navigate('request-service')"><i data-lucide="file-text"></i><span>اطلب عرض سعر الآن</span></button>
              <button class="btn btn-nav-ghost" onclick="PublicViews.navigate('services')"><i data-lucide="layout-grid"></i><span>استكشف وحدات الأعمال</span></button>
            </div>
          </div>
          <div class="hero-metrics">
            <div class="metric-box"><div class="metric-val">${stats.business_units}</div><div class="metric-lbl">وحدات أعمال متخصصة</div></div>
            <div class="metric-box"><div class="metric-val">${stats.verified_partners}</div><div class="metric-lbl">شركاء تشغيل معتمدين داخلياً</div></div>
            <div class="metric-box"><div class="metric-val">${stats.service_requests}</div><div class="metric-lbl">طلبات خدمات مسجلة</div></div>
            <div class="metric-box"><div class="metric-val">${stats.active_executions + stats.manufacturing_ops}</div><div class="metric-lbl">ملفات تنفيذ وتشغيل</div></div>
          </div>
        </div>
      </section>

      <section class="trust-strip" aria-label="مميزات الثقة">
        <div class="container trust-grid">
          <div class="trust-item">
            <div class="trust-icon"><i data-lucide="factory"></i></div>
            <div><div class="trust-title">شبكة مصانع معتمدة</div><div class="trust-desc">خطوط إنتاج وموردون مفحوصون داخلياً</div></div>
          </div>
          <div class="trust-item">
            <div class="trust-icon"><i data-lucide="shield-check"></i></div>
            <div><div class="trust-title">فحص جودة QC</div><div class="trust-desc">تقارير جودة ميدانية قبل الشحن</div></div>
          </div>
          <div class="trust-item">
            <div class="trust-icon"><i data-lucide="clock"></i></div>
            <div><div class="trust-title">التزام بمواعيد التسليم</div><div class="trust-desc">جداول تنفيذ ومؤشرات SLA واضحة</div></div>
          </div>
          <div class="trust-item">
            <div class="trust-icon"><i data-lucide="file-signature"></i></div>
            <div><div class="trust-title">عقود رسمية موثقة</div><div class="trust-desc">نطاق عمل وتسعير شفاف ومكتوب</div></div>
          </div>
        </div>
      </section>

      <section class="container section-pad">
        <div class="section-header">
          <div>
            <h2 class="section-title">وحدات أعمال TEXLINK</h2>
            <p class="section-sub">اختر الإدارة المتخصصة لتنفيذ عملياتك التجارية أو الصناعية نيابة عنك</p>
          </div>
          <button class="btn btn-dark btn-sm" onclick="PublicViews.navigate('request-service')"><i data-lucide="plus"></i><span>تقديم طلب جديد</span></button>
        </div>
        ${this.renderServiceCardsGrid()}
      </section>

      <section class="steps-section">
        <div class="container">
          <div class="section-header">
            <div>
              <h2 class="section-title">كيف نعمل في TEXLINK؟</h2>
              <p class="section-sub">أربع خطوات واضحة تحكم كل عملية من الفكرة حتى الاستلام النهائي</p>
            </div>
          </div>
          <div class="steps-grid">
            <div class="step-card">
              <div class="step-num">1</div>
              <h4>إرسال المواصفات</h4>
              <p>حدد وحدة الأعمال وأرسل تفاصيل المنتج أو الخامة والكمية والجدول الزمني المطلوب.</p>
            </div>
            <div class="step-card">
              <div class="step-num">2</div>
              <h4>التسعير والعينة الذهبية</h4>
              <p>نصُدر عرضاً تجارياً رسمياً بالتكلفة والمدة مع تنفيذ واعتماد العينة قبل التشغيل الكامل.</p>
            </div>
            <div class="step-card">
              <div class="step-num">3</div>
              <h4>التشغيل والمتابعة</h4>
              <p>إدارة التوريد وخطوط الإنتاج مع تقارير مرحلية مستمرة لمتابعة القص والحياكة والتجهيز.</p>
            </div>
            <div class="step-card">
              <div class="step-num">4</div>
              <h4>الفحص والتسليم</h4>
              <p>فحص جودة QC نهائي، شحن موثق، وإغلاق ملف التنفيذ مع السجلات المالية الشفافة.</p>
            </div>
          </div>
        </div>
      </section>
    `;
  },

  renderAbout(main) {
    main.innerHTML = `
      <div class="container section-pad">
        <div class="panel">
          <div class="panel-header"><h2 class="section-title">عن مؤسسة TEXLINK</h2></div>
          <div class="panel-body" style="max-width:900px;">
            <p style="margin-bottom:14px;">
              <strong>TEXLINK 3.0</strong> هي مؤسسة تشغيل تجاري وصناعي متخصصة في قطاع الملابس الجاهزة والغزل والنسيج. تعمل المؤسسة كذراع تنفيذي وتنظيمي لعملائها، حيث تتولى إدارة التعاقدات، التوريد، التصنيع، فحص الجودة، والتسليم عبر إداراتها الداخلية وشبكة شركاء التشغيل المعتمدين.
            </p>
            <p style="margin-bottom:14px;">
              بخلاف المنصات الإعلانية أو الأدلة المفتوحة التي تترك الأطراف دون إشراف، تلتزم TEXLINK بإدارة دورة العمل الكاملة وفق نطاق متفق عليه، وعرض تجاري رسمي، ومتابعة مرحلية موثقة لكل عملية.
            </p>
            <div class="notice-banner">
              مبدأ الحوكمة المالية: توثق المؤسسة العروض، العقود، التكاليف، والإيرادات المرجعية بشفافية دون حفظ أموال العملاء أو تشغيل محافظ مالية خارج القنوات المرخصة.
            </div>
            <button class="btn btn-primary" onclick="PublicViews.navigate('request-service')">ابدأ طلب خدمة مع المؤسسة</button>
          </div>
        </div>
      </div>
    `;
  },

  async renderServicesOverview(main) {
    const units = await TexlinkAPI.get('/api/public/services-catalog');
    main.innerHTML = `
      <div class="container section-pad">
        <div class="section-header">
          <div><h2 class="section-title">خدمات ووحدات أعمال TEXLINK</h2><p class="section-sub">اختر الوحدة المناسبة لاحتياجك التجاري أو الصناعي</p></div>
          <button class="btn btn-primary" onclick="PublicViews.navigate('request-service')"><i data-lucide="file-text"></i><span>اطلب عرض سعر</span></button>
        </div>
        ${this.renderServiceCardsGrid(units)}
      </div>
    `;
  },

  renderBusinessUnitPage(main, unitId) {
    const u = this.unitMeta[unitId];
    main.innerHTML = `
      <div class="container section-pad">
        <div class="panel">
          <div class="panel-header">
            <div style="display:flex;align-items:center;gap:14px;">
              <div class="service-icon-box"><i data-lucide="${u.icon}"></i></div>
              <div>
                <h2 class="section-title">${UI.esc(u.fullTitle || u.title)}</h2>
                <p class="section-sub">${UI.esc(u.subtitle)}</p>
              </div>
            </div>
            <button class="btn btn-primary" onclick="PublicViews.requestUnit('${unitId}')">اطلب هذه الخدمة الآن</button>
          </div>
          <div class="panel-body">
            <div class="notice-banner" style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
              <span class="badge badge-gold">${UI.esc(u.sla)}</span>
              <span class="badge badge-info">${UI.esc(u.contractBadge)}</span>
            </div>
            <h4 style="margin-bottom:10px;">كيف تدير TEXLINK هذه الخدمة؟</h4>
            <ul class="service-checklist" style="margin-bottom:20px;">
              ${u.scope.map((s) => `<li><i data-lucide="check-circle-2"></i><span>${UI.esc(s)}</span></li>`).join('')}
            </ul>
            <h4 style="margin-bottom:10px;">المخرجات الرسمية للعميل</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:20px;">
              ${u.outputs.map((o) => `<span class="badge badge-neutral" style="padding:6px 12px;font-size:12px;">${UI.esc(o)}</span>`).join('')}
            </div>
            <button class="btn btn-dark" onclick="PublicViews.requestUnit('${unitId}')">إرسال طلب تنفيذ في ${UI.esc(u.title)}</button>
          </div>
        </div>
      </div>
    `;
  },

  renderRequestService(main) {
    const u = App.user;
    main.innerHTML = `
      <div class="container section-pad">
        <div class="panel" style="max-width:780px;margin:0 auto;">
          <div class="panel-header">
            <div>
              <h2 class="section-title">اطلب خدمة من مؤسسة TEXLINK</h2>
              <p class="section-sub">يستقبل فريقنا طلبك ويراجعه لإعداد عرض تجاري رسمي وفتح ملف التنفيذ</p>
            </div>
          </div>
          <div class="panel-body">
            <div id="srv-req-result"></div>
            <form id="srv-req-form">
              <div class="form-field">
                <label>وحدة الأعمال المطلوبة</label>
                <select class="input" name="business_unit" required>
                  ${Object.entries(this.unitMeta).map(([id, meta]) => `
                    <option value="${id}" ${this.preselectedUnit === id ? 'selected' : ''}>${UI.esc(meta.title)}</option>
                  `).join('')}
                </select>
              </div>
              <div class="form-grid">
                <div class="form-field"><label>الاسم الكامل</label><input class="input" name="contact_name" value="${UI.esc(u?.full_name || '')}" required /></div>
                <div class="form-field"><label>البريد الإلكتروني</label><input class="input" type="email" name="contact_email" value="${UI.esc(u?.email || '')}" required /></div>
                <div class="form-field"><label>رقم الهاتف</label><input class="input" name="contact_phone" value="${UI.esc(u?.phone || '')}" required /></div>
                <div class="form-field"><label>اسم الشركة / البراند</label><input class="input" name="company_name" value="${UI.esc(u?.active_org?.org_name || '')}" /></div>
                <div class="form-field"><label>المحافظة</label><input class="input" name="governorate" value="${UI.esc(u?.active_org?.governorate || 'القاهرة')}" required /></div>
                <div class="form-field"><label>الجدول الزمني المتوقع</label><input class="input" name="expected_timeline" placeholder="مثال: خلال 3 أسابيع" /></div>
              </div>
              <div class="form-field"><label>عنوان الطلب التجاري</label><input class="input" name="title" placeholder="مثال: تصنيع 1000 هودي قطن بعلامة تجارية خاصة" required /></div>
              <div class="form-grid">
                <div class="form-field"><label>الكمية التقريبية</label><input class="input" type="number" step="0.01" name="quantity" placeholder="1000" /></div>
                <div class="form-field"><label>الوحدة</label><input class="input" name="unit" value="قطعة" /></div>
                <div class="form-field"><label>الميزانية التقديرية (ج.م)</label><input class="input" type="number" step="0.01" name="target_budget" /></div>
              </div>
              <div class="form-field"><label>التفاصيل والمواصفات الفنية المطلوبة</label><textarea class="input" rows="4" name="specifications" placeholder="اذكر نوع الخامة، الألوان، المقاسات، التغليف، أو طبيعة الشراكة المطلوبة..." required></textarea></div>
              <button class="btn btn-primary" type="submit">إرسال طلب الخدمة إلى فريق TEXLINK</button>
            </form>
          </div>
        </div>
      </div>
    `;
    document.getElementById('srv-req-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target).entries());
      if (fd.quantity) fd.quantity = Number(fd.quantity);
      else delete fd.quantity;
      if (fd.target_budget) fd.target_budget = Number(fd.target_budget);
      else delete fd.target_budget;
      try {
        const res = await TexlinkAPI.post('/api/public/service-requests', fd);
        document.getElementById('srv-req-result').innerHTML = `
          <div class="notice-banner">
            <strong>${UI.esc(res.message)}</strong><br/>
            الرقم المرجعي للطلب: <strong>${UI.esc(res.request_number)}</strong>
          </div>
        `;
        UI.toast('تم إرسال طلب الخدمة بنجاح');
        e.target.reset();
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
  },

  renderContact(main) {
    main.innerHTML = `
      <div class="container section-pad">
        <div class="panel" style="max-width:680px;margin:0 auto;">
          <div class="panel-header"><h2 class="section-title">تواصل مع مؤسسة TEXLINK</h2></div>
          <div class="panel-body">
            <form id="contact-form">
              <div class="form-grid">
                <div class="form-field"><label>الاسم الكامل</label><input class="input" name="name" required /></div>
                <div class="form-field"><label>البريد الإلكتروني</label><input class="input" type="email" name="email" required /></div>
                <div class="form-field"><label>رقم الهاتف</label><input class="input" name="phone" /></div>
                <div class="form-field"><label>اسم الشركة</label><input class="input" name="company_name" /></div>
              </div>
              <div class="form-field"><label>الموضوع</label><input class="input" name="subject" required /></div>
              <div class="form-field"><label>الرسالة</label><textarea class="input" rows="4" name="message" required></textarea></div>
              <button class="btn btn-primary" type="submit">إرسال الرسالة</button>
            </form>
          </div>
        </div>
      </div>
    `;
    document.getElementById('contact-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        const res = await TexlinkAPI.post('/api/public/contact', Object.fromEntries(fd.entries()));
        UI.toast(res.message);
        e.target.reset();
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
  },

  renderLogin(main) {
    main.innerHTML = `
      <div class="auth-wrapper">
        <div class="auth-box">
          <h2 style="margin-bottom:6px;">دخول العملاء وفريق التشغيل</h2>
          <p style="color:var(--text-muted);margin-bottom:18px;">تابع طلبات الخدمة، العروض التجارية، وملفات التنفيذ</p>
          <div id="login-err"></div>
          <form id="login-form">
            <div class="form-field"><label>البريد الإلكتروني</label><input class="input" type="email" name="email" required /></div>
            <div class="form-field"><label>كلمة المرور</label><input class="input" type="password" name="password" required /></div>
            <button class="btn btn-primary" style="width:100%;margin-top:6px;" type="submit">دخول</button>
          </form>
          <div style="margin-top:14px;display:flex;justify-content:space-between;font-size:12px;">
            <a href="#" onclick="App.goPublic('recover');return false;" style="color:var(--gold-600);">نسيت كلمة المرور؟</a>
            <a href="#" onclick="App.goPublic('signup');return false;" style="color:var(--charcoal-900);font-weight:700;">تسجيل حساب عميل جديد</a>
          </div>
        </div>
      </div>
    `;
    document.getElementById('login-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        const res = await TexlinkAPI.post('/api/auth/login', Object.fromEntries(fd.entries()));
        TexlinkAPI.setToken(res.access_token);
        await App.loadUser();
        App.goWorkspace();
      } catch (err) {
        document.getElementById('login-err').innerHTML = `<div class="error-banner">${UI.esc(err.message)}</div>`;
      }
    };
  },

  renderSignup(main) {
    main.innerHTML = `
      <div class="auth-wrapper">
        <div class="auth-box" style="max-width:560px;">
          <h2 style="margin-bottom:6px;">تسجيل حساب عميل مؤسسي</h2>
          <p style="color:var(--text-muted);margin-bottom:18px;">أنشئ حساب منشأتك لمتابعة العروض التجارية وملفات التنفيذ</p>
          <div id="signup-err"></div>
          <form id="signup-form">
            <div class="form-grid">
              <div class="form-field"><label>الاسم الكامل</label><input class="input" name="full_name" required /></div>
              <div class="form-field"><label>رقم الهاتف</label><input class="input" name="phone" /></div>
              <div class="form-field"><label>البريد الإلكتروني</label><input class="input" type="email" name="email" required /></div>
              <div class="form-field"><label>كلمة المرور (8 أحرف فأكثر)</label><input class="input" type="password" name="password" minlength="8" required /></div>
              <div class="form-field"><label>اسم المنشأة / البراند</label><input class="input" name="org_name" required /></div>
              <div class="form-field"><label>طبيعة النشاط</label>
                <select class="input" name="org_type" required>
                  <option value="buyer">عميل مشتريات وتوريد</option>
                  <option value="brand">براند / علامة تجارية</option>
                  <option value="wholesaler">تاجر جملة وتوزيع</option>
                  <option value="retailer">تاجر تجزئة</option>
                  <option value="factory">شريك تشغيل — مصنع</option>
                  <option value="supplier">شريك تشغيل — مورد خامات</option>
                  <option value="carrier">شريك تشغيل — شحن</option>
                </select>
              </div>
              <div class="form-field"><label>المحافظة</label><input class="input" name="governorate" value="القاهرة" /></div>
            </div>
            <button class="btn btn-primary" style="width:100%;margin-top:8px;" type="submit">إنشاء الحساب</button>
          </form>
        </div>
      </div>
    `;
    document.getElementById('signup-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        const res = await TexlinkAPI.post('/api/auth/signup', Object.fromEntries(fd.entries()));
        TexlinkAPI.setToken(res.access_token);
        UI.toast('تم إنشاء الحساب بنجاح');
        await App.loadUser();
        App.goWorkspace();
      } catch (err) {
        document.getElementById('signup-err').innerHTML = `<div class="error-banner">${UI.esc(err.message)}</div>`;
      }
    };
  },

  renderRecover(main) {
    main.innerHTML = `
      <div class="auth-wrapper">
        <div class="auth-box">
          <h2 style="margin-bottom:10px;">استعادة كلمة المرور</h2>
          <form id="rec-req-form" style="margin-bottom:18px;">
            <div class="form-field"><label>البريد الإلكتروني</label><input class="input" type="email" name="email" required /></div>
            <button class="btn btn-dark" type="submit">طلب رمز الاستعادة</button>
          </form>
          <div id="rec-token-box"></div>
          <form id="rec-confirm-form">
            <div class="form-field"><label>رمز الاستعادة</label><input class="input" name="token" required /></div>
            <div class="form-field"><label>كلمة المرور الجديدة</label><input class="input" type="password" name="new_password" minlength="8" required /></div>
            <button class="btn btn-primary" type="submit">تعيين كلمة المرور</button>
          </form>
        </div>
      </div>
    `;
    document.getElementById('rec-req-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const res = await TexlinkAPI.post('/api/auth/password-reset/request', Object.fromEntries(fd.entries()));
      document.getElementById('rec-token-box').innerHTML = res.reset_token
        ? `<div class="notice-banner">رمز الاستعادة: <strong>${UI.esc(res.reset_token)}</strong></div>`
        : `<div class="notice-banner">${UI.esc(res.message)}</div>`;
    };
    document.getElementById('rec-confirm-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        const res = await TexlinkAPI.post('/api/auth/password-reset/confirm', Object.fromEntries(fd.entries()));
        UI.toast(res.message);
        App.goPublic('login');
      } catch (err) {
        UI.toast(err.message, true);
      }
    };
  },
};

document.addEventListener('click', (e) => {
  const dd = document.getElementById('pub-services-dd');
  if (dd && !dd.contains(e.target)) dd.classList.remove('open');
});
