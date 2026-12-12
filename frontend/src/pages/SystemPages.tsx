import { useState } from "react";
import {
  Activity,
  CheckCircle2,
  Cloud,
  CreditCard,
  Database,
  FileSpreadsheet,
  Globe,
  HardDrive,
  KeyRound,
  Layers,
  Lock,
  Mic,
  Moon,
  RefreshCw,
  Server,
  ShieldCheck,
  Sparkles,
  Star,
  Store,
  Sun,
  Table2,
  Users,
  Volume2,
  Webhook,
} from "lucide-react";

import {
  ComingSoonBadge,
  PageErrorCard,
  SkeletonGrid,
} from "../components/ui/CommonUi";
import type { CommerceConnectionsResponse } from "../types/commerce";
import type { PageId, ThemeMode } from "../types/navigation";
import type { DataConnectionsResponse, HealthResponse } from "../types/operations";

interface DataConnectionsPageProps {
  data: DataConnectionsResponse | null;
  commerceConnections: CommerceConnectionsResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onNotify: (title: string, tone?: "success" | "info" | "error") => void;
}

interface FutureConnector {
  id: string;
  name: string;
  category: string;
  description: string;
  architectureNote: string;
  icon: typeof Database;
}

const FUTURE_CONNECTORS: FutureConnector[] = [
  {
    id: "olist",
    name: "Kaggle Brazilian E-Commerce (Olist)",
    category: "Phase 2 Historical ETL (commerce.db)",
    description:
      "Import ~100k historical orders, order items, products, customers, sellers, payments, and reviews from backend/data/raw/olist/ (CC BY-NC-SA 4.0).",
    architectureNote:
      "Target Phase 2/3 pipeline: pandas batch ETL populates a dedicated read-only commerce.db without altering legacy voiceops.db.",
    icon: FileSpreadsheet,
  },
  {
    id: "postgres",
    name: "PostgreSQL / Supabase",
    category: "Relational Warehouse",
    description:
      "Connect organization-specific field sales, distributor, and ERP schemas over read-only pooled SSL.",
    architectureNote:
      "Planned adapter: implements DataSourceAdapter.inspectSchema() + parameterized ReadOnlyQueryRunner.",
    icon: Database,
  },
  {
    id: "bigquery",
    name: "BigQuery Analytics",
    category: "Cloud Data Warehouse",
    description:
      "Run low-latency voice aggregations over millions of secondary sales and retail scan events.",
    architectureNote:
      "Planned adapter: delegates regional KPI rollups with strict row-level tenant isolation.",
    icon: Cloud,
  },
  {
    id: "webhook",
    name: "REST / ERP Webhook",
    category: "Live Enterprise API",
    description:
      "Query real-time stock, invoice status, and territory targets from existing SAP or Zoho deployments.",
    architectureNote:
      "Planned adapter: wraps organization API endpoints behind validated Gemini Live tool schemas.",
    icon: Webhook,
  },
];

