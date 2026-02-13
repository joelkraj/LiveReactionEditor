import { useEffect, useState } from "react";
import { useContentManagerStore, type CMSubView, type CMContent, type CMAccount } from "../stores/contentManagerStore";

const SUB_VIEWS: { id: CMSubView; label: string; icon: string }[] = [
  { id: "operations", label: "Operations", icon: "⚡" },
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
    store.checkAllServiceStatus();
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
        {store.activeSubView === "operations" && <OperationsView />}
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
// Operations View — Control Center
// ---------------------------------------------------------------------------

function OperationsView() {
  const {
    workerRunning, batchEditorRunning, sfBatchRunning, telegramBotRunning,
    startUploadWorker, stopUploadWorker,
    startBatchEditor, stopBatchEditor,
    startSFBatch, stopSFBatch,
    startTelegramBot, stopTelegramBot,
    checkAllServiceStatus,
    runCycle, scanContent, classifyAll, autoSchedule, generateMetadataAll,
    scrapeAnalytics, getInsights, isLoading,
  } = useContentManagerStore();

  useEffect(() => { checkAllServiceStatus(); }, []);

  const services = [
    {
      name: "Upload Worker",
      desc: "Processes upload queue — uploads videos to YouTube via Playwright",
      running: workerRunning,
      onStart: () => startUploadWorker(WORKSPACE),
      onStop: () => stopUploadWorker(),
      icon: "📤",
    },
    {
      name: "Longform Batch Editor",
      desc: "Watches inbox for new recordings — auto-edits with silence cuts + zoom",
      running: batchEditorRunning,
      onStart: () => startBatchEditor(WORKSPACE),
      onStop: () => stopBatchEditor(),
      icon: "🎬",
    },
    {
      name: "Shorts Factory Batch",
      desc: "Watches shorts inbox — auto-detects clips and exports 9:16 shorts",
      running: sfBatchRunning,
      onStart: () => startSFBatch(WORKSPACE),
      onStop: () => stopSFBatch(),
      icon: "📱",
    },
    {
      name: "Telegram Bot",
      desc: "Remote control via Telegram — send commands from your phone",
      running: telegramBotRunning,
      onStart: () => startTelegramBot(WORKSPACE),
      onStop: () => stopTelegramBot(),
      icon: "🤖",
    },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {/* Services */}
      <h3 style={{ margin: 0 }}>Services</h3>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem" }}>
        {services.map((svc) => (
          <div
            key={svc.name}
            style={{
              padding: "1rem",
              borderRadius: "8px",
              background: "var(--card-bg, #1e1e2e)",
              border: `1px solid ${svc.running ? "#10b981" : "var(--border-color, #333)"}`,
              display: "flex", flexDirection: "column", gap: "0.5rem",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
              <span style={{ fontSize: "1.5rem" }}>{svc.icon}</span>
              <div style={{ flex: 1 }}>
                <div style={{ fontWeight: 600 }}>{svc.name}</div>
                <div style={{ fontSize: "0.75rem", color: "var(--text-secondary)" }}>{svc.desc}</div>
              </div>
              <span style={{ fontSize: "1.25rem" }}>{svc.running ? "🟢" : "🔴"}</span>
            </div>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              {svc.running ? (
                <ActionButton label="Stop" icon="⏹" onClick={svc.onStop} />
              ) : (
                <ActionButton label="Start" icon="▶️" onClick={svc.onStart} accent />
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Quick Actions */}
      <h3 style={{ margin: "0.5rem 0 0 0" }}>Quick Actions</h3>
      <div style={{
        display: "flex", gap: "0.5rem", flexWrap: "wrap",
        padding: "1rem", borderRadius: "8px",
        background: "var(--card-bg, #1e1e2e)", border: "1px solid var(--border-color, #333)",
      }}>
        <ActionButton label="Run Full Cycle" icon="🔄" onClick={() => runCycle(WORKSPACE)} disabled={isLoading} accent />
        <ActionButton label="Scan" icon="🔍" onClick={() => scanContent(WORKSPACE)} disabled={isLoading} />
        <ActionButton label="Classify All" icon="🧠" onClick={() => classifyAll(WORKSPACE)} disabled={isLoading} />
        <ActionButton label="Auto Schedule" icon="📅" onClick={() => autoSchedule(WORKSPACE)} disabled={isLoading} />
        <ActionButton label="Generate All Metadata" icon="📝" onClick={() => generateMetadataAll(WORKSPACE)} disabled={isLoading} />
        <ActionButton label="Scrape Analytics" icon="📊" onClick={() => scrapeAnalytics(WORKSPACE)} disabled={isLoading} />
        <ActionButton label="AI Insights" icon="💡" onClick={() => getInsights(WORKSPACE)} disabled={isLoading} />
      </div>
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
              <th style={thStyle}>Channel</th>
              <th style={thStyle}>Scheduled</th>
              <th style={{ ...thStyle, width: "50px" }}></th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((item) => (
              <ContentRow key={item.id} item={item} />
            ))}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={9} style={{ padding: "2rem", textAlign: "center", color: "var(--text-secondary)" }}>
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
  const { accounts, reassignContent, deleteContent } = useContentManagerStore();
  const [expanded, setExpanded] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const topic = item.classification?.topic ?? "—";
  const virality = item.classification?.virality;
  const duration = item.duration_seconds ? `${Math.round(item.duration_seconds)}s` : "—";
  const scheduled = item.scheduled_at ? new Date(item.scheduled_at).toLocaleString() : "—";

  return (
    <>
      <tr onClick={() => setExpanded(!expanded)} style={{ cursor: "pointer" }}>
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
        <td style={tdStyle} onClick={(e) => e.stopPropagation()}>
          <select
            value={item.account_id || ""}
            onChange={(e) => {
              if (e.target.value) reassignContent(WORKSPACE, item.id, e.target.value);
            }}
            style={{
              padding: "2px 4px", borderRadius: "4px", fontSize: "0.75rem",
              border: "1px solid var(--border-color, #333)",
              background: "var(--bg-color, #111)", color: "var(--text-primary, #e0e0e0)",
              maxWidth: "130px",
            }}
          >
            <option value="">Unassigned</option>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>{a.name}</option>
            ))}
          </select>
        </td>
        <td style={{ ...tdStyle, fontSize: "0.8rem", color: "var(--text-secondary)" }}>{scheduled}</td>
        <td style={tdStyle} onClick={(e) => e.stopPropagation()}>
          {confirmDelete ? (
            <div style={{ display: "flex", gap: "4px" }}>
              <button
                onClick={() => { deleteContent(WORKSPACE, item.id); setConfirmDelete(false); }}
                style={{ background: "#ef444422", color: "#ef4444", border: "1px solid #ef444444", borderRadius: "4px", padding: "2px 6px", cursor: "pointer", fontSize: "0.7rem", fontWeight: 600 }}
              >Yes</button>
              <button
                onClick={() => setConfirmDelete(false)}
                style={{ background: "none", border: "1px solid #555", color: "#aaa", borderRadius: "4px", padding: "2px 6px", cursor: "pointer", fontSize: "0.7rem" }}
              >No</button>
            </div>
          ) : (
            <button
              onClick={() => setConfirmDelete(true)}
              style={{ background: "none", border: "none", color: "#ef4444", cursor: "pointer", fontSize: "0.85rem", padding: "2px 4px" }}
              title="Delete content and file"
            >&#128465;</button>
          )}
        </td>
      </tr>
      {expanded && (
        <tr>
          <td colSpan={9} style={{ padding: 0, border: "none" }}>
            <ContentDetailPanel item={item} />
          </td>
        </tr>
      )}
    </>
  );
}

function ContentDetailPanel({ item }: { item: CMContent }) {
  const { generateMetadata } = useContentManagerStore();
  const meta = item.metadata;
  const cls = item.classification;
  const labelStyle: React.CSSProperties = { fontSize: "0.7rem", color: "var(--text-secondary, #888)", textTransform: "uppercase", letterSpacing: "0.05em", marginBottom: "2px" };
  const valStyle: React.CSSProperties = { fontSize: "0.85rem", color: "var(--text-primary, #e0e0e0)" };
  const cardStyle: React.CSSProperties = { padding: "0.75rem", borderRadius: "6px", background: "var(--bg-color, #111)", border: "1px solid var(--border-color, #333)" };

  return (
    <div style={{ padding: "0.75rem 1rem 1rem 2.5rem", background: "var(--card-bg, #1a1a2e)", borderBottom: "2px solid var(--border-color, #333)" }}>
      <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
        {/* Metadata Section */}
        <div style={{ flex: 2, minWidth: "300px", display: "flex", flexDirection: "column", gap: "0.5rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.25rem" }}>
            <strong style={{ fontSize: "0.9rem" }}>Upload Metadata</strong>
            {!meta && (
              <ActionButton label="Generate" icon="📝" onClick={() => generateMetadata(WORKSPACE, item.id)} />
            )}
            {meta && <span style={{ fontSize: "0.7rem", color: "#10b981" }}>Ready</span>}
          </div>
          {meta ? (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
              <div style={cardStyle}>
                <div style={labelStyle}>Title (Clickbait)</div>
                <div style={valStyle}>{meta.title_clickbait}</div>
              </div>
              <div style={cardStyle}>
                <div style={labelStyle}>Title (Balanced)</div>
                <div style={valStyle}>{meta.title_balanced}</div>
              </div>
              <div style={cardStyle}>
                <div style={labelStyle}>Title (Descriptive / SEO)</div>
                <div style={valStyle}>{meta.title_descriptive}</div>
              </div>
              <div style={cardStyle}>
                <div style={labelStyle}>Description</div>
                <div style={{ ...valStyle, fontSize: "0.8rem", maxHeight: "120px", overflowY: "auto", whiteSpace: "pre-wrap" }}>{meta.description}</div>
              </div>
              <div style={cardStyle}>
                <div style={labelStyle}>Tags</div>
                <div style={{ display: "flex", gap: "4px", flexWrap: "wrap" }}>
                  {meta.tags.map((t, i) => (
                    <span key={i} style={{ padding: "1px 6px", borderRadius: "3px", fontSize: "0.7rem", background: "#3b82f622", color: "#60a5fa" }}>{t}</span>
                  ))}
                </div>
              </div>
              {meta.pinned_comment && (
                <div style={cardStyle}>
                  <div style={labelStyle}>Pinned Comment</div>
                  <div style={valStyle}>{meta.pinned_comment}</div>
                </div>
              )}
              <div style={cardStyle}>
                <div style={labelStyle}>Category</div>
                <div style={valStyle}>{meta.category || "—"}</div>
              </div>
            </div>
          ) : (
            <div style={{ ...cardStyle, color: "var(--text-secondary)", fontStyle: "italic" }}>
              No metadata generated yet. Click "Generate" to create titles, description, and tags.
            </div>
          )}
        </div>

        {/* Classification + Info Section */}
        <div style={{ flex: 1, minWidth: "200px", display: "flex", flexDirection: "column", gap: "0.5rem" }}>
          <strong style={{ fontSize: "0.9rem", marginBottom: "0.25rem" }}>Classification</strong>
          {cls ? (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
              <div style={cardStyle}>
                <div style={labelStyle}>Topic</div>
                <div style={valStyle}>{cls.topic}</div>
              </div>
              <div style={{ display: "flex", gap: "0.5rem" }}>
                <div style={{ ...cardStyle, flex: 1 }}>
                  <div style={labelStyle}>Energy</div>
                  <div style={valStyle}>{cls.energy}/5</div>
                </div>
                <div style={{ ...cardStyle, flex: 1 }}>
                  <div style={labelStyle}>Virality</div>
                  <div style={{ ...valStyle, color: (cls.virality ?? 0) >= 7 ? "#10b981" : (cls.virality ?? 0) >= 4 ? "#f59e0b" : "#6b7280" }}>{cls.virality}/10</div>
                </div>
              </div>
              <div style={cardStyle}>
                <div style={labelStyle}>Summary</div>
                <div style={{ ...valStyle, fontSize: "0.8rem" }}>{cls.summary}</div>
              </div>
              <div style={cardStyle}>
                <div style={labelStyle}>AI Tags</div>
                <div style={{ display: "flex", gap: "4px", flexWrap: "wrap" }}>
                  {cls.tags.map((t, i) => (
                    <span key={i} style={{ padding: "1px 6px", borderRadius: "3px", fontSize: "0.7rem", background: "#8b5cf622", color: "#a78bfa" }}>{t}</span>
                  ))}
                </div>
              </div>
              {cls.time_sensitive && (
                <div style={{ padding: "4px 8px", borderRadius: "4px", background: "#ef444422", color: "#f87171", fontSize: "0.75rem", fontWeight: 600 }}>
                  Time-Sensitive Content
                </div>
              )}
            </div>
          ) : (
            <div style={{ ...cardStyle, color: "var(--text-secondary)", fontStyle: "italic" }}>Not classified yet</div>
          )}

          <div style={{ marginTop: "0.5rem" }}>
            <strong style={{ fontSize: "0.9rem" }}>File Info</strong>
            <div style={{ ...cardStyle, marginTop: "0.25rem", fontSize: "0.8rem", display: "flex", flexDirection: "column", gap: "4px" }}>
              <div><span style={{ color: "var(--text-secondary)" }}>Path:</span> {item.file_path}</div>
              <div><span style={{ color: "var(--text-secondary)" }}>Size:</span> {(item.file_size_bytes / 1048576).toFixed(1)} MB</div>
              <div><span style={{ color: "var(--text-secondary)" }}>Duration:</span> {Math.round(item.duration_seconds)}s</div>
              <div><span style={{ color: "var(--text-secondary)" }}>Source:</span> {item.source}</div>
              <div><span style={{ color: "var(--text-secondary)" }}>Added:</span> {new Date(item.created_at).toLocaleString()}</div>
              {item.error_message && (
                <div style={{ color: "#f87171" }}>Error: {item.error_message}</div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Schedule View
// ---------------------------------------------------------------------------

function ScheduleView() {
  const { content, accounts, rescheduleContent, uploadNow, deleteContent } = useContentManagerStore();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDateTime, setEditDateTime] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const scheduled = content
    .filter((c) => c.status === "scheduled" || c.status === "uploading" || c.status === "uploaded")
    .sort((a, b) => (a.scheduled_at || "").localeCompare(b.scheduled_at || ""));

  // Group by date
  const byDate: Record<string, typeof scheduled> = {};
  for (const item of scheduled) {
    const date = item.scheduled_at ? item.scheduled_at.split("T")[0] : "unscheduled";
    if (!byDate[date]) byDate[date] = [];
    byDate[date].push(item);
  }
  const dates = Object.keys(byDate).sort();

  const handleEditTime = (item: CMContent) => {
    setEditingId(item.id);
    // Convert ISO to datetime-local format (YYYY-MM-DDTHH:MM)
    const d = item.scheduled_at ? new Date(item.scheduled_at) : new Date();
    const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
    setEditDateTime(local);
  };

  const handleSaveTime = async (contentId: string) => {
    if (!editDateTime) return;
    const isoTime = new Date(editDateTime).toISOString();
    await rescheduleContent(WORKSPACE, contentId, isoTime);
    setEditingId(null);
  };

  const handleUploadNow = async (contentId: string) => {
    await uploadNow(WORKSPACE, contentId);
  };

  const handleSwap = async (itemA: CMContent, itemB: CMContent) => {
    // Swap their scheduled_at times
    if (!itemA.scheduled_at || !itemB.scheduled_at) return;
    await rescheduleContent(WORKSPACE, itemA.id, itemB.scheduled_at);
    await rescheduleContent(WORKSPACE, itemB.id, itemA.scheduled_at);
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      <div className="card" style={{ background: "var(--card-bg, #1e1e2e)", padding: "1rem", borderRadius: "8px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
          <h3 style={{ margin: 0 }}>📅 Schedule Timeline</h3>
          <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
            {scheduled.length} items scheduled
          </span>
        </div>
        {dates.length === 0 && (
          <p style={{ color: "var(--text-secondary)" }}>No scheduled content. Use Auto Schedule from the Inventory tab.</p>
        )}
        {dates.map((date) => {
          const dateItems = byDate[date].sort((a, b) => (a.scheduled_at || "").localeCompare(b.scheduled_at || ""));
          return (
            <div key={date} style={{ marginBottom: "1.25rem" }}>
              <h4 style={{ margin: "0 0 0.5rem 0", color: "var(--text-secondary)", fontSize: "0.85rem" }}>
                {new Date(date + "T00:00:00").toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" })}
              </h4>
              {dateItems.map((item, idx) => {
                const time = item.scheduled_at ? new Date(item.scheduled_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
                const account = accounts.find((a) => a.id === item.account_id);
                const isEditing = editingId === item.id;
                const canUpload = item.status === "scheduled";
                const typeIcon = item.type === "short" ? "📱" : "🎬";

                return (
                  <div
                    key={item.id}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "0.5rem",
                      padding: "0.5rem 0.75rem",
                      borderLeft: `3px solid ${STATUS_COLORS[item.status] || "#555"}`,
                      marginBottom: "2px",
                      borderRadius: "0 6px 6px 0",
                      background: isEditing ? "var(--accent-color, #3b82f6)11" : "var(--bg-color, #111)22",
                    }}
                  >
                    {/* Move up/down */}
                    {canUpload && (
                      <div style={{ display: "flex", flexDirection: "column", gap: "1px", fontSize: "0.65rem", lineHeight: 1 }}>
                        <button
                          onClick={() => idx > 0 && handleSwap(item, dateItems[idx - 1])}
                          disabled={idx === 0}
                          style={{ background: "none", border: "none", color: idx > 0 ? "var(--text-primary)" : "#555", cursor: idx > 0 ? "pointer" : "default", padding: "1px 3px", fontSize: "0.7rem" }}
                          title="Move earlier"
                        >&#9650;</button>
                        <button
                          onClick={() => idx < dateItems.length - 1 && handleSwap(item, dateItems[idx + 1])}
                          disabled={idx === dateItems.length - 1}
                          style={{ background: "none", border: "none", color: idx < dateItems.length - 1 ? "var(--text-primary)" : "#555", cursor: idx < dateItems.length - 1 ? "pointer" : "default", padding: "1px 3px", fontSize: "0.7rem" }}
                          title="Move later"
                        >&#9660;</button>
                      </div>
                    )}

                    {/* Time — click to edit */}
                    {isEditing ? (
                      <div style={{ display: "flex", gap: "4px", alignItems: "center" }}>
                        <input
                          type="datetime-local"
                          value={editDateTime}
                          onChange={(e) => setEditDateTime(e.target.value)}
                          style={{ ...inputStyle, width: "190px", fontSize: "0.8rem" }}
                        />
                        <button onClick={() => handleSaveTime(item.id)} style={{ background: "var(--accent-color, #3b82f6)", color: "#fff", border: "none", borderRadius: "4px", padding: "3px 8px", cursor: "pointer", fontSize: "0.75rem" }}>Set</button>
                        <button onClick={() => setEditingId(null)} style={{ background: "none", border: "1px solid #555", color: "#aaa", borderRadius: "4px", padding: "3px 6px", cursor: "pointer", fontSize: "0.75rem" }}>X</button>
                      </div>
                    ) : (
                      <span
                        onClick={() => canUpload && handleEditTime(item)}
                        style={{ fontWeight: 600, minWidth: "65px", cursor: canUpload ? "pointer" : "default", fontSize: "0.9rem" }}
                        title={canUpload ? "Click to change time" : ""}
                      >
                        {time}
                      </span>
                    )}

                    {/* Type icon */}
                    <span style={{ fontSize: "0.85rem" }}>{typeIcon}</span>

                    {/* Title */}
                    <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: "0.9rem" }}>
                      {item.file_name}
                    </span>

                    {/* Account */}
                    <span style={{ fontSize: "0.75rem", color: "var(--text-secondary)", maxWidth: "100px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {account?.name || "Unassigned"}
                    </span>

                    {/* Status badge */}
                    <span
                      style={{
                        fontSize: "0.7rem",
                        padding: "2px 6px",
                        borderRadius: "4px",
                        background: (STATUS_COLORS[item.status] || "#555") + "22",
                        color: STATUS_COLORS[item.status] || "#888",
                      }}
                    >
                      {item.status}
                    </span>

                    {/* Upload Now button */}
                    {canUpload && (
                      <button
                        onClick={() => handleUploadNow(item.id)}
                        style={{
                          background: "#22c55e22",
                          color: "#22c55e",
                          border: "1px solid #22c55e44",
                          borderRadius: "4px",
                          padding: "3px 8px",
                          cursor: "pointer",
                          fontSize: "0.7rem",
                          fontWeight: 600,
                          whiteSpace: "nowrap",
                        }}
                        title="Create upload job immediately"
                      >
                        Upload Now
                      </button>
                    )}

                    {/* Delete button */}
                    {confirmDeleteId === item.id ? (
                      <div style={{ display: "flex", gap: "3px" }}>
                        <button
                          onClick={() => { deleteContent(WORKSPACE, item.id); setConfirmDeleteId(null); }}
                          style={{ background: "#ef444422", color: "#ef4444", border: "1px solid #ef444444", borderRadius: "4px", padding: "2px 6px", cursor: "pointer", fontSize: "0.65rem", fontWeight: 600 }}
                        >Delete</button>
                        <button
                          onClick={() => setConfirmDeleteId(null)}
                          style={{ background: "none", border: "1px solid #555", color: "#aaa", borderRadius: "4px", padding: "2px 5px", cursor: "pointer", fontSize: "0.65rem" }}
                        >X</button>
                      </div>
                    ) : (
                      <button
                        onClick={() => setConfirmDeleteId(item.id)}
                        style={{ background: "none", border: "none", color: "#ef444488", cursor: "pointer", fontSize: "0.8rem", padding: "2px 3px" }}
                        title="Remove from schedule and delete file"
                      >&#128465;</button>
                    )}
                  </div>
                );
              })}
            </div>
          );
        })}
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

function formatNumber(n: number): string {
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
  if (n >= 1_000) return (n / 1_000).toFixed(1) + "K";
  return String(n);
}

function formatDuration(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

function AnalyticsView() {
  const { insights, channelAnalytics, content, getInsights, scrapeAnalytics, loadChannelAnalytics, isLoading } = useContentManagerStore();
  const [expandedCard, setExpandedCard] = useState<string | null>(null);

  useEffect(() => {
    loadChannelAnalytics(WORKSPACE);
  }, []);

  const metricCard = (label: string, value: string | number, color: string = "#fff", sub?: string) => (
    <div style={{ textAlign: "center", padding: "0.5rem" }}>
      <div style={{ fontSize: "1.4rem", fontWeight: 700, color }}>{value}</div>
      <div style={{ fontSize: "0.7rem", color: "var(--text-secondary)", marginTop: "2px" }}>{label}</div>
      {sub && <div style={{ fontSize: "0.65rem", color: "#888", marginTop: "1px" }}>{sub}</div>}
    </div>
  );

  const detailRow = (label: string, value: string | number, color: string = "#ccc") => (
    <div style={{ display: "flex", justifyContent: "space-between", padding: "0.3rem 0", borderBottom: "1px solid #ffffff08" }}>
      <span style={{ fontSize: "0.75rem", color: "#999" }}>{label}</span>
      <span style={{ fontSize: "0.75rem", fontWeight: 600, color }}>{value}</span>
    </div>
  );

  // Content allocation stats per channel
  const allocationMap: Record<string, { scheduled: number; uploaded: number; uploading: number }> = {};
  for (const item of content) {
    if (!item.account_id) continue;
    if (!allocationMap[item.account_id]) allocationMap[item.account_id] = { scheduled: 0, uploaded: 0, uploading: 0 };
    if (item.status === "scheduled") allocationMap[item.account_id].scheduled++;
    else if (item.status === "uploaded") allocationMap[item.account_id].uploaded++;
    else if (item.status === "uploading") allocationMap[item.account_id].uploading++;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {/* Action buttons */}
      <div style={{ display: "flex", gap: "0.5rem" }}>
        <ActionButton label="Scrape Analytics" icon="📡" onClick={() => scrapeAnalytics(WORKSPACE)} disabled={isLoading} />
        <ActionButton label="Generate Insights" icon="🧠" onClick={() => getInsights(WORKSPACE)} disabled={isLoading} accent />
      </div>

      {/* Channel Overview Cards */}
      <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
        {channelAnalytics.map((ch) => {
          const alloc = allocationMap[ch.account_id] || { scheduled: 0, uploaded: 0, uploading: 0 };
          const totalAlloc = alloc.scheduled + alloc.uploaded + alloc.uploading;
          const hasScrape = !!ch.scraped_at;
          const isExpanded = expandedCard === ch.account_id;

          return (
            <div
              key={ch.account_id}
              style={{
                flex: isExpanded ? "1 1 100%" : "1 1 340px",
                maxWidth: isExpanded ? "100%" : "480px",
                background: "var(--card-bg, #1e1e2e)",
                borderRadius: "10px",
                padding: "1rem",
                border: isExpanded ? "1px solid #8b5cf6" : "1px solid #333",
                cursor: "pointer",
                transition: "all 0.2s ease",
              }}
              onClick={() => setExpandedCard(isExpanded ? null : ch.account_id)}
            >
              {/* Channel header */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
                <div>
                  <div style={{ fontWeight: 700, fontSize: "0.95rem" }}>📺 {ch.account_name}</div>
                  {ch.channel_url && (
                    <div style={{ fontSize: "0.7rem", color: "#888", marginTop: "2px" }}>{ch.channel_url}</div>
                  )}
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                  {hasScrape ? (
                    <div style={{ fontSize: "0.6rem", color: "#10b981", background: "#10b98122", padding: "2px 6px", borderRadius: "4px" }}>
                      Last scraped: {new Date(ch.scraped_at!).toLocaleDateString()}
                    </div>
                  ) : (
                    <div style={{ fontSize: "0.6rem", color: "#f59e0b", background: "#f59e0b22", padding: "2px 6px", borderRadius: "4px" }}>
                      Not scraped yet
                    </div>
                  )}
                  <span style={{ fontSize: "0.7rem", color: "#666", transition: "transform 0.2s", transform: isExpanded ? "rotate(180deg)" : "rotate(0)" }}>▼</span>
                </div>
              </div>

              {/* Metrics grid */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: "0.25rem", marginBottom: "0.75rem", background: "#0005", borderRadius: "8px", padding: "0.5rem" }}>
                {metricCard("Subscribers", hasScrape ? formatNumber(ch.subscribers) : "—", "#8b5cf6")}
                {metricCard("Views (28d)", hasScrape ? formatNumber(ch.views_28d) : "—", "#3b82f6")}
                {metricCard("Watch Time", hasScrape ? `${(ch.watch_time_hours_28d || 0).toFixed(1)}h` : "—", "#10b981")}
                {metricCard("Avg Duration", hasScrape ? formatDuration(ch.avg_view_duration_seconds || 0) : "—", "#f59e0b")}
              </div>

              {/* Expanded: Advanced Metrics */}
              {isExpanded && hasScrape && (
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem", marginBottom: "0.75rem" }}>
                  {/* Overview section */}
                  <div style={{ background: "#0003", borderRadius: "8px", padding: "0.75rem" }}>
                    <div style={{ fontSize: "0.7rem", fontWeight: 700, color: "#8b5cf6", marginBottom: "0.5rem", textTransform: "uppercase", letterSpacing: "0.05em" }}>Overview</div>
                    {detailRow("Views", formatNumber(ch.views_28d), "#3b82f6")}
                    {detailRow("Engaged Views", formatNumber(ch.engaged_views_28d || 0), "#3b82f6")}
                    {detailRow("Watch Time (hours)", (ch.watch_time_hours_28d || 0).toFixed(1), "#10b981")}
                    {detailRow("Subscribers", formatNumber(ch.subscribers_28d || 0), "#8b5cf6")}
                    {detailRow("Avg View Duration", formatDuration(ch.avg_view_duration_seconds || 0), "#f59e0b")}
                    {detailRow("Avg % Viewed", `${(ch.avg_percentage_viewed_28d || 0).toFixed(1)}%`, "#f59e0b")}
                    {detailRow("Videos Added", String(ch.videos_added_28d || 0), "#ccc")}
                  </div>

                  {/* Reach section */}
                  <div style={{ background: "#0003", borderRadius: "8px", padding: "0.75rem" }}>
                    <div style={{ fontSize: "0.7rem", fontWeight: 700, color: "#3b82f6", marginBottom: "0.5rem", textTransform: "uppercase", letterSpacing: "0.05em" }}>Reach</div>
                    {detailRow("Impressions", formatNumber(ch.impressions_28d || 0), "#3b82f6")}
                    {detailRow("Impressions CTR", `${(ch.ctr_28d || 0).toFixed(1)}%`, "#10b981")}
                    {detailRow("Stayed to Watch", `${(ch.stayed_to_watch_28d || 0).toFixed(1)}%`, "#10b981")}
                    {detailRow("Unique Viewers", formatNumber(ch.unique_viewers_28d || 0), "#8b5cf6")}
                    {detailRow("Avg Views/Viewer", (ch.avg_views_per_viewer_28d || 0).toFixed(1), "#f59e0b")}
                    {detailRow("New Viewers", formatNumber(ch.new_viewers_28d || 0), "#10b981")}
                    {detailRow("Returning Viewers", formatNumber(ch.returning_viewers_28d || 0), "#f59e0b")}
                    {detailRow("Casual Viewers", formatNumber(ch.casual_viewers_28d || 0), "#ccc")}
                    {detailRow("Regular Viewers", formatNumber(ch.regular_viewers_28d || 0), "#ccc")}
                  </div>
                </div>
              )}

              {isExpanded && !hasScrape && (
                <div style={{ padding: "0.75rem", background: "#0003", borderRadius: "8px", marginBottom: "0.75rem", textAlign: "center" }}>
                  <span style={{ fontSize: "0.8rem", color: "#888" }}>Click "Scrape Analytics" to fetch advanced metrics</span>
                </div>
              )}

              {/* Content allocation */}
              <div style={{ marginBottom: "0.5rem" }}>
                <div style={{ fontSize: "0.75rem", fontWeight: 600, marginBottom: "0.35rem", color: "#aaa" }}>Content Allocation</div>
                <div style={{ display: "flex", gap: "0.5rem", fontSize: "0.75rem" }}>
                  <span style={{ color: "#f59e0b" }}>📅 {alloc.scheduled} scheduled</span>
                  <span style={{ color: "#8b5cf6" }}>📤 {alloc.uploading} uploading</span>
                  <span style={{ color: "#10b981" }}>✅ {alloc.uploaded} uploaded</span>
                </div>
                {totalAlloc === 0 && (
                  <div style={{ fontSize: "0.7rem", color: "#ef4444", marginTop: "4px" }}>
                    ⚠ No content allocated to this channel
                  </div>
                )}
              </div>

              {/* Top topics */}
              {ch.top_topics && ch.top_topics.length > 0 && (
                <div>
                  <div style={{ fontSize: "0.75rem", fontWeight: 600, marginBottom: "0.25rem", color: "#aaa" }}>Top Topics</div>
                  <div style={{ display: "flex", gap: "4px", flexWrap: "wrap" }}>
                    {ch.top_topics.map((t, i) => (
                      <span key={i} style={{ fontSize: "0.65rem", background: "#3b82f622", color: "#3b82f6", padding: "2px 6px", borderRadius: "4px" }}>{t}</span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {channelAnalytics.length === 0 && (
        <div style={{ background: "var(--card-bg, #1e1e2e)", padding: "1.5rem", borderRadius: "8px", textAlign: "center" }}>
          <p style={{ color: "var(--text-secondary)", margin: 0 }}>No channels connected. Add accounts in the Accounts tab.</p>
        </div>
      )}

      {/* Insights Section */}
      {insights.length > 0 && (
        <div>
          <div style={{ fontSize: "0.85rem", fontWeight: 700, marginBottom: "0.5rem", color: "#aaa" }}>🧠 AI Insights</div>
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
        </div>
      )}
    </div>
  );
}


function AccountsView() {
  const { accounts, addAccount, deleteAccount, updateAccount, updateScheduleRules } = useContentManagerStore();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [editUrl, setEditUrl] = useState("");
  const [editDescAppend, setEditDescAppend] = useState("");
  const [editMaxLongs, setEditMaxLongs] = useState("");
  const [editMaxShorts, setEditMaxShorts] = useState("");

  const handleEdit = (account: CMAccount) => {
    setEditingId(account.id);
    setEditName(account.name);
    setEditUrl(account.channel_url || "");
    setEditDescAppend(account.description_append || "");
    setEditMaxLongs(account.schedule_rules?.max_longs_per_day?.toString() || "");
    setEditMaxShorts(account.schedule_rules?.max_shorts_per_day?.toString() || "");
  };

  const handleSave = async () => {
    if (!editingId) return;
    await updateAccount(WORKSPACE, editingId, {
      name: editName,
      'channel-url': editUrl,
      'description-append': editDescAppend,
    });
    
    // Update schedule rules separately
    if (editMaxLongs || editMaxShorts) {
      const rulesFields: Record<string, string> = {};
      if (editMaxLongs) rulesFields['max-longs-per-day'] = editMaxLongs;
      if (editMaxShorts) rulesFields['max-shorts-per-day'] = editMaxShorts;
      await updateScheduleRules(WORKSPACE, editingId, rulesFields);
    }
    
    setEditingId(null);
  };

  const handleCancel = () => {
    setEditingId(null);
    setEditName("");
    setEditUrl("");
    setEditDescAppend("");
    setEditMaxLongs("");
    setEditMaxShorts("");
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {/* Add new account */}
      <div className="card" style={{ background: "var(--card-bg, #1e1e2e)", padding: "1rem", borderRadius: "8px" }}>
        <h3 style={{ margin: "0 0 0.75rem 0" }}>Add New Account</h3>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
          <input
            type="text"
            placeholder="Channel name"
            id="new-account-name"
            style={inputStyle}
          />
          <input
            type="url"
            placeholder="Channel URL (optional)"
            id="new-account-url"
            style={inputStyle}
          />
          <ActionButton
            label="Add Account"
            icon="➕"
            onClick={() => {
              const name = (document.getElementById("new-account-name") as HTMLInputElement)?.value;
              const url = (document.getElementById("new-account-url") as HTMLInputElement)?.value;
              if (name) {
                addAccount(WORKSPACE, name, url);
                (document.getElementById("new-account-name") as HTMLInputElement).value = "";
                (document.getElementById("new-account-url") as HTMLInputElement).value = "";
              }
            }}
          />
        </div>
      </div>

      {/* Accounts list */}
      {accounts.map((account) => (
        <div key={account.id} className="card" style={{ background: "var(--card-bg, #1e1e2e)", padding: "1rem", borderRadius: "8px" }}>
          {editingId === account.id ? (
            // Edit mode
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                <input
                  type="text"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  placeholder="Channel name"
                  style={inputStyle}
                />
                <input
                  type="url"
                  value={editUrl}
                  onChange={(e) => setEditUrl(e.target.value)}
                  placeholder="Channel URL"
                  style={inputStyle}
                />
              </div>
              
              <div>
                <label style={{ fontSize: "0.7rem", color: "var(--text-secondary)", display: "block", marginBottom: "0.25rem" }}>
                  Description Footer (appended to all uploads for this account)
                </label>
                <textarea
                  value={editDescAppend}
                  onChange={(e) => setEditDescAppend(e.target.value)}
                  placeholder="Example:&#10;Discord: https://discord.gg/yourserver&#10;Twitter: https://twitter.com/yourhandle&#10;&#10;Send me stuff!&#123;address&#125;&#10;&#10;#shorts #funny #react"
                  rows={6}
                  style={{
                    ...inputStyle,
                    width: "100%",
                    resize: "vertical",
                    fontFamily: "monospace",
                    fontSize: "0.8rem",
                  }}
                />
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
                <div style={{ flex: 1 }} />
                <ActionButton label="Save" icon="💾" onClick={handleSave} accent />
                <ActionButton label="Cancel" icon="❌" onClick={handleCancel} />
              </div>
            </div>
          ) : (
            // View mode
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "0.5rem" }}>
                <div>
                  <h4 style={{ margin: 0, display: "flex", alignItems: "center", gap: "0.5rem" }}>
                    {account.name}
                    <span style={{
                      padding: "2px 8px", borderRadius: "4px", fontSize: "0.65rem",
                      background: account.status === "connected" ? "#10b98122" : "#6b728022",
                      color: account.status === "connected" ? "#10b981" : "#6b7280",
                    }}>
                      {account.status}
                    </span>
                  </h4>
                  {account.channel_url && (
                    <a href={account.channel_url} target="_blank" rel="noopener noreferrer" style={{
                      fontSize: "0.8rem", color: "var(--accent-color, #3b82f6)",
                    }}>{account.channel_url}</a>
                  )}
                </div>
                <div style={{ display: "flex", gap: "0.5rem" }}>
                  <ActionButton label="Edit" icon="✏️" onClick={() => handleEdit(account)} />
                  <ActionButton label="Delete" icon="🗑️" onClick={() => deleteAccount(WORKSPACE, account.id)} />
                </div>
              </div>

              {account.description_append && (
                <div style={{ marginTop: "0.5rem" }}>
                  <label style={{ fontSize: "0.7rem", color: "var(--text-secondary)", display: "block", marginBottom: "0.25rem" }}>
                    Description Footer Preview:
                  </label>
                  <div style={{
                    padding: "0.5rem",
                    background: "var(--bg-color, #111)",
                    borderRadius: "4px",
                    fontSize: "0.8rem",
                    whiteSpace: "pre-wrap",
                    fontFamily: "monospace",
                  }}>{account.description_append}</div>
                </div>
              )}

              <div style={{ marginTop: "0.5rem", fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                Daily caps: {account.schedule_rules?.max_longs_per_day || 0} longs, {account.schedule_rules?.max_shorts_per_day || 0} shorts
              </div>
            </div>
          )}
        </div>
      ))}
      
      {accounts.length === 0 && (
        <div style={{ textAlign: "center", color: "var(--text-secondary)", padding: "2rem" }}>
          <p>No accounts yet. Add your first YouTube channel above.</p>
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
