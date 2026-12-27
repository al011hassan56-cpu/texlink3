from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


# --- Auth ---
PublicAccountType = Literal[
    "factory",
    "supplier",
    "wholesaler",
    "retailer",
    "brand_owner",
    "service_provider",
    "affiliate_marketer",
    "investor_financier",
    "student_graduate",
    "regular_user",
]


class SignUpRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    phone: Optional[str] = Field(default="", max_length=30)
    password: str = Field(..., min_length=8, max_length=128)
    account_type: Optional[PublicAccountType] = None
    org_name: Optional[str] = Field(default=None, max_length=160)
    org_type: Optional[Literal["buyer", "supplier", "factory", "brand", "wholesaler", "retailer", "carrier", "service_provider"]] = None
    governorate: Optional[str] = Field(default="القاهرة", max_length=60)
    referral_code: Optional[str] = Field(default=None, max_length=40)
    campaign_code: Optional[str] = Field(default=None, max_length=60)
    acquisition_source: Optional[str] = Field(default="organic", max_length=80)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("البريد الإلكتروني غير صالح")
        return v


class LoginRequest(BaseModel):
    email: str
    password: str


class PasswordResetRequest(BaseModel):
    email: str


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8, max_length=128)


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: Optional[str] = Field(default="", max_length=30)
    active_org_id: Optional[int] = None


# --- Institutional Service Requests, Proposals, Contracts & Internal Tasks ---
BusinessUnitType = Literal[
    "procurement_sourcing",
    "manufacturing_ops",
    "wholesale_distribution",
    "private_label",
    "business_development",
]


class PublicServiceRequestCreate(BaseModel):
    business_unit: BusinessUnitType
    contact_name: str = Field(..., min_length=2, max_length=120)
    contact_email: str = Field(..., min_length=5, max_length=160)
    contact_phone: str = Field(default="", max_length=30)
    company_name: str = Field(default="", max_length=160)
    governorate: str = Field(default="القاهرة", max_length=60)
    title: str = Field(..., min_length=3, max_length=200)
    specifications: str = Field(..., min_length=5, max_length=3000)
    quantity: Optional[float] = Field(default=None, gt=0)
    unit: str = Field(default="قطعة", max_length=30)
    target_budget: Optional[float] = Field(default=None, gt=0)
    expected_timeline: str = Field(default="", max_length=120)

    @field_validator("contact_email")
    @classmethod
    def check_contact_email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("البريد الإلكتروني غير صالح")
        return v


class ServiceRequestScopeUpdate(BaseModel):
    status: Literal["under_review", "scoped", "rejected"]
    scope_summary: str = Field(..., min_length=3, max_length=2000)


class CommercialProposalCreate(BaseModel):
    scope_of_work: str = Field(..., min_length=5, max_length=3000)
    deliverables: str = Field(..., min_length=3, max_length=2000)
    total_amount: float = Field(..., gt=0)
    estimated_cost: float = Field(default=0, ge=0)
    lead_time_days: int = Field(default=14, ge=1, le=365)
    payment_terms: str = Field(default="50% عند التعاقد و50% عند التسليم", max_length=300)
    valid_until: Optional[str] = None


class ProposalClientDecision(BaseModel):
    decision: Literal["approved", "revision_requested", "rejected"]
    client_notes: str = Field(default="", max_length=1000)


class InternalTaskCreate(BaseModel):
    service_request_id: Optional[int] = None
    order_id: Optional[int] = None
    title: str = Field(..., min_length=3, max_length=200)
    department: Literal["sourcing", "manufacturing", "wholesale", "private_label", "bd", "finance", "qc"] = "sourcing"
    requires_approval: bool = False
    due_date: Optional[str] = None
    notes: str = ""


class InternalTaskUpdate(BaseModel):
    status: Optional[Literal["todo", "in_progress", "done", "blocked"]] = None
    approval_status: Optional[Literal["none", "pending", "approved", "rejected"]] = None
    notes: Optional[str] = None


