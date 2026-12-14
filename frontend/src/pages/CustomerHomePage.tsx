import type { RefObject } from "react";
import {
  ArrowRight,
  CheckCircle2,
  Globe,
  Mic,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

import { ProductCard } from "../components/commerce/ProductCard";
import { VoiceShowcaseSection } from "../components/commerce/VoiceShowcaseSection";
import type { ShopCategorySummary, ShopProduct } from "../types/commerce";
import type { PageId } from "../types/navigation";
import type { VoiceDisplayState } from "../utils/voiceStateSync";

interface CustomerHomePageProps {
  products: ShopProduct[];
  categories: ShopCategorySummary[];
  selectedLanguage: string;
  onChangeLanguage: (lang: string) => void;
  onNavigate: (page: PageId) => void;
  onBrowseCategory: (category: string) => void;
  onOpenProduct: (productId: string) => void;
  onAddToCart: (product: ShopProduct, variant?: string, color?: string) => void;
  onBuyNow: (product: ShopProduct, variant?: string, color?: string) => void;
  onStartVoicePrompt: (prompt: string) => void;
  voiceShowcase?: VoiceDisplayState | null;
  voiceSectionRef?: RefObject<HTMLElement>;
  onClearVoiceShowcase?: () => void;
}

const VOICE_EXAMPLES = [
  "Show me laptops under ₹60,000.",
  "Show me men's cotton shirts under ₹1,000 in blue colour.",
  "I need a red dress in medium size.",
  "Find clothes for a 5-year-old child.",
  "Show me kitchen products under ₹2,000.",
] as const;

const DEPARTMENT_SHELVES = [
  { id: "Electronics", title: "Electronics" },
  { id: "Men's Shirts", title: "Men's Fashion" },
  { id: "Women's Dresses", title: "Women's Fashion" },
  { id: "Kids Clothing", title: "Kids Clothing" },
  { id: "Home & Living", title: "Home & Living" },
] as const;

export function CustomerHomePage({
  products,
  onNavigate,
  onBrowseCategory,
  onOpenProduct,
  onAddToCart,
  onBuyNow,
  onStartVoicePrompt,
  voiceShowcase = null,
  voiceSectionRef,
  onClearVoiceShowcase,
}: CustomerHomePageProps) {
  const featuredProducts = [
    ...products.filter((p) =>
      ["elec-01", "mens-01", "women-03", "home-01"].includes(p.id),
    ),
  ].slice(0, 4);

  const popularProducts = [...products]
    .sort((a, b) => b.rating - a.rating || b.review_count - a.review_count)
    .slice(0, 4);

  return (
    <div className="aishop-home-stack">
      {/* Clean Consumer Voice-First Hero */}
      <section className="aishop-hero">
        <div className="aishop-hero__content">
          <div className="aishop-hero__eyebrow">
            <span>AI_ShopNow · Created by Vijay</span>
          </div>

          <h1 className="aishop-hero__title">Shopping Made Simple with AI</h1>

          <p className="aishop-hero__subtitle">
            Just tell us what you need. Your AI shopping assistant will find it
            for you.
          </p>

          <div className="aishop-hero__cta-wrap">
            <button
              type="button"
              className="aishop-talk-btn"
              onClick={() => onNavigate("voice")}
            >
              <span className="aishop-talk-btn__mic">
                <Mic size={20} />
              </span>
              <span>Talk to AI ShopNow</span>
            </button>

            <button
              type="button"
              className="btn-secondary"
              onClick={() => onBrowseCategory("All")}
            >
              Browse Catalog <ArrowRight size={15} />
            </button>
          </div>

          <p className="aishop-hero__hint">
            <Sparkles size={15} />
            <span>
              Try saying: <strong>&ldquo;Show me laptops under ₹60,000.&rdquo;</strong>
            </span>
          </p>

          <div className="aishop-hero__examples" aria-label="Voice shopping examples">
            {VOICE_EXAMPLES.map((prompt) => (
              <button
                key={prompt}
                type="button"
                className="aishop-example-pill"
                onClick={() => onStartVoicePrompt(prompt)}
              >
                <Mic size={13} />
                <span>{prompt}</span>
              </button>
            ))}
          </div>
        </div>
      </section>

      {voiceShowcase && voiceSectionRef && onClearVoiceShowcase && (
        <VoiceShowcaseSection
          showcase={voiceShowcase}
          sectionRef={voiceSectionRef}
          onOpenProduct={onOpenProduct}
          onAddToCart={onAddToCart}
          onBuyNow={onBuyNow}
          onClear={onClearVoiceShowcase}
        />
      )}

      {/* Featured Products */}
      <section className="aishop-shelf">
        <div className="aishop-shelf__head">
          <div>
            <h2>Featured Products</h2>
            <p>Handpicked items ready for instant voice or visual browsing</p>
          </div>
          <button
            type="button"
            className="btn-link"
            onClick={() => onBrowseCategory("All")}
          >
            View All <ArrowRight size={14} />
          </button>
        </div>

        <div className="aishop-grid-4">
          {featuredProducts.map((item) => (
            <ProductCard
              key={item.id}
              product={item}
              onOpenProduct={onOpenProduct}
              onAddToCart={onAddToCart}
            />
          ))}
        </div>
      </section>

      {/* Popular Products */}
      <section className="aishop-shelf">
        <div className="aishop-shelf__head">
          <div>
            <h2>Popular Products</h2>
            <p>Highest rated customer favorites across the store</p>
          </div>
          <button
            type="button"
            className="btn-link"
            onClick={() => onBrowseCategory("All")}
          >
            See More <ArrowRight size={14} />
          </button>
        </div>

        <div className="aishop-grid-4">
          {popularProducts.map((item) => (
            <ProductCard
              key={item.id}
              product={item}
              onOpenProduct={onOpenProduct}
              onAddToCart={onAddToCart}
            />
          ))}
        </div>
      </section>

      {/* Category Shelves */}
      {DEPARTMENT_SHELVES.map((shelf) => {
        const items = products
          .filter((p) => p.category === shelf.id)
          .slice(0, 4);
        if (items.length === 0) return null;

        return (
          <section key={shelf.id} className="aishop-shelf">
            <div className="aishop-shelf__head">
              <div>
                <h2>{shelf.title}</h2>
                <p>Explore {shelf.title.toLowerCase()} with size, colour &amp; voice search</p>
              </div>
              <button
                type="button"
                className="btn-link"
                onClick={() => onBrowseCategory(shelf.id)}
              >
                Shop {shelf.title} <ArrowRight size={14} />
              </button>
            </div>

            <div className="aishop-grid-4">
              {items.map((item) => (
                <ProductCard
                  key={item.id}
                  product={item}
                  onOpenProduct={onOpenProduct}
                  onAddToCart={onAddToCart}
                />
              ))}
            </div>
          </section>
        );
      })}

      {/* Simple Customer Trust Strip */}
      <section className="aishop-trust-strip">
        <div className="aishop-trust-item">
          <CheckCircle2 size={18} />
          <div>
            <strong>Verified Pricing</strong>
            <span>Transparent INR prices, discounts &amp; options.</span>
          </div>
        </div>
        <div className="aishop-trust-item">
          <Globe size={18} />
          <div>
            <strong>5 Voice Languages</strong>
            <span>Speak in English, Telugu, Hindi, Kannada, or Tamil.</span>
          </div>
        </div>
        <div className="aishop-trust-item">
          <ShieldCheck size={18} />
          <div>
            <strong>Safe Demo Orders</strong>
            <span>Complete read-back confirmation with no card details needed.</span>
          </div>
        </div>
      </section>
    </div>
  );
}
