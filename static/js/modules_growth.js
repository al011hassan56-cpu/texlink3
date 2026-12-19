// TEXLINK 3.0 — Modules: Order Financing & Digital Products (Calculators + Patterns Library)
window.TexlinkModules = window.TexlinkModules || {};

Object.assign(window.TexlinkModules, {
  // ======================= 3. ORDER FINANCING =======================
  async viewFinancing(el) {
    const [reqData, finMe, oppsData, dash] = await Promise.all([
      TexlinkAPI.get('/api/financing/requests').catch(() => ({ disclaimer: '', requests: [] })),
      TexlinkAPI.get('/api/financing/financiers/me').catch(() => ({ profile: null })),
      TexlinkAPI.get('/api/financing/opportunities').catch(() => null),
      TexlinkAPI.get('/api/financing/dashboard').catch(() => null),
    ]);

    const roleTitles = {
      admin: 'لوحة تمويل الإدارة',
      buyer: 'لوحة تمويل المشتري',
      supplier: 'لوحة تمويل المورد / المصنع',
      financier: 'لوحة الشريك الممول',
    };

    const dashHtml = dash ? `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header">
          <span class="panel-title">${roleTitles[dash.role_view] || 'لوحة التمويل'} — فصل القيم المتوقعة عن الفعلية</span>
          ${dash.role_view === 'financier' ? `<span class="badge ${dash.financier_verified ? 'badge-success' : 'badge-warning'}">${dash.financier_verified ? 'ممول موثّق' : 'بانتظار التوثيق'}</span>` : ''}
        </div>
        <div class="panel-body">
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;">
            <div style="background:var(--bg-subtle);padding:12px;border-radius:8px;">
              <div style="font-size:12px;font-weight:700;color:var(--text-muted);margin-bottom:6px;">القيم المتوقعة (Projected — تقديرات)</div>
              ${Object.entries(dash.projected || {}).map(([k, v]) => `<div style="display:flex;justify-content:space-between;font-size:12px;padding:2px 0;"><span>${UI.esc(k)}</span><strong>${typeof v === 'number' && v >= 100 ? UI.fmtMoney(v) : v}</strong></div>`).join('')}
            </div>
            <div style="background:var(--success-bg);padding:12px;border-radius:8px;">
              <div style="font-size:12px;font-weight:700;color:var(--success);margin-bottom:6px;">المعاملات الفعلية المسجلة (Actual)</div>
              ${Object.entries(dash.actual || {}).map(([k, v]) => `<div style="display:flex;justify-content:space-between;font-size:12px;padding:2px 0;"><span>${UI.esc(k)}</span><strong>${typeof v === 'number' && v >= 100 ? UI.fmtMoney(v) : v}</strong></div>`).join('')}
            </div>
          </div>
        </div>
      </div>` : '';

    const stages = {
      draft: 'مسودة', submitted: 'مُرسل', under_review: 'قيد المراجعة', approved: 'معتمد',
      funded: 'مموّل تشغيلياً', in_execution: 'قيد التنفيذ', delivered: 'تم التسليم',
      settled: 'تمت التسوية', closed: 'مغلق', rejected: 'مرفوض',
    };

    const reqRows = (reqData.requests || []).length
      ? `<table class="table"><thead><tr><th>رقم الطلب</th><th>المشتري / المورد</th><th>التكلفة</th><th>التمويل المطلوب</th><th>هامش الربح</th><th>الحالة</th><th>إجراء</th></tr></thead><tbody>
          ${reqData.requests.map((r) => `<tr>
            <td><strong>${UI.esc(r.financing_number)}</strong>${r.order_number ? `<div style="font-size:11px;color:var(--text-muted);">طلب: ${UI.esc(r.order_number)}</div>` : ''}</td>
            <td>${UI.esc(r.buyer_name)}<div style="font-size:11px;color:var(--text-muted);">← ${UI.esc(r.supplier_name)}</div></td>
            <td>${UI.fmtMoney(Number(r.total_order_cost) + Number(r.additional_expenses || 0))}</td>
            <td><strong style="color:var(--gold-600);">${UI.fmtMoney(r.requested_amount)}</strong></td>
            <td>${Number(r.expected_profit_margin_pct || 0).toFixed(1)}%</td>
            <td>${UI.statusBadge(r.status)}</td>
            <td><button class="btn btn-dark btn-sm" onclick="TexlinkModules.openFinancingDetail(${r.id})">التفاصيل</button></td>
          </tr>`).join('')}
        </tbody></table>`
      : `<div class="empty-state">لا توجد طلبات تمويل مسجلة حالياً</div>`;

    const oppHtml = oppsData && oppsData.opportunities
      ? `<div class="panel" style="margin-top:16px;">
          <div class="panel-header"><span class="panel-title">لوحة الممولين — فرص التمويل المتاحة (${oppsData.opportunities.length})</span></div>
          <div class="panel-body">
            ${oppsData.opportunities.length ? `<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:12px;">
              ${oppsData.opportunities.map((o) => `
                <div style="border:1px solid var(--border);border-radius:10px;padding:12px;">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                    <strong>${UI.esc(o.financing_number)}</strong>
                    ${UI.statusBadge(o.status)}
                  </div>
                  <div style="font-size:13px;font-weight:600;margin-bottom:4px;">${UI.esc(o.buyer_name)} ← ${UI.esc(o.supplier_name)}</div>
                  <div style="font-size:12px;color:var(--text-muted);margin-bottom:8px;">${UI.esc(o.product_details.slice(0, 90))}</div>
                  <div style="font-size:14px;font-weight:700;color:var(--gold-600);margin-bottom:6px;">التمويل المطلوب: ${UI.fmtMoney(o.requested_amount)}</div>
                  <div style="font-size:12px;margin-bottom:10px;">هامش متوقع: <strong>${Number(o.expected_profit_margin_pct || 0).toFixed(1)}%</strong> • التسليم: ${UI.esc(o.expected_delivery_date || 'يُحدد لاحقاً')}</div>
                  <div style="display:flex;gap:6px;">
                    <button class="btn btn-dark btn-sm" style="flex:1;" onclick="TexlinkModules.openFinancingDetail(${o.id})">تفاصيل</button>
                    <button class="btn btn-primary btn-sm" onclick="TexlinkModules.openInterestModal(${o.id}, '${UI.esc(o.financing_number)}')">إبداء اهتمام</button>
                  </div>
                </div>
              `).join('')}
            </div>` : `<div class="empty-state">لا توجد فرص تمويل مفتوحة حالياً</div>`}
          </div>
        </div>`
      : '';

    el.innerHTML = `
      <div style="background:var(--warning-bg);border:1px solid #F59E0B;color:#92400E;padding:12px 16px;border-radius:10px;margin-bottom:16px;font-size:13px;">
        <strong>تنويه تنظيمي وتشغيلي مهم:</strong> ${UI.esc(reqData.disclaimer || '')}
      </div>
      ${dashHtml}
      <div class="panel">
        <div class="panel-header">
          <div>
            <div class="panel-title">إدارة تمويل الطلبات الفعلية (Order Financing)</div>
            <div style="font-size:12px;color:var(--text-muted);">تسجيل طلبات التمويل المرتبطة بعمليات شراء فعلية ومتابعة المراجعة، الاهتمام، التحصيل، والتسوية</div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-outline btn-sm" onclick="TexlinkModules.openFinancierProfileModal()">${finMe.profile ? 'ملف الممول الخاص بي' : 'التسجيل كشريك ممول'}</button>
            <button class="btn btn-primary btn-sm" onclick="TexlinkModules.openFinancingFormModal()">+ طلب تمويل جديد</button>
          </div>
        </div>
        <div class="panel-body">${reqRows}</div>
      </div>
      ${oppHtml}
    `;
  },

  async openFinancierProfileModal() {
    const data = await TexlinkAPI.get('/api/financing/financiers/me').catch(() => ({ profile: null }));
    const p = data.profile || {};
    UI.openModal('ملف الشريك الممول / المستثمر', `
      <form onsubmit="TexlinkModules.saveFinancierProfile(event)">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
          <div><label class="label">الاسم / الكيان *</label><input name="display_name" class="input" required value="${UI.esc(p.display_name || App.user?.full_name || '')}" /></div>
          <div><label class="label">نوع الممول</label><select name="financier_type" class="input">
            <option value="individual" ${p.financier_type === 'individual' ? 'selected' : ''}>مستثمر فردي</option>
            <option value="company" ${p.financier_type === 'company' ? 'selected' : ''}>شركة تمويل / تجارة</option>
            <option value="fund" ${p.financier_type === 'fund' ? 'selected' : ''}>صندوق استثمار</option>
            <option value="institution" ${p.financier_type === 'institution' ? 'selected' : ''}>مؤسسة مالية</option>
          </select></div>
          <div><label class="label">الحد الأدنى للعملية (ج.م)</label><input name="ticket_min" type="number" min="0" class="input" value="${p.ticket_min ?? 25000}" /></div>
          <div><label class="label">الحد الأقصى للعملية (ج.م)</label><input name="ticket_max" type="number" min="0" class="input" value="${p.ticket_max ?? 500000}" /></div>
          <div><label class="label">الهاتف</label><input name="phone" class="input" value="${UI.esc(p.phone || App.user?.phone || '')}" /></div>
          <div><label class="label">القطاعات المفضلة</label><input name="preferred_sectors" class="input" value="${UI.esc(p.preferred_sectors || 'ملابس جاهزة، أقمشة، تصنيع')}" /></div>
        </div>
        <div style="margin-bottom:12px;"><label class="label">نبذة</label><textarea name="bio" class="input" rows="3">${UI.esc(p.bio || '')}</textarea></div>
        <button type="submit" class="btn btn-primary" style="width:100%;">حفظ ملف الممول</button>
      </form>
    `);
  },

  async saveFinancierProfile(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    d.ticket_min = Number(d.ticket_min);
    d.ticket_max = Number(d.ticket_max);
    try {
      const res = await TexlinkAPI.put('/api/financing/financiers/me', d);
      UI.toast(res.message);
      UI.closeModal();
      Workspace.render('financing');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openFinancingFormModal() {
    const orders = await TexlinkAPI.get('/api/orders').catch(() => []);
    const ordOpts = `<option value="">— غير مرتبط بطلب حالي —</option>` + (orders || []).map((o) => `<option value="${o.id}">${UI.esc(o.order_number)} — ${UI.esc(o.title)} (${UI.fmtMoney(o.total_amount)})</option>`).join('');
    UI.openModal('إنشاء طلب تمويل مرتبط بعملية شراء', `
      <form onsubmit="TexlinkModules.submitFinancingRequest(event)">
        <input type="hidden" name="idempotency_key" value="fnq-${Date.now()}-${Math.random().toString(36).slice(2, 7)}" />
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
          <div style="grid-column:1/-1;"><label class="label">ربط بطلب شراء مسجل (إن وجد)</label><select name="order_id" class="input">${ordOpts}</select></div>
          <div><label class="label">بيانات المشتري *</label><input name="buyer_name" class="input" required value="${UI.esc(App.user?.active_org?.org_name || '')}" /></div>
          <div><label class="label">المصنع / المورد *</label><input name="supplier_name" class="input" required /></div>
          <div><label class="label">الكمية *</label><input name="quantity" type="number" step="1" min="1" class="input" required value="500" /></div>
          <div><label class="label">الوحدة</label><input name="unit" class="input" value="قطعة" /></div>
          <div><label class="label">إجمالي تكلفة الطلب (ج.م) *</label><input name="total_order_cost" type="number" step="0.01" min="1" class="input" required /></div>
          <div><label class="label">مصاريف إضافية (ج.م)</label><input name="additional_expenses" type="number" step="0.01" min="0" class="input" value="0" /></div>
          <div><label class="label">العائد / البيع المتوقع (ج.م)</label><input name="expected_revenue" type="number" step="0.01" min="0" class="input" value="0" /></div>
          <div><label class="label">مبلغ التمويل المطلوب (ج.م) *</label><input name="requested_amount" type="number" step="0.01" min="1" class="input" required /></div>
          <div><label class="label">موعد التنفيذ</label><input name="expected_execution_date" type="date" class="input" /></div>
          <div><label class="label">موعد التسليم</label><input name="expected_delivery_date" type="date" class="input" /></div>
          <div style="grid-column:1/-1;"><label class="label">مرجع عرض السعر</label><input name="quotation_ref" class="input" placeholder="QT-..." /></div>
        </div>
        <div style="margin-bottom:10px;"><label class="label">تفاصيل المنتجات والمواصفات *</label><textarea name="product_details" class="input" rows="3" required></textarea></div>
        <label style="display:flex;gap:8px;align-items:center;font-size:12px;margin-bottom:10px;">
          <input type="checkbox" name="submit_immediately" checked /> إرسال الطلب مباشرة للمراجعة الإدارية
        </label>
        <label style="display:flex;gap:8px;align-items:center;font-size:12px;margin-bottom:14px;">
          <input type="checkbox" name="disclaimer_accepted" required checked /> أقرّ بأن التطبيق يوثّق ويتابع العمليات فقط ولا ينفذ تحويلات مالية فعلية أو يقدم ضمانات قانونية غير موثقة.
        </label>
        <button type="submit" class="btn btn-primary" style="width:100%;">حفظ طلب التمويل</button>
      </form>
    `);
  },

  async submitFinancingRequest(e) {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = {
      order_id: fd.get('order_id') ? Number(fd.get('order_id')) : null,
      buyer_name: fd.get('buyer_name'),
      supplier_name: fd.get('supplier_name'),
      product_details: fd.get('product_details'),
      quantity: Number(fd.get('quantity')),
      unit: fd.get('unit'),
      quotation_ref: fd.get('quotation_ref') || '',
      total_order_cost: Number(fd.get('total_order_cost')),
      additional_expenses: Number(fd.get('additional_expenses') || 0),
      expected_revenue: Number(fd.get('expected_revenue') || 0),
      requested_amount: Number(fd.get('requested_amount')),
      expected_execution_date: fd.get('expected_execution_date') || '',
      expected_delivery_date: fd.get('expected_delivery_date') || '',
      submit_immediately: fd.get('submit_immediately') === 'on',
      disclaimer_accepted: fd.get('disclaimer_accepted') === 'on',
      idempotency_key: fd.get('idempotency_key'),
    };
    try {
      const res = await TexlinkAPI.post('/api/financing/requests', body);
      UI.toast(`${res.message} — ${res.financing_number}`);
      UI.closeModal();
      Workspace.render('financing');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openInterestModal(reqId, finNum) {
    UI.openModal(`إبداء اهتمام تمويلي: ${finNum}`, `
      <form onsubmit="TexlinkModules.submitInterest(event, ${reqId})">
        <div style="margin-bottom:10px;"><label class="label">المبلغ المقترح (ج.م) *</label><input name="proposed_amount" type="number" step="0.01" min="1" class="input" required /></div>
        <div style="margin-bottom:10px;"><label class="label">الشروط المقترحة</label><input name="proposed_terms" class="input" placeholder="مثال: مشاركة ربح 40/60 بعد التحصيل" /></div>
        <div style="margin-bottom:14px;"><label class="label">ملاحظات</label><textarea name="notes" class="input" rows="3"></textarea></div>
        <button type="submit" class="btn btn-primary" style="width:100%;">تسجيل إبداء الاهتمام</button>
      </form>
    `);
  },

  async submitInterest(e, reqId) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    d.proposed_amount = Number(d.proposed_amount);
    try {
      const res = await TexlinkAPI.post(`/api/financing/requests/${reqId}/interest`, d);
      UI.toast(res.message);
      UI.closeModal();
      Workspace.render('financing');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openFinancingDetail(reqId) {
    try {
      const data = await TexlinkAPI.get(`/api/financing/requests/${reqId}`);
      const r = data.request;
      const isAdmin = App.user?.platform_role === 'admin';

      const adminControls = isAdmin ? `
        <div style="background:var(--bg-subtle);padding:12px;border-radius:8px;margin-top:12px;">
          <strong style="display:block;margin-bottom:8px;">تحكم الإدارة في حالة التمويل</strong>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
            <select id="fin-new-status" class="input" style="max-width:200px;">
              ${['under_review', 'approved', 'funded', 'in_execution', 'delivered', 'settled', 'closed', 'rejected'].map((s) => `<option value="${s}" ${r.status === s ? 'selected' : ''}>${s}</option>`).join('')}
            </select>
            <button class="btn btn-dark btn-sm" onclick="TexlinkModules.changeFinancingStatus(${r.id})">تحديث الحالة</button>
          </div>
          <form onsubmit="TexlinkModules.submitSettlement(event, ${r.id})" style="display:grid;grid-template-columns:1fr 1fr auto;gap:8px;align-items:end;">
            <div><label class="label">إجمالي المحصّل للتسوية (ج.م)</label><input name="collected_amount" type="number" step="0.01" required class="input" value="${r.expected_revenue || r.total_order_cost}" /></div>
            <div><label class="label">حصة الممول من الربح %</label><input name="financier_profit_share_pct" type="number" min="0" max="100" value="50" class="input" /></div>
            <button type="submit" class="btn btn-primary btn-sm">تسجيل التسوية</button>
          </form>
        </div>` : '';

      const interestsHtml = data.interests.length
        ? data.interests.map((i) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid var(--border);">
            <div><strong>${UI.esc(i.financier_name)}</strong> — ${UI.fmtMoney(i.proposed_amount)} <div style="font-size:11px;color:var(--text-muted);">${UI.esc(i.proposed_terms || '')}</div></div>
            <div style="display:flex;gap:6px;align-items:center;">${UI.statusBadge(i.status)} ${isAdmin && i.status === 'submitted' ? `<button class="btn btn-primary btn-sm" onclick="TexlinkModules.acceptInterest(${i.id})">اعتماد</button>` : ''}</div>
          </div>`).join('')
        : `<p style="font-size:12px;color:var(--text-muted);">لا توجد عروض اهتمام مسجلة.</p>`;

      const settlementHtml = data.settlement
        ? `<div style="background:var(--success-bg);padding:12px;border-radius:8px;margin-top:12px;font-size:13px;">
            <strong>التسوية النهائية (${UI.esc(data.settlement.settlement_number)}):</strong>
            المحصّل: ${UI.fmtMoney(data.settlement.collected_amount)} • صافي الربح الإجمالي: ${UI.fmtMoney(data.settlement.gross_profit)} • رسوم المنصة: ${UI.fmtMoney(data.settlement.platform_fee_amount)} • حصة الممول: ${UI.fmtMoney(data.settlement.financier_share_amount)}
          </div>`
        : '';

      UI.openModal(`ملف التمويل: ${r.financing_number}`, `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
          ${UI.statusBadge(r.status)}
          <span style="font-size:12px;color:var(--text-muted);">الممول المعتمد: ${UI.esc(r.financier_name || 'غير محدد')}</span>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:13px;background:var(--bg-subtle);padding:12px;border-radius:8px;margin-bottom:12px;">
          <div><strong>المشتري:</strong> ${UI.esc(r.buyer_name)}</div>
          <div><strong>المورد / المصنع:</strong> ${UI.esc(r.supplier_name)}</div>
          <div><strong>التكلفة + المصاريف:</strong> ${UI.fmtMoney(Number(r.total_order_cost) + Number(r.additional_expenses || 0))}</div>
          <div><strong>التمويل المطلوب:</strong> <strong style="color:var(--gold-600);">${UI.fmtMoney(r.requested_amount)}</strong></div>
          <div><strong>الربح المتوقع:</strong> ${Number(r.expected_profit_margin_pct || 0).toFixed(1)}%</div>
          <div><strong>المحصّل حتى الآن:</strong> ${UI.fmtMoney(r.collected_amount || 0)}</div>
        </div>
        <p style="font-size:13px;margin-bottom:12px;"><strong>تفاصيل العملية:</strong> ${UI.esc(r.product_details)}</p>
        <h4 style="margin-bottom:6px;">المستندات (${data.documents.length})</h4>
        <form onsubmit="TexlinkModules.uploadFinancingDoc(event, ${r.id})" style="display:flex;gap:8px;margin-bottom:10px;">
          <input type="file" name="file" class="input" required />
          <button type="submit" class="btn btn-outline btn-sm">رفع مستند</button>
        </form>
        ${data.documents.map((d) => `<div style="font-size:12px;margin-bottom:4px;"><a href="${d.url}" target="_blank" style="color:var(--info);text-decoration:underline;">${UI.esc(d.original_filename)}</a></div>`).join('')}
        <h4 style="margin:12px 0 6px;">إبداءات الاهتمام (${data.interests.length})</h4>
        ${interestsHtml}
        ${settlementHtml}
        ${adminControls}
      `);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async changeFinancingStatus(reqId) {
    const status = document.getElementById('fin-new-status').value;
    try {
      const res = await TexlinkAPI.put(`/api/financing/requests/${reqId}/status`, { status });
      UI.toast(res.message);
      this.openFinancingDetail(reqId);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async acceptInterest(interestId) {
    try {
      const res = await TexlinkAPI.post(`/api/financing/interests/${interestId}/accept`, {});
      UI.toast(res.message);
      UI.closeModal();
      Workspace.render('financing');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async submitSettlement(e, reqId) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    try {
      const res = await TexlinkAPI.post(`/api/financing/requests/${reqId}/settlement`, {
        collected_amount: Number(d.collected_amount),
        financier_profit_share_pct: Number(d.financier_profit_share_pct),
        idempotency_key: `stl-${reqId}-${Date.now()}`,
      });
      UI.toast(res.message);
      this.openFinancingDetail(reqId);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async uploadFinancingDoc(e, reqId) {
    e.preventDefault();
    const fd = new FormData(e.target);
    fd.append('entity_type', 'financing_request');
    fd.append('entity_id', String(reqId));
    fd.append('visibility', 'private');
    try {
      const res = await TexlinkAPI.upload('/api/documents/upload', fd);
      UI.toast(res.message);
      this.openFinancingDetail(reqId);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  // ======================= 4. DIGITAL PRODUCTS (CALCULATORS + PATTERNS) =======================
  async viewDigital(el) {
    const isAdmin = App.user?.platform_role === 'admin';
    const cats = await TexlinkAPI.get('/api/digital/categories').catch(() => []);
    const catOpts = cats.map((c) => `<option value="${UI.esc(c.name_ar)}">${UI.esc(c.name_ar)} (${c.products_count})</option>`).join('');
    el.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:16px;margin-bottom:20px;">
        <!-- Garment Costing Calculator -->
        <div class="panel">
          <div class="panel-header"><span class="panel-title">حاسبة تكلفة وتسعير الملابس (Garment Costing)</span></div>
          <div class="panel-body">
            <form id="calc-cost-form" onsubmit="TexlinkModules.runCostingCalc(event)">
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;">
                <div style="grid-column:1/-1;"><label class="label">اسم الموديل</label><input name="title" class="input" value="هودي أوفر سايز" /></div>
                <div><label class="label">القماش / قطعة (ج.م)</label><input name="fabric_cost_per_unit" type="number" step="0.01" min="0" value="145" class="input" required /></div>
                <div><label class="label">الإكسسوارات / قطعة</label><input name="accessories_cost_per_unit" type="number" step="0.01" min="0" value="25" class="input" /></div>
                <div><label class="label">العمالة / قطعة</label><input name="labor_cost_per_unit" type="number" step="0.01" min="0" value="55" class="input" /></div>
                <div><label class="label">التشغيل والتصنيع / قطعة</label><input name="overhead_cost_per_unit" type="number" step="0.01" min="0" value="20" class="input" /></div>
                <div><label class="label">التعبئة / قطعة</label><input name="packaging_cost_per_unit" type="number" step="0.01" min="0" value="15" class="input" /></div>
                <div><label class="label">مصاريف إضافية (إجمالي)</label><input name="extra_expenses_total" type="number" step="0.01" min="0" value="3000" class="input" /></div>
                <div><label class="label">الكمية (قطعة)</label><input name="quantity" type="number" min="1" value="300" class="input" required /></div>
                <div><label class="label">هامش الربح المستهدف %</label><input name="desired_margin_pct" type="number" step="0.1" min="0" max="90" value="25" class="input" /></div>
                <div style="grid-column:1/-1;"><label class="label">سعر البيع المتوقع (اختياري — يحسب الهامش الفعلي)</label><input name="expected_selling_price" type="number" step="0.01" min="0.01" class="input" placeholder="اتركه فارغاً لاستخدام هامش الربح المستهدف" /></div>
              </div>
              <label style="display:flex;gap:6px;align-items:center;font-size:12px;margin-bottom:10px;"><input type="checkbox" name="save_log" /> حفظ النتيجة في سجلي</label>
              <button type="submit" class="btn btn-primary" style="width:100%;">احسب التكلفة وتحليل الربح</button>
            </form>
            <div id="calc-cost-result" style="margin-top:12px;"></div>
          </div>
        </div>

        <!-- Fabric Consumption Calculator -->
        <div class="panel">
          <div class="panel-header"><span class="panel-title">حاسبة استهلاك القماش (Fabric Consumption)</span></div>
          <div class="panel-body">
            <form id="calc-fab-form" onsubmit="TexlinkModules.runFabricCalc(event)">
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;">
                <div style="grid-column:1/-1;"><label class="label">نوع المنتج</label><input name="product_type" class="input" value="هودي أوفر سايز" /></div>
                <div><label class="label">استهلاك القطعة</label><input name="consumption_per_piece" type="number" step="0.001" min="0.01" value="0.58" class="input" required /></div>
                <div><label class="label">الوحدة</label><select name="unit_type" class="input"><option value="kg">كيلوجرام (كجم)</option><option value="meter">متر</option></select></div>
                <div><label class="label">عدد القطع</label><input name="pieces_count" type="number" min="1" value="500" class="input" required /></div>
                <div><label class="label">نسبة الهالك %</label><input name="waste_pct" type="number" step="0.1" min="0" max="50" value="8" class="input" /></div>
                <div style="grid-column:1/-1;"><label class="label">سعر الكيلو أو المتر (ج.م)</label><input name="unit_price" type="number" step="0.01" min="0" value="265" class="input" required /></div>
              </div>
              <label style="display:flex;gap:6px;align-items:center;font-size:12px;margin-bottom:10px;"><input type="checkbox" name="save_log" /> حفظ النتيجة في سجلي</label>
              <button type="submit" class="btn btn-dark" style="width:100%;">احسب كمية وتكلفة الخامة</button>
            </form>
            <div id="calc-fab-result" style="margin-top:12px;"></div>
          </div>
        </div>
      </div>

      <!-- Digital Patterns Library -->
      <div class="panel">
        <div class="panel-header">
          <div>
            <div class="panel-title">مكتبة الموديلات والباترونات الرقمية (Digital Patterns Library)</div>
            <div style="font-size:12px;color:var(--text-muted);">تعرض المكتبة الملفات الفعلية المرفوعة داخل النظام فقط مع صلاحيات وصول وحقوق استخدام واضحة</div>
          </div>
          ${isAdmin ? `<button class="btn btn-primary btn-sm" onclick="TexlinkModules.openAddPatternModal()">+ إضافة باترون / ملف رقمي</button>` : ''}
        </div>
        <div class="panel-body">
          <div style="display:flex;gap:10px;margin-bottom:14px;flex-wrap:wrap;">
            <input id="pat-q" class="input" style="flex:2;min-width:180px;" placeholder="ابحث عن باترون أو موديل..." />
            <select id="pat-cat" class="input" style="flex:1;min-width:160px;"><option value="">جميع التصنيفات</option>${catOpts}</select>
            <button class="btn btn-dark btn-sm" onclick="TexlinkModules.loadPatternsGrid()">بحث وتصفية</button>
          </div>
          <div id="patterns-grid"></div>
        </div>
      </div>
    `;
    await this.loadPatternsGrid();
  },

  async runCostingCalc(e) {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = {
      title: fd.get('title'),
      fabric_cost_per_unit: Number(fd.get('fabric_cost_per_unit')),
      accessories_cost_per_unit: Number(fd.get('accessories_cost_per_unit') || 0),
      labor_cost_per_unit: Number(fd.get('labor_cost_per_unit') || 0),
      overhead_cost_per_unit: Number(fd.get('overhead_cost_per_unit') || 0),
      packaging_cost_per_unit: Number(fd.get('packaging_cost_per_unit') || 0),
      extra_expenses_total: Number(fd.get('extra_expenses_total') || 0),
      quantity: Number(fd.get('quantity')),
      desired_margin_pct: Number(fd.get('desired_margin_pct')),
      expected_selling_price: fd.get('expected_selling_price') ? Number(fd.get('expected_selling_price')) : null,
      save_log: fd.get('save_log') === 'on',
    };
    try {
      const res = await TexlinkAPI.post('/api/digital/calculators/costing', body);
      const o = res.outputs;
      const breakdownHtml = (o.cost_breakdown || []).map((b) => `
        <div style="display:flex;justify-content:space-between;font-size:12px;padding:3px 0;border-bottom:1px dashed var(--border);">
          <span>${UI.esc(b.label)}</span>
          <span>${UI.fmtMoney(b.total_amount)} (${b.share_pct}%)</span>
        </div>
      `).join('');
      document.getElementById('calc-cost-result').innerHTML = `
        <div style="background:var(--bg-subtle);padding:12px;border-radius:8px;font-size:13px;display:grid;grid-template-columns:1fr 1fr;gap:6px;">
          <div>تكلفة القطعة: <strong>${UI.fmtMoney(o.unit_cost)}</strong></div>
          <div>إجمالي التكلفة: <strong>${UI.fmtMoney(o.total_production_cost)}</strong></div>
          <div>سعر البيع: <strong style="color:var(--gold-600);">${UI.fmtMoney(o.expected_selling_price)}</strong></div>
          <div>إجمالي الإيراد المتوقع: <strong>${UI.fmtMoney(o.expected_total_revenue)}</strong></div>
          <div>الهامش الإجمالي: <strong>${o.gross_margin_pct}%</strong></div>
          <div>إجمالي الربح: <strong style="color:${o.gross_profit >= 0 ? 'var(--success)' : 'var(--danger)'};">${UI.fmtMoney(o.gross_profit)}</strong></div>
          <div style="grid-column:1/-1;margin-top:8px;"><strong>توزيع التكلفة:</strong>${breakdownHtml}</div>
        </div>
      `;
      if (res.saved_log_id) UI.toast('تم حفظ الحساب في سجلك بنجاح');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async runFabricCalc(e) {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = {
      product_type: fd.get('product_type'),
      consumption_per_piece: Number(fd.get('consumption_per_piece')),
      unit_type: fd.get('unit_type'),
      pieces_count: Number(fd.get('pieces_count')),
      waste_pct: Number(fd.get('waste_pct')),
      unit_price: Number(fd.get('unit_price')),
      save_log: fd.get('save_log') === 'on',
    };
    try {
      const res = await TexlinkAPI.post('/api/digital/calculators/fabric', body);
      const o = res.outputs;
      document.getElementById('calc-fab-result').innerHTML = `
        <div style="background:var(--bg-subtle);padding:12px;border-radius:8px;font-size:13px;display:grid;grid-template-columns:1fr 1fr;gap:6px;">
          <div>الاستهلاك الصافي: <strong>${o.net_consumption} ${o.unit_label}</strong></div>
          <div>تقدير الهالك: <strong>${o.waste_quantity} ${o.unit_label}</strong></div>
          <div>الكمية المطلوبة: <strong style="color:var(--gold-600);">${o.required_quantity} ${o.unit_label}</strong></div>
          <div>تكلفة الخامة للقطعة: <strong>${UI.fmtMoney(o.material_cost_per_piece)}</strong></div>
          <div style="grid-column:1/-1;border-top:1px solid var(--border);padding-top:6px;">إجمالي تكلفة الخامة: <strong style="color:var(--success);font-size:15px;">${UI.fmtMoney(o.material_cost_total)}</strong></div>
        </div>
      `;
      if (res.saved_log_id) UI.toast('تم حفظ الحساب في سجلك بنجاح');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async loadPatternsGrid() {
    const q = encodeURIComponent((document.getElementById('pat-q')?.value || '').trim());
    const cat = encodeURIComponent((document.getElementById('pat-cat')?.value || '').trim());
    const params = [];
    if (q) params.push(`q=${q}`);
    if (cat) params.push(`category=${cat}`);
    const box = document.getElementById('patterns-grid');
    if (!box) return;
    try {
      const data = await TexlinkAPI.get(`/api/digital/products${params.length ? '?' + params.join('&') : ''}`);
      if (!data.items.length) {
        box.innerHTML = `<div class="empty-state">لا توجد باترونات أو ملفات رقمية مرفوعة حالياً.<br><small style="color:var(--text-muted);">${UI.esc(data.notice)}</small></div>`;
        return;
      }
      box.innerHTML = `
        <div style="font-size:12px;color:var(--text-muted);margin-bottom:10px;">إجمالي المنتجات الفعلية المتاحة: <strong>${data.total_available}</strong> — ${UI.esc(data.notice)}</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px;">
          ${data.items.map((p) => `
            <div style="border:1px solid var(--border);border-radius:10px;padding:12px;">
              <div style="display:flex;justify-content:space-between;margin-bottom:6px;">
                <span class="badge badge-gold">${UI.esc(p.category)}</span>
                <span style="font-size:11px;color:var(--text-muted);">${UI.esc(p.code)}</span>
              </div>
              <h4 style="margin-bottom:4px;">${UI.esc(p.title)}</h4>
              <p style="font-size:12px;color:var(--text-muted);margin-bottom:8px;">${UI.esc(p.description.slice(0, 100))}</p>
              <div style="font-size:12px;margin-bottom:8px;">المقاسات: ${UI.esc(p.size_range)} • ملفات: <strong>${p.files_count}</strong></div>
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <strong>${p.price == 0 ? 'مجاني' : UI.fmtMoney(p.price)}</strong>
                <button class="btn btn-dark btn-sm" onclick="TexlinkModules.openPatternDetail(${p.id})">عرض / تحميل</button>
              </div>
            </div>
          `).join('')}
        </div>
      `;
    } catch (err) {
      box.innerHTML = `<div class="empty-state" style="color:var(--danger);">${UI.esc(err.message)}</div>`;
    }
  },

  async openPatternDetail(productId) {
    try {
      const data = await TexlinkAPI.get(`/api/digital/products/${productId}`);
      const p = data.product;
      const isAdmin = App.user?.platform_role === 'admin';
      const filesHtml = data.files.length
        ? data.files.map((f) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid var(--border);">
            <div><strong>${UI.esc(f.file_label)}</strong> (${UI.esc(f.file_format)}) ${f.is_preview ? '<span class="badge badge-info">معاينة</span>' : ''}</div>
            ${f.download_url ? `<a class="btn btn-primary btn-sm" href="${f.download_url}" target="_blank">تحميل</a>` : `<span class="badge badge-warning">يتطلب صلاحية</span>`}
          </div>`).join('')
        : `<p style="font-size:12px;color:var(--text-muted);">لم يتم إرفاق ملفات فعلية بعد.</p>`;

      UI.openModal(p.title, `
        <div style="margin-bottom:10px;"><span class="badge badge-gold">${UI.esc(p.category)}</span> <span class="badge badge-neutral">${UI.esc(p.size_range)}</span></div>
        <p style="margin-bottom:10px;">${UI.esc(p.description)}</p>
        <div style="background:var(--bg-subtle);padding:10px;border-radius:8px;font-size:12px;margin-bottom:12px;">
          <strong>حقوق الاستخدام:</strong> ${UI.esc(p.usage_rights)}
        </div>
        <h4 style="margin-bottom:6px;">الملفات القابلة للتنزيل</h4>
        ${filesHtml}
        ${!data.has_access && App.user ? `<div style="margin-top:12px;"><button class="btn btn-primary" style="width:100%;" onclick="TexlinkModules.requestPatternAccess(${p.id})">طلب شراء / تفعيل صلاحية التحميل (${UI.fmtMoney(p.price)})</button></div>` : ''}
        ${isAdmin ? `
          <hr style="margin:14px 0;border:none;border-top:1px solid var(--border);" />
          <h4 style="margin-bottom:6px;">إرفاق ملف فعلي (للإدارة)</h4>
          <form onsubmit="TexlinkModules.uploadAndAttachPatternFile(event, ${p.id})" style="display:grid;gap:8px;">
            <input name="file_label" class="input" placeholder="عنوان الملف (مثال: باترون DXF أساسي)" required />
            <input type="file" name="file" class="input" required />
            <label style="font-size:12px;"><input type="checkbox" name="is_preview" /> ملف معاينة عام</label>
            <button type="submit" class="btn btn-dark btn-sm">رفع وإرفاق الملف</button>
          </form>
        ` : ''}
      `);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async requestPatternAccess(productId) {
    try {
      const res = await TexlinkAPI.post(`/api/digital/products/${productId}/request-access`, {});
      UI.toast(res.message);
      this.openPatternDetail(productId);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  openAddPatternModal() {
    UI.openModal('إضافة باترون أو منتج رقمي جديد', `
      <form onsubmit="TexlinkModules.submitNewPattern(event)">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
          <div style="grid-column:1/-1;"><label class="label">العنوان *</label><input name="title" class="input" required /></div>
          <div><label class="label">النوع</label><select name="product_type" class="input"><option value="pattern">باترون</option><option value="tech_pack">Tech Pack</option><option value="guide">دليل فني</option><option value="template">قالب جاهز</option></select></div>
          <div><label class="label">التصنيف</label><input name="category" class="input" value="هوديز وسويت شيرت" /></div>
          <div><label class="label">المقاسات</label><input name="size_range" class="input" value="S - XXL" /></div>
          <div><label class="label">السعر (ج.م)</label><input name="price" type="number" step="0.01" min="0" value="0" class="input" /></div>
        </div>
        <div style="margin-bottom:10px;"><label class="label">الوصف *</label><textarea name="description" class="input" rows="3" required></textarea></div>
        <div style="margin-bottom:12px;"><label class="label">حقوق الاستخدام</label><input name="usage_rights" class="input" value="ترخيص استخدام تجاري لمنشأة واحدة — يُمنع إعادة البيع أو النشر" /></div>
        <button type="submit" class="btn btn-primary" style="width:100%;">إنشاء المنتج الرقمي</button>
      </form>
    `);
  },

  async submitNewPattern(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    d.price = Number(d.price || 0);
    try {
      const res = await TexlinkAPI.post('/api/digital/products', d);
      UI.toast(res.message);
      UI.closeModal();
      this.loadPatternsGrid();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async uploadAndAttachPatternFile(e, productId) {
    e.preventDefault();
    const fd = new FormData(e.target);
    const label = fd.get('file_label');
    const isPrev = fd.get('is_preview') === 'on';
    const file = fd.get('file');
    const upFd = new FormData();
    upFd.append('file', file);
    upFd.append('entity_type', 'pattern_file');
    upFd.append('entity_id', String(productId));
    upFd.append('visibility', isPrev ? 'public' : 'private');
    try {
      const up = await TexlinkAPI.upload('/api/documents/upload', upFd);
      const ext = (file.name.split('.').pop() || 'FILE').toUpperCase();
      await TexlinkAPI.post(`/api/digital/products/${productId}/files`, {
        document_id: up.id,
        file_label: label,
        file_format: ext,
        is_preview: isPrev,
      });
      UI.toast('تم رفع وإرفاق الملف الفعلي بنجاح');
      this.openPatternDetail(productId);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },
});
