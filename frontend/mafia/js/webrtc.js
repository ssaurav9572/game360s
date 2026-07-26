const webrtcManager = {
    localStream: null,
    peers: {},
    
    async init(container, roomId) {
        this.roomId = roomId;
        console.log('[WEBRTC] Initializing');
        try {
            this.localStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
            console.log('[WEBRTC] Got local stream');
            const tile = utils.createEl('div', 'webrtc-tile');
            const video = document.createElement('video');
            video.srcObject = this.localStream;
            video.muted = true; // Mute local
            video.autoplay = true;
            video.playsInline = true;
            tile.appendChild(video);
            tile.appendChild(utils.createEl('div', 'webrtc-tile-name', 'You'));
            container.appendChild(tile);
            this.connectSignaling(roomId);   
        } catch (err) {
            console.error('[WEBRTC] Error accessing media devices', err);
            const tile = utils.createEl('div', 'webrtc-tile');
            tile.appendChild(utils.createEl('div', null, 'Camera/Mic blocked'));
            container.appendChild(tile);
        }
        const iceConfig = await utils.api('/webrtc/config');
        if (iceConfig && iceConfig.iceServers) {
            CONFIG.ICE_SERVERS = iceConfig.iceServers;
        }
    },

    signalingSocket: null,
    
    connectSignaling(roomId) {
        const token = localStorage.getItem('mafia_token');
        this.signalingSocket = new WebSocket(`${CONFIG.WS_URL}/ws/webrtc/${roomId}?token=${token}`);
        
        this.signalingSocket.onmessage = async (e) => {
            const msg = JSON.parse(e.data);
            console.log('[WEBRTC] Signal received:', msg);

            if (msg.type === 'peer_joined') {
                // We received a new peer, create an offer to them
                this.createOffer(msg.peer_id);
            } else if (msg.type === 'offer') {
                // We received an offer, create an answer
                this.handleOffer(msg.from, msg.data);
            } else if (msg.type === 'answer') {
                // We received an answer to our offer
                this.handleAnswer(msg.from, msg.data);
            } else if (msg.type === 'ice-candidate') {
                // We received an ICE candidate
                this.handleIceCandidate(msg.from, msg.data);
            } else if (msg.type === 'peer_left') {
                this.removePeer(msg.peer_id);
            }
        };
    },

    async createOffer(peerId) {
        console.log(`[WEBRTC] Creating offer for ${peerId}`);
        const pc = new RTCPeerConnection(CONFIG.ICE_SERVERS);
        this.peers[peerId] = pc;
        this.localStream.getTracks().forEach(track => pc.addTrack(track, this.localStream));
        
        pc.onicecandidate = (e) => {
            if (e.candidate) this.signalingSocket.send(JSON.stringify({type: 'ice-candidate', target: peerId, data: e.candidate}));
        };
        pc.ontrack = (e) => this.addRemoteVideo(peerId, e.streams[0]);

        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        this.signalingSocket.send(JSON.stringify({type: 'offer', target: peerId, data: offer}));
    },

    async handleOffer(peerId, offer) {
        console.log(`[WEBRTC] Handling offer from ${peerId}`);
        const pc = new RTCPeerConnection(CONFIG.ICE_SERVERS);
        this.peers[peerId] = pc;
        this.localStream.getTracks().forEach(track => pc.addTrack(track, this.localStream));
        
        pc.onicecandidate = (e) => {
            if (e.candidate) this.signalingSocket.send(JSON.stringify({type: 'ice-candidate', target: peerId, data: e.candidate}));
        };
        pc.ontrack = (e) => this.addRemoteVideo(peerId, e.streams[0]);

        await pc.setRemoteDescription(offer);
        const answer = await pc.createAnswer();
        await pc.setLocalDescription(answer);
        this.signalingSocket.send(JSON.stringify({type: 'answer', target: peerId, data: answer}));
    },

    async handleAnswer(peerId, answer) {
        console.log(`[WEBRTC] Handling answer from ${peerId}`);
        const pc = this.peers[peerId];
        if (pc) await pc.setRemoteDescription(answer);
    },

    async handleIceCandidate(peerId, candidate) {
        console.log(`[WEBRTC] Handling ICE from ${peerId}`);
        const pc = this.peers[peerId];
        if (pc) await pc.addIceCandidate(candidate);
    },

    addRemoteVideo(peerId, stream) {
        let tile = document.getElementById(`webrtc_tile_${peerId}`);
        if (!tile) {
            tile = utils.createEl('div', 'webrtc-tile', null, {id: `webrtc_tile_${peerId}`});
            document.getElementById('game_video_area').appendChild(tile);
        }
        let video = tile.querySelector('video');
        if (!video) {
            video = document.createElement('video');
            video.autoplay = true;
            video.playsInline = true;
            tile.appendChild(video);
        }
        video.srcObject = stream;
        tile.appendChild(utils.createEl('div', 'webrtc-tile-name', `User ${peerId}`));
    },

    removePeer(peerId) {
        console.log(`[WEBRTC] Removing peer ${peerId}`);
        const tile = document.getElementById(`webrtc_tile_${peerId}`);
        if (tile) tile.remove();
        if (this.peers[peerId]) {
            this.peers[peerId].close();
            delete this.peers[peerId];
        }
    }
};