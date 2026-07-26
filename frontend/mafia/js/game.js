const gameView = {
    gameId: null,
    state: null,

    async render(app, gameId) {
        console.log(`[GAME] Rendering game ${gameId}`);
        this.gameId = gameId;
        app.innerHTML = '';
        
        const container = utils.createEl('div', 'game-container');
        
        // Header
        const header = utils.createEl('div', 'game-header');
        header.appendChild(utils.createEl('div', null, `Game ID: ${gameId}`));
        const phaseInd = utils.createEl('div', 'game-phase-indicator', 'Loading...', {id: 'game_phase'});
        header.appendChild(phaseInd);
        container.appendChild(header);

        // Main Area
        const main = utils.createEl('div', 'game-main');
        
        // Video Area
        const videoArea = utils.createEl('div', 'game-video-area', null, {id: 'game_video_area'});
        main.appendChild(videoArea);
        
        // Sidebar (Chat)
        const sidebar = utils.createEl('div', 'game-sidebar', null, {id: 'game_sidebar'});
        main.appendChild(sidebar);
        
        container.appendChild(main);

        // Actions Footer
        const actions = utils.createEl('div', 'game-actions', null, {id: 'game_actions'});
        container.appendChild(actions);
        app.appendChild(container);
        // Initialize components
        chatView.init(sidebar, initialState.room_id);
        // Fetch initial state to get room_id for WebRTC
        const initialState = await utils.api(`/game/${gameId}/state`);
        if (initialState) {
            this.state = initialState;
            this.updateUI();
            webrtcManager.init(videoArea, initialState.room_id);
        }
        // Connect WS
        utils.wsManager.connect(`/ws/game/${gameId}`, (msg) => this.handleMessage(msg));
    },

    async handleMessage(msg) {
        if (msg.type === 'state' || msg.type === 'phase' || msg.type === 'phase_auto_advanced') {
            console.log('[GAME] State updated:', msg.data || msg);
            this.state = msg.data || msg;
            this.updateUI();
        } else if (msg.type === 'chat') {
            chatView.appendMessage(msg);
        } else if (msg.type === 'investigation_result') {
            alert(`Investigation Result: Target is ${msg.is_mafia ? 'MAFIA 🕵️' : 'NOT MAFIA 🛡️'}`);
        } else if (msg.type === 'game_over') {
            const result = await utils.api(`/game/${this.gameId}/result`);
            utils.showModal('Game Over', `Winner: ${result.winner}\nRoles: ${JSON.stringify(result.roles)}`);
            alert(`Game Over! Winner: ${msg.winner}`);
        }
    },

    updateUI() {
        if (!this.state) return;
        const phaseInd = document.getElementById('game_phase');
        phaseInd.textContent = `Phase: ${this.state.phase.toUpperCase()} | Round: ${this.state.round_number}`;
        const timer = document.getElementById('game_timer') || utils.createEl('div', 'game-timer', '', {id: 'game_timer'});
        if (this.state.phase_ends_at) {
            const remaining = Math.max(0, this.state.phase_ends_at - Math.floor(Date.now()/1000));
            timer.textContent = `⏱️ ${remaining}s`;
        } else {
            timer.textContent = '';
        }
        const list = document.getElementById('game_player_list') || utils.createEl('div', 'game-player-list', null, {id: 'game_player_list'});
        list.innerHTML = '';
        this.state.alive.forEach(uid => {
            const card = utils.createEl('div', 'game-player-card');
            card.textContent = `User ${uid}`;
            list.appendChild(card);
        });
        const actions = document.getElementById('game_actions');
        actions.innerHTML = '';
        const user = JSON.parse(localStorage.getItem('mafia_user'));
        const myRole = this.state.my_role;
        actions.appendChild(utils.createEl('div', null, `Your Role: ${myRole || 'Hidden'}`));
        if (this.state.phase === 'night') {
            if (myRole === 'mafia' || myRole === 'godfather') {
                this.renderTargetAction(actions, 'Kill', 'kill');
            } else if (myRole === 'detective') {
                this.renderTargetAction(actions, 'Investigate', 'investigate');
            } else if (myRole === 'doctor') {
                this.renderTargetAction(actions, 'Protect', 'protect');
            } else {
                actions.appendChild(utils.createEl('p', null, 'It is night. Wait for morning.'));
            }
        } else if (this.state.phase === 'voting') {
            this.renderTargetAction(actions, 'Vote', 'vote');
        } else if (this.state.phase === 'day_discussion') {
            actions.appendChild(utils.createEl('p', null, 'Discuss and find the mafia!'));
        }
    },

    renderTargetAction(parent, btnText, actionType) {
        const select = utils.createEl('select', 'landing-input', null, {style: 'width: auto; margin: "0 10px";'});
        this.state.alive.forEach(uid => {
            if (uid !== JSON.parse(localStorage.getItem('mafia_user')).id) {
                select.appendChild(utils.createEl('option', null, `User ${uid}`, {value: uid}));
            }
        });
        const btn = utils.createEl('button', 'game-btn-action', btnText);
        btn.onclick = () => {
            const target = select.value;
            console.log(`[GAME] Action ${actionType} on ${target}`);
            if (actionType === 'vote') {
                utils.wsManager.send({type: 'vote', target: parseInt(target)});
            } else {
                utils.wsManager.send({type: 'night_action', target: parseInt(target)});
            }
        };
        parent.appendChild(select);
        parent.appendChild(btn);
    }
};