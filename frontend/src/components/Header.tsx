import type { HealthResponse } from "../types/operations";

interface HeaderProps {
  health: HealthResponse | null;
  isOffline: boolean;
  onRefresh: () => void;
  isLoading: boolean;
}

export function Header({
  health,
  isOffline,
  onRefresh,
  isLoading,
}: HeaderProps) {
  const statusLabel = isOffline
    ? "API Offline"
    : health?.database === "connected"
      ? "API Connected"
      : "Checking API...";

  const statusClass = isOffline
    ? "status-pill status-pill--offline"
    : health?.database === "connected"
      ? "status-pill status-pill--online"
      : "status-pill";

  return (
    <header className="app-header">
      <div className="app-header__top">
        <div>
          <p className="app-eyebrow">Step 4 · Live Voice + Read-Only DB Tools</p>
          <h1 className="app-title">AI_ShopNow</h1>
          <p className="app-subtitle">Field Operations Dashboard</p>
        </div>
        <div className="app-header__actions">
          <span className={statusClass}>
            <span className="status-dot" aria-hidden="true" />
            {statusLabel}
          </span>
          <button
            type="button"
            className="refresh-btn"
            onClick={onRefresh}
            disabled={isLoading}
          >
            {isLoading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
      </div>
    </header>
  );
}
