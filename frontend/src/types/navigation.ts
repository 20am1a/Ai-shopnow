export type PageId =
  | "home"
  | "products"
  | "product_detail"
  | "categories"
  | "cart"
  | "checkout"
  | "my_orders"
  | "order_tracking"
  | "voice"
  | "profile"
  | "admin"
  | "overview"
  | "orders"
  | "customers"
  | "sellers"
  | "payments"
  | "reviews"
  | "inventory"
  | "insights"
  | "chat"
  | "connections"
  | "settings";

export type ThemeMode = "dark" | "light";

export interface ToastItem {
  id: string;
  title: string;
  tone: "success" | "info" | "error";
}

export interface ConfirmDialogState {
  title: string;
  message: string;
  confirmLabel: string;
  onConfirm: () => void;
}