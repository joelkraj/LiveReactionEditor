import { useEffect, useState } from "react";
import { useContentManagerStore, type CMSubView, type CMContent } from "../stores/contentManagerStore";

const SUB_VIEWS: { id: CMSubView; label: string; icon: string }[] = [
  { id: "strategist", label: "Strategist", icon: "🧠" },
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
    store.loadNotifications(WORKSPACE);
    store.loadChatHistory(WORKSPACE);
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
        {store.activeSubView === "strategist" && <StrategistView />}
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

// Accounts View
// ---------------------------------------------------------------------------

function AccountsView() {
  const {
    accounts, addAccount, deleteAccount, connectAccount,
    updateAccount, updateScheduleRules, testTelegram,
  } = useContentManagerStore();
  const [newName, setNewName] = useState("");
  const [newUrl, setNewUrl] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [telegramStatus, setTelegramStatus] = useState<"idle" | "sending" | "ok" | "fail">("idle");

  const handleAdd = async () => {
    if (!newName.trim()) return;
    await addAccount(WORKSPACE, newName.trim(), newUrl.trim() || undefined);
    setNewName("");
    setNewUrl("");
  };

  const handleTestTelegram = async () => {
    setTelegramStatus("sending");
    const ok = await testTelegram(WORKSPACE);
    setTelegramStatus(ok ? "ok" : "fail");
    setTimeout(() => setTelegramStatus("idle"), 3000);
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
        <div style={{ marginLeft: "auto" }}>
          <ActionButton
            label={telegramStatus === "sending" ? "Sending..." : telegramStatus === "ok" ? "Sent!" : telegramStatus === "fail" ? "Failed" : "Test Telegram"}
            icon={telegramStatus === "ok" ? "✅" : telegramStatus === "fail" ? "❌" : "📱"}
            onClick={handleTestTelegram}
            disabled={telegramStatus === "sending"}
          />
        </div>
      </div>

      {/* Account list */}
      {accounts.map((acc) => (
        <AccountCard
          key={acc.id}
          acc={acc}
          isEditing={editingId === acc.id}
          onToggleEdit={() => setEditingId(editingId === acc.id ? null : acc.id)}
          onConnect={() => connectAccount(WORKSPACE, acc.id)}
          onDelete={() => deleteAccount(WORKSPACE, acc.id)}
          onUpdateAccount={(fields) => updateAccount(WORKSPACE, acc.id, fields)}
          onUpdateRules={(fields) => updateScheduleRules(WORKSPACE, acc.id, fields)}
        />
      ))}
      {accounts.length === 0 && (
        <p style={{ color: "var(--text-secondary)", textAlign: "center", padding: "2rem" }}>
          No accounts configured. Add a YouTube channel above.
        </p>
      )}
    </div>
  );
}

function AccountCard({
  acc, isEditing, onToggleEdit, onConnect, onDelete, onUpdateAccount, onUpdateRules,
}: {
  acc: any;
  isEditing: boolean;
  onToggleEdit: () => void;
  onConnect: () => void;
  onDelete: () => void;
  onUpdateAccount: (fields: Record<string, string>) => void;
  onUpdateRules: (fields: Record<string, string>) => void;
}) {
  const rules = acc.schedule_rules;
  const [editName, setEditName] = useState(acc.name);
  const [editUrl, setEditUrl] = useState(acc.channel_url || "");
  const [editMaxLongs, setEditMaxLongs] = useState(String(rules?.max_longs_per_day ?? 2));
  const [editMaxShorts, setEditMaxShorts] = useState(String(rules?.max_shorts_per_day ?? 6));

  const statusEmoji = acc.status === "connected" ? "🟢" : acc.status === "needs_login" ? "🟡" : "🔴";

  const handleSave = () => {
    const accUpdates: Record<string, string> = {};
    if (editName !== acc.name) accUpdates.name = editName;
    if (editUrl !== (acc.channel_url || "")) accUpdates['channel-url'] = editUrl;
    if (Object.keys(accUpdates).length > 0) onUpdateAccount(accUpdates);

    const ruleUpdates: Record<string, string> = {};
    if (editMaxLongs !== String(rules?.max_longs_per_day ?? 2)) ruleUpdates['max-longs-per-day'] = editMaxLongs;
    if (editMaxShorts !== String(rules?.max_shorts_per_day ?? 6)) ruleUpdates['max-shorts-per-day'] = editMaxShorts;
    if (Object.keys(ruleUpdates).length > 0) onUpdateRules(ruleUpdates);

    onToggleEdit();
  };

  return (
    <div style={{
      borderRadius: "8px",
      background: "var(--card-bg, #1e1e2e)",
      border: isEditing ? "1px solid var(--accent-color, #3b82f6)" : "1px solid var(--border-color, #333)",
      overflow: "hidden",
    }}>
      {/* Main row */}
      <div style={{
        display: "flex", alignItems: "center", gap: "1rem",
        padding: "0.75rem 1rem",
      }}>
        <span style={{ fontSize: "1.5rem" }}>{statusEmoji}</span>
        <div style={{ flex: 1 }}>
          <div style={{ fontWeight: 600 }}>{acc.name}</div>
          <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
            {acc.platform} • {acc.status}
            {rules && ` • ${rules.max_longs_per_day} longs / ${rules.max_shorts_per_day} shorts per day`}
            {!rules && ` • Cap: ${acc.daily_upload_cap}/day`}
            {acc.channel_url && ` • ${acc.channel_url}`}
          </div>
        </div>
        <ActionButton label="Connect" icon="🔗" onClick={onConnect} disabled={acc.status === "connected"} />
        <ActionButton label={isEditing ? "Cancel" : "Edit"} icon={isEditing ? "✕" : "✏️"} onClick={onToggleEdit} />
        <button onClick={onDelete} style={{
          padding: "0.4rem 0.75rem", border: "1px solid #ef4444", borderRadius: "6px",
          background: "transparent", color: "#ef4444", cursor: "pointer", fontSize: "0.8rem",
        }}>
          Delete
        </button>
      </div>

      {/* Edit panel */}
      {isEditing && (
        <div style={{
          padding: "0.75rem 1rem", borderTop: "1px solid var(--border-color, #333)",
          display: "flex", flexDirection: "column", gap: "0.75rem",
        }}>
          <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap", alignItems: "flex-end" }}>
            <div>
              <label style={{ fontSize: "0.7rem", color: "var(--text-secondary)", display: "block", marginBottom: "0.15rem" }}>Channel Name</label>
              <input value={editName} onChange={(e) => setEditName(e.target.value)} style={{ ...inputStyle, width: "200px" }} />
            </div>
            <div>
              <label style={{ fontSize: "0.7rem", color: "var(--text-secondary)", display: "block", marginBottom: "0.15rem" }}>Channel URL</label>
              <input value={editUrl} onChange={(e) => setEditUrl(e.target.value)} style={{ ...inputStyle, width: "280px" }} />
            </div>
          </div>
          <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap", alignItems: "flex-end" }}>
            <div>
              <label style={{ fontSize: "0.7rem", color: "var(--text-secondary)", display: "block", marginBottom: "0.15rem" }}>Max Longs / Day</label>
              <input type="number" min="0" max="20" value={editMaxLongs} onChange={(e) => setEditMaxLongs(e.target.value)}
                style={{ ...inputStyle, width: "80px", textAlign: "center" as const }} />
            </div>
            <div>
              <label style={{ fontSize: "0.7rem", color: "var(--text-secondary)", display: "block", marginBottom: "0.15rem" }}>Max Shorts / Day</label>
              <input type="number" min="0" max="50" value={editMaxShorts} onChange={(e) => setEditMaxShorts(e.target.value)}
                style={{ ...inputStyle, width: "80px", textAlign: "center" as const }} />
            </div>
            <ActionButton label="Save" icon="💾" onClick={handleSave} accent />
          </div>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Strategist View — Chat + Notifications + Memory
// ---------------------------------------------------------------------------

function StrategistView() {
  const {
    chatMessages, chatLoading, notifications, memories,
    sendChat, loadMemories, loadNotifications, markNotificationRead, proactiveCheck,
  } = useContentManagerStore();
  const [input, setInput] = useState("");
  const [showMemories, setShowMemories] = useState(false);
  const [showNotifs, setShowNotifs] = useState(false);
  const chatEndRef = { current: null as HTMLDivElement | null };

  const unreadCount = notifications.filter((n) => !n.read).length;

  useEffect(() => {
    loadNotifications(WORKSPACE);
    loadMemories(WORKSPACE);
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatMessages]);

  const handleSend = async () => {
    const msg = input.trim();
    if (!msg || chatLoading) return;
    setInput("");
    await sendChat(WORKSPACE, msg);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div style={{ display: "flex", gap: "1rem", height: "calc(100vh - 220px)" }}>
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
          <h3 style={{ margin: 0 }}>Content Strategist</h3>
          <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
            <ActionButton label="Check Now" icon="🔔" onClick={() => proactiveCheck(WORKSPACE)} />
            <button onClick={() => { setShowNotifs(!showNotifs); setShowMemories(false); }} style={{
              position: "relative", padding: "0.4rem 0.6rem",
              border: showNotifs ? "1px solid var(--accent-color, #3b82f6)" : "1px solid var(--border-color, #333)",
              borderRadius: "6px",
              background: showNotifs ? "var(--accent-color, #3b82f6)22" : "var(--card-bg, #1e1e2e)",
              color: "var(--text-primary, #e0e0e0)", cursor: "pointer", fontSize: "1rem",
            }}>
              🔔
              {unreadCount > 0 && (
                <span style={{
                  position: "absolute", top: -4, right: -4, background: "#ef4444", color: "#fff",
                  borderRadius: "50%", width: 18, height: 18, fontSize: "0.65rem", fontWeight: 700,
                  display: "flex", alignItems: "center", justifyContent: "center",
                }}>{unreadCount}</span>
              )}
            </button>
            <button onClick={() => { setShowMemories(!showMemories); setShowNotifs(false); }} style={{
              padding: "0.4rem 0.6rem",
              border: showMemories ? "1px solid var(--accent-color, #3b82f6)" : "1px solid var(--border-color, #333)",
              borderRadius: "6px",
              background: showMemories ? "var(--accent-color, #3b82f6)22" : "var(--card-bg, #1e1e2e)",
              color: "var(--text-primary, #e0e0e0)", cursor: "pointer", fontSize: "1rem",
            }}>
              💾 {memories.length}
            </button>
          </div>
        </div>

        <div style={{
          flex: 1, overflowY: "auto", padding: "0.75rem", borderRadius: "8px",
          background: "var(--bg-color, #111)", border: "1px solid var(--border-color, #333)",
          display: "flex", flexDirection: "column", gap: "0.75rem",
        }}>
          {chatMessages.length === 0 && !chatLoading && (
            <div style={{ textAlign: "center", color: "var(--text-secondary)", padding: "3rem 1rem" }}>
              <div style={{ fontSize: "2rem", marginBottom: "0.5rem" }}>🧠</div>
              <p style={{ fontWeight: 600, marginBottom: "0.25rem" }}>Content Strategist</p>
              <p style={{ fontSize: "0.85rem" }}>
                I have full context on your inventory, accounts, schedule, and analytics.<br />
                Ask me anything about your content strategy.
              </p>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", justifyContent: "center", marginTop: "1rem" }}>
                {["What should I upload next?", "How's my channel doing?", "Give me a content plan for this week", "What topics perform best?"].map((q) => (
                  <button key={q} onClick={() => { setInput(q); }} style={{
                    padding: "0.4rem 0.75rem", borderRadius: "16px",
                    border: "1px solid var(--border-color, #444)",
                    background: "transparent", color: "var(--text-primary, #ccc)",
                    cursor: "pointer", fontSize: "0.8rem",
                  }}>{q}</button>
                ))}
              </div>
            </div>
          )}

          {chatMessages.map((msg) => (
            <div key={msg.id} style={{
              alignSelf: msg.role === "user" ? "flex-end" : "flex-start", maxWidth: "80%",
              padding: "0.6rem 0.85rem",
              borderRadius: msg.role === "user" ? "12px 12px 2px 12px" : "12px 12px 12px 2px",
              background: msg.role === "user" ? "var(--accent-color, #3b82f6)" : "var(--card-bg, #1e1e2e)",
              color: msg.role === "user" ? "#fff" : "var(--text-primary, #e0e0e0)",
              fontSize: "0.85rem", lineHeight: 1.5, whiteSpace: "pre-wrap", wordBreak: "break-word",
            }}>
              {msg.content}
              <div style={{ fontSize: "0.65rem", marginTop: "0.25rem", opacity: 0.5,
                textAlign: msg.role === "user" ? "right" : "left",
              }}>{new Date(msg.created_at).toLocaleTimeString()}</div>
            </div>
          ))}

          {chatLoading && (
            <div style={{
              alignSelf: "flex-start", padding: "0.6rem 0.85rem",
              borderRadius: "12px 12px 12px 2px", background: "var(--card-bg, #1e1e2e)",
              color: "var(--text-secondary)", fontSize: "0.85rem",
            }}>Thinking...</div>
          )}
          <div ref={(el) => { chatEndRef.current = el; }} />
        </div>

        <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.5rem" }}>
          <textarea value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={handleKeyDown}
            placeholder="Ask your strategist..." rows={1} style={{
              flex: 1, padding: "0.6rem 0.85rem", borderRadius: "8px",
              border: "1px solid var(--border-color, #333)", background: "var(--bg-color, #111)",
              color: "var(--text-primary, #e0e0e0)", fontSize: "0.85rem", resize: "none", fontFamily: "inherit",
            }} />
          <button onClick={handleSend} disabled={chatLoading || !input.trim()} style={{
            padding: "0.6rem 1.25rem", borderRadius: "8px", border: "none",
            background: chatLoading || !input.trim() ? "#555" : "var(--accent-color, #3b82f6)",
            color: "#fff", cursor: chatLoading || !input.trim() ? "not-allowed" : "pointer",
            fontWeight: 600, fontSize: "0.85rem",
          }}>Send</button>
        </div>
      </div>

      {(showNotifs || showMemories) && (
        <div style={{
          width: "280px", flexShrink: 0, borderRadius: "8px",
          border: "1px solid var(--border-color, #333)", background: "var(--card-bg, #1e1e2e)",
          overflowY: "auto", padding: "0.75rem", display: "flex", flexDirection: "column", gap: "0.5rem",
        }}>
          {showNotifs && (<>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <h4 style={{ margin: 0 }}>🔔 Notifications</h4>
              {unreadCount > 0 && (
                <button onClick={() => markNotificationRead(WORKSPACE, "all")} style={{
                  fontSize: "0.7rem", background: "none", border: "none",
                  color: "var(--accent-color, #3b82f6)", cursor: "pointer",
                }}>Mark all read</button>
              )}
            </div>
            {notifications.length === 0 && <p style={{ color: "var(--text-secondary)", fontSize: "0.8rem" }}>No notifications yet.</p>}
            {notifications.map((n) => {
              const pc: Record<string, string> = { urgent: "#ef4444", high: "#f59e0b", medium: "#3b82f6", low: "#6b7280" };
              return (
                <div key={n.id} onClick={() => { if (!n.read) markNotificationRead(WORKSPACE, n.id); }} style={{
                  padding: "0.5rem", borderRadius: "6px", borderLeft: `3px solid ${pc[n.priority] || "#555"}`,
                  background: n.read ? "transparent" : "var(--bg-color, #111)",
                  cursor: n.read ? "default" : "pointer", opacity: n.read ? 0.6 : 1,
                }}>
                  <div style={{ fontWeight: 600, fontSize: "0.8rem" }}>{n.title}</div>
                  <div style={{ fontSize: "0.75rem", color: "var(--text-secondary)" }}>{n.message}</div>
                  <div style={{ fontSize: "0.65rem", color: "var(--text-secondary)", marginTop: "0.2rem" }}>
                    {new Date(n.created_at).toLocaleString()} · {n.source}
                  </div>
                </div>
              );
            })}
          </>)}

          {showMemories && (<>
            <h4 style={{ margin: 0 }}>💾 Memories ({memories.length})</h4>
            {memories.length === 0 && (
              <p style={{ color: "var(--text-secondary)", fontSize: "0.8rem" }}>
                No memories yet. Chat with the strategist and it will remember your preferences and strategies.
              </p>
            )}
            {memories.map((m) => {
              const tc: Record<string, string> = { preference: "#8b5cf6", strategy: "#10b981", fact: "#3b82f6", insight: "#f59e0b", goal: "#ef4444" };
              const ti: Record<string, string> = { preference: "⚙️", strategy: "♟️", fact: "📌", insight: "💡", goal: "🎯" };
              return (
                <div key={m.id} style={{
                  padding: "0.5rem", borderRadius: "6px", borderLeft: `3px solid ${tc[m.type] || "#555"}`,
                  background: "var(--bg-color, #111)",
                }}>
                  <div style={{ fontSize: "0.7rem", color: tc[m.type] || "#888", fontWeight: 600 }}>
                    {ti[m.type] || "📝"} {m.type.toUpperCase()}
                  </div>
                  <div style={{ fontSize: "0.8rem", marginTop: "0.15rem" }}>{m.content}</div>
                </div>
              );
            })}
          </>)}
        </div>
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
