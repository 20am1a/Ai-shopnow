"""Pydantic schemas describing read-only API responses."""

from pydantic import BaseModel


class TableCounts(BaseModel):
    """Row counts per table reported by the health check."""

    retailers: int
    distributors: int
    products: int
    field_visits: int
    follow_up_tasks: int
    orders: int


class HealthResponse(BaseModel):
    """Health status returned by GET /health."""

    status: str
    service: str
    database: str
    tables: TableCounts


class RetailerSummary(BaseModel):
    """Retailer details joined with distributor and open task information."""

    id: int
    code: str
    name: str
    state: str
    district: str
    distributor_id: int
    distributor_name: str
    qr_scanned: bool
    last_scan_date: str | None
    pending_order_value: float
    tier: str
    open_tasks: int
    last_visit_date: str | None


class RetailerListResponse(BaseModel):
    """Response payload for GET /retailers."""

    total: int
    scanned_count: int
    unscanned_count: int
    available_states: list[str]
    retailers: list[RetailerSummary]


class UnscannedRetailersResponse(BaseModel):
    """Response payload for GET /retailers/unscanned."""

    state: str | None
    district: str | None
    unscanned_count: int
    total_retailers_in_scope: int
    retailers: list[RetailerSummary]


class DistrictPerformanceItem(BaseModel):
    """Aggregated QR scan and pending order metrics for a single district."""

    state: str
    district: str
    total_retailers: int
    scanned_retailers: int
    unscanned_retailers: int
    scan_rate_percent: float
    total_pending_order_value: float
    open_follow_up_tasks: int


class DistrictPerformanceResponse(BaseModel):
    """Response payload for GET /district-performance."""

    state: str | None
    total_districts: int
    districts: list[DistrictPerformanceItem]


class ChatRequest(BaseModel):
    """Request payload for POST /chat."""

    message: str


class ChatResponse(BaseModel):
    """Response payload for POST /chat."""

    reply: str


class DistributorItem(BaseModel):
    """Distributor details with assigned retailer scan summary."""

    id: int
    code: str
    name: str
    state: str
    district: str
    contact_name: str
    active: bool
    retailer_count: int
    scanned_retailers: int
    unscanned_retailers: int
    total_pending_order_value: float


class DistributorListResponse(BaseModel):
    total: int
    active_count: int
    distributors: list[DistributorItem]


class OrderItem(BaseModel):
    """Itemized synthetic order joined with retailer, distributor, and product."""

    id: int
    order_code: str
    order_date: str
    quantity: int
    amount: float
    status: str
    is_synthetic: bool
    product_sku: str
    product_name: str
    retailer_code: str
    retailer_name: str
    distributor_code: str
    distributor_name: str
    district: str
    state: str


class OrderListResponse(BaseModel):
    total: int
    pending_count: int
    total_quantity: int
    total_amount: float
    pending_amount: float
    orders: list[OrderItem]


class ProductItem(BaseModel):
    id: int
    sku: str
    name: str
    category: str
    unit_price: float
    stock_qty: int
    reorder_level: int
    below_reorder: bool


class ProductListResponse(BaseModel):
    total: int
    total_units: int
    low_stock_count: int
    categories: list[str]
    products: list[ProductItem]


class FieldVisitItem(BaseModel):
    id: int
    retailer_code: str
    retailer_name: str
    district: str
    state: str
    rep_name: str
    visit_date: str
    purpose: str
    notes: str
    qr_verified: bool


class FieldVisitListResponse(BaseModel):
    total: int
    verified_count: int
    visits: list[FieldVisitItem]


class FollowUpTaskItem(BaseModel):
    id: int
    retailer_code: str
    retailer_name: str
    district: str
    state: str
    title: str
    assigned_to: str
    due_date: str
    priority: str
    status: str


class FollowUpTaskListResponse(BaseModel):
    total: int
    open_count: int
    completed_count: int
    tasks: list[FollowUpTaskItem]


class StatePerformanceItem(BaseModel):
    state: str
    total_retailers: int
    scanned_retailers: int
    unscanned_retailers: int
    scan_rate_percent: float
    total_pending_order_value: float


class ScanTrendPoint(BaseModel):
    label: str
    date: str
    daily_scans: int
    cumulative_scans: int
    field_visits: int
    orders_count: int


class MonthlyTrendPoint(BaseModel):
    month: str
    scans_count: int
    visits_count: int
    orders_count: int
    orders_amount: float


class ActivityFeedItem(BaseModel):
    id: str
    category: str
    title: str
    subtitle: str
    date: str
    status: str


class OverviewKPIs(BaseModel):
    total_retailers: int
    total_distributors: int
    scanned_retailers: int
    unscanned_retailers: int
    scan_coverage_percent: float
    pending_orders_count: int
    pending_orders_qty: int
    pending_orders_amount: float
    field_visits_count: int
    open_tasks_count: int
    total_products: int
    low_stock_products: int


class OverviewAnalyticsResponse(BaseModel):
    start_date: str | None
    end_date: str | None
    kpis: OverviewKPIs
    state_performance: list[StatePerformanceItem]
    district_performance: list[DistrictPerformanceItem]
    scan_trends: list[ScanTrendPoint]
    monthly_trends: list[MonthlyTrendPoint]
    recent_activity: list[ActivityFeedItem]
    business_insights: list[str]


class TableSchemaInfo(BaseModel):
    name: str
    row_count: int
    columns: list[str]


class DataConnectionsResponse(BaseModel):
    engine: str
    database_label: str
    read_only_tools_enabled: bool
    is_synthetic_demo: bool
    tables: list[TableSchemaInfo]
