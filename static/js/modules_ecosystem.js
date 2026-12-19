// TEXLINK 3.0 — Modules: Affiliate Network, Professional Community & Master Admin Hub
window.TexlinkModules = window.TexlinkModules || {};

Object.assign(window.TexlinkModules, {
  // ======================= 5. AFFILIATE NETWORK =======================
  async viewAffiliate(el) {
    const [me, products] = await Promise.all([
      TexlinkAPI.get('/api/affiliate/me').catch(() => ({ enrolled: false })),
      TexlinkAPI.get('/api/affiliate/products').catch(() => []),
    ]);

    if (!me.enrolled) {
      el.innerHTML = `
        <div class="panel" style="max-width:640px;margin:0 auto;">
          <div class="panel-header"><span class="panel-title">الانضمام إلى شبكة المسوقين بالعمولة (Affiliate Network)</span></div>
          <div class="panel-body">
            <p style="font-size:13px;color:var(--text-muted);margin-bottom:14px;">
              احصل على كود ورابط إحالة خاص، وسوّق منتجات وخامات المصانع والموردين المعتمدين داخل TEXLINK. لا تُحتسب العمولة النهائية إلا بعد التحقق من إتمام الطلب وتحصيله فعلياً.
            </p>
            <form onsubmit="TexlinkModules.registerAffiliate(event)">
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
                <div><label class="label">الاسم الظاهر للمسوق *</label><input name="display_name" class="input" required value="${UI.esc(App.user?.full_name || '')}" /></div>
                <div><label class="label">رقم الهاتف</label><input name="phone" class="input" value="${UI.esc(App.user?.phone || '')}" /></div>
                <div style="grid-column:1/-1;"><label class="label">قنوات التسويق</label><input name="channels" class="input" placeholder="مثال: واتساب بيزنس، إنستجرام، علاقات مع تجار الجملة" /></div>
                <div style="grid-column:1/-1;"><label class="label">طريقة استلام العمولات المفضلة</label><input name="payout_method_note" class="input" placeholder="تحويل بنكي / فودافون كاش (يُراجع مع الإدارة)" /></div>
              </div>
              <div style="margin-bottom:12px;"><label class="label">نبذة</label><textarea name="bio" class="input" rows="2"></textarea></div>
              <button type="submit" class="btn btn-primary" style="width:100%;">تفعيل حساب المسوق وإنشاء كود الإحالة</button>
            </form>
          </div>
        </div>
      `;
      return;
    }

    const a = me.account;
    const t = me.totals;
    const refLink = `${window.location.origin}/?ref=${encodeURIComponent(a.referral_code)}`;
    el.innerHTML = `
      <div style="background:var(--info-bg);border:1px solid #93C5FD;color:#1E3A8A;padding:10px 14px;border-radius:8px;font-size:12px;margin-bottom:16px;">
        <strong>سياسة العمولات:</strong> ${UI.esc(me.policy_notice)}
      </div>
      <div class="kpi-grid" style="margin-bottom:16px;">
        <div class="kpi-card"><div class="kpi-label">كود الإحالة</div><div class="kpi-value" style="color:var(--gold-600);font-size:20px;">${UI.esc(a.referral_code)}</div><button class="btn btn-outline btn-sm" style="margin-top:6px;" onclick="navigator.clipboard?.writeText('${refLink}');UI.toast('تم نسخ رابط الإحالة');">نسخ الرابط</button></div>
        <div class="kpi-card"><div class="kpi-label">النقرات / الإحالات</div><div class="kpi-value">${a.total_clicks} / ${me.referrals.length}</div></div>
        <div class="kpi-card"><div class="kpi-label">عمولات بانتظار التحصيل</div><div class="kpi-value" style="font-size:18px;">${UI.fmtMoney(t.pending_total)}</div></div>
        <div class="kpi-card"><div class="kpi-label">عمولات معتمدة / مدفوعة</div><div class="kpi-value" style="font-size:18px;color:var(--success);">${UI.fmtMoney(t.approved_total)} / ${UI.fmtMoney(t.paid_total)}</div></div>
      </div>

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;margin-bottom:16px;">
        <div class="panel">
          <div class="panel-header"><span class="panel-title">تسجيل عميل محال جديد</span></div>
          <div class="panel-body">
            <form onsubmit="TexlinkModules.submitReferralLead(event)" style="display:grid;gap:8px;">
              <input name="lead_name" class="input" placeholder="اسم العميل / المتجر *" required />
              <input name="lead_contact" class="input" placeholder="رقم الهاتف أو البريد *" required />
              <button type="submit" class="btn btn-dark btn-sm">تسجيل الإحالة</button>
            </form>
          </div>
        </div>
        <div class="panel">
          <div class="panel-header"><span class="panel-title">طلب صرف من الرصيد المعتمد</span></div>
          <div class="panel-body">
            <form onsubmit="TexlinkModules.submitPayoutReq(event)" style="display:grid;gap:8px;">
              <input name="amount" type="number" step="0.01" min="1" class="input" placeholder="المبلغ المطلوب (ج.م) *" required />
              <input name="method_note" class="input" placeholder="تفاصيل التحويل / المحفظة *" required value="${UI.esc(a.payout_method_note || '')}" />
              <button type="submit" class="btn btn-primary btn-sm">إرسال طلب الصرف</button>
            </form>
          </div>
        </div>
      </div>

      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header"><span class="panel-title">العمولات المرتبطة بالطلبات (${me.commissions.length})</span></div>
        <div class="panel-body">
          ${me.commissions.length ? `<table class="table"><thead><tr><th>رقم العمولة</th><th>الطلب</th><th>قيمة الطلب</th><th>العمولة</th><th>حالة التحصيل</th><th>حالة العمولة</th></tr></thead><tbody>
            ${me.commissions.map((c) => `<tr>
              <td>${UI.esc(c.commission_number)}</td>
              <td>${UI.esc(c.order_number)}</td>
              <td>${UI.fmtMoney(c.order_amount)}</td>
              <td><strong>${UI.fmtMoney(c.commission_amount)}</strong> (${(c.commission_rate * 100).toFixed(1)}%)</td>
              <td>${UI.statusBadge(c.payment_status)}</td>
              <td>${UI.statusBadge(c.status)}</td>
            </tr>`).join('')}
          </tbody></table>` : `<div class="empty-state">لا توجد عمولات مسجلة بعد</div>`}
        </div>
      </div>

      <div class="panel">
        <div class="panel-header"><span class="panel-title">المنتجات المتاحة للتسويق (${products.length})</span></div>
        <div class="panel-body">
          <table class="table"><thead><tr><th>المنتج</th><th>المورد</th><th>السعر المرجعي</th><th>نسبة العمولة</th></tr></thead><tbody>
            ${products.map((p) => `<tr>
              <td><strong>${UI.esc(p.name)}</strong><div style="font-size:11px;color:var(--text-muted);">${UI.esc(p.sku)}</div></td>
              <td>${UI.esc(p.supplier_name)}</td>
              <td>${UI.fmtMoney(p.reference_price)} / ${UI.esc(p.unit)}</td>
              <td><span class="badge badge-gold">${(Number(p.affiliate_commission_rate || 0.03) * 100).toFixed(1)}%</span></td>
            </tr>`).join('')}
          </tbody></table>
        </div>
      </div>
    `;
  },

  async registerAffiliate(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    try {
      const res = await TexlinkAPI.post('/api/affiliate/register', d);
      UI.toast(res.message);
      Workspace.render('affiliate');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async submitReferralLead(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    try {
      const res = await TexlinkAPI.post('/api/affiliate/referrals', d);
      UI.toast(res.message);
      Workspace.render('affiliate');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async submitPayoutReq(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    try {
      const res = await TexlinkAPI.post('/api/affiliate/payouts', {
        amount: Number(d.amount),
        method_note: d.method_note,
        idempotency_key: `pay-${Date.now()}`,
      });
      UI.toast(res.message);
      Workspace.render('affiliate');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  // ======================= 6. PROFESSIONAL COMMUNITY =======================
  async viewCommunity(el, cat = '') {
    const cats = [
      ['', 'الكل'],
      ['discussion', 'نقاشات صناعية'],
      ['question', 'أسئلة مهنية'],
      ['training', 'فرص تدريب'],
      ['job', 'فرص عمل'],
      ['event', 'فعاليات'],
      ['insight', 'خبرات ومقالات'],
    ];
    el.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header">
          <div>
            <div class="panel-title">المجتمع المهني لصناعة الملابس والمنسوجات</div>
            <div style="font-size:12px;color:var(--text-muted);">مساحة مهنية متخصصة للمصانع، التجار، الموردين، البراندات، الطلاب والخريجين</div>
          </div>
          <button class="btn btn-primary btn-sm" onclick="TexlinkModules.openNewPostModal()">+ مشاركة جديدة</button>
        </div>
        <div class="panel-body" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          ${cats.map(([val, lbl]) => `<button class="btn ${cat === val ? 'btn-dark' : 'btn-outline'} btn-sm" onclick="TexlinkModules.loadCommunityPosts('${val}')">${lbl}</button>`).join('')}
        </div>
      </div>
      <div id="comm-feed" style="display:grid;gap:12px;"></div>
    `;
    await this.loadCommunityPosts(cat);
  },

  async loadCommunityPosts(cat = '') {
    const feed = document.getElementById('comm-feed');
    if (!feed) return;
    try {
      const posts = await TexlinkAPI.get(`/api/community/posts${cat ? '?category=' + encodeURIComponent(cat) : ''}`);
      if (!posts.length) {
        feed.innerHTML = `<div class="empty-state">لا توجد منشورات في هذا التصنيف بعد — كن أول من يشارك خبرته أو سؤاله!</div>`;
        return;
      }
      feed.innerHTML = posts.map((p) => `
        <div class="panel">
          <div class="panel-body">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;flex-wrap:wrap;gap:6px;">
              <div>
                <span class="badge badge-gold">${UI.communityCatLabel(p.category)}</span>
                ${p.is_pinned ? '<span class="badge badge-info">مثبّت</span>' : ''}
                <strong style="margin-right:6px;">${UI.esc(p.author_name)}</strong>
                <span style="font-size:11px;color:var(--text-muted);">(${UI.accountTypeLabel(p.author_role)})</span>
              </div>
              <span style="font-size:11px;color:var(--text-muted);">${UI.esc((p.created_at || '').slice(0, 10))}</span>
            </div>
            <h3 style="font-size:15px;margin-bottom:6px;cursor:pointer;" onclick="TexlinkModules.openPostDetail(${p.id})">${UI.esc(p.title)}</h3>
            <p style="font-size:13px;color:var(--text-main);white-space:pre-line;margin-bottom:10px;">${UI.esc(p.content.slice(0, 280))}${p.content.length > 280 ? '...' : ''}</p>
            ${(p.location || p.event_date) ? `<div style="font-size:12px;color:var(--text-muted);margin-bottom:8px;">${p.location ? '📍 ' + UI.esc(p.location) : ''} ${p.event_date ? ' • 📅 ' + UI.esc(p.event_date) : ''}</div>` : ''}
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;border-top:1px solid var(--border);padding-top:10px;">
              <button class="btn ${p.my_reaction === 'helpful' ? 'btn-primary' : 'btn-outline'} btn-sm" onclick="TexlinkModules.reactPost(${p.id}, 'helpful')">مفيد (${p.reactions_count})</button>
              <button class="btn btn-outline btn-sm" onclick="TexlinkModules.openPostDetail(${p.id})">التعليقات (${p.comments_count})</button>
              <button class="btn btn-outline btn-sm" style="margin-right:auto;color:var(--danger);" onclick="TexlinkModules.openReportModal(${p.id})">إبلاغ</button>
            </div>
          </div>
        </div>
      `).join('');
    } catch (err) {
      feed.innerHTML = `<div class="empty-state" style="color:var(--danger);">${UI.esc(err.message)}</div>`;
    }
  },

  openNewPostModal() {
    UI.openModal('نشر موضوع جديد في المجتمع المهني', `
      <form onsubmit="TexlinkModules.submitNewPost(event)">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
          <div><label class="label">التصنيف *</label><select name="category" class="input">
            <option value="discussion">نقاش صناعي</option>
            <option value="question">سؤال مهني</option>
            <option value="training">فرصة تدريب</option>
            <option value="job">فرصة عمل</option>
            <option value="event">فعالية / معرض</option>
            <option value="insight">خبرة وتجربة</option>
          </select></div>
          <div><label class="label">الموقع (اختياري)</label><input name="location" class="input" placeholder="مثال: المحلة / القاهرة" /></div>
          <div style="grid-column:1/-1;"><label class="label">العنوان *</label><input name="title" class="input" required /></div>
          <div><label class="label">الوسوم (Tags)</label><input name="tags" class="input" placeholder="باترون، ميلتون، جودة" /></div>
          <div><label class="label">تاريخ الفعالية (إن وجد)</label><input name="event_date" type="date" class="input" /></div>
        </div>
        <div style="margin-bottom:12px;"><label class="label">المحتوى *</label><textarea name="content" class="input" rows="5" required></textarea></div>
        <button type="submit" class="btn btn-primary" style="width:100%;">نشر</button>
      </form>
    `);
  },

  async submitNewPost(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    try {
      const res = await TexlinkAPI.post('/api/community/posts', d);
      UI.toast(res.message);
      UI.closeModal();
      this.loadCommunityPosts();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async openPostDetail(postId) {
    try {
      const data = await TexlinkAPI.get(`/api/community/posts/${postId}`);
      const p = data.post;
      UI.openModal(p.title, `
        <div style="margin-bottom:8px;"><span class="badge badge-gold">${UI.communityCatLabel(p.category)}</span> <strong>${UI.esc(p.author_name)}</strong></div>
        <p style="white-space:pre-line;margin-bottom:16px;font-size:14px;">${UI.esc(p.content)}</p>
        <h4 style="margin-bottom:8px;">التعليقات (${data.comments.length})</h4>
        <div style="margin-bottom:12px;">
          ${data.comments.map((c) => `<div style="padding:8px 10px;background:var(--bg-subtle);border-radius:8px;margin-bottom:8px;"><strong>${UI.esc(c.author_name)}</strong> <span style="font-size:11px;color:var(--text-muted);">${UI.esc((c.created_at || '').slice(0, 16))}</span><div style="font-size:13px;margin-top:2px;">${UI.esc(c.content)}</div></div>`).join('') || '<p style="font-size:12px;color:var(--text-muted);">لا توجد تعليقات بعد.</p>'}
        </div>
        <form onsubmit="TexlinkModules.submitComment(event, ${p.id})" style="display:flex;gap:8px;">
          <input name="content" class="input" placeholder="أضف تعليقاً مهنياً..." required />
          <button type="submit" class="btn btn-primary btn-sm">إرسال</button>
        </form>
      `);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async submitComment(e, postId) {
    e.preventDefault();
    const content = new FormData(e.target).get('content');
    try {
      await TexlinkAPI.post(`/api/community/posts/${postId}/comments`, { content });
      this.openPostDetail(postId);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async reactPost(postId, rtype) {
    try {
      await TexlinkAPI.post(`/api/community/posts/${postId}/react`, { reaction_type: rtype });
      this.loadCommunityPosts();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  openReportModal(postId) {
    UI.openModal('الإبلاغ عن محتوى مخالف', `
      <form onsubmit="TexlinkModules.submitReport(event, ${postId})">
        <div style="margin-bottom:10px;"><label class="label">السبب *</label><select name="reason" class="input">
          <option value="محتوى غير مهني / مخالف">محتوى غير مهني / مخالف</option>
          <option value="إعلان مضلل أو احتيال">إعلان مضلل أو احتيال</option>
          <option value="سبام / تكرار">سبام / تكرار</option>
          <option value="بيانات غير صحيحة">بيانات غير صحيحة</option>
        </select></div>
        <div style="margin-bottom:12px;"><label class="label">تفاصيل إضافية</label><textarea name="details" class="input" rows="3"></textarea></div>
        <button type="submit" class="btn btn-dark" style="width:100%;">إرسال البلاغ للإدارة</button>
      </form>
    `);
  },

  async submitReport(e, postId) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target).entries());
    try {
      const res = await TexlinkAPI.post(`/api/community/posts/${postId}/report`, d);
      UI.toast(res.message);
      UI.closeModal();
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  // ======================= 7. MASTER ADMIN HUB =======================
  async viewAdminHub(el, dateFrom = '', dateTo = '', excludeDemo = false) {
    const qs = [];
    if (dateFrom) qs.push(`date_from=${encodeURIComponent(dateFrom)}`);
    if (dateTo) qs.push(`date_to=${encodeURIComponent(dateTo)}`);
    if (excludeDemo) qs.push('exclude_demo=true');
    const qStr = qs.length ? `?${qs.join('&')}` : '';

    const [ov, bi, users, affOv, reports, purchases] = await Promise.all([
      TexlinkAPI.get('/api/admin/overview').catch(() => null),
      TexlinkAPI.get(`/api/admin/bi/report${qStr}`).catch(() => null),
      TexlinkAPI.get('/api/admin/users').catch(() => []),
      TexlinkAPI.get('/api/affiliate/admin/overview').catch(() => ({ affiliates: [], commissions: [], payouts: [] })),
      TexlinkAPI.get('/api/community/admin/reports').catch(() => []),
      TexlinkAPI.get('/api/digital/purchases').catch(() => []),
    ]);
    if (!ov || !bi) {
      el.innerHTML = `<div class="empty-state">صلاحية المدير مطلوبة</div>`;
      return;
    }
    const m = bi.metrics;
    const ap = bi.affiliate_performance;
    const ca = bi.community_activity;

    el.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header">
          <div>
            <div class="panel-title">ذكاء الأعمال والتقارير الإدارية (BI Dashboard)</div>
            <div style="font-size:12px;color:var(--text-muted);">جميع الأرقام محسوبة مباشرة من قاعدة البيانات الفعلية — دون أي بيانات مصطنعة</div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button class="btn btn-outline btn-sm" onclick="TexlinkModules.exportBICsv('orders')">CSV الطلبات</button>
            <button class="btn btn-outline btn-sm" onclick="TexlinkModules.exportBICsv('financing')">CSV التمويل</button>
            <button class="btn btn-outline btn-sm" onclick="TexlinkModules.exportBICsv('commissions')">CSV العمولات</button>
            <button class="btn btn-outline btn-sm" onclick="TexlinkModules.exportBICsv('financial_records')">CSV المالية</button>
            <button class="btn btn-outline btn-sm" onclick="TexlinkModules.exportBICsv('users')">CSV المستخدمين</button>
            <button class="btn btn-outline btn-sm" onclick="TexlinkModules.exportBICsv('companies')">CSV الشركات</button>
          </div>
        </div>
        <div class="panel-body">
          <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:end;margin-bottom:12px;">
            <div><label class="label">من تاريخ</label><input id="bi-from" type="date" class="input" value="${UI.esc(dateFrom)}" /></div>
            <div><label class="label">إلى تاريخ</label><input id="bi-to" type="date" class="input" value="${UI.esc(dateTo)}" /></div>
            <label style="display:flex;gap:6px;align-items:center;font-size:12px;margin-bottom:8px;"><input id="bi-nodemo" type="checkbox" ${excludeDemo ? 'checked' : ''} /> استبعاد البيانات التجريبية</label>
            <button class="btn btn-dark btn-sm" onclick="TexlinkModules.applyBIFilter()">تحديث التقرير</button>
          </div>
          <div style="background:var(--bg-subtle);border:1px solid var(--border-strong);padding:10px 14px;border-radius:8px;font-size:12px;display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:6px;">
            <div>• <strong>GMV ≠ Revenue</strong></div>
            <div>• <strong>Revenue ≠ Profit</strong></div>
            <div>• <strong>Projected profit ≠ Actual profit</strong></div>
            <div>• <strong>Requested funding ≠ Funded capital</strong></div>
          </div>
        </div>
      </div>

      <!-- Strictly Separated Financial Metrics -->
      <div class="kpi-grid" style="margin-bottom:16px;">
        <div class="kpi-card"><div class="kpi-label">إجمالي قيمة الطلبات (GMV)</div><div class="kpi-value">${UI.fmtMoney(m.gmv)}</div><div style="font-size:11px;color:var(--text-muted);">المحصّل: ${UI.fmtMoney(m.collected_gmv)}</div></div>
        <div class="kpi-card"><div class="kpi-label">الإيرادات الفعلية للمنصة (Revenue)</div><div class="kpi-value" style="color:var(--info);">${UI.fmtMoney(m.actual_platform_revenue)}</div><div style="font-size:11px;color:var(--text-muted);">الدفتري: ${UI.fmtMoney(m.booked_platform_fees)} | الرقمية: ${UI.fmtMoney(m.digital_product_sales_revenue)}</div></div>
        <div class="kpi-card"><div class="kpi-label">تكاليف التشغيل (Operating Costs)</div><div class="kpi-value" style="color:var(--warning);">${UI.fmtMoney(m.operating_costs)}</div><div style="font-size:11px;color:var(--text-muted);">عمولات مدفوعة: ${UI.fmtMoney(m.commission_revenue)}</div></div>
        <div class="kpi-card"><div class="kpi-label">الربح المسجّل فعلياً (Recorded Profit)</div><div class="kpi-value" style="color:${m.recorded_profit >= 0 ? 'var(--success)' : 'var(--danger)'};">${UI.fmtMoney(m.recorded_profit)}</div><div style="font-size:11px;color:var(--text-muted);">التقديري (Projected): ${UI.fmtMoney(m.projected_profit)}</div></div>
      </div>

      <!-- Financing Metrics: Requested vs Funded -->
      <div class="kpi-grid" style="margin-bottom:16px;">
        <div class="kpi-card"><div class="kpi-label">طلبات التمويل / المطلوب (Requested)</div><div class="kpi-value">${m.financing_requests}</div><div style="font-size:11px;color:var(--text-muted);">${UI.fmtMoney(m.requested_funding_amount)}</div></div>
        <div class="kpi-card"><div class="kpi-label">الطلبات الممولة / رأس المال المموّل (Funded)</div><div class="kpi-value" style="color:var(--gold-600);">${m.funded_orders}</div><div style="font-size:11px;color:var(--text-muted);">${UI.fmtMoney(m.funded_capital)}</div></div>
        <div class="kpi-card"><div class="kpi-label">تسويات معلقة (Outstanding)</div><div class="kpi-value">${m.outstanding_settlements}</div><div style="font-size:11px;color:var(--text-muted);">تمت تسويتها: ${m.settled_financing_count}</div></div>
        <div class="kpi-card"><div class="kpi-label">مبيعات المنتجات الرقمية</div><div class="kpi-value">${m.digital_product_sales_count}</div><div style="font-size:11px;color:var(--text-muted);">${UI.fmtMoney(m.digital_product_sales_revenue)}</div></div>
      </div>

      <!-- Operational Counts -->
      <div class="kpi-grid" style="margin-bottom:16px;">
        <div class="kpi-card"><div class="kpi-label">المستخدمون المسجلون</div><div class="kpi-value">${m.total_registered_users}</div></div>
        <div class="kpi-card"><div class="kpi-label">الشركات النشطة</div><div class="kpi-value">${m.active_companies}</div></div>
        <div class="kpi-card"><div class="kpi-label">المصانع الموثقة / الموردون</div><div class="kpi-value">${m.verified_factories} / ${m.active_suppliers}</div></div>
        <div class="kpi-card"><div class="kpi-label">الطلبات (معلقة / مكتملة)</div><div class="kpi-value">${m.total_orders} (${m.pending_orders} / ${m.completed_orders})</div></div>
        <div class="kpi-card"><div class="kpi-label">المسوقون (نقرات / إحالات)</div><div class="kpi-value">${ap.total_affiliates} (${ap.total_clicks} / ${ap.total_referrals})</div></div>
        <div class="kpi-card"><div class="kpi-label">المجتمع (منشورات / تعليقات)</div><div class="kpi-value">${ca.published_posts} / ${ca.published_comments}</div></div>
        <div class="kpi-card"><div class="kpi-label">ملفات الطلاب والخريجين</div><div class="kpi-value">${ca.student_graduate_profiles}</div></div>
        <div class="kpi-card"><div class="kpi-label">بلاغات المجتمع المفتوحة</div><div class="kpi-value" style="color:${ca.open_reports ? 'var(--danger)' : 'inherit'};">${ca.open_reports}</div></div>
      </div>

      <!-- Users & Roles -->
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header">
          <span class="panel-title">إدارة المستخدمين والأدوار (12 دوراً)</span>
          <button class="btn btn-dark btn-sm" onclick="TexlinkModules.triggerBackup()">إنشاء نسخة احتياطية (Backup)</button>
        </div>
        <div class="panel-body">
          <table class="table"><thead><tr><th>الاسم</th><th>البريد</th><th>الدور</th><th>الحالة</th><th>تغيير الدور</th></tr></thead><tbody>
            ${users.map((u) => `<tr>
              <td><strong>${UI.esc(u.full_name)}</strong></td>
              <td>${UI.esc(u.email)}</td>
              <td><span class="badge badge-gold">${UI.accountTypeLabel(u.account_type)}</span></td>
              <td>${u.is_active ? '<span class="badge badge-success">نشط</span>' : '<span class="badge badge-danger">موقوف</span>'}</td>
              <td>
                <select class="input" style="max-width:170px;padding:4px 8px;" onchange="TexlinkModules.changeUserRole(${u.id}, this.value)">
                  ${['super_admin', 'admin', 'factory', 'supplier', 'wholesaler', 'retailer', 'brand_owner', 'service_provider', 'affiliate_marketer', 'investor_financier', 'student_graduate', 'regular_user'].map((r) => `<option value="${r}" ${u.account_type === r ? 'selected' : ''}>${UI.accountTypeLabel(r)}</option>`).join('')}
                </select>
              </td>
            </tr>`).join('')}
          </tbody></table>
        </div>
      </div>

      <!-- Affiliate Commissions & Digital Access -->
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:16px;margin-bottom:16px;">
        <div class="panel">
          <div class="panel-header"><span class="panel-title">عمولات المسوقين (${affOv.commissions.length})</span></div>
          <div class="panel-body">
            ${affOv.commissions.length ? `<table class="table"><thead><tr><th>المسوق</th><th>الطلب</th><th>العمولة</th><th>الحالة</th><th>إجراء</th></tr></thead><tbody>
              ${affOv.commissions.map((c) => `<tr>
                <td>${UI.esc(c.affiliate_name)}</td>
                <td>${UI.esc(c.order_number)}</td>
                <td>${UI.fmtMoney(c.commission_amount)}</td>
                <td>${UI.statusBadge(c.status)}</td>
                <td>${c.status === 'eligible' ? `<button class="btn btn-primary btn-sm" onclick="TexlinkModules.adminCommAction(${c.id}, 'approved')">اعتماد</button>` : c.status === 'approved' ? `<button class="btn btn-dark btn-sm" onclick="TexlinkModules.adminCommAction(${c.id}, 'paid')">تأكيد الدفع</button>` : '-'}</td>
              </tr>`).join('')}
            </tbody></table>` : `<div class="empty-state">لا توجد عمولات</div>`}
          </div>
        </div>
        <div class="panel">
          <div class="panel-header"><span class="panel-title">طلبات الوصول للباترونات (${purchases.length})</span></div>
          <div class="panel-body">
            ${purchases.length ? `<table class="table"><thead><tr><th>المستخدم</th><th>المنتج</th><th>الحالة</th><th>إجراء</th></tr></thead><tbody>
              ${purchases.map((p) => `<tr>
                <td>${UI.esc(p.full_name)}</td>
                <td>${UI.esc(p.product_title)}</td>
                <td>${UI.statusBadge(p.access_status)}</td>
                <td>${p.access_status !== 'granted' ? `<button class="btn btn-primary btn-sm" onclick="TexlinkModules.adminGrantDigital(${p.id}, 'granted')">تفعيل</button>` : `<button class="btn btn-outline btn-sm" onclick="TexlinkModules.adminGrantDigital(${p.id}, 'revoked')">إيقاف</button>`}</td>
              </tr>`).join('')}
            </tbody></table>` : `<div class="empty-state">لا توجد طلبات</div>`}
          </div>
        </div>
      </div>

      <!-- Community Moderation -->
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header"><span class="panel-title">بلاغات المجتمع المهني (${reports.length})</span></div>
        <div class="panel-body">
          ${reports.length ? `<table class="table"><thead><tr><th>المنشور</th><th>المُبلّغ</th><th>السبب</th><th>الحالة</th><th>إجراء</th></tr></thead><tbody>
            ${reports.map((r) => `<tr>
              <td>${UI.esc(r.post_title)}</td>
              <td>${UI.esc(r.reporter_name)}</td>
              <td>${UI.esc(r.reason)}</td>
              <td>${UI.statusBadge(r.status)}</td>
              <td>${r.status === 'open' ? `<button class="btn btn-dark btn-sm" onclick="TexlinkModules.resolveReport(${r.id}, true)">إخفاء المنشور</button> <button class="btn btn-outline btn-sm" onclick="TexlinkModules.resolveReport(${r.id}, false)">رفض البلاغ</button>` : '-'}</td>
            </tr>`).join('')}
          </tbody></table>` : `<div class="empty-state">لا توجد بلاغات مفتوحة</div>`}
        </div>
      </div>

      <!-- Recent Activity -->
      <div class="panel">
        <div class="panel-header"><span class="panel-title">النشاط الأخير (Audit Log)</span></div>
        <div class="panel-body">
          <table class="table"><thead><tr><th>الإجراء</th><th>المستخدم</th><th>الكيان</th><th>التفاصيل</th><th>الوقت</th></tr></thead><tbody>
            ${(ov.recent_activity || []).map((a) => `<tr>
              <td><code>${UI.esc(a.action)}</code></td>
              <td>${UI.esc(a.actor_name || 'زائر / نظام')}</td>
              <td>${UI.esc(a.entity_type)} #${a.entity_id || '-'}</td>
              <td style="font-size:12px;">${UI.esc(a.details || '')}</td>
              <td style="font-size:11px;color:var(--text-muted);">${UI.esc((a.created_at || '').slice(0, 16))}</td>
            </tr>`).join('')}
          </tbody></table>
        </div>
      </div>
    `;
  },

  async changeUserRole(userId, accountType) {
    try {
      const res = await TexlinkAPI.put(`/api/admin/users/${userId}`, { account_type: accountType });
      UI.toast(res.message);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async adminCommAction(commId, status) {
    try {
      const res = await TexlinkAPI.put(`/api/affiliate/admin/commissions/${commId}`, { status });
      UI.toast(res.message);
      Workspace.render('admin_hub');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async adminGrantDigital(purchaseId, accessStatus) {
    try {
      const res = await TexlinkAPI.put(`/api/digital/purchases/${purchaseId}/grant?access_status=${accessStatus}`, {});
      UI.toast(res.message);
      Workspace.render('admin_hub');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async resolveReport(reportId, hidePost) {
    try {
      const res = await TexlinkAPI.put(`/api/community/admin/reports/${reportId}`, {
        status: hidePost ? 'action_taken' : 'dismissed',
        hide_post: hidePost,
      });
      UI.toast(res.message);
      Workspace.render('admin_hub');
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  async triggerBackup() {
    try {
      const res = await TexlinkAPI.post('/api/admin/backup', {});
      UI.toast(res.message);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },

  applyBIFilter() {
    const f = document.getElementById('bi-from')?.value || '';
    const t = document.getElementById('bi-to')?.value || '';
    const nd = !!document.getElementById('bi-nodemo')?.checked;
    const box = document.getElementById('ws-content');
    if (box) this.viewAdminHub(box, f, t, nd);
  },

  async exportBICsv(reportType) {
    const f = document.getElementById('bi-from')?.value || '';
    const t = document.getElementById('bi-to')?.value || '';
    const qs = [`report_type=${encodeURIComponent(reportType)}`];
    if (f) qs.push(`date_from=${encodeURIComponent(f)}`);
    if (t) qs.push(`date_to=${encodeURIComponent(t)}`);
    try {
      const headers = {};
      const tok = TexlinkAPI.getToken();
      if (tok) headers['Authorization'] = `Bearer ${tok}`;
      const res = await fetch(`/api/admin/bi/export?${qs.join('&')}`, { headers, credentials: 'same-origin' });
      if (!res.ok) throw new Error('تعذّر تصدير التقرير');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `texlink_${reportType}_report.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      UI.toast(`تم تصدير تقرير ${reportType} بنجاح`);
    } catch (err) {
      UI.toast(err.message, true);
    }
  },
});
