const lobbyView = {
    renderDashboardPanel(parent) {
        console.log('[LOBBY] Rendering Create Panel');
        const panel = utils.createEl('div', 'lobby-panel');
        panel.appendChild(utils.createEl('h2', 'lobby-panel-title', 'Create Room'));
        const nameInput = utils.createEl('input', 'landing-input', null, {id: 'lobby_name', placeholder: 'Room Name'});
        const maxInput = utils.createEl('input', 'landing-input', null, {id: 'lobby_max', placeholder: 'Max Players (4-12)', type: 'number', value: 8});
        const privateCheck = utils.createEl('input', null, null, {id: 'lobby_private', type: 'checkbox'});
        privateCheck.style.marginRight = '10px';
        const privateLabel = utils.createEl('label', null, ' Private');
        panel.appendChild(nameInput);
        const createBtn = utils.createEl('button', 'lobby-btn-create', 'Create');
        createBtn.onclick = async () => {
            try {
                const res = await utils.api('/lobby/create', 'POST', { name: nameInput.value, max_players: parseInt(maxInput.value) || 8,is_private: privateCheck.checked });
                if (res) mainRouter.navigate(`/room/${res.code}`);
            } catch (e) { alert(e.message); }
        };
        panel.appendChild(createBtn);
        parent.appendChild(panel);
    },

    async renderRoomList(parent) {
        console.log('[LOBBY] Rendering Room List');
        if (this._refreshInterval) clearInterval(this._refreshInterval);
        this._refreshInterval = setInterval(async () => {}, 5000);
        const panel = utils.createEl('div', 'lobby-panel');
        panel.appendChild(utils.createEl('h2', 'lobby-panel-title', 'Active Rooms'));
        try {
            const rooms = await utils.api('/lobby/rooms');
            if (rooms && rooms.length > 0) {
                rooms.forEach(r => {
                    const card = utils.createEl('div', 'lobby-room-card');
                    const info = utils.createEl('div');
                    info.appendChild(utils.createEl('div', null, r.name || 'Unnamed'));
                    info.appendChild(utils.createEl('div', 'chat-message-user', `${r.players.length}/${r.max_players} players`));
                    const btn = utils.createEl('button', 'lobby-btn-create', 'Join');
                    btn.onclick = async () => {
                        try {
                            await utils.api(`/lobby/join/${r.code}`, 'POST', {});
                            mainRouter.navigate(`/room/${r.code}`);
                        } catch(e) { alert(e.message); }
                    };
                    card.appendChild(info);
                    card.appendChild(btn);
                    panel.appendChild(card);
                });
            } else {
                panel.appendChild(utils.createEl('p', null, 'No active rooms. Create one!'));
            }
        } catch (e) {
            panel.appendChild(utils.createEl('p', null, 'Error loading rooms.'));
        }
        parent.appendChild(panel);
    }
};