# --- Organizations ---
class OrganizationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    org_type: Literal["buyer", "supplier", "factory", "brand", "wholesaler", "retailer", "carrier", "service_provider"]
    governorate: str = Field(default="القاهرة", max_length=60)
    city: str = Field(default="", max_length=80)
    address: str = Field(default="", max_length=250)
    commercial_reg_no: str = Field(default="", max_length=60)
    tax_id: str = Field(default="", max_length=60)
    phone: str = Field(default="", max_length=30)
    email: str = Field(default="", max_length=160)
    description: str = Field(default="", max_length=1000)
    specialties: str = Field(default="", max_length=500)


class OrganizationUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    governorate: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    description: Optional[str] = None
    specialties: Optional[str] = None


class InvitationCreate(BaseModel):
    email: str
    role: Literal["manager", "operator", "viewer"] = "operator"


class MemberRoleUpdate(BaseModel):
    role: Literal["owner", "manager", "operator", "viewer"]
    status: Literal["active", "suspended"] = "active"


class CatalogItemCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=160)
    category: str = Field(..., min_length=2, max_length=80)
    material_composition: str = ""
    unit: str = "كجم"
    width_cm: Optional[float] = None
    gsm: Optional[float] = None
    yield_m_per_kg: Optional[float] = None
    moq: float = Field(default=50, gt=0)
    reference_price: float = Field(default=0, ge=0)
    lead_time_days: int = Field(default=7, ge=1)
    stock_status: Literal["in_stock", "made_to_order", "low_stock", "out_of_stock"] = "in_stock"
    description: str = ""


# --- Procurement ---
class PurchaseRequestCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    category: str = Field(..., min_length=2, max_length=80)
    specifications: str = Field(..., min_length=3, max_length=2000)
    quantity: float = Field(..., gt=0)
    unit: str = Field(default="كجم", max_length=30)
    target_unit_price: Optional[float] = Field(default=None, gt=0)
    governorate: str = Field(default="القاهرة", max_length=60)
    required_by_date: Optional[str] = None
    publish_as_rfq: bool = True
    deadline_date: Optional[str] = None


class RFQCreate(BaseModel):
    purchase_request_id: Optional[int] = None
    title: str = Field(..., min_length=3, max_length=200)
    category: str = Field(..., min_length=2, max_length=80)
    specifications: str = Field(..., min_length=3, max_length=2000)
    quantity: float = Field(..., gt=0)
    unit: str = Field(default="كجم", max_length=30)
    target_budget: Optional[float] = Field(default=None, gt=0)
    delivery_governorate: str = Field(default="القاهرة", max_length=60)
    deadline_date: str = Field(..., min_length=8, max_length=25)
    visibility: Literal["public", "verified_only"] = "public"


class QuotationCreate(BaseModel):
    unit_price: float = Field(..., gt=0)
    moq: float = Field(default=1, gt=0)
    lead_time_days: int = Field(..., ge=1, le=365)
    payment_terms: str = Field(default="تحويل بنكي 50% مقدم و50% عند التسليم", max_length=250)
    notes: str = Field(default="", max_length=1000)
    expires_at: Optional[str] = None


# --- Manufacturing ---
class FactoryProfileUpsert(BaseModel):
    production_lines: int = Field(..., ge=1)
    total_machines: int = Field(..., ge=1)
    daily_capacity_units: int = Field(..., ge=1)
    available_capacity_pct: int = Field(..., ge=0, le=100)
    min_order_qty: int = Field(..., ge=1)
    specialties: str = Field(..., min_length=2, max_length=500)
    certifications: str = ""
    sample_lead_days: int = Field(default=5, ge=1)
    bulk_lead_days: int = Field(default=21, ge=1)


class ManufacturingRequestCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    garment_type: str = Field(..., min_length=2, max_length=100)
    fabric_spec: str = Field(..., min_length=2, max_length=500)
    quantity: int = Field(..., gt=0)
    target_price_per_unit: Optional[float] = Field(default=None, gt=0)
    factory_org_id: Optional[int] = None
    sample_required: bool = True
    due_date: Optional[str] = None
    notes: str = ""
    service_mode: Literal["CMT", "FOB"] = "FOB"
    colors_spec: str = Field(default="", max_length=300)
    sizes_spec: str = Field(default="", max_length=300)
    target_delivery_date: Optional[str] = None


class SampleSubmitRequest(BaseModel):
    factory_notes: str = Field(default="تم تجهيز العينة وفق المواصفات المطلوبة", max_length=500)


class SampleReviewRequest(BaseModel):
    decision: Literal["approved", "revision_requested"]
    client_feedback: str = Field(default="", max_length=500)


class ProductionUpdateCreate(BaseModel):
    stage: Literal["assigned", "cutting", "sewing", "finishing", "qc_inspection", "completed"]
    progress_pct: int = Field(..., ge=0, le=100)
    units_completed: int = Field(default=0, ge=0)
    notes: str = ""


class QCInspectionCreate(BaseModel):
    sample_size: int = Field(default=50, ge=1)
    defects_found: int = Field(default=0, ge=0)
    result: Literal["passed", "conditional", "failed"]
    report_notes: str = Field(..., min_length=3, max_length=1000)


# --- Demand Pool ---
class DemandPoolCreate(BaseModel):
    pool_type: Literal["group_purchasing", "group_manufacturing"]
    title: str = Field(..., min_length=3, max_length=200)
    category: str = Field(..., min_length=2, max_length=80)
    specifications: str = Field(..., min_length=3, max_length=1500)
    unit: str = Field(default="كجم", max_length=30)
    target_quantity: float = Field(..., gt=0)
    initial_commitment: float = Field(..., gt=0)
    estimated_unit_price: float = Field(..., gt=0)
    deadline_date: str = Field(..., min_length=8, max_length=25)


class DemandPoolJoin(BaseModel):
    committed_quantity: float = Field(..., gt=0)
    notes: str = ""


# --- Orders & Logistics ---
class OrderStatusUpdate(BaseModel):
    status: Literal["confirmed", "in_production", "qc_passed", "shipped", "delivered", "completed", "cancelled"]
    note: str = ""


class ShipmentAssign(BaseModel):
    carrier_org_id: int
    driver_name: str = Field(default="", max_length=100)
    driver_phone: str = Field(default="", max_length=30)
    pickup_governorate: str = Field(default="القاهرة", max_length=60)
    estimated_delivery: Optional[str] = None


class ShipmentUpdate(BaseModel):
    status: Literal["assigned", "picked_up", "in_transit", "out_for_delivery", "delivered"]
    delivery_notes: str = ""


class OrderReviewCreate(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    quality_rating: Optional[int] = Field(default=None, ge=1, le=5)
    timeliness_rating: Optional[int] = Field(default=None, ge=1, le=5)
    comment: str = Field(..., min_length=3, max_length=1000)


class DisputeCreate(BaseModel):
    reason: str = Field(..., min_length=3, max_length=150)
    description: str = Field(..., min_length=5, max_length=1500)


class DisputeResolve(BaseModel):
    status: Literal["under_review", "resolved", "closed"]
    resolution_notes: str = Field(..., min_length=3, max_length=1500)


# --- Finance & Public Contact ---
class FinancialStatusUpdate(BaseModel):
    payment_status: Literal["pending_direct", "invoiced", "paid_direct", "fee_settled", "disputed"]
    payment_method_note: Optional[str] = None


class ContactInquiryCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    phone: str = ""
    company_name: str = ""
    subject: str = Field(..., min_length=3, max_length=200)
    message: str = Field(..., min_length=5, max_length=2000)


class OrgVerificationUpdate(BaseModel):
    verification_status: Literal["verified", "rejected", "suspended", "pending"]
