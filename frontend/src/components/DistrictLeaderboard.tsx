import type { DistrictPerformanceItem } from "../types/operations";
import { formatCurrency } from "../utils/format";

interface DistrictLeaderboardProps {
  districts: DistrictPerformanceItem[];
  selectedDistrict: string;
  onSelectDistrict: (district: string) => void;
}

export function DistrictLeaderboard({
  districts,
  selectedDistrict,
  onSelectDistrict,
}: DistrictLeaderboardProps) {
  return (
    <section className="panel" aria-labelledby="district-heading">
      <div className="panel__header">
        <div>
          <h2 id="district-heading" className="panel__title">
            Top Districts by Unscanned QR
          </h2>
          <p className="panel__hint">
            Tap a district card to filter retailers below.
          </p>
        </div>
        {selectedDistrict && (
          <button
            type="button"
            className="text-btn"
            onClick={() => onSelectDistrict("")}
          >
            Clear filter
          </button>
        )}
      </div>

      {districts.length === 0 ? (
        <p className="empty-state">No districts found for this state.</p>
      ) : (
        <div className="district-list">
          {districts.map((item, index) => {
            const isSelected = selectedDistrict === item.district;
            return (
              <button
                key={`${item.state}-${item.district}`}
                type="button"
                className={`district-card${isSelected ? " district-card--selected" : ""}`}
                onClick={() =>
                  onSelectDistrict(isSelected ? "" : item.district)
                }
              >
                <div className="district-card__top">
                  <div className="district-card__title-group">
                    <span className="rank-badge">#{index + 1}</span>
                    <div>
                      <div className="district-name">{item.district}</div>
                      <div className="district-state">{item.state}</div>
                    </div>
                  </div>
                  <span
                    className={`count-pill${
                      item.unscanned_retailers > 0
                        ? " count-pill--warn"
                        : " count-pill--ok"
                    }`}
                  >
                    {item.unscanned_retailers} unscanned
                  </span>
                </div>

                <div className="progress-track" aria-hidden="true">
                  <div
                    className="progress-fill"
                    style={{ width: `${item.scan_rate_percent}%` }}
                  />
                </div>

                <div className="district-card__stats">
                  <span>
                    {item.scanned_retailers}/{item.total_retailers} scanned (
                    {item.scan_rate_percent}%)
                  </span>
                  <span>
                    Pending: {formatCurrency(item.total_pending_order_value)}
                  </span>
                  <span>{item.open_follow_up_tasks} open tasks</span>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
