"""Pydantic response schemas for Phase 4 & 5 Commerce Operations API endpoints."""

from pydantic import BaseModel


class CommerceOverviewKPIs(BaseModel):
    dataset_imported: bool
    total_products: int
    total_orders: int
    total_customers: int
    unique_customers: int
    total_sellers: int
    total_revenue: float
    average_order_value: float
    average_review_score: float
    historical_period_start: str | None = None
    historical_period_end: str | None = None
    low_stock_sku_count: int
    total_simulated_units: int


class OrderStatusCount(BaseModel):
    status: str
    count: int
    percent: float


class MonthlyRevenuePoint(BaseModel):
    month: str
    orders_count: int
    revenue: float
    avg_order_value: float


class CategoryPerformanceItem(BaseModel):
    category: str
    products_count: int
    items_sold: int
    revenue: float
    freight: float
    avg_review_score: float | None = None


class TopProductItem(BaseModel):
    product_id: str
    category: str
    items_sold: int
    revenue: float
    avg_price: float
    avg_review_score: float | None = None
    simulated_stock_qty: int | None = None
    below_reorder: bool = False


class SellerPerformanceItem(BaseModel):
    seller_id: str
    seller_city: str | None = None
    seller_state: str
    orders_count: int
    items_sold: int
    revenue: float
    avg_review_score: float | None = None
    on_time_rate_percent: float | None = None


class DeliveryPerformanceSummary(BaseModel):
    delivered_orders: int
    on_time_orders: int
    late_orders: int
    on_time_rate_percent: float
    avg_delivery_days: float
    avg_estimated_days: float


class CommerceOverviewResponse(BaseModel):
    data_source: str = "historical_kaggle_olist"
    inventory_data_source: str = "simulated_prototype_inventory"
    start_date: str | None = None
    end_date: str | None = None
    kpis: CommerceOverviewKPIs
    order_status_distribution: list[OrderStatusCount]
    monthly_revenue_trends: list[MonthlyRevenuePoint]
    top_categories: list[CategoryPerformanceItem]
    top_products: list[TopProductItem]
    seller_performance: list[SellerPerformanceItem]
    delivery_performance: DeliveryPerformanceSummary


class CommerceProductRow(BaseModel):
    product_id: str
    sku: str | None = None
    category: str
    category_raw: str | None = None
    photos_qty: int | None = None
    weight_g: float | None = None
    items_sold: int
    revenue: float
    avg_price: float
    avg_review_score: float | None = None
    simulated_stock_qty: int | None = None
    reorder_level: int | None = None
    below_reorder: bool = False
    is_simulated_inventory: bool = True


class CommerceProductsResponse(BaseModel):
    total: int
    dataset_imported: bool
    categories: list[str]
    products: list[CommerceProductRow]


class CommerceOrderRow(BaseModel):
    order_id: str
    order_status: str
    order_purchase_timestamp: str
    order_delivered_customer_date: str | None = None
    order_estimated_delivery_date: str | None = None
    customer_id: str
    customer_city: str | None = None
    customer_state: str
    item_count: int
    payment_total: float
    primary_payment_type: str | None = None
    review_score: int | None = None


class CommerceOrdersResponse(BaseModel):
    total: int
    dataset_imported: bool
    statuses: list[str]
    orders: list[CommerceOrderRow]


class CustomerStateStat(BaseModel):
    state: str
    customer_records: int
    unique_customers: int
    orders_count: int
    revenue: float


class CommerceCustomerRow(BaseModel):
    customer_unique_id: str
    customer_city: str | None = None
    customer_state: str
    orders_count: int
    total_spent: float
    last_order_date: str | None = None


class CommerceCustomersResponse(BaseModel):
    total_unique_customers: int
    total_customer_records: int
    repeat_buyers_count: int
    repeat_rate_percent: float
    states: list[str]
    state_breakdown: list[CustomerStateStat]
    customers: list[CommerceCustomerRow]


class CommerceSellersResponse(BaseModel):
    total: int
    states: list[str]
    sellers: list[SellerPerformanceItem]


class PaymentTypeSummary(BaseModel):
    payment_type: str
    transactions: int
    total_value: float
    avg_value: float
    avg_installments: float


class CommercePaymentRow(BaseModel):
    order_id: str
    payment_sequential: int
    payment_type: str
    payment_installments: int
    payment_value: float
    order_status: str
    order_purchase_timestamp: str


class CommercePaymentsResponse(BaseModel):
    total_transactions: int
    total_payment_volume: float
    payment_types: list[PaymentTypeSummary]
    payments: list[CommercePaymentRow]


class ReviewScoreBucket(BaseModel):
    score: int
    count: int
    percent: float


class CommerceReviewRow(BaseModel):
    review_id: str
    order_id: str
    review_score: int
    review_comment_title: str | None = None
    review_comment_message: str | None = None
    review_creation_date: str | None = None
    order_status: str | None = None
    primary_category: str | None = None


class CommerceReviewsResponse(BaseModel):
    total_reviews: int
    average_score: float
    score_distribution: list[ReviewScoreBucket]
    reviews: list[CommerceReviewRow]


class SimulatedInventoryItem(BaseModel):
    product_id: str
    sku: str
    category: str
    warehouse_code: str
    stock_qty: int
    reorder_level: int
    unit_cost: float
    below_reorder: bool
    last_updated: str
    data_source: str = "simulated_prototype_inventory"


class StockMovementItem(BaseModel):
    id: int
    product_id: str
    sku: str | None = None
    category: str | None = None
    movement_type: str
    qty_delta: int
    previous_qty: int
    new_qty: int
    reason: str
    created_at: str
    data_source: str = "simulated_prototype_inventory"


class CommerceInventoryResponse(BaseModel):
    is_simulated: bool = True
    disclaimer: str
    total_skus: int
    low_stock_count: int
    total_units: int
    items: list[SimulatedInventoryItem]
    recent_movements: list[StockMovementItem]


class CommerceTableStatus(BaseModel):
    name: str
    row_count: int
    layer: str
    columns: list[str]


class ImportRunSummary(BaseModel):
    id: int
    imported_at: str
    order_limit: int
    orders_inserted: int
    products_inserted: int
    customers_inserted: int
    sellers_inserted: int
    min_order_timestamp: str | None = None
    max_order_timestamp: str | None = None


class CommerceConnectionsResponse(BaseModel):
    commerce_db_path: str
    legacy_db_path: str
    dataset_imported: bool
    read_only_tools_enabled: bool
    license_name: str = "CC BY-NC-SA 4.0 (Olist Kaggle Dataset)"
    raw_dir: str
    raw_files_present: int
    raw_files_expected: int
    tables: list[CommerceTableStatus]
    last_import: ImportRunSummary | None = None
