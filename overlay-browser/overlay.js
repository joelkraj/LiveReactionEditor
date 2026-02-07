/**
 * LiveReactionEditor Chat Overlay
 * WebSocket client for OBS Browser Source
 */

class ChatOverlay {
    constructor(options = {}) {
        this.wsUrl = options.wsUrl || 'ws://localhost:8765';
        this.maxMessages = options.maxMessages || 15;
        this.messageFadeTime = options.messageFadeTime || 30000; // 30 seconds
        
        this.container = document.getElementById('chat-container');
        this.statusEl = document.getElementById('status');
        this.messages = [];
        this.ws = null;
        this.reconnectDelay = 1000;
        this.maxReconnectDelay = 30000;
        
        this.connect();
    }
    
    connect() {
        this.setStatus('connecting', 'Connecting...');
        
        try {
            this.ws = new WebSocket(this.wsUrl);
            
            this.ws.onopen = () => {
                console.log('[Chat] Connected to', this.wsUrl);
                this.setStatus('connected', 'Connected');
                this.reconnectDelay = 1000; // Reset delay on success
            };
            
            this.ws.onclose = () => {
                console.log(`[Chat] Disconnected, retry in ${this.reconnectDelay}ms`);
                this.setStatus('disconnected', 'Reconnecting...');
                setTimeout(() => this.connect(), this.reconnectDelay);
                this.reconnectDelay = Math.min(
                    this.reconnectDelay * 2,
                    this.maxReconnectDelay
                );
            };
            
            this.ws.onerror = (err) => {
                console.error('[Chat] Error:', err);
                this.ws.close();
            };
            
            this.ws.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    this.handleMessage(data);
                } catch (e) {
                    console.error('[Chat] Parse error:', e);
                }
            };
        } catch (e) {
            console.error('[Chat] Connection error:', e);
            setTimeout(() => this.connect(), this.reconnectDelay);
        }
    }
    
    handleMessage(data) {
        switch (data.type) {
            case 'connected':
                console.log('[Chat] Server message:', data.message);
                break;
                
            case 'chat':
                this.addChatMessage(data);
                break;
                
            case 'pong':
                // Heartbeat response
                break;
                
            case 'clear':
                this.clearMessages();
                break;
                
            default:
                console.log('[Chat] Unknown message type:', data.type);
        }
    }
    
    addChatMessage(data) {
        const { username, text, color } = data;
        
        // Create message element
        const messageEl = document.createElement('div');
        messageEl.className = 'chat-line';
        
        // Check if emote-only (simple heuristic)
        if (text.length <= 10 && /^[A-Z]+$/.test(text)) {
            messageEl.classList.add('emote-only');
        }
        
        // Username
        const usernameEl = document.createElement('span');
        usernameEl.className = 'username';
        usernameEl.style.color = color || '#FFFFFF';
        usernameEl.textContent = username + ':';
        
        // Message text
        const textEl = document.createElement('span');
        textEl.className = 'message';
        textEl.textContent = text;
        
        messageEl.appendChild(usernameEl);
        messageEl.appendChild(textEl);
        
        // Add to container
        this.container.appendChild(messageEl);
        this.messages.push({
            element: messageEl,
            timestamp: Date.now()
        });
        
        // Remove old messages
        this.pruneMessages();
        
        // Schedule fade out
        setTimeout(() => {
            messageEl.classList.add('fading');
            setTimeout(() => {
                if (messageEl.parentNode) {
                    messageEl.remove();
                }
                this.messages = this.messages.filter(m => m.element !== messageEl);
            }, 500);
        }, this.messageFadeTime);
    }
    
    pruneMessages() {
        while (this.messages.length > this.maxMessages) {
            const oldest = this.messages.shift();
            if (oldest.element.parentNode) {
                oldest.element.classList.add('fading');
                setTimeout(() => oldest.element.remove(), 500);
            }
        }
    }
    
    clearMessages() {
        this.messages.forEach(m => {
            if (m.element.parentNode) {
                m.element.remove();
            }
        });
        this.messages = [];
    }
    
    setStatus(status, text) {
        this.statusEl.className = status;
        this.statusEl.textContent = text;
    }
}

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    // Parse URL parameters for configuration
    const params = new URLSearchParams(window.location.search);
    
    const options = {
        wsUrl: params.get('ws') || 'ws://localhost:8765',
        maxMessages: parseInt(params.get('max')) || 15,
        messageFadeTime: parseInt(params.get('fade')) || 30000
    };
    
    console.log('[Chat] Initializing with options:', options);
    
    window.chatOverlay = new ChatOverlay(options);
});
