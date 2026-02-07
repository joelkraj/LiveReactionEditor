import { listen } from "@tauri-apps/api/event";
import { getCurrentWindow } from "@tauri-apps/api/window";

// Enable dragging via drag handle
const dragHandle = document.getElementById("drag-handle");
if (dragHandle) {
    dragHandle.addEventListener("mousedown", async () => {
        try {
            await getCurrentWindow().startDragging();
        } catch (e) {
            console.error("Failed to start dragging:", e);
        }
    });
}

interface ChatMessage {
    username: string;
    text: string;
    color: string;
}

interface SettingsPayload {
    opacity: number;
}

const container = document.getElementById('chat-container')!;
const MAX_MESSAGES = 15;

// Listen for settings changes
listen<SettingsPayload>("settings-changed", (event) => {
    const opacity = event.payload.opacity / 100;
    document.body.style.opacity = opacity.toString();
});

function addMessage(msg: ChatMessage) {
    const div = document.createElement('div');
    div.className = 'chat-message';
    div.style.setProperty('--username-color', msg.color);
    div.innerHTML = `
    <span class="username">${msg.username}:</span>
    <span class="text">${msg.text}</span>
  `;
    container.appendChild(div);

    // Remove old messages
    while (container.children.length > MAX_MESSAGES) {
        container.removeChild(container.children[0]);
    }
}

// Connect to Python WebSocket
function connect() {
    const ws = new WebSocket('ws://localhost:8765');

    ws.onopen = () => {
        console.log('Connected to chat server');
    };

    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            if (data.type === 'chat') {
                addMessage({
                    username: data.username || 'chatter',
                    text: data.message || data.text,
                    color: data.color || '#ff7b7b',
                });
            }
        } catch (e) {
            console.error('Failed to parse message:', e);
        }
    };

    ws.onclose = () => {
        console.log('Disconnected, reconnecting in 3s...');
        setTimeout(connect, 3000);
    };

    ws.onerror = (error) => {
        console.error('WebSocket error:', error);
    };
}

connect();
