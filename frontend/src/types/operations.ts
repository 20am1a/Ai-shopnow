export interface TableCounts {
  retailers: number;
  distributors: number;
  products: number;
  field_visits: number;
  follow_up_tasks: number;
  orders: number;
}

export interface HealthResponse {
  status: string;
  service: string;
  database: string;
  tables: TableCounts;
}

export interface RetailerSummary {
  id: number;
  code: string;
  name: string;
  state: string;
  district: string;
  distributor_id: number;
  distributor_name: string;
  qr_scanned: boolean;
  last_scan_date: string | null;
  pending_order_value: number;
  tier: string;
  open_tasks: number;
  last_visit_date: string | null;
}

export interface RetailerListResponse {
  total: number;
  scanned_count: number;
  unscanned_count: number;
  available_states: string[];
  retailers: RetailerSummary[];
}

export interface UnscannedRetailersResponse {
  state: string | null;
  district: string | null;
  unscanned_count: number;
  total_retailers_in_scope: number;
  retailers: RetailerSummary[];
}

export interface DistrictPerformanceItem {
  state: string;
  district: string;
  total_retailers: number;
  scanned_retailers: number;
  unscanned_retailers: number;
  scan_rate_percent: number;
  total_pending_order_value: number;
  open_follow_up_tasks: number;
}

export interface DistrictPerformanceResponse {
  state: string | null;
  total_districts: number;
  districts: DistrictPerformanceItem[];
}

export interface DistributorItem {
  id: number;
  code: string;
  name: string;
  state: string;
  district: string;
  contact_name: string;
  active: boolean;
  retailer_count: number;
  scanned_retailers: number;
  unscanned_retailers: number;
  total_pending_order_value: number;
}

export interface DistributorListResponse {
  total: number;
  active_count: number;
  distributors: DistributorItem[];
}

export interface OrderItem {
  id: number;
  order_code: string;
  order_date: string;
  quantity: number;
  amount: floatNumber;
  status: string;
  is_synthetic: boolean;
  product_sku: string;
  product_name: string;
  retailer_code: string;
  retailer_name: string;
  distributor_code: string;
  distributor_name: string;
  district: string;
  state: string;
}

type floatNumber = number;

export interface OrderListResponse {
  total: number;
  pending_count: number;
  total_quantity: number;
  total_amount: number;
  pending_amount: number;
  orders: OrderItem[];
}

export interface ProductItem {
  id: number;
  sku: string;
  name: string;
  category: string;
  unit_price: number;
  stock_qty: number;
  reorder_level: number;
  below_reorder: boolean;
}

export interface ProductListResponse {
  total: number;
  total_units: number;
  low_stock_count: number;
  categories: string[];
  products: ProductItem[];
}

export interface FieldVisitItem {
  id: number;
  retailer_code: string;
  retailer_name: string;
  district: string;
  state: string;
  rep_name: string;
  visit_date: string;
  purpose: string;
  notes: string;
  qr_verified: boolean;
}

export interface FieldVisitListResponse {
  total: number;
  verified_count: number;
  visits: FieldVisitItem[];
}

export interface FollowUpTaskItem {
  id: number;
  retailer_code: string;
  retailer_name: string;
  district: string;
  state: string;
  title: string;
  assigned_to: string;
  due_date: string;
  priority: string;
  status: string;
}

export interface FollowUpTaskListResponse {
  total: number;
  open_count: number;
  completed_count: number;
  tasks: FollowUpTaskItem[];
}

export interface StatePerformanceItem {
  state: string;
  total_retailers: number;
  scanned_retailers: number;
  unscanned_retailers: number;
  scan_rate_percent: number;
  total_pending_order_value: number;
}

export interface ScanTrendPoint {
  label: string;
  date: string;
  daily_scans: number;
  cumulative_scans: number;
  field_visits: number;
  orders_count: number;
}

export interface MonthlyTrendPoint {
  month: string;
  scans_count: number;
  visits_count: number;
  orders_count: number;
  orders_amount: number;
}

export interface ActivityFeedItem {
  id: string;
  category: string;
  title: string;
  subtitle: string;
  date: string;
  status: string;
}

export interface OverviewKPIs {
  total_retailers: number;
  total_distributors: number;
  scanned_retailers: number;
  unscanned_retailers: number;
  scan_coverage_percent: number;
  pending_orders_count: number;
  pending_orders_qty: number;
  pending_orders_amount: number;
  field_visits_count: number;
  open_tasks_count: number;
  total_products: number;
  low_stock_products: number;
}

export interface OverviewAnalyticsResponse {
  start_date: string | null;
  end_date: string | null;
  kpis: OverviewKPIs;
  state_performance: StatePerformanceItem[];
  district_performance: DistrictPerformanceItem[];
  scan_trends: ScanTrendPoint[];
  monthly_trends: MonthlyTrendPoint[];
  recent_activity: ActivityFeedItem[];
  business_insights: string[];
}

export interface TableSchemaInfo {
  name: string;
  row_count: number;
  columns: string[];
}

export interface DataConnectionsResponse {
  engine: string;
  database_label: string;
  read_only_tools_enabled: boolean;
  is_synthetic_demo: boolean;
  tables: TableSchemaInfo[];
}
