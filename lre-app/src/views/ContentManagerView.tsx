import { useEffect, useState } from "react";
import { useContentManagerStore, type CMSubView, type CMContent } from "../stores/contentManagerStore";

const SUB_VIEWS: { id: CMSubView; label: string; icon: string }[] = [
  { id: "inventory", label: "Inventory", icon: "📦" },
  { id: "schedule", label: "Schedule", icon: "📅" },
  { id: "upload_queue", label: "Upload Queue", icon: "📤" },
  { id: "analytics", label: "Analytics", icon: "📊" },
  { id: "accounts", label: "Accounts", icon: "📺" },
];

const STATUS_COLORS: Record<string, string> = {
  scanned: "#6b7280",
  classified: "#3b82f6",
  scheduled: "#f59e0b",
  uploading: "#8b5cf6",
  uploaded: "#10b981",
  failed: "#ef4444",
};

const STATUS_EMOJI: Record<string, string> = {
  scanned: "🔍",
  classified: "🧠",
  scheduled: "📅",
  uploading: "📤",
  uploaded: "✅",
  failed: "❌",
};

// Placeholder workspace path — will be wired to settings
const WORKSPACE = "C:\\Users\\Yeyian PC\\Videos\\ContentBot";

export default function ContentManagerView() {
  const store = useContentManagerStore();

  useEffect(() => {
    store.loadAll(WORKSPACE);
  }, []);

  return (
    <div className="content-manager-view" style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {/* Stats Bar */}
      <StatsBar />

      {/* Sub-navigation */}
      <div style={{ display: "flex", gap: "0.5rem", borderBottom: "1px solid var(--border-color)", paddingBottom: "0.5rem" }}>
        {SUB_VIEWS.map((sv) => (
          <button
            key={sv.id}
            onClick={() => store.setSubView(sv.id)}
            style={{
              padding: "0.5rem 1rem",
              border: "none",
              borderRadius: "6px",
              cursor: "pointer",
              background: store.activeSubView === sv.id ? "var(--accent-color, #3b82f6)" : "transparent",
              color: store.activeSubView === sv.id ? "#fff" : "var(--text-primary, #e0e0e0)",
              fontWeight: store.activeSubView === sv.id ? 600 : 400,
              fontSize: "0.85rem",
            }}
          >
            {sv.icon} {sv.label}
          </button>
        ))}
      </div>

      {/* Sub-view content */}
      <div style={{ flex: 1, minHeight: 0 }}>
        {store.activeSubView === "inventory" && <InventoryView />}
        {store.activeSubView === "schedule" && <ScheduleView />}
        {store.activeSubView === "upload_queue" && <UploadQueueView />}
        {store.activeSubView === "analytics" && <AnalyticsView />}
        {store.activeSubView === "accounts" && <AccountsView />}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Stats Bar
// ---------------------------------------------------------------------------

function StatsBar() {
  const { stats, isLoading } = useContentManagerStore();

  const statItems = [
    { label: "Total", value: stats?.total_content ?? 0, color: "#6b7280" },
    { label: "Classified", value: stats?.content_by_status?.classified ?? 0, color: "#3b82f6" },
    { label: "Scheduled", value: stats?.content_by_status?.scheduled ?? 0, color: "#f59e0b" },
    { label: "Uploaded", value: stats?.content_by_status?.uploaded ?? 0, color: "#10b981" },
    { label: "Accounts", value: stats?.total_accounts ?? 0, color: "#8b5cf6" },
    { label: "Jobs", value: stats?.total_jobs ?? 0, color: "#ec4899" },
  ];

  return (
    <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
      {statItems.map((s) => (
        <div
          key={s.label}
          style={{
            padding: "0.5rem 1rem",
            borderRadius: "8px",
            background: "var(--card-bg, #1e1e2e)",
            border: "1px solid var(--border-color, #333)",
            minWidth: "80px",
            textAlign: "center",
          }}
        >
          <div style={{ fontSize: "1.5rem", fontWeight: 700, color: s.color }}>{s.value}</div>
          <div style={{ fontSize: "0.75rem", color: "var(--text-secondary, #888)" }}>{s.label}</div>
        </div>
      ))}
      {isLoading && <div style={{ alignSelf: "center", color: "var(--text-secondary)" }}>Loading...</div>}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Inventory View
// ---------------------------------------------------------------------------

function InventoryView() {
  const { content, isLoading, scanContent, classifyAll, autoSchedule, runCycle } = useContentManagerStore();
  const [filter, setFilter] = useState<string>("all");

  const filtered = filter === "all" ? content : content.filter((c) => c.status === filter);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
      {/* Action bar */}
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        <ActionButton label="Scan" icon="🔍" onClick={() => scanContent(WORKSPACE)} disabled={isLoading} />
        <ActionButton label="Classify All" icon="🧠" onClick={() => classifyAll(WORKSPACE)} disabled={isLoading} />
        <ActionButton label="Auto Schedule" icon="📅" onClick={() => autoSchedule(WORKSPACE)} disabled={isLoading} />
        <ActionButton label="Run Full Cycle" icon="🔄" onClick={() => runCycle(WORKSPACE)} disabled={isLoading} accent />
        <div style={{ flex: 1 }} />
        <select
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          style={{
            padding: "0.4rem 0.75rem",
            borderRadius: "6px",
            border: "1px solid var(--border-color, #333)",
            background: "var(--card-bg, #1e1e2e)",
            color: "var(--text-primary, #e0e0e0)",
          }}
        >
          <option value="all">All ({content.length})</option>
          <option value="scanned">Scanned</option>
          <option value="classified">Classified</option>
          <option value="scheduled">Scheduled</option>
          <option value="uploaded">Uploaded</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      {/* Content table */}
      <div style={{ overflowX: "auto" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.85rem" }}>
          <thead>
            <tr style={{ borderBottom: "2px solid var(--border-color, #333)", textAlign: "left" }}>
              <th style={thStyle}>Status</th>
              <th style={thStyle}>File</th>
              <th style={thStyle}>Type</th>
              <th style={thStyle}>Topic</th>
              <th style={thStyle}>Virality</th>
              <th style={thStyle}>Duration</th>
              <th style={thStyle}>Scheduled</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((item) => (
              <ContentRow key={item.id} item={item} />
            ))}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={7} style={{ padding: "2rem", textAlign: "center", color: "var(--text-secondary)" }}>
                  {content.length === 0 ? "No content yet. Click Scan to discover videos." : "No items match this filter."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

const thStyle: React.CSSProperties = { padding: "0.5rem 0.75rem", fontWeight: 600 };
const tdStyle: React.CSSProperties = { padding: "0.5rem 0.75rem", borderBottom: "1px solid var(--border-color, #222)" };

function ContentRow({ item }: { item: CMContent }) {
  const topic = item.classification?.topic ?? "—";
  const virality = item.classification?.virality;
  const duration = item.duration_seconds ? `${Math.round(item.duration_seconds)}s` : "—";
  const scheduled = item.scheduled_at ? new Date(item.scheduled_at).toLocaleString() : "—";

  return (
    <tr>
      <td style={tdStyle}>
        <span
          style={{
            display: "inline-block",
            padding: "2px 8px",
            borderRadius: "4px",
            fontSize: "0.75rem",
            fontWeight: 600,
            background: (STATUS_COLORS[item.status] || "#555") + "22",
            color: STATUS_COLORS[item.status] || "#888",
          }}
        >
          {STATUS_EMOJI[item.status] || "⚪"} {item.status}
        </span>
      </td>
      <td style={{ ...tdStyle, maxWidth: "200px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
        {item.file_name}
      </td>
      <td style={tdStyle}>
        <span style={{ fontSize: "0.8rem" }}>{item.type === "longform" ? "🎬 Long" : "📱 Short"}</span>
      </td>
      <td style={tdStyle}>{topic}</td>
      <td style={tdStyle}>
        {virality != null ? (
          <span style={{ color: virality >= 7 ? "#10b981" : virality >= 4 ? "#f59e0b" : "#6b7280" }}>
            {virality}/10
          </span>
        ) : "—"}
      </td>
      <td style={tdStyle}>{duration}</td>
      <td style={{ ...tdStyle, fontSize: "0.8rem", color: "var(--text-secondary)" }}>{scheduled}</td>
    </tr>
  );
}

// ---------------------------------------------------------------------------
// Schedule View
// ---------------------------------------------------------------------------

function ScheduleView() {
  const { content, accounts } = useContentManagerStore();
  const scheduled = content.filter((c) => c.status === "scheduled" || c.status === "uploading" || c.status === "uploaded");

  // Group by date
  const byDate: Record<string, CMContent[]> = {};
  for (const item of scheduled) {
    const date = item.scheduled_at ? item.scheduled_at.split("T")[0] : "unscheduled";
    if (!byDate[date]) byDate[date] = [];
    byDate[date].push(item);
  }
  const dates = Object.keys(byDate).sort();

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      <div className="card" style={{ background: "var(--card-bg, #1e1e2e)", padding: "1rem", borderRadius: "8px" }}>
        <h3 style={{ margin: "0 0 0.5rem 0" }}>📅 Schedule Timeline</h3>
        {dates.length === 0 && (
          <p style={{ color: "var(--text-secondary)" }}>No scheduled content. Use Auto Schedule from the Inventory tab.</p>
        )}
        {dates.map((date) => (
          <div key={date} style={{ marginBottom: "1rem" }}>
            <h4 style={{ margin: "0 0 0.5rem 0", color: "var(--text-secondary)" }}>{date}</h4>
            {byDate[date]
              .sort((a, b) => (a.scheduled_at || "").localeCompare(b.scheduled_at || ""))
              .map((item) => {
                const time = item.scheduled_at ? new Date(item.scheduled_at).toLocaleTimeString() : "";
                const account = accounts.find((a) => a.id === item.account_id);
                return (
                  <div
                    key={item.id}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "0.75rem",
                      padding: "0.5rem 0.75rem",
                      borderLeft: `3px solid ${STATUS_COLORS[item.status] || "#555"}`,
                      marginBottom: "0.25rem",
                      borderRadius: "0 4px 4px 0",
                      background: "var(--bg-color, #111)22",
                    }}
                  >
                    <span style={{ fontWeight: 600, minWidth: "70px" }}>{time}</span>
                    <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {item.file_name}
                    </span>
                    <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                      {account?.name || "Unassigned"}
                    </span>
                    <span
                      style={{
                        fontSize: "0.75rem",
                        padding: "2px 6px",
                        borderRadius: "4px",
                        background: (STATUS_COLORS[item.status] || "#555") + "22",
                        color: STATUS_COLORS[item.status] || "#888",
                      }}
                    >
                      {item.status}
                    </span>
                  </div>
                );
              })}
          </div>
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Upload Queue View
// ---------------------------------------------------------------------------

function UploadQueueView() {
  const { uploadJobs, workerRunning, loadUploadJobs } = useContentManagerStore();

  useEffect(() => {
    loadUploadJobs(WORKSPACE);
  }, []);

  const needsAction = uploadJobs.filter((j) =>
    ["needs_login", "needs_captcha", "needs_2fa", "ui_changed"].includes(j.status)
  );
  const active = uploadJobs.filter((j) => j.status === "running");
  const queued = uploadJobs.filter((j) => j.status === "queued");
  const done = uploadJobs.filter((j) => j.status === "done" || j.status === "failed");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {/* Worker status */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: "0.75rem",
          padding: "0.75rem 1rem",
          borderRadius: "8px",
          background: workerRunning ? "#10b98122" : "var(--card-bg, #1e1e2e)",
          border: `1px solid ${workerRunning ? "#10b981" : "var(--border-color, #333)"}`,
        }}
      >
        <span style={{ fontSize: "1.25rem" }}>{workerRunning ? "🟢" : "🔴"}</span>
        <span style={{ fontWeight: 600 }}>Upload Worker: {workerRunning ? "Running" : "Stopped"}</span>
      </div>

      {/* Needs action */}
      {needsAction.length > 0 && (
        <div className="card" style={{ background: "#ef444422", padding: "1rem", borderRadius: "8px", border: "1px solid #ef4444" }}>
          <h3 style={{ margin: "0 0 0.5rem 0", color: "#ef4444" }}>⚠️ Needs Action ({needsAction.length})</h3>
          {needsAction.map((job) => (
            <div key={job.id} style={{ padding: "0.5rem 0", borderBottom: "1px solid #ef444444" }}>
              <strong>Job {job.id}</strong> — {job.status}
              {job.error_message && <div style={{ fontSize: "0.85rem", color: "#ef4444" }}>{job.error_message}</div>}
            </div>
          ))}
        </div>
      )}

      {/* Active + Queued */}
      <div className="card" style={{ background: "var(--card-bg, #1e1e2e)", padding: "1rem", borderRadius: "8px" }}>
        <h3 style={{ margin: "0 0 0.5rem 0" }}>
          📤 Queue ({active.length} active, {queued.length} waiting)
        </h3>
        {[...active, ...queued].map((job) => (
          <div key={job.id} style={{ display: "flex", justifyContent: "space-between", padding: "0.5rem 0", borderBottom: "1px solid var(--border-color, #222)" }}>
            <span>Job {job.id}</span>
            <span style={{ color: job.status === "running" ? "#8b5cf6" : "var(--text-secondary)" }}>
              {job.status} {job.current_step ? `(${job.current_step})` : ""}
            </span>
          </div>
        ))}
        {active.length === 0 && queued.length === 0 && (
          <p style={{ color: "var(--text-secondary)" }}>Queue is empty.</p>
        )}
      </div>

      {/* Recent completed */}
      {done.length > 0 && (
        <div className="card" style={{ background: "var(--card-bg, #1e1e2e)", padding: "1rem", borderRadius: "8px" }}>
          <h3 style={{ margin: "0 0 0.5rem 0" }}>Recent ({done.length})</h3>
          {done.slice(0, 5).map((job) => (
            <div key={job.id} style={{ display: "flex", justifyContent: "space-between", padding: "0.5rem 0", borderBottom: "1px solid var(--border-color, #222)" }}>
              <span>Job {job.id}</span>
              <span style={{ color: job.status === "done" ? "#10b981" : "#ef4444" }}>
                {job.status === "done" ? "✅ Done" : "❌ Failed"}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Analytics View
// ---------------------------------------------------------------------------

function AnalyticsView() {
  const { insights, getInsights, isLoading } = useContentManagerStore();

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      <div style={{ display: "flex", gap: "0.5rem" }}>
        <ActionButton label="Generate Insights" icon="🧠" onClick={() => getInsights(WORKSPACE)} disabled={isLoading} accent />
      </div>

      {insights.length > 0 ? (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
          {insights.map((insight, i) => {
            const colors: Record<string, string> = {
              opportunity: "#10b981",
              warning: "#f59e0b",
              urgent: "#ef4444",
              performance: "#3b82f6",
            };
            const icons: Record<string, string> = {
              opportunity: "🔥",
              warning: "⚠️",
              urgent: "🚨",
              performance: "📊",
            };
            return (
              <div
                key={i}
                style={{
                  padding: "0.75rem 1rem",
                  borderRadius: "8px",
                  borderLeft: `4px solid ${colors[insight.type] || "#555"}`,
                  background: "var(--card-bg, #1e1e2e)",
                }}
              >
                <div style={{ fontWeight: 600, marginBottom: "0.25rem" }}>
                  {icons[insight.type] || "💡"} {insight.title}
                </div>
                <div style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>{insight.message}</div>
                {insight.action && (
                  <div style={{ fontSize: "0.8rem", marginTop: "0.25rem", color: colors[insight.type] }}>
                    → {insight.action}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="card" style={{ background: "var(--card-bg, #1e1e2e)", padding: "2rem", borderRadius: "8px", textAlign: "center" }}>
          <p style={{ color: "var(--text-secondary)" }}>No insights yet. Click "Generate Insights" to analyze your content performance.</p>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Accounts View
// ---------------------------------------------------------------------------

function AccountsView() {
  const { accounts, addAccount, deleteAccount } = useContentManagerStore();
  const [newName, setNewName] = useState("");
  const [newUrl, setNewUrl] = useState("");

  const handleAdd = async () => {
    if (!newName.trim()) return;
    await addAccount(WORKSPACE, newName.trim(), newUrl.trim() || undefined);
    setNewName("");
    setNewUrl("");
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {/* Add account form */}
      <div
        className="card"
        style={{
          background: "var(--card-bg, #1e1e2e)",
          padding: "1rem",
          borderRadius: "8px",
          display: "flex",
          gap: "0.5rem",
          alignItems: "flex-end",
          flexWrap: "wrap",
        }}
      >
        <div>
          <label style={{ fontSize: "0.75rem", color: "var(--text-secondary)", display: "block", marginBottom: "0.25rem" }}>
            Channel Name
          </label>
          <input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Gaming Channel"
            style={inputStyle}
          />
        </div>
        <div>
          <label style={{ fontSize: "0.75rem", color: "var(--text-secondary)", display: "block", marginBottom: "0.25rem" }}>
            Channel URL (optional)
          </label>
          <input
            value={newUrl}
            onChange={(e) => setNewUrl(e.target.value)}
            placeholder="https://youtube.com/@channel"
            style={{ ...inputStyle, width: "250px" }}
          />
        </div>
        <ActionButton label="Add Account" icon="+" onClick={handleAdd} accent />
      </div>

      {/* Account list */}
      {accounts.map((acc) => {
        const statusEmoji = acc.status === "connected" ? "🟢" : acc.status === "needs_login" ? "🟡" : "🔴";
        return (
          <div
            key={acc.id}
            style={{
              display: "flex",
              alignItems: "center",
              gap: "1rem",
              padding: "0.75rem 1rem",
              borderRadius: "8px",
              background: "var(--card-bg, #1e1e2e)",
              border: "1px solid var(--border-color, #333)",
            }}
          >
            <span style={{ fontSize: "1.5rem" }}>{statusEmoji}</span>
            <div style={{ flex: 1 }}>
              <div style={{ fontWeight: 600 }}>{acc.name}</div>
              <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                {acc.platform} • {acc.status} • Cap: {acc.daily_upload_cap}/day
                {acc.channel_url && ` • ${acc.channel_url}`}
              </div>
            </div>
            <ActionButton
              label="Connect"
              icon="🔗"
              onClick={() => {}}
              disabled={acc.status === "connected"}
            />
            <button
              onClick={() => deleteAccount(WORKSPACE, acc.id)}
              style={{
                padding: "0.4rem 0.75rem",
                border: "1px solid #ef4444",
                borderRadius: "6px",
                background: "transparent",
                color: "#ef4444",
                cursor: "pointer",
                fontSize: "0.8rem",
              }}
            >
              Delete
            </button>
          </div>
        );
      })}
      {accounts.length === 0 && (
        <p style={{ color: "var(--text-secondary)", textAlign: "center", padding: "2rem" }}>
          No accounts configured. Add a YouTube channel above.
        </p>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Shared components
// ---------------------------------------------------------------------------

function ActionButton({
  label,
  icon,
  onClick,
  disabled,
  accent,
}: {
  label: string;
  icon: string;
  onClick: () => void;
  disabled?: boolean;
  accent?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      style={{
        padding: "0.4rem 0.75rem",
        border: accent ? "none" : "1px solid var(--border-color, #333)",
        borderRadius: "6px",
        background: accent ? "var(--accent-color, #3b82f6)" : "var(--card-bg, #1e1e2e)",
        color: accent ? "#fff" : "var(--text-primary, #e0e0e0)",
        cursor: disabled ? "not-allowed" : "pointer",
        opacity: disabled ? 0.5 : 1,
        fontSize: "0.85rem",
        fontWeight: 500,
      }}
    >
      {icon} {label}
    </button>
  );
}

const inputStyle: React.CSSProperties = {
  padding: "0.4rem 0.75rem",
  borderRadius: "6px",
  border: "1px solid var(--border-color, #333)",
  background: "var(--bg-color, #111)",
  color: "var(--text-primary, #e0e0e0)",
  fontSize: "0.85rem",
};