const roomView = {
    code: null,
    intervalId: null,

    async render(app, code) {
        console.log(`[ROOM] Rendering room ${code}`);
        this.code = code;
        app.innerHTML = '';
        const container = utils.createEl('div', 'main-container');
        container.appendChild(utils.createEl('h1', 'room-header', `Room: ${code}`));
        const playerGrid = utils.createEl('div', 'room-player-grid', null, {id: 'room_players'});
        container.appendChild(playerGrid);
        await this.fetchState();
        if (this.intervalId) clearInterval(this.intervalId);
        this.intervalId = setInterval(() => this.fetchState(), 3000);
        app.appendChild(container);
    },

    async fetchState() {
        try {
            const res = await utils.api(`/lobby/room/${this.code}`);
            if (!res) return;
            const grid = document.getElementById('room_players');
            if (!grid) return;
            grid.innerHTML = '';
            console.log('[ROOM] Players:', res.players);
            res.players.forEach(p => {
                const card = utils.createEl('div', 'room-player-card');
                card.appendChild(utils.createEl('h3', null, p.display_name));
                card.appendChild(utils.createEl('p', 'chat-message-user', p.is_host ? 'Host' : 'Player'));
                card.appendChild(utils.createEl('p', null, p.ready ? '✅ Ready' : '⏳ Not Ready'));
                grid.appendChild(card);
            });
            if (res.status === 'playing' && res.current_game_id) {
                console.log('[ROOM] Game started! Redirecting...');
                clearInterval(this.intervalId);
                mainRouter.navigate(`/game/${res.current_game_id}`);
                return;
            }
            const currentUser = JSON.parse(localStorage.getItem('mafia_user'));
            const isHost = res.host_id === currentUser.id;
            const myData = res.players.find(p => p.user_id === currentUser.id);
            const actionsDiv = utils.createEl('div', null, null, {style: 'margin-top: 20px; display: flex; gap: 10px;'});
            const readyBtn = utils.createEl('button', 'lobby-btn-create', myData?.ready ? 'Not Ready' : 'Ready Up');
            readyBtn.onclick = async () => {
                await utils.api(`/lobby/${res.id}/ready`, 'POST', {ready: !myData?.ready});
                this.fetchState();
            };
            actionsDiv.appendChild(readyBtn);

            const leaveBtn = utils.createEl('button', 'lobby-btn-create', 'Leave Room', {style: 'background: #555;'});
            leaveBtn.onclick = async () => {
                await utils.api(`/lobby/leave/${this.code}`, 'POST', {});
                clearInterval(this.intervalId);
                mainRouter.navigate('/dashboard');
            };
            actionsDiv.appendChild(leaveBtn);

            if (isHost) {
                const botBtn = utils.createEl('button', 'lobby-btn-create', 'Add Bot', {style: 'background: #555;'});
                botBtn.onclick = async () => {
                    await utils.api(`/lobby/${res.id}/bots`, 'POST', {count: 1});
                };
                actionsDiv.appendChild(botBtn);

                const kickSelect = utils.createEl('select', 'game-select');
                res.players.forEach(p => {
                    if (p.user_id !== currentUser.id) {
                        kickSelect.appendChild(utils.createEl('option', null, p.display_name, {value: p.user_id}));
                    }
                });

                const kickBtn = utils.createEl('button', 'lobby-btn-create', 'Kick', {style: 'background: #e74c3c;'});
                kickBtn.onclick = async () => {
                    const target = parseInt(kickSelect.value);
                    if (target) {
                        await utils.api(`/lobby/${res.id}/kick`, 'POST', {user_id: target});
                        this.fetchState();
                    }
                };
                actionsDiv.appendChild(kickSelect);
                actionsDiv.appendChild(kickBtn);

                const startBtn = utils.createEl('button', 'room-btn-start', 'Start Game');
                startBtn.onclick = async () => {
                    try {
                        const gameRes = await utils.api(`/game/room/${res.id}/start`, 'POST', {});
                        if (gameRes) {
                            clearInterval(this.intervalId);
                            mainRouter.navigate(`/game/${gameRes.game_id}`);
                        }
                    } catch(e) { alert(e.message); }
                };
                actionsDiv.appendChild(startBtn);

                const closeBtn = utils.createEl('button', 'lobby-btn-create', 'Close Room', {style: 'background: #e74c3c;'});
                closeBtn.onclick = async () => {
                    await utils.api(`/lobby/${res.id}/close`, 'POST', {});
                    clearInterval(this.intervalId);
                    mainRouter.navigate('/dashboard');
                };
                actionsDiv.appendChild(closeBtn);
                const configBtn = utils.createEl('button', 'lobby-btn-create', 'Config', {style: 'background: #3498db;'});
                configBtn.onclick = () => {
                    const modal = utils.createEl('div', 'modal-overlay');
                    const box = utils.createEl('div', 'modal-box');
                    const title = utils.createEl('h2', 'modal-title', 'Update Room Config');
                    box.appendChild(title);
                    const maxInput = utils.createEl('input', 'landing-input', null, {type: 'number', value: res.max_players, placeholder: 'Max Players'});
                    const modeSelect = utils.createEl('select', 'landing-input');
                    ['classic', 'custom'].forEach(m => modeSelect.appendChild(utils.createEl('option', null, m, {value: m})));
                    modeSelect.value = res.mode;
                    const voiceCheck = utils.createEl('input', null, null, {type: 'checkbox'});
                    voiceCheck.checked = res.voice_enabled;
                    const voiceLabel = utils.createEl('label', null, ' Voice Enabled');
                    box.appendChild(maxInput);
                    box.appendChild(modeSelect);
                    box.appendChild(voiceCheck);
                    box.appendChild(voiceLabel);
                    const saveBtn = utils.createEl('button', 'lobby-btn-create', 'Save');
                    saveBtn.onclick = async () => {
                        await utils.api(`/lobby/${res.id}/config`, 'PUT', {
                            max_players: parseInt(maxInput.value),
                            mode: modeSelect.value,
                            voice_enabled: voiceCheck.checked
                        });
                        document.body.removeChild(modal);
                        this.fetchState();
                    };
                    box.appendChild(saveBtn);
                    const closeBtn = utils.createEl('button', 'lobby-btn-create', 'Close', {style: 'background: #555;'});
                    closeBtn.onclick = () => document.body.removeChild(modal);
                    box.appendChild(closeBtn);
                    modal.appendChild(box);
                    document.body.appendChild(modal);
                };
                actionsDiv.appendChild(configBtn);
            }
            container.appendChild(actionsDiv);
        } catch (e) {
            console.error('[ROOM] Error fetching state', e);
        }
    }
};