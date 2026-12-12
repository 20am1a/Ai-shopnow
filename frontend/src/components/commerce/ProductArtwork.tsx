import type { StorefrontCatalogItem } from "../../types/commerce";

export { STOREFRONT_CATALOG } from "../../data/storefrontCatalog";

export function ProductArtwork({
  kind,
  primary,
  secondary,
}: {
  kind: StorefrontCatalogItem["illustration"];
  primary: string;
  secondary: string;
}) {
  return (
    <svg
      viewBox="0 0 120 120"
      className="product-artwork-svg"
      role="img"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={`grad-${kind}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor={primary} />
          <stop offset="100%" stopColor={secondary} />
        </linearGradient>
      </defs>
      {kind === "mens_shirt" || kind === "mens_polo" || kind === "kids_tee" ? (
        <g fill={`url(#grad-${kind})`} stroke="rgba(255,255,255,0.45)" strokeWidth="2">
          <path d="M38 26 L48 22 L60 32 L72 22 L82 26 L102 42 L92 58 L82 52 L82 96 L38 96 L38 52 L28 58 L18 42 Z" />
          <path d="M48 22 L60 38 L72 22" fill="none" stroke="#ffffff" strokeWidth="2.2" />
          <line x1="60" y1="38" x2="60" y2="94" stroke="rgba(255,255,255,0.45)" strokeWidth="1.5" strokeDasharray="3 4" />
        </g>
      ) : kind === "womens_dress" || kind === "womens_maxi" || kind === "kids_dress" ? (
        <g fill={`url(#grad-${kind})`} stroke="rgba(255,255,255,0.45)" strokeWidth="2">
          <path d="M44 22 L52 34 L60 28 L68 34 L76 22 L82 40 L74 52 L92 98 L28 98 L46 52 L38 40 Z" />
          <path d="M46 52 Q60 57 74 52" fill="none" stroke="#ffffff" strokeWidth="2" />
        </g>
      ) : kind === "headphones" ? (
        <g fill="none" stroke={`url(#grad-${kind})`} strokeWidth="7" strokeLinecap="round">
          <path d="M28 66 V56 A32 32 0 0 1 92 56 V66" />
          <rect x="20" y="60" width="16" height="30" rx="7" fill={primary} stroke="none" />
          <rect x="84" y="60" width="16" height="30" rx="7" fill={secondary} stroke="none" />
        </g>
      ) : kind === "smartwatch" ? (
        <g>
          <rect x="47" y="16" width="26" height="88" rx="6" fill={secondary} opacity="0.7" />
          <rect x="34" y="34" width="52" height="52" rx="14" fill={`url(#grad-${kind})`} stroke="#ffffff" strokeWidth="2" />
          <path d="M48 60 H55 L58 51 L63 69 L67 60 H74" fill="none" stroke="#ffffff" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      ) : (
        <g>
          <path d="M34 58 L46 28 H74 L86 58 Z" fill={`url(#grad-${kind})`} stroke="rgba(255,255,255,0.45)" strokeWidth="2" />
          <line x1="60" y1="58" x2="60" y2="86" stroke="#e2e8f0" strokeWidth="4" />
          <ellipse cx="60" cy="90" rx="22" ry="7" fill={secondary} />
        </g>
      )}
    </svg>
  );
}
