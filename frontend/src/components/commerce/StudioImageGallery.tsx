import { useState, type MouseEvent } from "react";
import { Image as ImageIcon, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";

interface StudioImageGalleryProps {
  images: string[];
  productTitle: string;
  has3dUnavailableNotice?: boolean;
}

export function StudioImageGallery({
  images,
  productTitle,
  has3dUnavailableNotice = true,
}: StudioImageGalleryProps) {
  const safeImages = images.length > 0 ? images : ["/products/anc-headset.jpg"];
  const [activeIdx, setActiveIdx] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [origin, setOrigin] = useState({ x: 50, y: 50 });

  const currentSrc = safeImages[activeIdx] ?? safeImages[0];

  function handleMouseMove(e: MouseEvent<HTMLDivElement>) {
    if (zoom <= 1) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = Math.max(0, Math.min(100, ((e.clientX - rect.left) / rect.width) * 100));
    const y = Math.max(0, Math.min(100, ((e.clientY - rect.top) / rect.height) * 100));
    setOrigin({ x, y });
  }

  return (
    <div className="gallery2d-card">
      <div
        className={`gallery2d-stage${zoom > 1 ? " is-zoomed" : ""}`}
        onMouseMove={handleMouseMove}
        onClick={() => setZoom((prev) => (prev === 1 ? 1.85 : 1))}
        title={zoom > 1 ? "Click to reset zoom or move pointer to inspect" : "Click to zoom in"}
      >
        <div className="gallery2d-badge">
          <ImageIcon size={13} />
          <span>2D Studio Gallery · {zoom.toFixed(1)}x Zoom</span>
        </div>

        <img
          src={currentSrc}
          alt={`${productTitle} view ${activeIdx + 1}`}
          className="gallery2d-photo"
          style={{
            transform: `scale(${zoom})`,
            transformOrigin: `${origin.x}% ${origin.y}%`,
          }}
        />
      </div>

      <div className="gallery2d-controls">
        <span className="mini-sub">
          {has3dUnavailableNotice
            ? "3D model not available for this item — interactive high-res zoom active"
            : "Click photo or buttons to zoom"}
        </span>
        <div className="viewer3d-tools">
          <button
            type="button"
            className="icon-chip-btn"
            onClick={() => setZoom((z) => Math.min(2.6, Number((z + 0.5).toFixed(2))))}
            aria-label="Zoom in photo"
            title="Zoom in"
          >
            <ZoomIn size={14} />
          </button>
          <button
            type="button"
            className="icon-chip-btn"
            onClick={() => setZoom((z) => Math.max(1, Number((z - 0.5).toFixed(2))))}
            aria-label="Zoom out photo"
            title="Zoom out"
          >
            <ZoomOut size={14} />
          </button>
          {zoom > 1 && (
            <button
              type="button"
              className="chip-btn"
              onClick={() => {
                setZoom(1);
                setOrigin({ x: 50, y: 50 });
              }}
            >
              <RotateCcw size={13} /> 1x
            </button>
          )}
        </div>
      </div>

      {safeImages.length > 1 && (
        <div className="detail-thumb-row">
          {safeImages.map((imgUrl, idx) => (
            <button
              key={`${imgUrl}-${idx}`}
              type="button"
              className={`detail-thumb-btn${activeIdx === idx ? " detail-thumb-btn--active" : ""}`}
              onClick={() => {
                setActiveIdx(idx);
                setZoom(1);
              }}
              aria-label={`View photo ${idx + 1}`}
            >
              <img src={imgUrl} alt={`${productTitle} thumbnail ${idx + 1}`} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
