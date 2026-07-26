const matchmakingView = {
    render(parent) {
        console.log('[MM] Rendering panel');
        const panel = utils.createEl('div', 'matchmaking-panel');
        const btn = utils.createEl('button', 'matchmaking-btn', 'Quick Play');
        
        btn.onclick = async () => {
            console.log('[MM] Joining queue');
            btn.disabled = true;
            btn.textContent = 'Searching...';
            try {
                await utils.api('/matchmaking/queue', 'POST', {});
                this.pollStatus(btn);
            } catch(e) {
                btn.disabled = false;
                btn.textContent = 'Quick Play';
                alert(e.message);
            }
        };
        
        panel.appendChild(btn);
        const leaveBtn = utils.createEl('button', 'matchmaking-btn', 'Leave Queue');
        leaveBtn.style.display = 'none';
        leaveBtn.onclick = async () => {
            try {
                await utils.api('/matchmaking/leave', 'POST', {});
                btn.disabled = false;
                btn.textContent = 'Quick Play';
                leaveBtn.style.display = 'none';
                clearInterval(this._pollInterval);
            } catch(e) { alert(e.message); }
        };
        panel.appendChild(leaveBtn);
        parent.appendChild(panel);
    },

    async pollStatus(btn) {
        const interval = setInterval(async () => {
            try {
                const res = await utils.api('/matchmaking/status');
                if (!res.in_queue) {
                    clearInterval(interval);
                    btn.disabled = false;
                    btn.textContent = 'Quick Play';
                } else {
                    btn.textContent = `In Queue... Position: ${res.position}`;
                }
                leaveBtn.style.display = 'block';
            } catch(e) { clearInterval(interval); }
        }, 2000);
    }
};