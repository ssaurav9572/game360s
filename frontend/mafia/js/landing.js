const landingView = {
    render(app) {
        console.log('[LANDING] Rendering view');
        const container = utils.createEl('div', 'landing-container');
        const card = utils.createEl('div', 'landing-card');
        
        const title = utils.createEl('h1', 'landing-title', 'Mafia 360');
        card.appendChild(title);

        // Login Form
        const loginForm = utils.createEl('div');
        loginForm.appendChild(utils.createEl('input', 'landing-input', null, {id: 'login_user', placeholder: 'Username'}));
        loginForm.appendChild(utils.createEl('input', 'landing-input', null, {id: 'login_pass', type: 'password', placeholder: 'Password'}));
        const loginBtn = utils.createEl('button', 'landing-btn', 'Login');
        loginBtn.onclick = () => {
            const u = document.getElementById('login_user').value;
            const p = document.getElementById('login_pass').value;
            authController.login(u, p);
        };
        loginForm.appendChild(loginBtn);
        card.appendChild(loginForm);

        // Divider
        card.appendChild(utils.createEl('hr', null, null, {style: 'margin: 20px 0; border-color: var(--mafia-border);'}));

        // Register Form
        const regForm = utils.createEl('div');
        regForm.appendChild(utils.createEl('input', 'landing-input', null, {id: 'reg_user', placeholder: 'Username'}));
        regForm.appendChild(utils.createEl('input', 'landing-input', null, {id: 'reg_email', type: 'email', placeholder: 'Email'}));
        regForm.appendChild(utils.createEl('input', 'landing-input', null, {id: 'reg_pass', type: 'password', placeholder: 'Password'}));
        const regBtn = utils.createEl('button', 'landing-btn', 'Register');
        regBtn.onclick = () => {
            const u = document.getElementById('reg_user').value;
            const e = document.getElementById('reg_email').value;
            const p = document.getElementById('reg_pass').value;
            authController.register(u, e, p);
        };
        regForm.appendChild(regBtn);
        card.appendChild(regForm);

        // Guest Form
        const guestForm = utils.createEl('div', null, null, {style: 'margin-top: 15px;'});
        guestForm.appendChild(utils.createEl('input', 'landing-input', null, {id: 'guest_name', placeholder: 'Guest Display Name'}));
        const guestBtn = utils.createEl('button', 'landing-btn landing-btn-secondary', 'Play as Guest');
        guestBtn.onclick = () => {
            const n = document.getElementById('guest_name').value;
            if(n) authController.guest(n);
        };
        guestForm.appendChild(guestBtn);
        card.appendChild(guestForm);

        container.appendChild(card);
        app.appendChild(container);
    }
};