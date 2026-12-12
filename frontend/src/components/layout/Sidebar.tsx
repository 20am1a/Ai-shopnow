import {
  BarChart3,
  Boxes,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  CreditCard,
  Database,
  Grid,
  Home,
  LayoutDashboard,
  MessageSquare,
  Mic,
  Package,
  Rocket,
  Settings,
  ShieldCheck,
  ShoppingBag,
  ShoppingCart,
  Star,
  Store,
  Truck,
  UserCheck,
  Users,
  X,
} from "lucide-react";

import type { PageId } from "../../types/navigation";
import { BrandLogo } from "../commerce/BrandLogo";

export interface NavItemConfig {
  id: PageId;
  label: string;
  subtitle: string;
  icon: typeof Home;
  section: "storefront" | "main" | "system";
  comingSoon?: boolean;
}

export const NAV_ITEMS: NavItemConfig[] = [
  // Customer E-Commerce Storefront (10 Pages)
  {
    id: "home",
    label: "Home",
    subtitle: "Voice-first marketplace · English, Telugu, Hindi, Kannada & Tamil",
    icon: Home,
    section: "storefront",
  },
  {
    id: "products",
    label: "Products",
    subtitle: "Browse 100 diverse products across 5 sections with filters & compare",
    icon: ShoppingBag,
    section: "storefront",
  },
  {
    id: "categories",
    label: "Categories",
    subtitle: "Explore Electronics, Men, Women, Kids & Home collections",
    icon: Grid,
    section: "storefront",
  },
  {
    id: "product_detail",
    label: "Product Details",
    subtitle: "Specifications, simulated stock, reviews & variants",
    icon: Package,
    section: "storefront",
  },
  {
    id: "cart",
    label: "Shopping Cart",
    subtitle: "Live SQLite cart synced with AI Voice Assistant",
    icon: ShoppingCart,
    section: "storefront",
  },
  {
    id: "checkout",
    label: "Checkout",
    subtitle: "Two-step confirmation-gated Demo Checkout (no real payment)",
    icon: ShieldCheck,
    section: "storefront",
  },
  {
    id: "my_orders",
    label: "My Orders",
    subtitle: "Confirmed simulated demo order history & itemized receipts",
    icon: ClipboardList,
    section: "storefront",
  },
  {
    id: "order_tracking",
    label: "Order Tracking",
    subtitle: "Track simulated demo orders & Olist historical archive",
    icon: Truck,
    section: "storefront",
  },
  {
    id: "voice",
    label: "AI Voice Assistant",
    subtitle: "Hands-free Gemini Live multilingual shopping & order placement",
    icon: Mic,
    section: "storefront",
  },
  {
    id: "profile",
    label: "Customer Profile",
    subtitle: "Delivery address & preferred voice language",
    icon: UserCheck,
    section: "storefront",
  },

  // Admin & Commerce Operations Analytics
  {
    id: "admin",
    label: "Admin Dashboard",
    subtitle: "Storefront inventory, low-stock alerts, demo revenue & Olist status",
    icon: LayoutDashboard,
    section: "main",
  },
  {
    id: "overview",
    label: "Commerce Overview",
    subtitle: "Kaggle Olist operations overview & KPIs",
    icon: BarChart3,
    section: "main",
  },
  {
    id: "orders",
    label: "Olist Orders",
    subtitle: "Historical Olist order statuses & fulfillment archive",
    icon: ClipboardList,
    section: "main",
  },
  {
    id: "customers",
    label: "Customers",
    subtitle: "Olist historical customer geography & cohorts",
    icon: Users,
    section: "main",
  },
  {
    id: "sellers",
    label: "Sellers",
    subtitle: "Olist seller directory & revenue ranking",
    icon: Store,
    section: "main",
  },
  {
    id: "payments",
    label: "Payments",
    subtitle: "Olist payment methods & settlement volume",
    icon: CreditCard,
    section: "main",
  },
  {
    id: "reviews",
    label: "Reviews",
    subtitle: "Review score distribution & feedback archive",
    icon: Star,
    section: "main",
  },
  {
    id: "inventory",
    label: "Olist Inventory",
    subtitle: "Simulated Olist SKU inventory levels",
    icon: Boxes,
    section: "main",
  },
  {
    id: "insights",
    label: "Business Analytics",
    subtitle: "Interactive charts, monthly trends & regional filters",
    icon: BarChart3,
    section: "main",
  },
  {
    id: "chat",
    label: "AI Chat",
    subtitle: "Ask operations & shopping questions via Gemini text chat",
    icon: MessageSquare,
    section: "main",
  },

  // System
  {
    id: "connections",
    label: "Data Connections",
    subtitle: "SQLite databases, Kaggle Olist ETL & future sources",
    icon: Database,
    section: "system",
  },
  {
    id: "settings",
    label: "Settings",
    subtitle: "Appearance, default voice/language & API diagnostics",
    icon: Settings,
    section: "system",
  },
];

