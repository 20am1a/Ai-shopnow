export interface CommerceOverviewKPIs {
  dataset_imported: boolean;
  total_products: number;
  total_orders: number;
  total_customers: number;
  unique_customers: number;
  total_sellers: number;
  total_revenue: number;
  average_order_value: number;
  average_review_score: number;
  historical_period_start: string | null;
  historical_period_end: string | null;
  low_stock_sku_count: number;
  total_simulated_units: number;
}

export interface OrderStatusCount {
  status: string;
  count: number;
  percent: number;
}

export interface MonthlyRevenuePoint {
  month: string;
  orders_count: number;
  revenue: number;
  avg_order_value: number;
}

export interface CategoryPerformanceItem {
  category: string;
  products_count: number;
  items_sold: number;
  revenue: number;
  freight: number;
  avg_review_score: number | null;
}

export interface TopProductItem {
  product_id: string;
  category: string;
  items_sold: number;
  revenue: number;
  avg_price: number;
  avg_review_score: number | null;
  simulated_stock_qty: number | null;
  below_reorder: boolean;
}

export interface SellerPerformanceItem {
  seller_id: string;
  seller_city: string | null;
  seller_state: string;
  orders_count: number;
  items_sold: number;
  revenue: number;
  avg_review_score: number | null;
  on_time_rate_percent: number | null;
}

export interface DeliveryPerformanceSummary {
  delivered_orders: number;
  on_time_orders: number;
  late_orders: number;
  on_time_rate_percent: number;
  avg_delivery_days: number;
  avg_estimated_days: number;
}

export interface CommerceOverviewResponse {
  data_source: string;
  inventory_data_source: string;
  start_date: string | null;
  end_date: string | null;
  kpis: CommerceOverviewKPIs;
  order_status_distribution: OrderStatusCount[];
  monthly_revenue_trends: MonthlyRevenuePoint[];
  top_categories: CategoryPerformanceItem[];
  top_products: TopProductItem[];
  seller_performance: SellerPerformanceItem[];
  delivery_performance: DeliveryPerformanceSummary;
}

export interface CommerceProductRow {
  product_id: string;
  sku: string | null;
  category: string;
  category_raw: string | null;
  photos_qty: number | null;
  weight_g: number | null;
  items_sold: number;
  revenue: number;
  avg_price: number;
  avg_review_score: number | null;
  simulated_stock_qty: number | null;
  reorder_level: number | null;
  below_reorder: boolean;
  is_simulated_inventory: boolean;
}

export interface CommerceProductsResponse {
  total: number;
  dataset_imported: boolean;
  categories: string[];
  products: CommerceProductRow[];
}

export interface CommerceOrderRow {
  order_id: string;
  order_status: string;
  order_purchase_timestamp: string;
  order_delivered_customer_date: string | null;
  order_estimated_delivery_date: string | null;
  customer_id: string;
  customer_city: string | null;
  customer_state: string;
  item_count: number;
  payment_total: number;
  primary_payment_type: string | null;
  review_score: number | null;
}

export interface CommerceOrdersResponse {
  total: number;
  dataset_imported: boolean;
  statuses: string[];
  orders: CommerceOrderRow[];
}

export interface CustomerStateStat {
  state: string;
  customer_records: number;
  unique_customers: number;
  orders_count: number;
  revenue: number;
}

export interface CommerceCustomerRow {
  customer_unique_id: string;
  customer_city: string | null;
  customer_state: string;
  orders_count: number;
  total_spent: number;
  last_order_date: string | null;
}

export interface CommerceCustomersResponse {
  total_unique_customers: number;
  total_customer_records: number;
  repeat_buyers_count: number;
  repeat_rate_percent: number;
  states: string[];
  state_breakdown: CustomerStateStat[];
  customers: CommerceCustomerRow[];
}

export interface CommerceSellersResponse {
  total: number;
  states: string[];
  sellers: SellerPerformanceItem[];
}

export interface PaymentTypeSummary {
  payment_type: string;
  transactions: number;
  total_value: number;
  avg_value: number;
  avg_installments: number;
}

export interface CommercePaymentRow {
  order_id: string;
  payment_sequential: number;
  payment_type: string;
  payment_installments: number;
  payment_value: number;
  order_status: string;
  order_purchase_timestamp: string;
}

export interface CommercePaymentsResponse {
  total_transactions: number;
  total_payment_volume: number;
  payment_types: PaymentTypeSummary[];
  payments: CommercePaymentRow[];
}

export interface ReviewScoreBucket {
  score: number;
  count: number;
  percent: number;
}

export interface CommerceReviewRow {
  review_id: string;
  order_id: string;
  review_score: number;
  review_comment_title: string | null;
  review_comment_message: string | null;
  review_creation_date: string | null;
  order_status: string | null;
  primary_category: string | null;
}

export interface CommerceReviewsResponse {
  total_reviews: number;
  average_score: number;
  score_distribution: ReviewScoreBucket[];
  reviews: CommerceReviewRow[];
}

