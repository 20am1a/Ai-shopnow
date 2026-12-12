import { type FormEvent, useState } from "react";
import {
  ChevronDown,
  Globe,
  LayoutDashboard,
  Menu,
  Mic,
  Moon,
  Package,
  Search,
  Settings,
  ShoppingCart,
  Sun,
  Truck,
  User,
  X,
} from "lucide-react";

import type { PageId, ThemeMode } from "../../types/navigation";
import { BrandLogo } from "../commerce/BrandLogo";
import { NAV_ITEMS } from "./Sidebar";

const HEADER_CATEGORIES = [
  { value: "All", label: "All Categories" },
  { value: "Electronics", label: "Electronics" },
  { value: "Men's Shirts", label: "Men's Fashion" },
  { value: "Women's Dresses", label: "Women's Fashion" },
  { value: "Kids Clothing", label: "Kids Clothing" },
  { value: "Home & Living", label: "Home & Living" },
] as const;

const HEADER_LANGUAGES = [
  { id: "English", label: "English" },
  { id: "Telugu", label: "తెలుగు (Telugu)" },
  { id: "Hindi", label: "हिन्दी (Hindi)" },
  { id: "Kannada", label: "ಕನ್ನಡ (Kannada)" },
  { id: "Tamil", label: "தமிழ் (Tamil)" },
] as const;

interface TopNavProps {
  activePage: PageId;
  voiceActive?: boolean;
  isAdminView: boolean;
  onSelectPage: (page: PageId) => void;
  theme: ThemeMode;
  onToggleTheme: () => void;
  globalSearch: string;
  onChangeGlobalSearch: (value: string) => void;
  selectedTopCategory: string;
  onSelectCategoryAndBrowse: (category: string) => void;
  selectedLanguage: string;
  onChangeLanguage: (lang: string) => void;
  cartCount: number;
  onOpenCart: () => void;
  onOpenMobileMenu: () => void;
  customerName?: string;
}

