const mainRouter = {
    init() {
        console.log('[MAIN] Initializing Router');
        window.addEventListener('popstate', () => this.route());
        this.route();
    },

    navigate(path) {
        console.log(`[MAIN] Navigating to ${path}`);
        history.pushState({}, '', path);
        this.route();
    },

    route() {
        const path = window.location.pathname;
        const app = document.getElementById('app');
        app.innerHTML = ''; // Clear view
        
        const token = localStorage.getItem('mafia_token');
        console.log(`[MAIN] Routing path: ${path}, Token exists: ${!!token}`);

        if (!token) {
            landingView.render(app);
            return;
        }

        // Validate token before rendering dashboard
        if (path === '/' || path === '/dashboard') {
            utils.api('/auth/me').then(res => {
                if (!res) return; // utils.js will handle redirect
                this.renderDashboard(app);
            }).catch(() => mainRouter.navigate('/'));
            return;
        }

        // Authenticated routes
        if (path === '/' || path === '/dashboard') {
            this.renderDashboard(app);
        } else if (path.startsWith('/room/')) {
            const roomId = path.split('/')[2];
            roomView.render(app, roomId);
        } else if (path.startsWith('/game/')) {
            const gameId = path.split('/')[2];
            gameView.render(app, gameId);
        } else if (path.startsWith('/tournaments')) {
            tournamentView.render(app);
        } else if (path.startsWith('/statistics')) {
            statisticsView.render(app);
        } else if (path.startsWith('/moderation')) {
            moderationView.render(app);
        } else {
            this.renderDashboard(app);
        }
    },

    renderDashboard(app) {
        console.log('[MAIN] Rendering Dashboard');
        const nav = utils.createEl('nav', 'main-nav');
        const title = utils.createEl('div', 'main-nav-title', 'Mafia 360');
        const links = utils.createEl('div', 'main-nav-links');
        const mmBtn = utils.createEl('button', null, 'Dashboard');
        mmBtn.onclick = () => mainRouter.navigate('/dashboard');
        links.appendChild(mmBtn);

        const tournBtn = utils.createEl('button', null, 'Tournaments');
        tournBtn.onclick = () => mainRouter.navigate('/tournaments');
        links.appendChild(tournBtn);

        const statsBtn = utils.createEl('button', null, 'Profile');
        statsBtn.onclick = () => mainRouter.navigate('/statistics');
        links.appendChild(statsBtn);

        const modBtn = utils.createEl('button', null, 'Admin');
        modBtn.onclick = () => mainRouter.navigate('/moderation');
        links.appendChild(modBtn);
        
        const logoutBtn = utils.createEl('button', null, 'Logout');
        logoutBtn.onclick = () => authController.logout();
        links.appendChild(logoutBtn);
        
        nav.appendChild(title);
        nav.appendChild(links);
        app.appendChild(nav);

        const container = utils.createEl('div', 'main-container');
        const grid = utils.createEl('div', 'main-grid');
        
        const leftCol = utils.createEl('div');
        const rightCol = utils.createEl('div');
        
        grid.appendChild(leftCol);
        grid.appendChild(rightCol);
        container.appendChild(grid);
        app.appendChild(container);

        matchmakingView.render(leftCol);
        lobbyView.renderDashboardPanel(leftCol);
        lobbyView.renderRoomList(rightCol);
    }
};

document.addEventListener('DOMContentLoaded', () => mainRouter.init());