export interface SimulatedInventoryItem {
  product_id: string;
  sku: string;
  category: string;
  warehouse_code: string;
  stock_qty: number;
  reorder_level: number;
  unit_cost: number;
  below_reorder: boolean;
  last_updated: string;
  data_source: string;
}

export interface StockMovementItem {
  id: number;
  product_id: string;
  sku: string | null;
  category: string | null;
  movement_type: string;
  qty_delta: number;
  previous_qty: number;
  new_qty: number;
  reason: string;
  created_at: string;
  data_source: string;
}

export interface CommerceInventoryResponse {
  is_simulated: boolean;
  disclaimer: string;
  total_skus: number;
  low_stock_count: number;
  total_units: number;
  items: SimulatedInventoryItem[];
  recent_movements: StockMovementItem[];
}

export interface CommerceTableStatus {
  name: string;
  row_count: number;
  layer: string;
  columns: string[];
}

export interface ImportRunSummary {
  id: number;
  imported_at: string;
  order_limit: number;
  orders_inserted: number;
  products_inserted: number;
  customers_inserted: number;
  sellers_inserted: number;
  min_order_timestamp: string | null;
  max_order_timestamp: string | null;
}

export interface CommerceConnectionsResponse {
  commerce_db_path: string;
  legacy_db_path: string;
  dataset_imported: boolean;
  read_only_tools_enabled: boolean;
  license_name: string;
  raw_dir: string;
  raw_files_present: number;
  raw_files_expected: number;
  tables: CommerceTableStatus[];
  last_import: ImportRunSummary | null;
}

export interface StorefrontCatalogItem {
  id: string;
  title: string;
  brand: string;
  audience: "Men" | "Women" | "Kids" | "Electronics" | "Home";
  category:
    | "Men's Shirts"
    | "Women's Dresses"
    | "Kids' Wear"
    | "Kids Clothing"
    | "Electronics"
    | "Home & Living";
  olistCategory: string;
  price: number;
  mrp: number;
  discountPercent: number;
  rating: number;
  reviewCount: number;
  sizes: string[];
  colors?: string[];
  images?: string[];
  warranty?: string | null;
  fit?: string | null;
  style?: string | null;
  age_group?: string | null;
  dimensions?: string | null;
  material?: string | null;
  relevant_specs?: Record<string, string>;
  tag: string;
  fabricOrSpec: string;
  deliveryNote: string;
  description: string;
  defaultImage: string;
  illustration:
    | "mens_shirt"
    | "mens_polo"
    | "womens_dress"
    | "womens_maxi"
    | "kids_tee"
    | "kids_dress"
    | "headphones"
    | "smartwatch"
    | "home_lamp";
  colorPrimary: string;
  colorSecondary: string;
}

export interface CartEntry {
  item: StorefrontCatalogItem;
  size: string;
  quantity: number;
}

export interface ResolvedProductImage {
  product_id: string;
  available: boolean;
  image_url: string | null;
  query_used: string;
  cached_from: string;
  pixabay_id: number | null;
  photographer: string | null;
  page_url: string | null;
  source: string;
  reason: string | null;
}

export interface ProductMediaResolveResponse {
  pixabay_configured: boolean;
  cache_ttl_hours: number;
  images: Record<string, ResolvedProductImage>;
}

export interface ShopProduct {
  id: string;
  title: string;
  brand: string;
  department: "Men" | "Women" | "Kids" | "Electronics" | "Home" | string;
  category: string;
  subcategory: string;
  olist_category: string;
  price: number;
  mrp: number;
  discount_percent: number;
  rating: number;
  review_count: number;
  sizes: string[];
  colors?: string[];
  images?: string[];
  warranty?: string | null;
  fit?: string | null;
  style?: string | null;
  age_group?: string | null;
  dimensions?: string | null;
  material?: string | null;
  relevant_specs?: Record<string, string>;
  tag: string;
  fabric_or_spec: string;
  delivery_note: string;
  description: string;
  image_url: string;
  model_3d_url?: string | null;
  simulated_stock_qty: number;
  reorder_level: number;
  in_stock: boolean;
  low_stock: boolean;
  is_simulated_stock: boolean;
}

export interface ShopProductsResponse {
  total: number;
  limit: number;
  offset: number;
  items: ShopProduct[];
  inventory_notice: string;
}

export interface ShopReview {
  reviewer_name: string;
  rating: number;
  title: string;
  comment: string;
  created_at: string;
}

export interface ShopProductDetailResponse {
  found: boolean;
  product: ShopProduct;
  reviews: ShopReview[];
  related_products: ShopProduct[];
}

export interface ShopCompareResponse {
  found: boolean;
  compared_count?: number;
  products: ShopProduct[];
  highlights?: {
    best_value_id: string;
    best_value_title: string;
    best_value_price: number;
    highest_rated_id: string;
    highest_rated_title: string;
    highest_rated_score: number;
    biggest_discount_id: string;
    biggest_discount_percent: number;
  };
  missing?: string[];
  message?: string;
}

export interface ShopSubcategorySummary {
  subcategory: string;
  product_count: number;
  min_price: number;
  max_price: number;
}

