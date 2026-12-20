# TEXLINK 2.0 — ENHANCEMENTS LOG (Layer B)

All enhancements were implemented **modularly and backward-compatibly** on top of the verified TEXLINK platform without removing or breaking existing workflows.

## Migration `007_texlink2_enhancements` (`app/migrations.py`)
1. **Advanced Marketplace (`/api/v2/marketplace/*`)**
   - Arabic synonym search (`هودي/سويت شيرت`, `ميلتون/فليس/قطن`, `تيشيرت/بيزك`, `بنطلون/جوجر`, `قماش/أقمشة/خامة`).
   - Multi-criteria filtering (category, governorate, price range, GSM range, stock status, featured).
   - Saved products (`saved_products`), saved businesses (`saved_businesses`), recently viewed (`recently_viewed_products`).
   - Product comparison (`compare-products`), supplier comparison (`compare-suppliers`), related products, featured verified suppliers & factories.
2. **Advanced Wholesale System (`/api/v2/wholesale/*`)**
   - Quantity-based price tiers (`product_price_tiers`) + server-side `price-for-qty` lookup.
   - Quotation negotiation counter-offers (`quotation_negotiations`) with explicit commercial terms; sender cannot accept own offer; accepting updates quotation price atomically.
   - Offer expiration column (`quotations.expires_at`).
3. **Enhanced Manufacturing (CMT / FOB)**
   - Added `service_mode` (`CMT`/`FOB`), `colors_spec`, `sizes_spec`, `target_delivery_date` to `manufacturing_requests`.
4. **Trust & Formal Verification (`/api/v2/verification/*`)**
   - `verification_requests` table supporting document-backed submission and admin review (`approved`/`rejected`/`under_review`).
5. **Communication & WhatsApp Architecture (`/api/v2/communication/*`)**
   - Order-specific conversations (`order_messages`) with strict party RLS and unread counters.
   - Per-user notification preferences (`notification_preferences`).
   - Honest inactive WhatsApp Business API adapter (`app/services/whatsapp_adapter.py`).
6. **Monetization Foundation (`/api/v2/monetization/*`)**
   - `subscription_plans` (3 template plans seeded with `billing_enabled = 0`) and `company_subscriptions`.
   - Zero automatic charges or active payment billing.
