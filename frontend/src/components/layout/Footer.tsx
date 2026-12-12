import type { PageId } from "../../types/navigation";
import { BrandLogo } from "../commerce/BrandLogo";

interface FooterProps {
  onSelectPage: (page: PageId) => void;
  onBrowseCategory: (category: string) => void;
}

export function Footer({ onSelectPage, onBrowseCategory }: FooterProps) {
  return (
    <footer className="shop-footer">
      <div className="shop-footer__inner">
        <div className="shop-footer__brand">
          <BrandLogo />
          <p className="shop-footer__tagline">
            Your Voice. Your Choice. Your Shopping Assistant.
          </p>
          <p className="shop-footer__meta">
            AI_ShopNow · Created by Vijay · Safe demo checkout with synthetic prototype inventory (no real payments collected).
          </p>
        </div>

        <div className="shop-footer__cols">
          <div className="shop-footer__col">
            <h4>Shop Categories</h4>
            <button type="button" onClick={() => onBrowseCategory("Electronics")}>Electronics</button>
            <button type="button" onClick={() => onBrowseCategory("Men's Shirts")}>Men&apos;s Fashion</button>
            <button type="button" onClick={() => onBrowseCategory("Women's Dresses")}>Women&apos;s Fashion</button>
            <button type="button" onClick={() => onBrowseCategory("Kids Clothing")}>Kids Clothing</button>
            <button type="button" onClick={() => onBrowseCategory("Home & Living")}>Home &amp; Living</button>
          </div>

          <div className="shop-footer__col">
            <h4>Customer Care</h4>
            <button type="button" onClick={() => onSelectPage("voice")}>Talk to AI ShopNow</button>
            <button type="button" onClick={() => onSelectPage("my_orders")}>My Orders</button>
            <button type="button" onClick={() => onSelectPage("order_tracking")}>Track Order</button>
            <button type="button" onClick={() => onSelectPage("cart")}>Shopping Cart</button>
            <button type="button" onClick={() => onSelectPage("profile")}>Customer Profile</button>
          </div>

          <div className="shop-footer__col">
            <h4>Languages</h4>
            <span>English</span>
            <span>తెలుగు (Telugu)</span>
            <span>हिन्दी (Hindi)</span>
            <span>ಕನ್ನಡ (Kannada)</span>
            <span>தமிழ் (Tamil)</span>
          </div>
        </div>
      </div>

      <div className="shop-footer__bottom">
        <span>© {new Date().getFullYear()} AI_ShopNow · Created by Vijay</span>
        <span>Speak. Discover. Experience. Shop.</span>
      </div>
    </footer>
  );
}
