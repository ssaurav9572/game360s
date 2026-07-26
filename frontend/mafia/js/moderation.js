const moderationView = {
    async render(app) {
        console.log('[MOD] Rendering');
        app.innerHTML = '';
        const container = utils.createEl('div', 'main-container');
        container.appendChild(utils.createEl('h1', 'lobby-panel-title', 'Moderation Dashboard'));
        
        const panel = utils.createEl('div', 'lobby-panel');
        panel.appendChild(utils.createEl('h2', null, 'Open Reports'));
        
        try {
            const reports = await utils.api('/moderation/reports?status_filter=open');
            if (reports && reports.length > 0) {
                reports.forEach(r => {
                    const card = utils.createEl('div', 'moderation-report');
                    card.appendChild(utils.createEl('h3', null, `Report #${r.id}: ${r.reason}`));
                    card.appendChild(utils.createEl('p', null, `Desc: ${r.description || 'N/A'}`));
                    const reportPanel = utils.createEl('div', 'lobby-panel');
                    reportPanel.appendChild(utils.createEl('h2', null, 'File a Report'));
                    const reportedIdInput = utils.createEl('input', 'landing-input', null, {placeholder: 'Reported User ID'});
                    const reasonSelect = utils.createEl('select', 'landing-input');
                    ['cheating','abuse','spam','exploit','other'].forEach(r => {
                        reasonSelect.appendChild(utils.createEl('option', null, r, {value: r}));
                    });
                    const descInput = utils.createEl('textarea', 'landing-input', null, {placeholder: 'Description', rows: 3});
                    const reportBtn = utils.createEl('button', 'lobby-btn-create', 'Submit Report');
                    reportBtn.onclick = async () => {
                        const reported_id = parseInt(reportedIdInput.value);
                        if (!reported_id) return alert('Enter valid user ID');
                        await utils.api('/moderation/report', 'POST', {
                            reported_id,
                            reason: reasonSelect.value,
                            description: descInput.value,
                            severity: 'low'
                        });
                        alert('Report submitted');
                        this.render(app);
                    };
                    reportPanel.appendChild(reportedIdInput);
                    reportPanel.appendChild(reasonSelect);
                    reportPanel.appendChild(descInput);
                    reportPanel.appendChild(reportBtn);
                    container.appendChild(reportPanel);

                    const auditPanel = utils.createEl('div', 'lobby-panel');
                    auditPanel.appendChild(utils.createEl('h2', null, 'Audit User'));
                    const auditInput = utils.createEl('input', 'landing-input', null, {placeholder: 'User ID'});
                    const auditBtn = utils.createEl('button', 'lobby-btn-create', 'View Audit');
                    auditBtn.onclick = async () => {
                        const uid = parseInt(auditInput.value);
                        if (!uid) return;
                        try {
                            const audit = await utils.api(`/moderation/audit/${uid}`);
                            alert(JSON.stringify(audit, null, 2));
                        } catch(e) { alert(e.message); }
                    };
                    auditPanel.appendChild(auditInput);
                    auditPanel.appendChild(auditBtn);
                    container.appendChild(auditPanel);
                    const resolveBtn = utils.createEl('button', 'lobby-btn-create', 'Ban User & Resolve');
                    resolveBtn.onclick = async () => {
                        await utils.api(`/moderation/report/${r.id}/resolve`, 'POST', {action: 'ban', ban_reason: 'Resolved via UI'});
                        this.render(app);
                    };
                    card.appendChild(resolveBtn);
                    panel.appendChild(card);
                });
            } else {
                panel.appendChild(utils.createEl('p', null, 'No open reports. Good job!'));
            }
        } catch(e) {
            panel.appendChild(utils.createEl('p', null, 'Error fetching reports. Are you an admin?'));
            console.error(e);
        }
        container.appendChild(panel);
        app.appendChild(container);
    }
};