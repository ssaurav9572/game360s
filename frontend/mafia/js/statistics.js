const statisticsView = {
    async render(app) {
        console.log('[STATS] Rendering');
        app.innerHTML = '';
        const container = utils.createEl('div', 'main-container');
        container.appendChild(utils.createEl('h1', 'lobby-panel-title', 'Profile & Leaderboard'));
        
        // Profile Stats
        const user = JSON.parse(localStorage.getItem('mafia_user'));
        const profilePanel = utils.createEl('div', 'stats-card');
        try {
            const profile = await utils.api(`/statistics/profile/${user.id}`);
            profilePanel.appendChild(utils.createEl('h2', null, profile.display_name));
            profilePanel.appendChild(utils.createEl('p', null, `Rating: ${profile.rating}`));
            profilePanel.appendChild(utils.createEl('p', null, `Games: ${profile.stats.games} | Wins: ${profile.stats.wins}`));
        } catch(e) { console.error(e); }
        container.appendChild(profilePanel);

        // Leaderboard
        const lbPanel = utils.createEl('div', 'stats-card');
        lbPanel.appendChild(utils.createEl('h2', null, 'Leaderboard'));
        try {
            const lb = await utils.api('/statistics/leaderboard');
            lb.forEach((u, i) => {
                lbPanel.appendChild(utils.createEl('div', 'lobby-room-card', `#${i+1} ${u.display_name} - ${u.rating} (${u.stats.wins}W)`));
            });
        } catch(e) { console.error(e); }
        container.appendChild(lbPanel);
        // Achievements
        const achPanel = utils.createEl('div', 'stats-card');
        achPanel.appendChild(utils.createEl('h2', null, 'Achievements'));
        try {
            const achievements = await utils.api('/statistics/achievements');
            const userAch = profile.achievements; // from profile
            for (const [key, ach] of Object.entries(achievements.achievements)) {
                const unlocked = userAch[key] ? '✅' : '🔒';
                achPanel.appendChild(utils.createEl('div', null, `${unlocked} ${ach.name}: ${ach.desc}`));
            }
        } catch(e) {}
        container.appendChild(achPanel);

        // History
        const histPanel = utils.createEl('div', 'stats-card');
        histPanel.appendChild(utils.createEl('h2', null, 'Game History'));
        try {
            const history = await utils.api(`/statistics/history/${user.id}?limit=10`);
            history.history.forEach(h => {
                histPanel.appendChild(utils.createEl('div', 'lobby-room-card', `Game #${h.game_id} - ${h.role} - ${h.won ? 'Won' : 'Lost'}`));
            });
        } catch(e) {}
        container.appendChild(histPanel);

        // Friends
        const friendsPanel = utils.createEl('div', 'stats-card');
        friendsPanel.appendChild(utils.createEl('h2', null, 'Friends'));
        try {
            const friends = await utils.api(`/statistics/friends/${user.id}`);
            friends.friends.forEach(f => {
                const row = utils.createEl('div', 'lobby-room-card');
                row.appendChild(utils.createEl('span', null, f.display_name));
                const removeBtn = utils.createEl('button', 'lobby-btn-create', 'Remove');
                removeBtn.onclick = async () => {
                    await utils.api(`/statistics/friends/${f.user_id}`, 'DELETE');
                    this.render(app);
                };
                row.appendChild(removeBtn);
                friendsPanel.appendChild(row);
            });
            // Add friend input
            const addInput = utils.createEl('input', 'landing-input', null, {placeholder: 'User ID to add'});
            const addBtn = utils.createEl('button', 'lobby-btn-create', 'Add Friend');
            addBtn.onclick = async () => {
                const target = parseInt(addInput.value);
                if (target) {
                    await utils.api(`/statistics/friends/${target}`, 'POST', {});
                    this.render(app);
                }
            };
            friendsPanel.appendChild(addInput);
            friendsPanel.appendChild(addBtn);
        } catch(e) {}
        container.appendChild(friendsPanel);
        
        app.appendChild(container);
    },

    // Keep the dashboard panel function from before
    renderDashboardPanel(parent) {
        console.log('[STATS] Rendering dashboard panel');
        const panel = utils.createEl('div', 'stats-card');
        panel.appendChild(utils.createEl('h2', 'lobby-panel-title', 'Profile'));
        const btn = utils.createEl('button', 'lobby-btn-create', 'View My Stats');
        btn.onclick = () => mainRouter.navigate('/statistics');
        panel.appendChild(btn);
        parent.appendChild(panel);
    }
};