export function DataConnectionsPage({
  data,
  commerceConnections,
  loading,
  error,
  onRetry,
  onNotify,
}: DataConnectionsPageProps) {
  const [selectedTable, setSelectedTable] = useState<string | null>(null);
  const [inspectedConnector, setInspectedConnector] =
    useState<FutureConnector | null>(null);

  if (loading && !data) {
    return <SkeletonGrid count={4} />;
  }

  if (error && !data) {
    return <PageErrorCard message={error} onRetry={onRetry} />;
  }

  const tables = data?.tables ?? [];
  const totalRows = tables.reduce((sum, table) => sum + table.row_count, 0);
  const activeTable =
    tables.find((table) => table.name === selectedTable) ?? tables[0] ?? null;

  return (
    <div className="page-stack">
      <div className="page-header-row">
        <div>
          <h2 className="page-heading">Data Connections &amp; Dataset Adapters</h2>
          <p className="page-subheading">
            Universal dataset registry powering AI_ShopNow analytics and
            Gemini Live shopping tools.
          </p>
        </div>
        <button
          type="button"
          className="btn-secondary"
          onClick={() => {
            onRetry();
            onNotify("Refreshing schema & row counts from SQLite...", "info");
          }}
          disabled={loading}
        >
          <RefreshCw size={15} className={loading ? "spin-icon" : ""} />
          <span>{loading ? "Refreshing..." : "Refresh Schema"}</span>
        </button>
      </div>

      {commerceConnections && (
        <section className="glass-card active-connection-card">
          <div className="connection-hero">
            <div className="connection-badge-group">
              <div className="connection-icon-box">
                <Database size={22} />
              </div>
              <div>
                <div className="connection-title-row">
                  <h3>Commerce Olist &amp; Prototype Inventory DB</h3>
                  <span
                    className={`status-pill ${
                      commerceConnections.dataset_imported
                        ? "status-pill-success"
                        : "status-pill-info"
                    }`}
                  >
                    {commerceConnections.dataset_imported
                      ? "Olist Data Imported"
                      : "Schema Ready (Awaiting CSVs)"}
                  </span>
                </div>
                <p className="connection-meta">
                  License: <strong>{commerceConnections.license_name}</strong> · Raw
                  CSVs present:{" "}
                  <strong>
                    {commerceConnections.raw_files_present}/
                    {commerceConnections.raw_files_expected}
                  </strong>{" "}
                  in <code>backend/data/raw/olist/</code>
                </p>
              </div>
            </div>
            {commerceConnections.last_import && (
              <span className="status-pill status-pill-neutral">
                Last import:{" "}
                {commerceConnections.last_import.orders_inserted.toLocaleString()}{" "}
                orders ({commerceConnections.last_import.imported_at.slice(0, 10)})
              </span>
            )}
          </div>

          <div className="column-chip-grid">
            {commerceConnections.tables.map((t) => (
              <div key={t.name} className="column-chip">
                <Table2 size={13} />
                <span>
                  <strong>{t.name}</strong> ({t.row_count.toLocaleString()} rows ·{" "}
                  {t.layer === "simulated_prototype_inventory"
                    ? "Simulated"
                    : "Historical"}
                  )
                </span>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="glass-card active-connection-card">
        <div className="connection-hero">
          <div className="connection-badge-group">
            <div className="connection-icon-box">
              <HardDrive size={22} />
            </div>
            <div>
              <div className="connection-title-row">
                <h3>{data?.database_label ?? "SQLite Field Operations DB"}</h3>
                <span className="status-pill status-pill-success">
                  <CheckCircle2 size={13} />
                  <span>Connected</span>
                </span>
                {data?.is_synthetic_demo && (
                  <span className="status-pill status-pill-info">
                    Synthetic Demo Dataset
                  </span>
                )}
              </div>
              <p className="connection-meta">
                Engine: <strong>{data?.engine ?? "SQLite"}</strong> ·{" "}
                <strong>{tables.length}</strong> tables ·{" "}
                <strong>{totalRows}</strong> records · Read-only guard:{" "}
                <strong>
                  {data?.read_only_tools_enabled
                    ? "Active (PRAGMA query_only)"
                    : "Disabled"}
                </strong>
              </p>
            </div>
          </div>

          <div className="connection-security-note">
            <ShieldCheck size={16} />
            <span>
              Zero arbitrary SQL · Gemini Live only calls allowlisted read-only
              functions
            </span>
          </div>
        </div>

        <div className="schema-browser-grid">
          <div className="schema-table-list">
            <div className="schema-section-label">
              <Table2 size={15} />
              <span>Available Tables ({tables.length})</span>
            </div>
            <div className="table-pill-stack">
              {tables.map((table) => {
                const isSelected = activeTable?.name === table.name;
                return (
                  <button
                    key={table.name}
                    type="button"
                    className={`schema-table-btn ${isSelected ? "active" : ""}`}
                    onClick={() => setSelectedTable(table.name)}
                  >
                    <span className="schema-table-name">{table.name}</span>
                    <span className="schema-row-count">
                      {table.row_count} rows
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="schema-column-viewer">
            {activeTable ? (
              <>
                <div className="schema-viewer-header">
                  <div>
                    <span className="schema-viewer-eyebrow">
                      Table Schema Inspector
                    </span>
                    <h4>{activeTable.name}</h4>
                  </div>
                  <span className="status-pill status-pill-neutral">
                    {activeTable.columns.length} columns · {activeTable.row_count}{" "}
                    records
                  </span>
                </div>
                <div className="column-chip-grid">
                  {activeTable.columns.map((col) => (
                    <div key={col} className="column-chip">
                      <Layers size={13} />
                      <code>{col}</code>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <p className="empty-state-text">No tables discovered.</p>
            )}
          </div>
        </div>
      </section>

      <section className="glass-card panel-card">
        <div className="card-header-row">
          <div>
            <h3>Modular Organization Connectors</h3>
            <p className="card-subtitle">
              Future-ready connector architecture for plugging in company-specific
              databases. Unsupported sources stay disconnected until configured.
            </p>
          </div>
          <ComingSoonBadge label="Roadmap Architecture" />
        </div>

        <div className="connector-grid">
          {FUTURE_CONNECTORS.map((connector) => {
            const Icon = connector.icon;
            const isExpanded = inspectedConnector?.id === connector.id;
            return (
              <article
                key={connector.id}
                className={`connector-card ${isExpanded ? "expanded" : ""}`}
              >
                <div className="connector-card-top">
                  <div className="connector-icon">
                    <Icon size={20} />
                  </div>
                  <div className="connector-badges">
                    <span className="status-pill status-pill-neutral">
                      Not Connected
                    </span>
                    <ComingSoonBadge />
                  </div>
                </div>
                <h4>{connector.name}</h4>
                <span className="connector-category">{connector.category}</span>
                <p className="connector-desc">{connector.description}</p>
                {isExpanded && (
                  <div className="connector-arch-note">
                    {connector.architectureNote}
                  </div>
                )}
                <button
                  type="button"
                  className="btn-secondary btn-sm"
                  onClick={() => {
                    setInspectedConnector(isExpanded ? null : connector);
                    if (!isExpanded) {
                      onNotify(
                        `${connector.name} — Coming Soon (not connected yet)`,
                        "info",
                      );
                    }
                  }}
                >
                  <span>
                    {isExpanded ? "Hide Architecture" : "View Adapter Spec"}
                  </span>
                </button>
              </article>
            );
          })}
        </div>
      </section>
    </div>
  );
}

interface ComingSoonSectionMeta {
  title: string;
  subtitle: string;
  sourceTable: string;
  plannedMetrics: string[];
  icon: typeof Users;
}

const COMING_SOON_SECTIONS: Record<
  "customers" | "sellers" | "payments" | "reviews",
  ComingSoonSectionMeta
> = {
  customers: {
    title: "Customer Intelligence & Regional Cohorts",
    subtitle:
      "Activates after Phase 2/3 Kaggle Olist ETL imports olist_customers_dataset.csv into commerce.db.",
    sourceTable: "customers (olist_customers_dataset.csv)",
    plannedMetrics: [
      "Unique customer count and repeat purchase rate by customer_unique_id",
      "City & state geographic concentration across marketplace regions",
      "Voice queries powered by get_customer_insights",
    ],
    icon: Users,
  },
  sellers: {
    title: "Seller Performance & Marketplace Leaderboard",
    subtitle:
      "Activates after Phase 2/3 Kaggle Olist ETL imports olist_sellers_dataset.csv into commerce.db.",
    sourceTable: "sellers + order_items (olist_sellers_dataset.csv)",
    plannedMetrics: [
      "Revenue, fulfilled order volume, and average review score per seller",
      "On-time shipping performance by seller_state and seller_city",
      "Voice queries powered by get_seller_performance",
    ],
    icon: Store,
  },
  payments: {
    title: "Payments, Installments & Revenue Mix",
    subtitle:
      "Activates after Phase 2/3 Kaggle Olist ETL imports olist_order_payments_dataset.csv into commerce.db.",
    sourceTable: "payments (olist_order_payments_dataset.csv)",
    plannedMetrics: [
      "Payment method distribution (credit card, boleto, voucher, debit card)",
      "Average payment installments and order-level revenue reconciliation",
      "De-duplicated revenue calculations avoiding item/payment double-counting",
    ],
    icon: CreditCard,
  },
  reviews: {
    title: "Customer Reviews & Delivery Sentiment",
    subtitle:
      "Activates after Phase 2/3 Kaggle Olist ETL imports olist_order_reviews_dataset.csv into commerce.db.",
    sourceTable: "reviews (olist_order_reviews_dataset.csv)",
    plannedMetrics: [
      "1 to 5 star rating histogram across orders and product categories",
      "Delivery delay correlation with review scores",
      "Voice queries powered by get_product_reviews",
    ],
    icon: Star,
  },
};

export function CommerceComingSoonPage({
  section,
  onNavigate,
}: {
  section: "customers" | "sellers" | "payments" | "reviews";
  onNavigate: (page: PageId) => void;
}) {
  const meta = COMING_SOON_SECTIONS[section];
  const Icon = meta.icon;

  return (
    <div className="page-stack">
      <section className="glass-card coming-soon-panel">
        <div className="coming-soon-panel__header">
          <div className="connection-icon-box">
            <Icon size={22} />
          </div>
          <div>
            <div className="connection-title-row">
              <h2>{meta.title}</h2>
              <ComingSoonBadge />
            </div>
            <p className="page-subheading">{meta.subtitle}</p>
          </div>
        </div>

        <div className="glass-inset">
          <div className="schema-section-label">
            <Database size={15} />
            <span>Planned Target Table: {meta.sourceTable}</span>
          </div>
          <ul className="insight-bullet-list">
            {meta.plannedMetrics.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>

        <div className="btn-row">
          <button
            type="button"
            className="btn-primary"
            onClick={() => onNavigate("connections")}
          >
            <Database size={15} />
            Inspect Data Connections
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => onNavigate("voice")}
          >
            <Mic size={15} />
            Open AI Voice Assistant
          </button>
        </div>
      </section>
    </div>
  );
}

interface SettingsPageProps {
  theme: ThemeMode;
  onToggleTheme: () => void;
  defaultLanguage: string;
  onChangeLanguage: (lang: string) => void;
  defaultVoice: string;
  onChangeVoice: (voice: string) => void;
  health: HealthResponse | null;
  apiConnected: boolean;
  onTestConnection: () => Promise<void>;
  onNotify: (title: string, tone?: "success" | "info" | "error") => void;
}

const VOICE_PROFILES = [
  { id: "Puck", label: "Puck — Clear & Energetic" },
  { id: "Aoede", label: "Aoede — Warm & Conversational" },
  { id: "Kore", label: "Kore — Crisp & Professional" },
  { id: "Charon", label: "Charon — Calm & Steady" },
  { id: "Fenrir", label: "Fenrir — Deep & Authoritative" },
];

export function SettingsPage({
  theme,
  onToggleTheme,
  defaultLanguage,
  onChangeLanguage,
  defaultVoice,
  onChangeVoice,
  health,
  apiConnected,
  onTestConnection,
  onNotify,
}: SettingsPageProps) {
  const [testingHealth, setTestingHealth] = useState(false);

  const handleRunHealthCheck = async () => {
    setTestingHealth(true);
    try {
      await onTestConnection();
    } finally {
      setTestingHealth(false);
    }
  };

  return (
    <div className="page-stack">
      <div className="page-header-row">
        <div>
          <h2 className="page-heading">Platform Settings</h2>
          <p className="page-subheading">
            Manage visual theme, AI_ShopNow voice defaults, and inspect backend
            connectivity diagnostics.
          </p>
        </div>
      </div>

      <div className="settings-grid">
        <section className="glass-card panel-card">
          <div className="card-header-row">
            <div>
              <h3>Appearance &amp; Theme</h3>
              <p className="card-subtitle">
                Switch seamlessly between Dark Navy Enterprise and Clean Daylight.
              </p>
            </div>
          </div>

          <div className="theme-choice-grid">
            <button
              type="button"
              className={`theme-choice-card ${theme === "dark" ? "active" : ""}`}
              onClick={() => {
                if (theme !== "dark") onToggleTheme();
              }}
            >
              <div className="theme-preview theme-preview-dark">
                <Moon size={18} />
              </div>
              <div>
                <strong>Dark Navy SaaS</strong>
                <span>Deep navy glassmorphism with cyan &amp; purple glow</span>
              </div>
            </button>

            <button
              type="button"
              className={`theme-choice-card ${theme === "light" ? "active" : ""}`}
              onClick={() => {
                if (theme !== "light") onToggleTheme();
              }}
            >
              <div className="theme-preview theme-preview-light">
                <Sun size={18} />
              </div>
              <div>
                <strong>Daylight Clean</strong>
                <span>High-contrast crisp light surfaces for outdoor use</span>
              </div>
            </button>
          </div>
        </section>

        <section className="glass-card panel-card">
          <div className="card-header-row">
            <div>
              <h3>Voice Assistant Defaults</h3>
              <p className="card-subtitle">
                Saved locally in your browser and applied when starting a Gemini Live
                session.
              </p>
            </div>
          </div>

          <div className="settings-form-stack">
            <label className="settings-field">
              <span className="settings-label">
                <Globe size={15} /> Preferred Conversation Language
              </span>
              <select
                className="select-input"
                value={defaultLanguage}
                onChange={(e) => {
                  const next = e.target.value;
                  onChangeLanguage(next);
                  onNotify(`Default voice language set to ${next}`, "success");
                }}
              >
                <option value="English">English</option>
                <option value="Telugu">Telugu (తెలుగు)</option>
                <option value="Hindi">Hindi (हिन्दी)</option>
                <option value="Kannada">Kannada (ಕನ್ನಡ)</option>
                <option value="Tamil">Tamil (தமிழ்)</option>
              </select>
            </label>

            <label className="settings-field">
              <span className="settings-label">
                <Volume2 size={15} /> Gemini Live Voice Profile
              </span>
              <select
                className="select-input"
                value={defaultVoice}
                onChange={(e) => {
                  onChangeVoice(e.target.value);
                  onNotify(`Voice profile set to ${e.target.value}`, "success");
                }}
              >
                {VOICE_PROFILES.map((voice) => (
                  <option key={voice.id} value={voice.id}>
                    {voice.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </section>

        <section className="glass-card panel-card">
          <div className="card-header-row">
            <div>
              <h3>Backend API &amp; Health Diagnostics</h3>
              <p className="card-subtitle">
                Verify real-time FastAPI and SQLite connectivity without exposing
                server credentials.
              </p>
            </div>
            <span
              className={`status-pill ${
                apiConnected ? "status-pill-success" : "status-pill-danger"
              }`}
            >
              <Activity size={13} />
              <span>{apiConnected ? "Healthy" : "Disconnected"}</span>
            </span>
          </div>

          <div className="diagnostics-list">
            <div className="diagnostic-row">
              <span>
                <Server size={14} /> Service
              </span>
              <strong>{health?.service ?? "AI_ShopNow Commerce Backend"}</strong>
            </div>
            <div className="diagnostic-row">
              <span>
                <Database size={14} /> Database Engine
              </span>
              <strong>{health?.database ?? "SQLite (Read-Only Tools)"}</strong>
            </div>
            <div className="diagnostic-row">
              <span>
                <KeyRound size={14} /> Gemini API Key
              </span>
              <strong>Stored securely in backend .env only</strong>
            </div>
            <div className="diagnostic-row">
              <span>
                <Lock size={14} /> Write Operations
              </span>
              <strong>Disabled (Step 4 Read-Only Mode)</strong>
            </div>
          </div>

          <button
            type="button"
            className="btn-primary"
            onClick={() => void handleRunHealthCheck()}
            disabled={testingHealth}
          >
            <RefreshCw size={15} className={testingHealth ? "spin-icon" : ""} />
            <span>
              {testingHealth ? "Checking Backend..." : "Run Live Health Check"}
            </span>
          </button>
        </section>

        <section className="glass-card panel-card">
          <div className="card-header-row">
            <div>
              <h3>Enterprise Capabilities</h3>
              <p className="card-subtitle">
                Upcoming capabilities scheduled for later milestones.
              </p>
            </div>
            <ComingSoonBadge />
          </div>

          <div className="upcoming-list">
            <div className="upcoming-item">
              <div>
                <strong>
                  <Sparkles size={14} /> Step 5: Voice-Driven Field Visit Logging
                </strong>
                <p>
                  Create field visits, update follow-up tasks, and place orders via
                  confirmed voice commands.
                </p>
              </div>
              <ComingSoonBadge />
            </div>

            <div className="upcoming-item">
              <div>
                <strong>
                  <ShieldCheck size={14} /> Organization SSO &amp; Role Policies
                </strong>
                <p>
                  Workspace authentication, territory permissions, and custom connector
                  credentials vault.
                </p>
              </div>
              <ComingSoonBadge />
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
