// TEXLINK 3.0 — Institutional Business Portal (Public Website)
window.PublicViews = {
  currentPage: 'home',
  preselectedUnit: 'procurement_sourcing',

  pages: [
    { id: 'home', label: 'الرئيسية' },
    { id: 'about', label: 'عن TEXLINK' },
    { id: 'services', label: 'خدماتنا' },
    { id: 'request-service', label: 'اطلب خدمة' },
    { id: 'manufacturing-ops', label: 'إدارة التصنيع' },
    { id: 'procurement-sourcing', label: 'التوريد والمشتريات' },
    { id: 'wholesale-distribution', label: 'التجارة والتوزيع' },
    { id: 'private-label', label: 'البراندات الخاصة' },
    { id: 'business-development', label: 'الشراكات التجارية' },
    { id: 'contact', label: 'تواصل معنا' },
  ],

  unitMeta: {
    procurement_sourcing: {
      title: 'التوريد والمشتريات (Procurement & Sourcing)',
      subtitle: 'تأمين الخامات والأقمشة ومستلزمات الإنتاج بإدارة كاملة من فريق المشتريات المؤسسي.',
      sla: 'عرض تجاري مفصل خلال 48 ساعة عمل',
      scope: [
        'دراسة المواصفات الفنية للأقمشة (التركيب، الجرام، العرض، معدل الفرد).',
        'جمع عروض الأسعار من شبكة الموردين المعتمدين داخلياً والمقارنة الفنية والمالية.',
        'التفاوض التجاري وتثبيت شروط التوريد والحد الأدنى للطلب (MOQ).',
        'الإشراف على الفحص قبل الاستلام وجدولة الشحن حتى مخزن العميل.',
      ],
      outputs: ['دراسة مواصفات وتوريد', 'عرض تجاري موحد من TEXLINK', 'عقد توريد وجدول تسليم', 'تقرير فحص واستلام'],
    },
    manufacturing_ops: {
      title: 'إدارة التصنيع (Manufacturing Operations)',
      subtitle: 'تشغيل وإدارة خطوط الإنتاج لعملائنا عبر شبكة مصانع خاضعة لإشراف TEXLINK الكامل.',
      sla: 'ترشيح الخطوط وتنفيذ العينة خلال 5–7 أيام عمل',
      scope: [
        'تخصيص خطوط الإنتاج الأنسب لطبيعة المنتج (هوديز، تيشيرت، كاجوال، كلاسيك).',
        'إدارة دورة العينات (Pre-Production Samples) والمقاسات والاعتماد الفني.',
        'متابعة مراحل القص والحياكة والتشطيب وتحديثات الإنجاز المرحلية.',
        'فحص الجودة الميداني (QC Inspection) قبل التعبئة والتسليم.',
      ],
      outputs: ['خطة تشغيل وجدول إنتاج', 'عينة معتمدة للتشغيل', 'تقارير متابعة مرحلية', 'تقرير فحص جودة QC'],
    },
    wholesale_distribution: {
      title: 'التجارة والتوزيع (Wholesale & Distribution)',
      subtitle: 'إدارة صفقات الجملة وتوزيع المنتجات الجاهزة وربط الطلبات بمصادر التوريد الموثوقة.',
      sla: 'تجهيز وجدولة التوريد خلال 3–5 أيام عمل',
      scope: [
        'تأمين طلبيات الجملة للمتاجر والموزعين بمواصفات وجودة موحدة.',
        'تجميع الطلبات التجارية للحصول على تسعير مؤسسي وتكلفة وحدة أقل.',
        'تنظيم عمليات التغليف والشحن والتسليم الموثق بين المحافظات.',
      ],
      outputs: ['عرض أسعار جملة معتمد', 'جدول تسليم وتوزيع', 'بوليصة شحن وتتبع'],
    },
    private_label: {
      title: 'البراندات الخاصة (Private Label)',
      subtitle: 'تنفيذ خط إنتاج متكامل للعلامات التجارية من الفكرة والمواصفات حتى المنتج النهائي المغلف.',
      sla: 'إطلاق الكولكشن خلال 18–25 يوم عمل',
      scope: [
        'تحويل فكرة الكولكشن إلى ملف مواصفات فني (Tech Pack & Fabric Spec).',
        'توريد الأقمشة وتنفيذ الطباعة والتطريز والتيكت والتغليف باسم العلامة التجارية.',
        'اعتماد العينات وإدارة التشغيل الكامل بضمان الجودة ومواعيد الإطلاق.',
      ],
      outputs: ['ملف مواصفات الكولكشن', 'عينة براند معتمدة', 'إنتاج كامل مغلف باسم البراند'],
    },
    business_development: {
      title: 'الشراكات التجارية (Business Development)',
      subtitle: 'هيكلة الشراكات التجارية والمشروعات الصناعية وتطوير فرص التوريد والتصنيع المشترك.',
      sla: 'جلسة هيكلة ومراجعة خلال 48 ساعة عمل',
      scope: [
        'تصميم هياكل الشراكة بين الشركاء التجاريين والمصانع والموزعين.',
        'إعداد عقود التشغيل المشترك وتحديد الحوكمة وتوزيع الأدوار والالتزامات.',
        'تطوير الحسابات المؤسسية وخطط التوسع والتصدير.',
      ],
      outputs: ['مذكرة هيكلة الشراكة', 'مسودة اتفاقية تشغيلية', 'خطة تنفيذ ومتابعة مؤشرات'],
    },
  },

  renderHeader(activePage) {
    const navBtns = this.pages
      .map(
        (p) =>
          `<button class="${activePage === p.id ? 'active' : ''}" onclick="App.goPublic('${p.id}')">${p.label}</button>`
      )
      .join('');
    return `
      <header class="pub-header">
        <div class="pub-header-inner">
          <div style="display:flex;align-items:center;gap:12px;">
            <button class="mobile-menu-btn" style="color:#fff;border-color:#444;" onclick="document.getElementById('pub-nav').classList.toggle('mobile-open')">☰</button>
            <a href="#" onclick="App.goPublic('home');return false;" class="brand-mark" style="font-size:20px;">TEXLINK <span>3.0</span></a>
          </div>
          <nav class="pub-nav" id="pub-nav">${navBtns}</nav>
          <div class="pub-actions">
            ${
              App.user
                ? `<button class="btn btn-primary btn-sm" onclick="App.goWorkspace()">بوابة التشغيل</button>`
                : `<button class="btn btn-outline btn-sm" style="color:#fff;border-color:#555;" onclick="App.goPublic('login')">دخول العملاء</button>
                   <button class="btn btn-primary btn-sm" onclick="App.goPublic('request-service')">اطلب خدمة</button>`
            }
          </div>
        </div>
      </header>
    `;
  },

  requestUnit(unitId) {
    this.preselectedUnit = unitId;
    App.goPublic('request-service');
  },

  async render(page) {
    this.currentPage = page;
    const root = document.getElementById('app-root');
    const header = this.renderHeader(page);
    root.innerHTML = `${header}<main id="pub-main"><div class="container section-pad"><p>جاري التحميل...</p></div></main>`;
    const main = document.getElementById('pub-main');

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
      main.innerHTML = `<div class="container section-pad"><div class="error-banner">${UI.esc(err.message)}</div></div>`;
    }
  },

  async renderHome(main) {
    const stats = await TexlinkAPI.get('/api/public/overview');
    main.innerHTML = `
      <section class="hero-section">
        <div class="container hero-grid">
          <div>
            <span class="hero-badge">INDUSTRIAL & COMMERCIAL BUSINESS INSTITUTION</span>
            <h1 class="hero-title">مؤسسة التشغيل التجاري والصناعي لقطاع الملابس والنسيج</h1>
            <p class="hero-sub">
              TEXLINK ليست دليلاً مفتوحاً ولا وسيط إعلانات؛ نحن مؤسسة تشغيل تدير لعملائها عمليات التوريد، التصنيع، تجارة الجملة، تنفيذ البراندات الخاصة، والشراكات التجارية من المواصفات حتى التسليم الموثق.
            </p>
            <div style="display:flex;gap:10px;flex-wrap:wrap;">
              <button class="btn btn-primary" onclick="App.goPublic('request-service')">اطلب خدمة الآن</button>
              <button class="btn btn-outline" style="color:#fff;border-color:#6B7280;" onclick="App.goPublic('services')">استكشف وحدات الأعمال</button>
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

      <section class="container section-pad">
        <div class="section-header">
          <div>
            <h2 class="section-title">وحدات أعمال TEXLINK</h2>
            <p class="section-sub">تتولى إداراتنا المتخصصة تنفيذ العمليات التجارية والصناعية نيابة عن العميل</p>
          </div>
          <button class="btn btn-dark btn-sm" onclick="App.goPublic('request-service')">تقديم طلب خدمة</button>
        </div>

        <div class="panel">
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>وحدة الأعمال</th>
                  <th>نطاق التنفيذ المؤسسي</th>
                  <th>معدل الاستجابة (SLA)</th>
                  <th>إجراء</th>
                </tr>
              </thead>
              <tbody>
                ${Object.entries(this.unitMeta).map(([id, u]) => `
                  <tr>
                    <td><strong>${UI.esc(u.title)}</strong></td>
                    <td>${UI.esc(u.subtitle)}</td>
                    <td><span class="badge badge-gold">${UI.esc(u.sla)}</span></td>
                    <td style="white-space:nowrap;">
                      <button class="btn btn-outline btn-sm" onclick="App.goPublic('${id.replace(/_/g, '-')}')">التفاصيل</button>
                      <button class="btn btn-primary btn-sm" onclick="PublicViews.requestUnit('${id}')">اطلب الخدمة</button>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>

        <div class="section-header" style="margin-top:32px;">
          <div>
            <h2 class="section-title">رحلة العميل داخل مؤسسة TEXLINK</h2>
            <p class="section-sub">حوكمة كاملة من طلب الخدمة حتى إغلاق العملية وتوثيق التسليم</p>
          </div>
        </div>
        <div class="panel">
          <div class="panel-body">
            <div class="timeline">
              <div class="timeline-item"><strong>1–2. اختيار الخدمة وإرسال الطلب:</strong> يحدد العميل وحدة الأعمال ويرسل المواصفات والكمية والجدول الزمني.</div>
              <div class="timeline-item"><strong>3–5. المراجعة والعرض التجاري الرسمي:</strong> يراجع فريق TEXLINK الطلب، يحدد النطاق، ويصدر عرضاً تجارياً رسمياً بالتكلفة والمدة.</div>
              <div class="timeline-item"><strong>6–8. الموافقة وملف التنفيذ:</strong> بموافقة العميل يُفتح عقد وملف تنفيذ تُدار فيه عمليات التوريد والتصنيع والجودة داخلياً.</div>
              <div class="timeline-item"><strong>9–10. التسليم والنتائج المالية:</strong> يُوثّق التسليم، تُغلق العملية، وتُسجل الإيرادات والتكاليف التشغيلية بشفافية.</div>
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
            <button class="btn btn-primary" onclick="App.goPublic('request-service')">ابدأ طلب خدمة مع المؤسسة</button>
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
          <button class="btn btn-primary" onclick="App.goPublic('request-service')">اطلب خدمة الآن</button>
        </div>
        ${units.map((u) => `
          <div class="panel">
            <div class="panel-header">
              <span class="panel-title">${UI.esc(u.title)}</span>
              <span class="badge badge-gold">${UI.esc(u.sla)}</span>
            </div>
            <div class="panel-body">
              <p style="margin-bottom:12px;">${UI.esc(u.short_desc)}</p>
              <ul style="padding-right:20px;margin-bottom:14px;color:var(--text-muted);">
                ${u.scope.map((s) => `<li>${UI.esc(s)}</li>`).join('')}
              </ul>
              <div style="display:flex;gap:8px;">
                <button class="btn btn-dark btn-sm" onclick="App.goPublic('${u.id.replace(/_/g, '-')}')">صفحة الوحدة</button>
                <button class="btn btn-primary btn-sm" onclick="PublicViews.requestUnit('${u.id}')">اطلب هذه الخدمة</button>
              </div>
            </div>
          </div>
        `).join('')}
      </div>
    `;
  },

  renderBusinessUnitPage(main, unitId) {
    const u = this.unitMeta[unitId];
    main.innerHTML = `
      <div class="container section-pad">
        <div class="panel">
          <div class="panel-header">
            <div>
              <h2 class="section-title">${UI.esc(u.title)}</h2>
              <p class="section-sub">${UI.esc(u.subtitle)}</p>
            </div>
            <button class="btn btn-primary" onclick="PublicViews.requestUnit('${unitId}')">اطلب هذه الخدمة الآن</button>
          </div>
          <div class="panel-body">
            <div class="notice-banner">مؤشر الاستجابة المؤسسي (SLA): <strong>${UI.esc(u.sla)}</strong></div>
            <h4 style="margin-bottom:8px;">كيف تدير TEXLINK هذه الخدمة؟</h4>
            <ul style="padding-right:20px;margin-bottom:18px;">
              ${u.scope.map((s) => `<li style="margin-bottom:6px;">${UI.esc(s)}</li>`).join('')}
            </ul>
            <h4 style="margin-bottom:8px;">المخرجات الرسمية للعميل</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:20px;">
              ${u.outputs.map((o) => `<span class="badge badge-neutral" style="padding:6px 12px;font-size:12px;">${UI.esc(o)}</span>`).join('')}
            </div>
            <button class="btn btn-dark" onclick="PublicViews.requestUnit('${unitId}')">إرسال طلب تنفيذ في ${UI.esc(u.title.split('(')[0])}</button>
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
