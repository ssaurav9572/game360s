// bot.js handles UI rendering specifically for bot actions if needed, 
// to keep game.js clean. 
const botUI = {
    renderBotThinking(parent, botName) {
        console.log(`[BOT] Rendering thinking state for ${botName}`);
        const div = utils.createEl('div', 'chat-message', `${botName} is thinking...`);
        parent.appendChild(div);
    }
};