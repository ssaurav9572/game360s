const utils = {
    createEl(tag, className, text, attributes) {
        const el = document.createElement(tag);
        if (className) el.className = className;
        if (text) el.textContent = text;
        if (attributes) {
            for (const key in attributes) {
                el.setAttribute(key, attributes[key]);
            }
        }
        return el;
    },

    async api(path, method = 'GET', body = null) {
        console.log(`[API] ${method} ${path}`, body);
        const token = localStorage.getItem('mafia_token');
        const options = {
            method,
            headers: {
                'Content-Type': 'application/json',
                'Authorization': token ? `Bearer ${token}` : ''
            }
        };
        if (body) options.body = JSON.stringify(body);

        try {
            const res = await fetch(`${CONFIG.API_URL}${path}`, options);
            if (res.status === 401) {
                console.error('[API] 401 Unauthorized - Redirecting to login');
                localStorage.removeItem('mafia_token');
                mainRouter.navigate('/');
                return null;
            }
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'API Error');
            console.log(`[API] Response ${path}:`, data);
            return data;
        } catch (err) {
            console.error(`[API] Error ${path}:`, err);
            throw err;
        }
    },

        showModal(title, message) {
        const overlay = document.createElement('div');
        overlay.className = 'modal-overlay';
        const box = document.createElement('div');
        box.className = 'modal-box';
        const h2 = document.createElement('h2');
        h2.className = 'modal-title';
        h2.textContent = title;
        const p = document.createElement('p');
        p.textContent = message;
        const close = document.createElement('button');
        close.className = 'modal-close';
        close.textContent = 'OK';
        close.onclick = () => document.body.removeChild(overlay);
        box.appendChild(h2);
        box.appendChild(p);
        box.appendChild(close);
        overlay.appendChild(box);
        document.body.appendChild(overlay);
    },

    wsManager: {
        socket: null,
        connect(path, onMessageHandler) {
            const token = localStorage.getItem('mafia_token');
            if (!token) {
                console.error('[WS] No token found for WebSocket');
                return;
            }
            const fullUrl = `${CONFIG.WS_URL}${path}?token=${token}`;
            console.log(`[WS] Connecting to ${fullUrl}`);
            
            this.socket = new WebSocket(fullUrl);
            
            this.socket.onopen = () => console.log(`[WS] Connected to ${path}`);
            this.socket.onmessage = (e) => {
                const data = JSON.parse(e.data);
                console.log(`[WS] Message received from ${path}:`, data);
                onMessageHandler(data);
            };
            this.socket.onclose = (e) => console.log(`[WS] Disconnected from ${path}`, e.code);
            this.socket.onerror = (e) => console.error(`[WS] Error on ${path}:`, e);
        },
        send(data) {
            if (this.socket && this.socket.readyState === WebSocket.OPEN) {
                this.socket.send(JSON.stringify(data));
                console.log('[WS] Sent:', data);
            } else {
                console.error('[WS] Socket not open. Cannot send:', data);
            }
        }
    }
};