export function TopNav({
  activePage,
  voiceActive = false,
  isAdminView,
  onSelectPage,
  theme,
  onToggleTheme,
  globalSearch,
  onChangeGlobalSearch,
  selectedTopCategory,
  onSelectCategoryAndBrowse,
  selectedLanguage,
  onChangeLanguage,
  cartCount,
  onOpenCart,
  onOpenMobileMenu,
  customerName = "Aarav Sharma",
}: TopNavProps) {
  const [categoriesOpen, setCategoriesOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const activeConfig =
    NAV_ITEMS.find((item) => item.id === activePage) ?? NAV_ITEMS[0];

  function handleSearchSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    onSelectPage("products");
  }

  function closePopovers() {
    setCategoriesOpen(false);
    setProfileOpen(false);
  }

  return (
    <header className="shop-header">
      <div className="shop-header__inner">
        <div className="shop-header__left">
          {isAdminView ? (
            <>
              <button
                type="button"
                className="icon-btn mobile-only"
                onClick={onOpenMobileMenu}
                aria-label="Open menu"
              >
                <Menu size={20} />
              </button>
              <div className="shop-header__admin-title">
                <strong>{activeConfig.label}</strong>
                <span>{activeConfig.subtitle}</span>
              </div>
              <button
                type="button"
                className="btn-secondary btn-sm"
                onClick={() => onSelectPage("home")}
              >
                Back to Store
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                className="icon-btn shop-mobile-menu-btn"
                onClick={() => {
                  setMobileNavOpen((prev) => !prev);
                  closePopovers();
                }}
                aria-label="Toggle navigation menu"
              >
                {mobileNavOpen ? <X size={19} /> : <Menu size={19} />}
              </button>

              <button
                type="button"
                className="brand-home-btn"
                onClick={() => {
                  onSelectPage("home");
                  closePopovers();
                }}
                aria-label="Go to AI_ShopNow home"
              >
                <BrandLogo />
              </button>

              <div className="popover-anchor shop-desktop-nav">
                <button
                  type="button"
                  className={`shop-nav-link${activePage === "categories" ? " shop-nav-link--active" : ""}`}
                  onClick={() => {
                    setCategoriesOpen((prev) => !prev);
                    setProfileOpen(false);
                  }}
                >
                  <span>Categories</span>
                  <ChevronDown size={14} />
                </button>

                {categoriesOpen && (
                  <div className="shop-dropdown shop-dropdown--cats" role="menu">
                    {HEADER_CATEGORIES.map((cat) => (
                      <button
                        key={cat.value}
                        type="button"
                        className={`shop-dropdown__item${selectedTopCategory === cat.value ? " is-active" : ""}`}
                        onClick={() => {
                          onSelectCategoryAndBrowse(cat.value);
                          setCategoriesOpen(false);
                        }}
                      >
                        {cat.label}
                      </button>
                    ))}
                    <div className="shop-dropdown__divider" />
                    <button
                      type="button"
                      className="shop-dropdown__item"
                      onClick={() => {
                        onSelectPage("categories");
                        setCategoriesOpen(false);
                      }}
                    >
                      Explore All Departments
                    </button>
                  </div>
                )}
              </div>
            </>
          )}
        </div>

        <form className="shop-search-form" onSubmit={handleSearchSubmit} role="search">
          <Search size={16} className="shop-search-form__icon" />
          <input
            type="search"
            value={globalSearch}
            onChange={(event) => {
              onChangeGlobalSearch(event.target.value);
              if (event.target.value.trim() && activePage === "home") {
                onSelectPage("products");
              }
            }}
            placeholder="Search laptops, shirts, dresses, kitchen..."
            aria-label="Search products"
          />
        </form>

        <div className="shop-header__right">
          {!isAdminView && (
            <>
              <button
                type="button"
                className={`shop-nav-link shop-desktop-nav${activePage === "my_orders" ? " shop-nav-link--active" : ""}`}
                onClick={() => {
                  onSelectPage("my_orders");
                  closePopovers();
                }}
              >
                <Package size={15} />
                <span>My Orders</span>
              </button>

              <button
                type="button"
                className={`shop-voice-pill${voiceActive || activePage === "voice" ? " shop-voice-pill--active" : ""}`}
                onClick={() => {
                  onSelectPage("voice");
                  closePopovers();
                }}
              >
                <Mic size={15} />
                <span>AI Voice</span>
              </button>
            </>
          )}

          <label className="shop-lang-select" title="Select preferred language">
            <Globe size={14} />
            <select
              value={selectedLanguage}
              onChange={(event) => onChangeLanguage(event.target.value)}
              aria-label="Select shopping language"
            >
              {HEADER_LANGUAGES.map((lang) => (
                <option key={lang.id} value={lang.id}>
                  {lang.id}
                </option>
              ))}
            </select>
          </label>

          <button
            type="button"
            className="shop-cart-btn"
            onClick={() => {
              onOpenCart();
              closePopovers();
            }}
            aria-label={`Shopping cart with ${cartCount} item(s)`}
            title="Shopping Cart"
          >
            <ShoppingCart size={18} />
            {cartCount > 0 && <span className="shop-cart-btn__badge">{cartCount}</span>}
          </button>

          <div className="popover-anchor">
            <button
              type="button"
              className="shop-profile-btn"
              onClick={() => {
                setProfileOpen((prev) => !prev);
                setCategoriesOpen(false);
              }}
              aria-label="Customer profile menu"
            >
              <span className="shop-profile-btn__avatar">
                <User size={15} />
              </span>
              <span className="hide-sm">{customerName.split(" ")[0]}</span>
              <ChevronDown size={14} />
            </button>

            {profileOpen && (
              <div className="shop-dropdown shop-dropdown--profile" role="menu">
                <div className="shop-dropdown__head">
                  <strong>{customerName}</strong>
                  <span>AI_ShopNow Account</span>
                </div>
                <button
                  type="button"
                  className="shop-dropdown__item"
                  onClick={() => {
                    onSelectPage("profile");
                    setProfileOpen(false);
                  }}
                >
                  <User size={14} />
                  <span>Customer Profile</span>
                </button>
                <button
                  type="button"
                  className="shop-dropdown__item"
                  onClick={() => {
                    onSelectPage("my_orders");
                    setProfileOpen(false);
                  }}
                >
                  <Package size={14} />
                  <span>My Orders</span>
                </button>
                <button
                  type="button"
                  className="shop-dropdown__item"
                  onClick={() => {
                    onSelectPage("order_tracking");
                    setProfileOpen(false);
                  }}
                >
                  <Truck size={14} />
                  <span>Order Tracking</span>
                </button>
                <button
                  type="button"
                  className="shop-dropdown__item"
                  onClick={() => {
                    onSelectPage("cart");
                    setProfileOpen(false);
                  }}
                >
                  <ShoppingCart size={14} />
                  <span>Shopping Cart ({cartCount})</span>
                </button>
                <div className="shop-dropdown__divider" />
                <button
                  type="button"
                  className="shop-dropdown__item"
                  onClick={onToggleTheme}
                >
                  {theme === "dark" ? <Sun size={14} /> : <Moon size={14} />}
                  <span>{theme === "dark" ? "Clean Light Mode" : "Dark Mode"}</span>
                </button>
                <button
                  type="button"
                  className="shop-dropdown__item"
                  onClick={() => {
                    onSelectPage("admin");
                    setProfileOpen(false);
                  }}
                >
                  <LayoutDashboard size={14} />
                  <span>Store Admin Portal</span>
                </button>
                <button
                  type="button"
                  className="shop-dropdown__item"
                  onClick={() => {
                    onSelectPage("settings");
                    setProfileOpen(false);
                  }}
                >
                  <Settings size={14} />
                  <span>Settings</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {mobileNavOpen && !isAdminView && (
        <div className="shop-mobile-drawer">
          <div className="shop-mobile-drawer__section">
            <strong>Shop by Category</strong>
            <div className="shop-mobile-drawer__chips">
              {HEADER_CATEGORIES.map((cat) => (
                <button
                  key={cat.value}
                  type="button"
                  className={`cat-tab-btn${selectedTopCategory === cat.value ? " cat-tab-btn--active" : ""}`}
                  onClick={() => {
                    onSelectCategoryAndBrowse(cat.value);
                    setMobileNavOpen(false);
                  }}
                >
                  {cat.label}
                </button>
              ))}
            </div>
          </div>
          <div className="shop-mobile-drawer__links">
            <button
              type="button"
              onClick={() => {
                onSelectPage("voice");
                setMobileNavOpen(false);
              }}
            >
              AI Voice
            </button>
            <button
              type="button"
              onClick={() => {
                onSelectPage("my_orders");
                setMobileNavOpen(false);
              }}
            >
              My Orders
            </button>
            <button
              type="button"
              onClick={() => {
                onSelectPage("order_tracking");
                setMobileNavOpen(false);
              }}
            >
              Track Order
            </button>
            <button
              type="button"
              onClick={() => {
                onSelectPage("profile");
                setMobileNavOpen(false);
              }}
            >
              Customer Profile
            </button>
          </div>
        </div>
      )}
    </header>
  );
}
