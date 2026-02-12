import { useState } from "react";
import LiveView from "./views/LiveView";
import EditorView from "./views/EditorView";
import DashboardView from "./views/DashboardView";
import ShortsFactoryView from "./views/ShortsFactoryView";
import SettingsView from "./views/SettingsView";
import "./App.css";

type TabId = "live" | "editor" | "shorts_factory" | "dashboard" | "settings";

function App() {
  const [activeTab, setActiveTab] = useState<TabId>("live");

  const tabs: { id: TabId; label: string; icon: string }[] = [
    { id: "live", label: "Live Chat", icon: "🎙️" },
    { id: "editor", label: "Video Editor", icon: "🎬" },
    { id: "shorts_factory", label: "Shorts Factory", icon: "📱" },
    { id: "dashboard", label: "Dashboard", icon: "📊" },
    { id: "settings", label: "Settings", icon: "⚙️" },
  ];

  return (
    <div className="app">
      <nav className="tab-bar">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            className={`tab-button ${activeTab === tab.id ? "active" : ""}`}
            onClick={() => setActiveTab(tab.id)}
          >
            <span className="tab-icon">{tab.icon}</span>
            <span className="tab-label">{tab.label}</span>
          </button>
        ))}
      </nav>

      <main className="main-content">
        {activeTab === "live" && <LiveView />}
        {activeTab === "editor" && <EditorView />}
        {activeTab === "shorts_factory" && <ShortsFactoryView />}
        {activeTab === "dashboard" && <DashboardView />}
        {activeTab === "settings" && <SettingsView />}
      </main>
    </div>
  );
}

export default App;
