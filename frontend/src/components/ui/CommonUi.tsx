import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";

import type { ConfirmDialogState, ToastItem } from "../../types/navigation";

export function SkeletonGrid({ count = 4 }: { count?: number }) {
  return (
    <div className="saas-kpi-grid" aria-busy="true" aria-label="Loading data">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="glass-card skeleton-card">
          <div className="skeleton-line skeleton-line--sm" />
          <div className="skeleton-line skeleton-line--lg" />
          <div className="skeleton-line skeleton-line--md" />
        </div>
      ))}
    </div>
  );
}

export function PageErrorCard({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="glass-card error-card" role="alert">
      <div className="error-card__content">
        <AlertTriangle size={20} className="text-danger" />
        <div>
          <strong>Unable to load backend data</strong>
          <p>{message}</p>
        </div>
      </div>
      {onRetry && (
        <button type="button" className="btn-secondary" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function ComingSoonBadge({ label = "Coming Soon" }: { label?: string }) {
  return <span className="badge badge--soon">{label}</span>;
}

export function ToastContainer({
  toasts,
  onDismiss,
}: {
  toasts: ToastItem[];
  onDismiss: (id: string) => void;
}) {
  if (toasts.length === 0) {
    return null;
  }

  return (
    <div className="toast-stack" role="region" aria-label="Notifications">
      {toasts.map((toast) => (
        <div key={toast.id} className={`toast toast--${toast.tone}`}>
          {toast.tone === "success" ? (
            <CheckCircle2 size={16} />
          ) : toast.tone === "error" ? (
            <AlertTriangle size={16} />
          ) : (
            <Info size={16} />
          )}
          <span>{toast.title}</span>
          <button
            type="button"
            className="icon-btn"
            onClick={() => onDismiss(toast.id)}
            aria-label="Dismiss notification"
          >
            <X size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}

export function ConfirmModal({
  dialog,
  onCancel,
}: {
  dialog: ConfirmDialogState | null;
  onCancel: () => void;
}) {
  if (!dialog) {
    return null;
  }

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-title"
      onClick={onCancel}
    >
      <div
        className="glass-card modal-card"
        onClick={(event) => event.stopPropagation()}
      >
        <h3 id="confirm-title" className="modal-card__title">
          {dialog.title}
        </h3>
        <p className="modal-card__body">{dialog.message}</p>
        <div className="modal-card__actions">
          <button type="button" className="btn-secondary" onClick={onCancel}>
            Cancel
          </button>
          <button
            type="button"
            className="btn-danger"
            onClick={() => {
              dialog.onConfirm();
              onCancel();
            }}
          >
            {dialog.confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