interface SidebarProps {
  activePage: PageId;
  onSelectPage: (page: PageId) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  lowStockCount: number;
  cartCount?: number;
}

export function Sidebar({
  activePage,
  onSelectPage,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  lowStockCount,
  cartCount = 0,
}: SidebarProps) {
  const storefrontItems = NAV_ITEMS.filter((i) => i.section === "storefront");
  const mainItems = NAV_ITEMS.filter((i) => i.section === "main");
  const systemItems = NAV_ITEMS.filter((i) => i.section === "system");

  function handleNav(page: PageId) {
    onSelectPage(page);
    onCloseMobile();
  }

  function renderNavList(items: NavItemConfig[]) {
    return items.map((item) => {
      const Icon = item.icon;
      const isActive = activePage === item.id;
      return (
        <button
          key={item.id}
          type="button"
          onClick={() => handleNav(item.id)}
          className={`nav-item${isActive ? " nav-item--active" : ""}`}
          title={collapsed ? item.label : undefined}
        >
          <Icon size={18} className="nav-item__icon" />
          {!collapsed && <span className="nav-item__label">{item.label}</span>}
          {!collapsed && item.id === "cart" && cartCount > 0 && (
            <span className="nav-badge">{cartCount}</span>
          )}
          {!collapsed &&
            (item.id === "admin" || item.id === "inventory") &&
            lowStockCount > 0 && (
              <span className="nav-badge">{lowStockCount}</span>
            )}
        </button>
      );
    });
  }

  return (
    <>
      {mobileOpen && (
        <div
          className="sidebar-backdrop"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        className={`sidebar${collapsed ? " sidebar--collapsed" : ""}${
          mobileOpen ? " sidebar--mobile-open" : ""
        }`}
        aria-label="Primary navigation"
      >
        <div className="sidebar__brand">
          <BrandLogo compact={collapsed} />
          <button
            type="button"
            className="sidebar-collapse-btn desktop-only"
            onClick={onToggleCollapse}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight size={15} /> : <ChevronLeft size={15} />}
          </button>
          <button
            type="button"
            className="sidebar-collapse-btn mobile-only"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
          >
            <X size={16} />
          </button>
        </div>

        <nav className="sidebar__nav">
          {!collapsed && <div className="nav-section-title">Customer Storefront</div>}
          <div className="nav-group">{renderNavList(storefrontItems)}</div>

          <div className="nav-divider" />
          {!collapsed && <div className="nav-section-title">Admin &amp; Operations</div>}
          <div className="nav-group">{renderNavList(mainItems)}</div>

          <div className="nav-divider" />
          <div className="nav-group">{renderNavList(systemItems)}</div>
        </nav>

        {!collapsed && (
          <button
            type="button"
            className="sidebar__promo"
            onClick={() => handleNav("admin")}
          >
            <div className="promo-icon">
              <Rocket size={18} />
            </div>
            <div className="promo-copy">
              <strong>Admin Dashboard</strong>
              <span>Simulated Stock, Orders &amp; Audit Logs</span>
            </div>
            <ChevronRight size={16} />
          </button>
        )}
      </aside>
    </>
  );
}
