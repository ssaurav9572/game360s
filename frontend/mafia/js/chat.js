const chatView = {
    init(parent, roomId) {
        console.log('[CHAT] Initializing');
        const container = utils.createEl('div', 'chat-container');
        const messages = utils.createEl('div', 'chat-messages', null, {id: 'chat_messages'});

        const roomId = this.roomId;
        try {
            const msgs = await utils.api(`/chat/room/${roomId}/messages?limit=50`);
            if (msgs && msgs.length) {
                msgs.forEach(msg => {
                    this.appendMessage({username: msg.username, message: msg.message});
                });
            }
        } catch(e) { console.error('[CHAT] Failed to load history', e); }
        const inputArea = utils.createEl('div', 'chat-input-area');
        
        const input = utils.createEl('input', 'chat-input', null, {id: 'chat_input', placeholder: 'Type message...'});
        const channelToggle = utils.createEl('button', 'mafia-chat-toggle', 'All');
        let mafiaMode = false;
        channelToggle.onclick = () => {
            mafiaMode = !mafiaMode;
            channelToggle.textContent = mafiaMode ? 'Mafia' : 'All';
            channelToggle.classList.toggle('active', mafiaMode);
        };
        const sendBtn = utils.createEl('button', 'chat-btn-send', 'Send');
        
        sendBtn.onclick = () => this.sendMessage(gameId);
        input.onkeypress = (e) => { if(e.key === 'Enter') this.sendMessage(gameId); };
        
        inputArea.appendChild(input);
        inputArea.appendChild(sendBtn);
        
        container.appendChild(messages);
        container.appendChild(inputArea);
        parent.appendChild(container);
    },

    sendMessage(gameId) {
        const input = document.getElementById('chat_input');
        const msg = input.value.trim();
        if (!msg) return;
        
        const user = JSON.parse(localStorage.getItem('mafia_user'));
        console.log('[CHAT] Sending:', msg);
        utils.wsManager.send({type: 'chat', message: msg, username: user.name});
        input.value = '';
    },

    appendMessage(msg) {
        const messages = document.getElementById('chat_messages');
        if (!messages) return;
        
        const div = utils.createEl('div', 'chat-message');
        div.appendChild(utils.createEl('span', 'chat-message-user', `${msg.username || 'System'}: `));
        div.appendChild(utils.createEl('span', null, msg.message));
        
        messages.appendChild(div);
        messages.scrollTop = messages.scrollHeight;
    }
};