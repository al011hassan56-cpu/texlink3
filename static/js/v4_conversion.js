// TEXLINK 4.0 Conversion Engineering: A/B Headline Testing, UTM Attribution, Funnel Analytics & Guest Manufacturing Order Form
window.V4Conversion = {
  _submitting: false,
  _activeIdemKey: '',
  _formStarted: false,

  t(ar, en) {
    return (window.V4Shell && V4Shell.lang === 'en') ? en : ar;
  },

  getVisitorId() {
    try {
      let vid = localStorage.getItem('tl_visitor_id');
      if (!vid) {
        const rand = (window.crypto && crypto.randomUUID)
          ? crypto.randomUUID()
          : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
        vid = `v_${rand}`;
        localStorage.setItem('tl_visitor_id', vid);
      }
      return vid;
    } catch (_) {
      return `v_${Date.now().toString(36)}`;
    }
  },

  getVariant() {
    try {
      let v = localStorage.getItem('tl_ab_variant');
      if (v === 'A' || v === 'B') return v;
      // Independent 50/50 split based purely on anonymous visitor_id (NEVER utm_content)
      const vid = this.getVisitorId();
      let hash = 0;
      for (let i = 0; i < vid.length; i++) {
        hash = ((hash << 5) - hash) + vid.charCodeAt(i);
        hash |= 0;
      }
      v = (Math.abs(hash) % 2 === 0) ? 'A' : 'B';
      localStorage.setItem('tl_ab_variant', v);
      return v;
    } catch (_) {
      return 'A';
    }
  },

  captureUtm() {
    try {
      const sp = new URLSearchParams(window.location.search || '');
      const src = (sp.get('utm_source') || '').trim().slice(0, 80);
      const camp = (sp.get('utm_campaign') || '').trim().slice(0, 80);
      const cont = (sp.get('utm_content') || '').trim().slice(0, 80);
      if (src || camp || cont) {
        const saved = this.getUtm();
        const next = {
          utm_source: src || saved.utm_source || '',
          utm_campaign: camp || saved.utm_campaign || '',
          utm_content: cont || saved.utm_content || '',
        };
        localStorage.setItem('tl_utm_params', JSON.stringify(next));
      }
    } catch (_) {}
  },

  getUtm() {
    try {
      const raw = localStorage.getItem('tl_utm_params');
      if (!raw) return { utm_source: '', utm_campaign: '', utm_content: '' };
      const parsed = JSON.parse(raw);
      return {
        utm_source: String(parsed.utm_source || '').slice(0, 80),
        utm_campaign: String(parsed.utm_campaign || '').slice(0, 80),
        utm_content: String(parsed.utm_content || '').slice(0, 80),
      };
    } catch (_) {
      return { utm_source: '', utm_campaign: '', utm_content: '' };
    }
  },

  getHeroCopy() {
    const variant = this.getVariant();
    const isEn = window.V4Shell && V4Shell.lang === 'en';
    const headline = variant === 'B'
      ? (isEn ? 'Have a clothing order — or production and sourcing capacity? Start in one place' : 'عندك طلبية ملابس؟ أو قدرات تصنيع وتوريد؟ ابدأ من مكان واحد')
      : (isEn ? 'The digital industrial ecosystem uniting the apparel industry in one place' : 'البيئة الصناعية الرقمية التي تجمع أطراف صناعة الملابس في مكان واحد');
    const description = isEn
      ? 'An integrated ecosystem connecting factories, suppliers, brands, buyers, and service providers — from discovering opportunities and building relationships to turning manufacturing and sourcing needs into real business.'
      : 'منظومة متكاملة تربط المصانع والموردين والبراندات والمشترين ومقدمي الخدمات — من اكتشاف الفرص وبناء العلاقات إلى تحويل احتياجات التصنيع والتوريد إلى أعمال فعلية.';
    const cta = isEn ? 'Send Manufacturing Request Free' : 'ابعت طلب تصنيع مجاناً';
    const secondary = isEn ? 'Own a factory, supply fabrics, or offer services? Register here' : 'عندك مصنع أو تورّد خامات أو خدمات؟ سجّل منشأتك أو حسابك المهني';
    return { variant, headline, description, cta, secondary };
  },

  applyHeroCopy() {
    const copy = this.getHeroCopy();
    const hEl = document.getElementById('tl-hero-title');
    const dEl = document.getElementById('tl-hero-desc');
    const cEl = document.getElementById('tl-hero-cta');
    const sEl = document.getElementById('tl-hero-secondary');
    if (hEl) hEl.textContent = copy.headline;
    if (dEl) dEl.textContent = copy.description;
    if (cEl) cEl.textContent = copy.cta;
    if (sEl) sEl.textContent = copy.secondary;
  },

  trackEvent(eventName, dedupeKey = '') {
    try {
      const key = dedupeKey || eventName;
      const ssKey = `tl_ev_${eventName}_${key}`;
      if (eventName === 'page_view' && sessionStorage.getItem(ssKey)) return;
      if (eventName === 'form_start' && sessionStorage.getItem(ssKey)) return;
      sessionStorage.setItem(ssKey, '1');
      const utm = this.getUtm();
      const body = {
        event_name: eventName,
        variant: this.getVariant(),
        utm_source: utm.utm_source,
        utm_campaign: utm.utm_campaign,
        utm_content: utm.utm_content,
        visitor_id: this.getVisitorId(),
        dedupe_key: key,
      };
      fetch('/api/public/analytics/event', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        keepalive: true,
      }).catch(() => {});
    } catch (_) {}
  },

  boot() {
    this.captureUtm();
    this.getVariant();
    this.applyHeroCopy();
    this.trackEvent('page_view', window.location.pathname || '/');
  },

  isValidEgPhone(raw) {
    const clean = String(raw || '').replace(/[\s\-()]+/g, '');
    return /^(?:\+?20)?01[0125]\d{8}$/.test(clean) || /^\+?201[0125]\d{8}$/.test(clean);
  },

  newIdemKey() {
    return (window.crypto && crypto.randomUUID)
      ? `ord_${crypto.randomUUID()}`
      : `ord_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
  },

  openOrderModal(source = 'hero') {
    this.trackEvent('cta_click', source);
    this._formStarted = false;
    this._activeIdemKey = this.newIdemKey();
    const copy = this.getHeroCopy();
    const title = this.t('ابعت طلبية التصنيع مجاناً', 'Send Manufacturing Order Request');

    UI.openModal(title, `
      <div id="tl-order-msg"></div>
      <form id="tl-order-form" novalidate style="display:flex;flex-direction:column;gap:11px;">
        <input type="text" name="website" tabindex="-1" autocomplete="off" style="position:absolute;left:-9999px;opacity:0;height:0;width:0;" aria-hidden="true" />
        <div class="form-field">
          <label for="tl-ord-type">${this.t('نوع القطعة *', 'Garment / Product Type *')}</label>
          <input id="tl-ord-type" class="input" name="product_type" required maxlength="160" placeholder="${this.t('مثال: هودي أوفر سايز، تيشيرت قطن، بنطلون جينز...', 'e.g. Oversized hoodie, cotton t-shirt...')}" />
        </div>
        <div class="form-grid">
          <div class="form-field">
            <label for="tl-ord-qty">${this.t('الكمية المطلوبة (قطعة) *', 'Quantity (pcs) *')}</label>
            <input id="tl-ord-qty" class="input" type="number" name="quantity" min="1" step="1" required placeholder="300" />
          </div>
          <div class="form-field">
            <label for="tl-ord-date">${this.t('ميعاد التسليم المطلوب *', 'Target Delivery Date *')}</label>
            <input id="tl-ord-date" class="input" type="date" name="delivery_date" required />
          </div>
        </div>
        <div class="form-field">
          <label for="tl-ord-wa">${this.t('رقم واتساب مصري *', 'Egyptian WhatsApp Number *')}</label>
          <input id="tl-ord-wa" class="input" type="tel" name="whatsapp_number" dir="ltr" required placeholder="01012345678" />
        </div>
        <div class="form-field">
          <label for="tl-ord-notes">${this.t('ملاحظات إضافية (اختياري)', 'Additional Notes (optional)')}</label>
          <textarea id="tl-ord-notes" class="input" name="notes" rows="2" maxlength="2000" placeholder="${this.t('الخامة، المقاسات، الألوان، أو أي تفاصيل مهمة...', 'Fabric, sizes, colors, or other details...')}"></textarea>
        </div>
        <div class="form-field">
          <label for="tl-ord-img">${this.t('صورة أو مرجع للمنتج (اختياري — PNG/JPG/WEBP حتى 5 ميجا)', 'Product Reference Image (optional — PNG/JPG/WEBP up to 5MB)')}</label>
          <input id="tl-ord-img" class="input" type="file" name="attachment" accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp" />
        </div>
        <div style="font-size:12px;color:var(--tl-muted);background:var(--tl-surface-subtle);border:1px solid var(--tl-border);border-radius:10px;padding:9px 11px;line-height:1.6;">
          ${this.t('بياناتك هتُستخدم لمراجعة طلب التصنيع والتواصل معاك بخصوصه، ومش هتظهر للعامة.', 'Your data will only be used to review your manufacturing request and contact you about it. It will never be shown publicly.')}
        </div>
        <button id="tl-order-submit" class="btn btn-lime" type="submit" style="width:100%;padding:13px;font-size:14px;font-weight:900;">
          ${copy.cta}
        </button>
      </form>
    `);

    const form = document.getElementById('tl-order-form');
    const msgEl = document.getElementById('tl-order-msg');
    const submitBtn = document.getElementById('tl-order-submit');

    const markStarted = () => {
      if (!this._formStarted) {
        this._formStarted = true;
        this.trackEvent('form_start', this._activeIdemKey);
      }
    };
    form.addEventListener('input', markStarted, { once: true });
    form.addEventListener('change', markStarted, { once: true });

    const showErr = (text) => {
      msgEl.innerHTML = `<div class="error-banner" role="alert" style="margin-bottom:10px;">${UI.esc(text)}</div>`;
    };

    form.onsubmit = async (e) => {
      e.preventDefault();
      if (this._submitting) return;
      msgEl.innerHTML = '';

      const ptype = form.product_type.value.trim();
      const qty = Number(form.quantity.value);
      const ddate = form.delivery_date.value.trim();
      const wa = form.whatsapp_number.value.trim();
      const file = form.attachment.files && form.attachment.files[0];

      if (ptype.length < 2) return showErr(this.t('يرجى إدخال نوع القطعة المطلوب تصنيعها.', 'Please enter the garment/product type.'));
      if (!Number.isFinite(qty) || qty <= 0) return showErr(this.t('يرجى إدخال كمية صالحة أكبر من صفر.', 'Please enter a valid quantity greater than zero.'));
      if (!ddate) return showErr(this.t('يرجى اختيار ميعاد التسليم المطلوب.', 'Please choose a target delivery date.'));
      if (!this.isValidEgPhone(wa)) return showErr(this.t('يرجى إدخال رقم واتساب مصري صحيح (مثال: 01012345678).', 'Please enter a valid Egyptian WhatsApp number (e.g. 01012345678).'));
      if (file) {
        const ext = (file.name.split('.').pop() || '').toLowerCase();
        if (!['png', 'jpg', 'jpeg', 'webp'].includes(ext)) return showErr(this.t('يُسمح فقط بصور PNG أو JPG أو JPEG أو WEBP.', 'Only PNG, JPG, JPEG, or WEBP images are allowed.'));
        if (file.size > 5 * 1024 * 1024) return showErr(this.t('حجم الصورة يجب ألا يتجاوز 5 ميجابايت.', 'Image size must not exceed 5 MB.'));
      }

      const fd = new FormData();
      fd.append('product_type', ptype);
      fd.append('quantity', String(qty));
      fd.append('delivery_date', ddate);
      fd.append('whatsapp_number', wa);
      fd.append('notes', form.notes.value.trim());
      fd.append('website', form.website.value || '');
      fd.append('idempotency_key', this._activeIdemKey);
      fd.append('ab_variant', copy.variant);
      const utm = this.getUtm();
      fd.append('utm_source', utm.utm_source);
      fd.append('utm_campaign', utm.utm_campaign);
      fd.append('utm_content', utm.utm_content);
      fd.append('visitor_id', this.getVisitorId());
      if (file) fd.append('attachment', file);

      this._submitting = true;
      submitBtn.disabled = true;
      const origLabel = submitBtn.textContent;
      submitBtn.textContent = this.t('جاري إرسال الطلب...', 'Submitting order...');

      try {
        const res = await fetch('/api/public/order-requests', {
          method: 'POST',
          body: fd,
          credentials: 'same-origin',
        });
        let data = null;
        try { data = await res.json(); } catch (_) { data = null; }
        if (!res.ok) {
          throw new Error((data && (data.detail || data.message)) || this.t('تعذر إرسال الطلب حالياً، يرجى المحاولة مجدداً.', 'Failed to submit order. Please try again.'));
        }
        // Only show success after confirmed backend persistence!
        form.innerHTML = `
          <div style="text-align:center;padding:18px 8px;">
            <div style="font-size:36px;margin-bottom:8px;">✓</div>
            <h3 style="margin:0 0 8px;color:var(--tl-emerald);">${this.t('تم استلام طلبك بنجاح!', 'Order Request Received!')}</h3>
            <p style="font-size:13.5px;color:var(--tl-text);margin:0 0 10px;">
              ${this.t('رقم طلبك المرجعي:', 'Reference ID:')} <strong>${UI.esc(data.request_number)}</strong>
            </p>
            <p style="font-size:12.5px;color:var(--tl-muted);line-height:1.7;margin:0 0 16px;">
              ${this.t('هنراجع تفاصيل طلبيتك ونتواصل معاك على واتساب. بياناتك خاصة ومش هتظهر للعامة.', 'We will review your order details and contact you on WhatsApp. Your data stays private.')}
            </p>
            <button type="button" class="btn btn-charcoal" onclick="UI.closeModal()">${this.t('إغلاق', 'Close')}</button>
          </div>
        `;
      } catch (err) {
        showErr(err.message || this.t('تعذر الاتصال بالخادم، تأكد من الإنترنت وحاول مجدداً.', 'Connection error. Please check your internet and retry.'));
        submitBtn.disabled = false;
        submitBtn.textContent = origLabel;
      } finally {
        this._submitting = false;
      }
    };
  },
};
