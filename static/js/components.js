// TEXLINK 4.0 Shared UI Components & Security Helpers
window.UI = {
  esc(str) {
    if (str === null || str === undefined) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  },

  safeUrl(url) {
    const u = String(url || '').trim();
    if (!u) return '';
    if (u.startsWith('/') || u.startsWith('https://') || u.startsWith('http://')) return u;
    return '';
  },

  fmtMoney(val) {
    const n = Number(val || 0);
    return n.toLocaleString('ar-EG', { minimumFractionDigits: 0, maximumFractionDigits: 2 }) + ' ج.م';
  },

  orgTypeLabel(t) {
    const map = {
      buyer: 'عميل مشتريات',
      supplier: 'شريك توريد خامات',
      factory: 'شريك تصنيع (مصنع)',
      brand: 'براند / علامة تجارية',
      wholesaler: 'تاجر جملة',
      retailer: 'تاجر تجزئة',
      carrier: 'شريك شحن',
      service_provider: 'شريك خدمات مساندة',
    };
    return map[t] || t;
  },

  accountTypeLabel(t) {
    const map = {
      super_admin: 'مدير أعلى للنظام',
      admin: 'مدير عمليات',
      factory: 'مصنع ملابس',
      supplier: 'مورد خامات',
      wholesaler: 'تاجر جملة',
      retailer: 'تاجر تجزئة',
      brand_owner: 'صاحب براند',
      service_provider: 'مقدم خدمة صناعية',
      affiliate_marketer: 'مسوق بالعمولة',
      investor_financier: 'مستثمر / ممول',
      student_graduate: 'طالب / خريج',
      regular_user: 'مستخدم',
    };
    return map[t] || t || '-';
  },

  communityCatLabel(c) {
    const map = {
      discussion: 'نقاش صناعي',
      question: 'سؤال مهني',
      training: 'فرصة تدريب',
      job: 'فرصة عمل',
      event: 'فعالية / معرض',
      insight: 'مقال وتجربة',
    };
    return map[c] || c;
  },

  businessUnitLabel(u) {
    const map = {
      procurement_sourcing: 'التوريد والمشتريات',
      manufacturing_ops: 'إدارة التصنيع',
      wholesale_distribution: 'التجارة والتوزيع',
      private_label: 'البراندات الخاصة',
      business_development: 'الشراكات التجارية',
    };
    return map[u] || u;
  },

  statusBadge(s) {
    const map = {
      verified: ['معتمد', 'badge-success'],
      pending: ['قيد المراجعة', 'badge-warning'],
      rejected: ['مرفوض', 'badge-danger'],
      suspended: ['موقوف', 'badge-danger'],
      open: ['مفتوح', 'badge-info'],
      evaluating: ['قيد التقييم', 'badge-gold'],
      awarded: ['تمت الترسية', 'badge-success'],
      closed: ['مغلق', 'badge-neutral'],
      cancelled: ['ملغي', 'badge-danger'],
      submitted: ['مُرسل للمراجعة', 'badge-info'],
      under_review: ['قيد المراجعة الفنية', 'badge-warning'],
      scoped: ['تم تحديد النطاق', 'badge-info'],
      proposal_sent: ['صدر العرض التجاري', 'badge-gold'],
      client_approved: ['تمت موافقة العميل', 'badge-success'],
      in_execution: ['قيد التنفيذ', 'badge-gold'],
      sent: ['مُرسل للعميل', 'badge-gold'],
      active: ['ساري', 'badge-success'],
      accepted: ['مقبول', 'badge-success'],
      created: ['تم الإنشاء', 'badge-info'],
      confirmed: ['مؤكد', 'badge-info'],
      in_production: ['قيد الإنتاج', 'badge-gold'],
      qc_passed: ['اجتاز الجودة', 'badge-success'],
      shipped: ['تم الشحن', 'badge-gold'],
      delivered: ['تم التسليم', 'badge-success'],
      completed: ['مكتمل', 'badge-success'],
      disputed: ['نزاع مفتوح', 'badge-danger'],
      assigned: ['مسند', 'badge-info'],
      picked_up: ['تم الاستلام', 'badge-info'],
      in_transit: ['في الطريق', 'badge-gold'],
      out_for_delivery: ['جاري التوصيل', 'badge-gold'],
      target_reached: ['اكتمل الهدف', 'badge-success'],
      locked: ['مغلق للتنفيذ', 'badge-neutral'],
      approved: ['معتمد', 'badge-success'],
      revision_requested: ['مطلوب تعديل', 'badge-warning'],
      requested: ['مطلوب عينة', 'badge-warning'],
      invoiced: ['صدرت فاتورة مرجعية', 'badge-info'],
      paid_direct: ['مدفوع مباشرة', 'badge-success'],
      fee_settled: ['تمت تسوية العملية', 'badge-success'],
      pending_direct: ['بانتظار الدفع المباشر', 'badge-warning'],
      passed: ['ناجح', 'badge-success'],
      conditional: ['مشروط', 'badge-warning'],
      failed: ['مرفوض', 'badge-danger'],
      todo: ['قائمة الانتظار', 'badge-neutral'],
      in_progress: ['جاري العمل', 'badge-gold'],
      done: ['منجز', 'badge-success'],
      blocked: ['متوقف', 'badge-danger'],
      // 9-stage commercial lifecycle
      new: ['جديد', 'badge-info'],
      quotation: ['عرض سعر', 'badge-gold'],
      processing: ['قيد التجهيز والتنفيذ', 'badge-gold'],
      collected: ['تم التحصيل', 'badge-success'],
      partial: ['تحصيل جزئي', 'badge-warning'],
      unpaid: ['غير محصل', 'badge-neutral'],
      // Financing statuses
      draft: ['مسودة', 'badge-neutral'],
      funded: ['مموّل تشغيلياً', 'badge-gold'],
      settled: ['تمت التسوية', 'badge-success'],
      // Affiliate & Digital
      pending_collection: ['بانتظار التحصيل', 'badge-warning'],
      eligible: ['مؤهل للمراجعة', 'badge-info'],
      paid: ['مدفوع', 'badge-success'],
      pending_approval: ['بانتظار الموافقة', 'badge-warning'],
      granted: ['مفعّل للتحميل', 'badge-success'],
      revoked: ['ملغي الصلاحية', 'badge-danger'],
      published: ['منشور', 'badge-success'],
      hidden: ['مخفي', 'badge-warning'],
      removed: ['محذوف', 'badge-danger'],
      read: ['مقروء', 'badge-info'],
      replied: ['تم الرد', 'badge-success'],
      declined: ['معتذر', 'badge-danger'],
      archived: ['مؤرشف', 'badge-neutral'],
    };
    const [label, cls] = map[s] || [s || '-', 'badge-neutral'];
    return `<span class="badge ${cls}">${this.esc(label)}</span>`;
  },

  toast(msg, isError = false) {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const el = document.createElement('div');
    el.className = `toast ${isError ? 'error' : ''}`;
    el.textContent = msg;
    container.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  },

  openModal(title, bodyHtml) {
    const root = document.getElementById('modal-root');
    root.innerHTML = `
      <div class="modal-backdrop" id="modal-backdrop">
        <div class="modal-card" role="dialog" aria-modal="true" aria-label="${this.esc(title)}">
          <div class="modal-header">
            <h3>${this.esc(title)}</h3>
            <button class="btn btn-outline btn-sm" id="modal-close-btn" aria-label="إغلاق النافذة">إغلاق</button>
          </div>
          <div class="modal-body">${bodyHtml}</div>
        </div>
      </div>
    `;
    document.getElementById('modal-close-btn').onclick = () => this.closeModal();
    document.getElementById('modal-backdrop').onclick = (e) => {
      if (e.target.id === 'modal-backdrop') this.closeModal();
    };
    const escHandler = (e) => {
      if (e.key === 'Escape') {
        this.closeModal();
        document.removeEventListener('keydown', escHandler);
      }
    };
    document.addEventListener('keydown', escHandler);
  },

  loading(text = 'جاري تحميل البيانات...') {
    return `<div class="loading-state" role="status"><span class="spinner" aria-hidden="true"></span><span>${this.esc(text)}</span></div>`;
  },

  emptyState(text = 'لا توجد بيانات حالياً') {
    return `<div class="empty-state">${this.esc(text)}</div>`;
  },

  errorState(text = 'حدث خطأ أثناء تحميل البيانات') {
    return `<div class="error-banner" role="alert">${this.esc(text)}</div>`;
  },

  confirm(title, message, onConfirm, confirmLabel = 'تأكيد') {
    this.openModal(title, `
      <p style="margin-bottom:16px;font-size:14px;">${this.esc(message)}</p>
      <div style="display:flex;gap:8px;justify-content:flex-end;">
        <button class="btn btn-outline btn-sm" onclick="UI.closeModal()">إلغاء</button>
        <button class="btn btn-primary btn-sm" id="ui-confirm-ok">${this.esc(confirmLabel)}</button>
      </div>
    `);
    document.getElementById('ui-confirm-ok').onclick = () => {
      this.closeModal();
      if (typeof onConfirm === 'function') onConfirm();
    };
  },

  closeModal() {
    const root = document.getElementById('modal-root');
    if (root) root.innerHTML = '';
  },

  renderBarChart(items, labelKey, valueKey, title) {
    if (!items || !items.length) {
      return `<div class="empty-state">لا توجد بيانات كافية للرسم البياني</div>`;
    }
    const maxVal = Math.max(...items.map((i) => Number(i[valueKey] || 0)), 1);
    const bars = items
      .map((item) => {
        const val = Number(item[valueKey] || 0);
        const pct = Math.max(4, Math.round((val / maxVal) * 100));
        return `
          <div style="margin-bottom:10px;">
            <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px;">
              <span>${this.esc(item[labelKey])}</span>
              <strong>${val.toLocaleString('ar-EG')}</strong>
            </div>
            <div class="progress-track">
              <div class="progress-fill" style="width:${pct}%;"></div>
            </div>
          </div>
        `;
      })
      .join('');
    return `
      <div class="panel">
        <div class="panel-header"><span class="panel-title">${this.esc(title)}</span></div>
        <div class="panel-body">${bars}</div>
      </div>
    `;
  },
};