export interface ShopCategorySummary {
  category: string;
  department: string;
  product_count: number;
  min_price: number;
  max_price: number;
  avg_rating: number;
  total_simulated_units: number;
  hero_image_url: string;
  subcategories: ShopSubcategorySummary[];
}

export interface ShopCategoriesResponse {
  total_categories: number;
  categories: ShopCategorySummary[];
}

export interface ShopCartLine {
  cart_item_id: number;
  product_id: string;
  title: string;
  brand: string;
  category: string;
  subcategory: string;
  selected_variant: string;
  selected_color?: string;
  available_sizes?: string[];
  available_colors?: string[];
  quantity: number;
  unit_price: number;
  mrp: number;
  line_total: number;
  image_url: string;
  delivery_note: string;
  simulated_stock_qty: number;
}

export interface ShopPendingCheckout {
  checkout_id: string;
  cart_version?: number;
  cart_hash: string;
  total_amount: number;
  customer_name: string;
  customer_phone?: string;
  delivery_address: string;
  status: string;
  created_at: string;
}

export interface ShopCartSummary {
  session_id: string;
  cart_version?: number;
  cart_hash?: string;
  confirmation_valid?: boolean;
  requires_fresh_confirmation?: boolean;
  items: ShopCartLine[];
  item_count: number;
  distinct_items: number;
  subtotal: number;
  total_mrp: number;
  total_savings: number;
  delivery_fee: number;
  free_delivery_threshold: number;
  total_amount: number;
  currency: string;
  stock_issues: string[];
  pending_checkout: ShopPendingCheckout | null;
}

export interface ShopValidateCheckoutResponse {
  valid: boolean;
  confirmation_required: boolean;
  is_demo: boolean;
  checkout_id: string;
  cart_version?: number;
  cart_hash: string;
  customer_name: string;
  customer_phone?: string;
  delivery_address: string;
  estimated_delivery: string;
  items: ShopCartLine[];
  item_count: number;
  subtotal: number;
  total_savings?: number;
  delivery_fee: number;
  total_amount: number;
  cart?: ShopCartSummary;
  message: string;
}

export interface ShopOrderItem {
  id: number;
  order_code: string;
  product_id: string;
  product_title: string;
  selected_variant: string;
  selected_color?: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  image_url?: string | null;
}

export interface ShopOrderTrackingStep {
  label: string;
  done: boolean;
  timestamp: string;
}

export interface ShopOrderAuditEntry {
  action: string;
  actor: string;
  details_json: string;
  created_at: string;
}

export interface ShopDemoOrder {
  order_code: string;
  session_id: string;
  checkout_id: string;
  customer_name: string;
  customer_phone?: string;
  delivery_address: string;
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  status: string;
  estimated_delivery: string;
  language_used: string;
  is_demo: boolean;
  created_at: string;
  items: ShopOrderItem[];
  audit_trail: ShopOrderAuditEntry[];
  tracking_steps: ShopOrderTrackingStep[];
}

export interface ShopOrderListResponse {
  session_id: string;
  count: number;
  is_demo: boolean;
  orders: ShopDemoOrder[];
}

export interface ShopOrderTrackResponse {
  found: boolean;
  source: "demo_orders" | "historical_olist_archive";
  is_demo: boolean;
  is_historical_archive: boolean;
  order?: ShopDemoOrder;
  historical_order?: {
    order_id: string;
    order_status: string;
    order_purchase_timestamp: string;
    order_delivered_customer_date: string | null;
    order_estimated_delivery_date: string | null;
  };
  message: string;
}

export interface ShopCustomerProfile {
  session_id: string;
  full_name: string;
  email: string;
  phone: string;
  address_line: string;
  city: string;
  state: string;
  pincode: string;
  preferred_language: string;
  formatted_address: string;
  updated_at?: string;
}

export interface ShopAdminDashboardResponse {
  storefront_metrics: {
    total_products: number;
    total_simulated_units: number;
    low_stock_count: number;
    avg_price: number;
    avg_rating: number;
    total_catalog_reviews: number;
    demo_orders_count: number;
    demo_revenue: number;
    active_sessions: number;
    is_simulated_inventory: boolean;
    is_demo_orders: boolean;
  };
  historical_olist_status: {
    dataset_imported: boolean;
    olist_orders_count: number;
    olist_products_count: number;
    olist_customers_count: number;
    is_historical_archive: boolean;
  };
  category_breakdown: Array<{
    category: string;
    sku_count: number;
    total_stock: number;
    avg_price: number;
    avg_rating: number;
  }>;
  low_stock_alerts: ShopProduct[];
  recent_demo_orders: ShopDemoOrder[];
  recent_audit_logs: Array<{
    id: number;
    session_id: string;
    checkout_id: string | null;
    order_code: string | null;
    action: string;
    actor: string;
    details_json: string;
    created_at: string;
  }>;
  recent_reviews: Array<{
    id: number;
    product_id: string;
    product_title: string;
    category: string;
    reviewer_name: string;
    rating: number;
    title: string;
    comment: string;
    created_at: string;
  }>;
}
