import type { CSSProperties } from "react";

interface BrandLogoProps {
  compact?: boolean;
  showCreator?: boolean;
  style?: CSSProperties;
}

export function BrandLogo({
  compact = false,
  showCreator = true,
  style,
}: BrandLogoProps) {
  return (
    <span className="aishop-brand" style={style}>
      <span className="aishop-brand__mark" aria-hidden="true">
        <svg
          width="32"
          height="32"
          viewBox="0 0 36 36"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <linearGradient id="aishopGrad" x1="2" y1="2" x2="34" y2="34" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stopColor="#0284c7" />
              <stop offset="100%" stopColor="#0d9488" />
            </linearGradient>
          </defs>
          <rect x="2" y="2" width="32" height="32" rx="10" fill="url(#aishopGrad)" />
          <path
            d="M12.5 14.5C12.5 11.4624 14.9624 9 18 9C21.0376 9 23.5 11.4624 23.5 14.5"
            stroke="#FFFFFF"
            strokeWidth="2.1"
            strokeLinecap="round"
          />
          <rect
            x="9.5"
            y="14.5"
            width="17"
            height="13"
            rx="3.5"
            fill="#FFFFFF"
            fillOpacity="0.16"
            stroke="#FFFFFF"
            strokeWidth="1.9"
          />
          <path
            d="M14.5 21V21M18 18.5V23.5M21.5 20V22"
            stroke="#FFFFFF"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        </svg>
      </span>
      {!compact && (
        <span className="aishop-brand__text">
          <span className="aishop-brand__name-row">
            <strong className="aishop-brand__name">AI_ShopNow</strong>
            {showCreator && <span className="aishop-brand__by">by Vijay</span>}
          </span>
          <span className="aishop-brand__tag">Speak. Discover. Experience. Shop.</span>
        </span>
      )}
    </span>
  );
}
