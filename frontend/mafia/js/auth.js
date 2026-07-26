const authController = {
    async login(username, password) {
        console.log('[AUTH] Attempting login', username);
        try {
            const res = await utils.api('/auth/login', 'POST', { username, password });
            if (res) {
                localStorage.setItem('mafia_token', res.token);
                localStorage.setItem('mafia_user', JSON.stringify({id: res.user_id, name: res.display_name}));
                mainRouter.navigate('/dashboard');
            }
        } catch (err) {
            alert(err.message);
        }
    },

    async register(username, email, password) {
        console.log('[AUTH] Attempting register', username);
        try {
            const res = await utils.api('/auth/register', 'POST', { username, email, password });
            if (res) {
                localStorage.setItem('mafia_token', res.token);
                localStorage.setItem('mafia_user', JSON.stringify({id: res.user_id, name: res.display_name}));
                mainRouter.navigate('/dashboard');
            }
        } catch (err) {
            alert(err.message);
        }
    },

    async guest(displayName) {
        console.log('[AUTH] Attempting guest login', displayName);
        try {
            const res = await utils.api('/auth/guest', 'POST', { display_name: displayName });
            if (res) {
                localStorage.setItem('mafia_token', res.token);
                localStorage.setItem('mafia_user', JSON.stringify({id: res.user_id, name: res.display_name}));
                mainRouter.navigate('/dashboard');
            }
        } catch (err) {
            alert(err.message);
        }
    },
    
    async logout() {
        console.log('[AUTH] Logging out');
        try {
            await utils.api('/auth/logout', 'POST');
        } catch (e) {
            console.error('[AUTH] Logout API failed, clearing local anyway', e);
        }
        localStorage.removeItem('mafia_token');
        localStorage.removeItem('mafia_user');
        mainRouter.navigate('/');
    }
};