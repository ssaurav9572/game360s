const tournamentView = {
    async render(app) {
        console.log('[TOURNAMENT] Rendering');
        app.innerHTML = '';
        const container = utils.createEl('div', 'main-container');
        container.appendChild(utils.createEl('h1', 'lobby-panel-title', 'Tournaments'));
        
        // Create Form
        const panel = utils.createEl('div', 'lobby-panel');
        panel.appendChild(utils.createEl('h2', null, 'Host Tournament'));
        const nameInput = utils.createEl('input', 'landing-input', null, {placeholder: 'Tournament Name'});
        panel.appendChild(nameInput);
        const btn = utils.createEl('button', 'lobby-btn-create', 'Create');
        btn.onclick = async () => {
            await utils.api('/tournament/create', 'POST', {name: nameInput.value, max_players: 8});
            this.render(app); // refresh
        };
        panel.appendChild(btn);
        container.appendChild(panel);

        // List Active
        const listPanel = utils.createEl('div', 'lobby-panel');
        listPanel.appendChild(utils.createEl('h2', null, 'Active Tournaments'));
        try {
            const list = await utils.api('/tournament/list');
            if (list && list.length > 0) {
                list.forEach(t => {
                    const card = utils.createEl('div', 'lobby-room-card');
                    card.appendChild(utils.createEl('div', null, `${t.name} (${t.status})`));
                    card.appendChild(utils.createEl('div', 'chat-message-user', `${t.participants} players`));
                    listPanel.appendChild(card);
                });
            } else {
                listPanel.appendChild(utils.createEl('p', null, 'No active tournaments.'));
            }
        } catch(e) { console.error(e); }
        container.appendChild(listPanel);
        app.appendChild(container);
    }
};