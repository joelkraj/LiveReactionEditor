export default function DashboardView() {
    return (
        <div className="dashboard-view">
            {/* Plan Overview */}
            <div className="card">
                <h2 className="card-title">Current Plan: Starter ($9/mo)</h2>
                <button className="btn btn-secondary" style={{ marginTop: "0.5rem" }}>
                    Upgrade
                </button>
            </div>

            {/* Usage Cards */}
            <div className="grid-2">
                <div className="card">
                    <h3 className="card-title">Live Chat Hours</h3>
                    <div style={{ fontSize: "2rem", fontWeight: "700", marginBottom: "0.5rem" }}>
                        8.5 / 15
                    </div>
                    <div className="progress-bar">
                        <div className="progress-fill" style={{ width: "57%" }} />
                    </div>
                </div>
                <div className="card">
                    <h3 className="card-title">Editor Exports</h3>
                    <div style={{ fontSize: "2rem", fontWeight: "700", marginBottom: "0.5rem" }}>
                        4 / ∞
                    </div>
                    <div className="progress-bar">
                        <div className="progress-fill" style={{ width: "100%" }} />
                    </div>
                </div>
            </div>

            {/* Recent Sessions */}
            <div className="card">
                <h2 className="card-title">Recent Sessions</h2>
                <ul style={{ listStyle: "none", padding: 0 }}>
                    <li
                        style={{
                            display: "flex",
                            justifyContent: "space-between",
                            padding: "0.75rem 0",
                            borderBottom: "1px solid var(--border-color)",
                        }}
                    >
                        <span>Jan 30 - Horror Movie Reaction</span>
                        <span style={{ color: "var(--text-secondary)" }}>1.2 hrs</span>
                    </li>
                    <li
                        style={{
                            display: "flex",
                            justifyContent: "space-between",
                            padding: "0.75rem 0",
                            borderBottom: "1px solid var(--border-color)",
                        }}
                    >
                        <span>Jan 28 - Gaming Stream</span>
                        <span style={{ color: "var(--text-secondary)" }}>2.5 hrs</span>
                    </li>
                    <li
                        style={{
                            display: "flex",
                            justifyContent: "space-between",
                            padding: "0.75rem 0",
                        }}
                    >
                        <span>Jan 25 - Podcast React</span>
                        <span style={{ color: "var(--text-secondary)" }}>0.8 hrs</span>
                    </li>
                </ul>
            </div>

            {/* Recent Exports */}
            <div className="card">
                <h2 className="card-title">Recent Exports</h2>
                <ul style={{ listStyle: "none", padding: 0 }}>
                    <li
                        style={{
                            display: "flex",
                            justifyContent: "space-between",
                            padding: "0.75rem 0",
                            borderBottom: "1px solid var(--border-color)",
                        }}
                    >
                        <span>horror_reaction_edited.mp4</span>
                        <span style={{ color: "var(--text-secondary)" }}>45:20 • Jan 30</span>
                    </li>
                    <li
                        style={{
                            display: "flex",
                            justifyContent: "space-between",
                            padding: "0.75rem 0",
                        }}
                    >
                        <span>gaming_highlights.mp4</span>
                        <span style={{ color: "var(--text-secondary)" }}>32:15 • Jan 28</span>
                    </li>
                </ul>
            </div>
        </div>
    );
}
