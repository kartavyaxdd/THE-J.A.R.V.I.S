/* ================================================================
   J.A.R.V.I.S Frontend — Main Application Logic
   Chat (from L&D) + Knowledge Graph + Activity / Soul State
   ================================================================ */

const API = (typeof window !== 'undefined' && window.location.origin)
    ? window.location.origin
    : 'http://localhost:8000';

// Must be declared before initAuth IIFE to avoid let TDZ crash
let _AUTH_TOKEN = localStorage.getItem('jarvis_token') || '';
function authHeader() { return _AUTH_TOKEN ? { 'X-Auth-Token': _AUTH_TOKEN } : {}; }

/* ══════════════════════════════════════════════════════════════════
   AUTH / PIN LOCK SCREEN
   Runs before anything else. If no auth required, invisible.
   ══════════════════════════════════════════════════════════════════ */
(async function initAuth() {
    const overlay = document.getElementById('pin-overlay');
    if (!overlay) return;

    // Check if auth is required
    let authRequired = false;
    try {
        const r = await fetch(`${API}/auth/status`);
        const d = await r.json();
        authRequired = !!d.required;
    } catch (err) {
        return;
    }

    if (!authRequired) return; // no PIN set, skip lock screen

    // Check if we already have a valid token
    const stored = localStorage.getItem('jarvis_token');
    if (stored) {
        try {
            const r = await fetch(`${API}/auth/verify`, { headers: { 'X-Auth-Token': stored } });
            const d = await r.json();
            if (d.valid) {
                _AUTH_TOKEN = stored;
                return; // token is still valid, skip lock screen
            }
        } catch (err) {
        }
        // Token is bad — clear it and show the lock screen
        localStorage.removeItem('jarvis_token');
    }

    // Show the lock screen
    overlay.style.display = 'flex';

    let pinBuffer = '';

    function updateDots() {
        document.querySelectorAll('.pin-dots span').forEach((dot, i) => {
            dot.classList.toggle('filled', i < pinBuffer.length);
        });
    }

    function showError(msg) {
        const el = document.getElementById('pin-error');
        if (el) { el.textContent = msg; setTimeout(() => { el.textContent = ''; }, 2000); }
        // Shake effect
        document.querySelector('.pin-dots').style.animation = 'none';
        setTimeout(() => { document.querySelector('.pin-dots').style.animation = ''; }, 10);
        pinBuffer = '';
        updateDots();
    }

    async function submitPin() {
        if (!pinBuffer) return;
        try {
            const r = await fetch(`${API}/auth/login`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ pin: pinBuffer }),
            });
            const d = await r.json();
            if (d.ok) {
                _AUTH_TOKEN = d.token;
                localStorage.setItem('jarvis_token', d.token);
                overlay.style.opacity = '0';
                overlay.style.transition = 'opacity 0.4s';
                setTimeout(() => { overlay.style.display = 'none'; }, 400);
            } else {
                showError('Wrong PIN');
            }
        } catch (err) {
            showError('Connection error');
        }
    }

    document.querySelectorAll('.pin-key[data-d]').forEach(btn => {
        btn.addEventListener('click', () => {
            if (pinBuffer.length >= 4) return;
            pinBuffer += btn.dataset.d;
            updateDots();
        });
    });
    document.getElementById('pin-clear-btn')?.addEventListener('click', () => {
        pinBuffer = pinBuffer.slice(0, -1);
        updateDots();
    });
    const _submitBtn = document.getElementById('pin-submit-btn');
    _submitBtn?.addEventListener('click', submitPin);

    // Keyboard support
    document.addEventListener('keydown', e => {
        if (overlay.style.display === 'none') return;
        if (e.key >= '0' && e.key <= '9' && pinBuffer.length < 4) {
            pinBuffer += e.key; updateDots();
        } else if (e.key === 'Backspace') {
            pinBuffer = pinBuffer.slice(0, -1); updateDots();
        } else if (e.key === 'Enter') {
            submitPin();
        }
    });
})();

// _AUTH_TOKEN + authHeader() declared at top of file (before initAuth IIFE)

// PC command override — stored for the session after entering the PC code
let _PC_OVERRIDE_TOKEN = sessionStorage.getItem('jarvis_pc_token') || '';
let _pendingPcRequest  = '';  // request waiting for PC auth

/* ── Device Identity ──────────────────────────────────────────────────────
   Each browser gets a unique permanent ID stored in localStorage.
   The name is auto-detected from the User-Agent and can be customised.
   Both are sent as headers so chats land in the right device subfolder.
   ──────────────────────────────────────────────────────────────────────── */
function _detectDeviceName() {
    const ua = navigator.userAgent || '';
    if (/iPad/i.test(ua))                          return 'iPad';
    if (/iPhone/i.test(ua))                        return 'iPhone';
    if (/Android.*Mobile/i.test(ua))               return 'Android Phone';
    if (/Android/i.test(ua))                       return 'Android Tablet';
    if (/Smart-?TV|Tizen|WebOS|BRAVIA/i.test(ua))  return 'TV';
    if (/Windows/i.test(ua))                       return 'Windows PC';
    if (/Macintosh/i.test(ua))                     return 'Mac';
    if (/Linux/i.test(ua))                         return 'Linux PC';
    return 'Desktop';
}

async function _computeDeviceFingerprint() {
    // Build a string from stable browser properties — same device = same string
    // regardless of which URL (ngrok, localhost, etc.) is being used.
    const parts = [
        navigator.userAgent,
        navigator.language || '',
        navigator.platform || '',
        (screen.width  || 0) + 'x' + (screen.height || 0),
        screen.colorDepth || '',
        Intl.DateTimeFormat().resolvedOptions().timeZone || '',
        navigator.hardwareConcurrency || '',
    ].join('|');

    try {
        const buf  = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(parts));
        const hex  = Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, '0')).join('');
        return 'dev_' + hex.slice(0, 16);
    } catch (_) {
        // Fallback: simple hash if SubtleCrypto not available
        let h = 0;
        for (const c of parts) { h = (Math.imul(31, h) + c.charCodeAt(0)) | 0; }
        return 'dev_' + Math.abs(h).toString(16).padStart(8, '0');
    }
}

async function _resolveDeviceId() {
    const fp = await _computeDeviceFingerprint();
    // If localStorage has a DIFFERENT id from a previous random UUID, migrate it
    const stored = localStorage.getItem('jarvis_device_id');
    if (stored && stored.startsWith('dev_') && stored !== fp) {
        // Keep the fingerprint as canonical; stored random ID becomes legacy
        console.log('[Jarvis] Device fingerprint changed/upgraded:', stored, '→', fp);
    }
    localStorage.setItem('jarvis_device_id', fp);
    return fp;
}

function _getDeviceName() {
    let name = localStorage.getItem('jarvis_device_name');
    if (!name) {
        name = _detectDeviceName();
        localStorage.setItem('jarvis_device_name', name);
    }
    return name;
}

// Device ID is resolved asynchronously via fingerprint.
// _DEVICE_ID is initialised synchronously with a cached value (or temp) and
// updated once the async fingerprint resolves.
let _DEVICE_ID   = localStorage.getItem('jarvis_device_id') || ('dev_tmp_' + Date.now());
const _DEVICE_NAME = _getDeviceName();

// Kick off fingerprint resolution immediately; update _DEVICE_ID once ready.
_resolveDeviceId().then(fp => { _DEVICE_ID = fp; });

// ── One-time migration of legacy (root-level) chats to this device ────────
(async function claimLegacyChats() {
    if (localStorage.getItem('jarvis_legacy_claimed')) return;
    try {
        const r = await fetch(`${window.location.origin}/chat/sessions/claim-legacy`, {
            method: 'POST',
            headers: {
                'X-Device-Id':   _DEVICE_ID,
                'X-Device-Name': _DEVICE_NAME,
                ...(_AUTH_TOKEN ? { 'X-Auth-Token': _AUTH_TOKEN } : {}),
            },
        });
        if (r.ok) {
            const d = await r.json();
            if (d.moved > 0) {
                console.log(`[Jarvis] Claimed ${d.moved} legacy chat(s) → device "${d.device_name}"`);
            }
            localStorage.setItem('jarvis_legacy_claimed', '1');
        }
    } catch (_) {}
})();

// Auto-inject auth token + device info into every request to the API
const _origFetch = window.fetch.bind(window);
window.fetch = function(url, opts = {}) {
    if (typeof url === 'string' && url.startsWith(API)) {
        opts = { ...opts };
        opts.headers = {
            ...(opts.headers || {}),
            ...(_AUTH_TOKEN     ? { 'X-Auth-Token':  _AUTH_TOKEN }     : {}),
            ...(_PC_OVERRIDE_TOKEN ? { 'X-PC-Override': _PC_OVERRIDE_TOKEN } : {}),
            'X-Device-Id':   _DEVICE_ID,
            'X-Device-Name': _DEVICE_NAME,
        };
    }
    return _origFetch(url, opts);
};

/* ── App State ────────────────────────────────────────────────── */
let sessionId        = null;
let currentMode      = 'general';
let currentView      = 'chat';
let isStreaming       = false;
let isListening      = false;
let orb              = null;
let recognition      = null;
let ttsPlayer        = null;
let graphState       = { nodes: [], edges: [], zoom: 1, panX: 0, panY: 0 };
let activityLogs     = [];
let pendingAttachment = null; // { file, previewUrl }

/* ── DOM Refs ─────────────────────────────────────────────────── */
const $ = id => document.getElementById(id);

const chatMessages   = $('chat-messages');
const messageInput   = $('message-input');
const sendBtn        = $('send-btn');
const micBtn         = $('mic-btn');
const ttsBtn         = $('tts-btn');
const newChatBtn     = $('new-chat-btn');
const exportBtn      = $('export-btn');
const modeLabel      = $('mode-label');
const charCount      = $('char-count');
const welcomeTitle   = $('welcome-title');
const modeSlider     = $('mode-slider');
const btnGeneral     = $('btn-general');
const btnRealtime    = $('btn-realtime');
const statusDot      = document.querySelector('.status-dot');
const statusText     = document.querySelector('.status-text');
const orbContainer   = $('orb-container');

const searchResultsToggle = $('search-results-toggle');
const searchResultsWidget = $('search-results-widget');
const searchResultsClose  = $('search-results-close');
const searchResultsQuery  = $('search-results-query');
const searchResultsAnswer = $('search-results-answer');
const searchResultsList   = $('search-results-list');

const attachBtn        = $('attach-btn');
const attachInput      = $('attach-input');
const attachPreview    = $('attachment-preview');
const historyBtn       = $('history-btn');
const historySidebar   = $('history-sidebar');
const historyClose     = $('history-close');
const historyList      = $('history-list');

const tabChat     = $('tab-chat');
const tabGraph    = $('tab-graph');
const tabActivity = $('tab-activity');
const tabSlider   = $('view-tab-slider');

// Mobile bottom nav buttons
const mnavChat     = $('mnav-chat');
const mnavGraph    = $('mnav-graph');
const mnavActivity = $('mnav-activity');

const graphSvg      = $('graph-svg');
const graphContainer = $('graph-container');
const graphTooltip   = $('graph-tooltip');
const graphLoading   = $('graph-loading');
const graphStats     = $('graph-stats');

/* ── TTS Player ───────────────────────────────────────────────── */
class TTSPlayer {
    constructor() {
        this.queue   = [];
        this.playing = false;
        this.enabled = true;
        this.stopped = false;
        this.audio   = document.createElement('audio');
        this.audio.preload = 'auto';
    }

    unlock() {
        const silentWav = 'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA';
        this.audio.src = silentWav;
        const p = this.audio.play();
        if (p) p.catch(() => {});
        try {
            const ctx = new (window.AudioContext || window.webkitAudioContext)();
            const g = ctx.createGain(); g.gain.value = 0;
            const o = ctx.createOscillator();
            o.connect(g); g.connect(ctx.destination);
            o.start(0); o.stop(ctx.currentTime + 0.001);
            setTimeout(() => ctx.close(), 200);
        } catch (_) {}
    }

    enqueue(base64Audio) {
        if (!this.enabled || this.stopped) return;
        this.queue.push(base64Audio);
        if (!this.playing) this._playLoop();
    }

    stop() {
        this.stopped = true;
        this.audio.pause();
        this.audio.removeAttribute('src');
        this.audio.load();
        this.queue   = [];
        this.playing = false;
        if (ttsBtn) ttsBtn.classList.remove('tts-speaking');
        if (orbContainer) orbContainer.classList.remove('speaking');
        if (orb) orb.setActive(false);
    }

    reset() { this.stop(); this.stopped = false; }

    async _playLoop() {
        if (this.playing) return;
        this.playing = true;
        this._loopId = (this._loopId || 0) + 1;
        const myId = this._loopId;
        if (ttsBtn) ttsBtn.classList.add('tts-speaking');
        if (orbContainer) orbContainer.classList.add('speaking');
        if (orb) orb.setActive(true);

        while (this.queue.length > 0) {
            if (this.stopped || myId !== this._loopId) break;
            const b64 = this.queue.shift();
            try { await this._playB64(b64); } catch (e) { console.warn('TTS segment error:', e); }
        }
        if (myId !== this._loopId) return;
        this.playing = false;
        if (ttsBtn) ttsBtn.classList.remove('tts-speaking');
        if (orbContainer) orbContainer.classList.remove('speaking');
        if (orb) orb.setActive(false);
    }

    _playB64(b64) {
        return new Promise(resolve => {
            this.audio.src = 'data:audio/mp3;base64,' + b64;
            const done = () => { resolve(); };
            this.audio.onended = done;
            this.audio.onerror = done;
            const p = this.audio.play();
            if (p) p.catch(done);
        });
    }
}

/* ══════════════════════════════════════════════════════════════════
   INITIALIZATION
   ══════════════════════════════════════════════════════════════════ */
function init() {
    // Critical path: make the UI interactive ASAP
    setGreeting();
    bindEvents();
    autoResizeInput();
    checkHealth();

    // Deferred: heavy or non-blocking initialisation
    requestAnimationFrame(() => {
        ttsPlayer = new TTSPlayer();
        if (ttsBtn) ttsBtn.classList.add('tts-active');
        initOrb();
        initSpeech();
        initReminderPanel();
        initGoalsPanel();
        initSettingsPanel();
    });

    // Lazy: fetch data after first paint
    setTimeout(() => {
        initSkillsCard();
        setInterval(pollReminders, 20000);
        setInterval(pollProactive, 5 * 60 * 1000);
        setInterval(fetchCostControls, 60000);
    }, 2000);

    setTimeout(pollProactive, 8000);
}

/* ── Greeting ─────────────────────────────────────────────────── */
function setGreeting() {
    const h = new Date().getHours();
    let g = 'Good evening.';
    if (h < 12) g = 'Good morning.';
    else if (h < 17) g = 'Good afternoon.';
    else if (h >= 22) g = 'Burning the midnight oil?';
    if (welcomeTitle) welcomeTitle.textContent = g;
}

/* ── WebGL Orb ────────────────────────────────────────────────── */
function initOrb() {
    if (typeof OrbRenderer === 'undefined') return;
    try {
        orb = new OrbRenderer(orbContainer, {
            hue: 0, hoverIntensity: 0.3,
            backgroundColor: [0.02, 0.02, 0.06]
        });
    } catch (e) { console.warn('Orb init failed:', e); }
}

/* ── Speech Recognition (backend STT via faster-whisper) ──────── */
let _sttAudioCtx     = null;
let _sttStream       = null;
let _sttScriptNode   = null;
let _sttChunks       = [];
let _sttReady        = false;
let _sttSpeechSeen   = false;
let _sttSilenceCount = 0;
const _STT_SPEECH_THRESHOLD = 0.025;
const _STT_SILENCE_BUFFERS  = 12;   // ~1s at 4096/48000
const _STT_TARGET_RATE      = 16000;

function _downsample(buf, fromRate, toRate) {
    if (fromRate === toRate) return buf;
    const ratio = fromRate / toRate;
    const len = Math.round(buf.length / ratio);
    const out = new Float32Array(len);
    for (let i = 0; i < len; i++) {
        const si = i * ratio;
        const lo = Math.floor(si);
        const hi = Math.min(lo + 1, buf.length - 1);
        const f  = si - lo;
        out[i] = buf[lo] * (1 - f) + buf[hi] * f;
    }
    return out;
}

function _trimSilence(buf, threshold) {
    let start = 0, end = buf.length;
    for (; start < buf.length; start++) { if (Math.abs(buf[start]) > threshold) break; }
    for (; end > start; end--) { if (Math.abs(buf[end - 1]) > threshold) break; }
    const pad = 1600;
    start = Math.max(0, start - pad);
    end   = Math.min(buf.length, end + pad);
    return buf.subarray(start, end);
}

function initSpeech() {
    const supported = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
    if (!supported) { if (micBtn) micBtn.title = 'Microphone not supported'; return; }
    _sttReady = true;
    recognition = true;
}

async function startListening() {
    if (!_sttReady || isStreaming || isListening) return;
    isListening = true;
    micBtn.classList.add('listening');
    _sttChunks = [];
    _sttSpeechSeen = false;
    _sttSilenceCount = 0;
    try {
        _sttStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        _sttAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
        const source = _sttAudioCtx.createMediaStreamSource(_sttStream);
        _sttScriptNode = _sttAudioCtx.createScriptProcessor(4096, 1, 1);
        _sttScriptNode.onaudioprocess = (e) => {
            if (!isListening) return;
            const buf = new Float32Array(e.inputBuffer.getChannelData(0));
            _sttChunks.push(buf);

            let sum = 0;
            for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
            const rms = Math.sqrt(sum / buf.length);

            if (rms >= _STT_SPEECH_THRESHOLD) {
                _sttSpeechSeen = true;
                _sttSilenceCount = 0;
            } else if (_sttSpeechSeen) {
                _sttSilenceCount++;
                if (_sttSilenceCount >= _STT_SILENCE_BUFFERS) {
                    stopListening();
                }
            }
        };
        source.connect(_sttScriptNode);
        _sttScriptNode.connect(_sttAudioCtx.destination);
    } catch (err) {
        stopListening();
    }
}

function stopListening() {
    const wasListening = isListening;
    isListening = false;
    micBtn.classList.remove('listening');

    if (_sttScriptNode) { _sttScriptNode.disconnect(); _sttScriptNode = null; }
    if (_sttStream) { _sttStream.getTracks().forEach(t => t.stop()); _sttStream = null; }

    if (!wasListening || _sttChunks.length === 0) {
        if (_sttAudioCtx) { _sttAudioCtx.close().catch(()=>{}); _sttAudioCtx = null; }
        return;
    }

    const nativeRate = _sttAudioCtx ? _sttAudioCtx.sampleRate : 48000;
    if (_sttAudioCtx) { _sttAudioCtx.close().catch(()=>{}); _sttAudioCtx = null; }

    const totalLen = _sttChunks.reduce((s, c) => s + c.length, 0);
    let merged = new Float32Array(totalLen);
    let off = 0;
    for (const c of _sttChunks) { merged.set(c, off); off += c.length; }
    _sttChunks = [];

    merged = _downsample(merged, nativeRate, _STT_TARGET_RATE);
    merged = _trimSilence(merged, 0.01);

    if (merged.length < 1600) return;

    const pcm = new Int16Array(merged.length);
    for (let i = 0; i < merged.length; i++) {
        pcm[i] = Math.max(-32768, Math.min(32767, Math.round(merged[i] * 32767)));
    }

    fetch(`/voice/transcribe?sample_rate=${_STT_TARGET_RATE}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/octet-stream' },
        body: pcm.buffer
    })
    .then(r => r.json())
    .then(data => {
        if (data.text && data.text.trim()) {
            messageInput.value = data.text.trim();
            autoResizeInput();
            sendMessage(data.text.trim());
        }
    })
    .catch(() => {});
}

/* ══════════════════════════════════════════════════════════════════
   LIVE CALL MODE — Full-duplex voice conversation
   ══════════════════════════════════════════════════════════════════ */
class LiveCallMode {
    constructor() {
        this.ws = null;
        this.stream = null;
        this.processor = null;
        this.audioCtx = null;
        this.active = false;
        this.state = 'off';
        this.ttsPlayer = new _CallTTSPlayer();
        this._elapsed = 0;
        this._timer = null;
    }

    async start() {
        if (this.active) return;
        try {
            this.stream = await navigator.mediaDevices.getUserMedia({
                audio: { sampleRate: 16000, channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true }
            });
        } catch (e) {
            showToast('Microphone access denied');
            return;
        }
        this.active = true;
        this._elapsed = 0;
        this._timer = setInterval(() => { this._elapsed++; this._updateTimer(); }, 1000);

        const wsProto = location.protocol === 'https:' ? 'wss:' : 'ws:';
        this.ws = new WebSocket(`${wsProto}//${location.host}/voice/call`);
        this.ws.binaryType = 'arraybuffer';

        this.ws.onmessage = (e) => this._onMessage(JSON.parse(e.data));
        this.ws.onclose = () => { if (this.active) this.stop(); };
        this.ws.onerror = () => { if (this.active) this.stop(); };

        this.ws.onopen = () => {
            this._startMicStream();
            this._showCallUI();
        };
    }

    stop() {
        this.active = false;
        if (this._timer) { clearInterval(this._timer); this._timer = null; }
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({ type: 'end_call' }));
            this.ws.close();
        }
        this.ws = null;
        if (this.processor) { this.processor.disconnect(); this.processor = null; }
        if (this.audioCtx) { this.audioCtx.close().catch(() => {}); this.audioCtx = null; }
        if (this.stream) { this.stream.getTracks().forEach(t => t.stop()); this.stream = null; }
        this.ttsPlayer.stop();
        this._hideCallUI();
        this.state = 'off';
    }

    _startMicStream() {
        const TARGET_SR = 16000;
        this.audioCtx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: TARGET_SR });
        const actualSR = this.audioCtx.sampleRate;
        const needResample = actualSR !== TARGET_SR;
        const source = this.audioCtx.createMediaStreamSource(this.stream);
        this.processor = this.audioCtx.createScriptProcessor(4096, 1, 1);
        this.processor.onaudioprocess = (e) => {
            if (!this.active || !this.ws || this.ws.readyState !== WebSocket.OPEN) return;
            let float32 = e.inputBuffer.getChannelData(0);
            if (needResample) {
                const ratio = TARGET_SR / actualSR;
                const outLen = Math.round(float32.length * ratio);
                const out = new Float32Array(outLen);
                for (let i = 0; i < outLen; i++) {
                    const idx = i / ratio;
                    const lo = Math.floor(idx);
                    const hi = Math.min(lo + 1, float32.length - 1);
                    const frac = idx - lo;
                    out[i] = float32[lo] * (1 - frac) + float32[hi] * frac;
                }
                float32 = out;
            }
            const int16 = new Int16Array(float32.length);
            for (let i = 0; i < float32.length; i++) {
                int16[i] = Math.max(-32768, Math.min(32767, Math.round(float32[i] * 32767)));
            }
            this.ws.send(int16.buffer);
        };
        source.connect(this.processor);
        this.processor.connect(this.audioCtx.destination);
    }

    _onMessage(msg) {
        switch (msg.type) {
            case 'state':
                this.state = msg.state;
                this._updateStateUI(msg.state);
                break;
            case 'transcript':
                this._showTranscript('user', msg.text);
                break;
            case 'chunk':
                this._appendAssistantChunk(msg.chunk);
                break;
            case 'audio':
                this.ttsPlayer.enqueue(msg.audio);
                break;
            case 'response_done':
                this._finalizeAssistant(msg.text);
                break;
            case 'interrupted':
                this.ttsPlayer.stop();
                this._showStatus('Interrupted — listening...');
                break;
            case 'activity':
                this._showActivity(msg.message || msg.step || 'Working...');
                break;
            case 'thinking':
                this._showActivity(`Thinking: ${msg.title || ''}`);
                break;
        }
    }

    _showCallUI() {
        const overlay = document.getElementById('call-overlay');
        if (overlay) { overlay.style.display = 'flex'; overlay.style.opacity = '1'; }
        this._updateStateUI('listening');
    }

    _hideCallUI() {
        const overlay = document.getElementById('call-overlay');
        if (overlay) { overlay.style.opacity = '0'; setTimeout(() => { overlay.style.display = 'none'; }, 300); }
    }

    _updateStateUI(state) {
        const dot = document.getElementById('call-state-dot');
        const label = document.getElementById('call-state-label');
        const ring = document.getElementById('call-pulse-ring');
        if (dot) dot.className = 'call-dot call-dot--' + state;
        if (label) label.textContent = state === 'listening' ? 'Listening...' : state === 'processing' ? 'Thinking...' : state === 'speaking' ? 'Speaking...' : state;
        if (ring) ring.className = 'call-pulse-ring' + (state === 'listening' ? ' pulse-listen' : state === 'speaking' ? ' pulse-speak' : '');
    }

    _updateTimer() {
        const el = document.getElementById('call-timer');
        if (!el) return;
        const m = Math.floor(this._elapsed / 60).toString().padStart(2, '0');
        const s = (this._elapsed % 60).toString().padStart(2, '0');
        el.textContent = `${m}:${s}`;
    }

    _showTranscript(role, text) {
        const log = document.getElementById('call-transcript');
        if (!log) return;
        const div = document.createElement('div');
        div.className = 'call-msg call-msg--' + role;
        div.textContent = (role === 'user' ? 'You: ' : 'Jarvis: ') + text;
        log.appendChild(div);
        log.scrollTop = log.scrollHeight;
    }

    _appendAssistantChunk(chunk) {
        const log = document.getElementById('call-transcript');
        if (!log) return;
        let last = log.querySelector('.call-msg--assistant:last-child._streaming');
        if (!last) {
            last = document.createElement('div');
            last.className = 'call-msg call-msg--assistant _streaming';
            last.textContent = 'Jarvis: ';
            log.appendChild(last);
        }
        last.textContent += chunk;
        log.scrollTop = log.scrollHeight;
    }

    _finalizeAssistant(text) {
        const log = document.getElementById('call-transcript');
        if (!log) return;
        const s = log.querySelector('._streaming');
        if (s) s.classList.remove('_streaming');
    }

    _showStatus(msg) {
        const label = document.getElementById('call-state-label');
        if (label) label.textContent = msg;
    }

    _showActivity(msg) {
        const label = document.getElementById('call-state-label');
        if (label) label.textContent = msg;
        const log = document.getElementById('call-transcript');
        if (!log) return;
        const div = document.createElement('div');
        div.className = 'call-msg call-msg--activity';
        div.textContent = msg;
        log.appendChild(div);
        log.scrollTop = log.scrollHeight;
    }
}

class _CallTTSPlayer {
    constructor() {
        this.queue = [];
        this.playing = false;
        this.audio = new Audio();
        this.audio.addEventListener('ended', () => this._next());
        this.audio.addEventListener('error', () => this._next());
    }
    enqueue(b64) {
        this.queue.push(b64);
        if (!this.playing) this._next();
    }
    stop() {
        this.queue = [];
        this.playing = false;
        this.audio.pause();
        this.audio.src = '';
    }
    _next() {
        if (!this.queue.length) { this.playing = false; return; }
        this.playing = true;
        const b64 = this.queue.shift();
        this.audio.src = 'data:audio/mp3;base64,' + b64;
        this.audio.play().catch(() => this._next());
    }
}

let liveCall = null;

function toggleLiveCall() {
    if (!liveCall) liveCall = new LiveCallMode();
    if (liveCall.active) {
        liveCall.stop();
    } else {
        liveCall.start();
    }
}

/* ── Health Check ─────────────────────────────────────────────── */
async function checkHealth() {
    try {
        const r = await fetch(`${API}/health`, { signal: AbortSignal.timeout(5000) });
        const d = await r.json();
        const ok = d.status === 'healthy';
        statusDot.classList.toggle('offline', !ok);
        statusText.textContent = ok ? 'Online' : 'Offline';
    } catch {
        statusDot.classList.add('offline');
        statusText.textContent = 'Offline';
    }
}

/* ══════════════════════════════════════════════════════════════════
   EVENT BINDING
   ══════════════════════════════════════════════════════════════════ */
function bindEvents() {
    sendBtn.addEventListener('click', () => { if (!isStreaming) sendMessage(); });
    messageInput.addEventListener('keydown', e => {
        if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (!isStreaming) sendMessage(); }
    });
    messageInput.addEventListener('input', () => {
        autoResizeInput();
        const len = messageInput.value.length;
        charCount.textContent = len > 100 ? `${len.toLocaleString()} / 32,000` : '';
    });
    micBtn.addEventListener('click', () => { isListening ? stopListening() : startListening(); });
    ttsBtn.addEventListener('click', () => {
        ttsPlayer.enabled = !ttsPlayer.enabled;
        ttsBtn.classList.toggle('tts-active', ttsPlayer.enabled);
        if (!ttsPlayer.enabled) ttsPlayer.stop();
    });
    newChatBtn.addEventListener('click', newChat);
    if (exportBtn) exportBtn.addEventListener('click', exportCurrentChat);
    btnGeneral.addEventListener('click',  () => setMode('general'));
    btnRealtime.addEventListener('click', () => setMode('realtime'));
    document.querySelectorAll('.chip').forEach(c => {
        c.addEventListener('click', () => { if (!isStreaming) sendMessage(c.dataset.msg); });
    });

    if (searchResultsToggle) {
        searchResultsToggle.addEventListener('click', () => {
            if (searchResultsWidget) searchResultsWidget.classList.add('open');
        });
    }
    if (searchResultsClose && searchResultsWidget) {
        searchResultsClose.addEventListener('click', () => searchResultsWidget.classList.remove('open'));
    }

    tabChat.addEventListener('click',     () => switchView('chat'));
    tabGraph.addEventListener('click',    () => switchView('graph'));
    tabActivity.addEventListener('click', () => switchView('activity'));

    // Mobile bottom nav
    mnavChat?.addEventListener('click',     () => switchView('chat'));
    mnavGraph?.addEventListener('click',    () => switchView('graph'));
    mnavActivity?.addEventListener('click', () => switchView('activity'));

    $('graph-zoom-in').addEventListener('click',  () => { graphState.zoom = Math.min(graphState.zoom * 1.3, 5); renderGraph(); });
    $('graph-zoom-out').addEventListener('click', () => { graphState.zoom = Math.max(graphState.zoom / 1.3, 0.2); renderGraph(); });
    $('graph-refresh').addEventListener('click',  () => fetchGraph());

    // Attach (image upload)
    if (attachBtn && attachInput) {
        attachBtn.addEventListener('click', () => {
            if (currentMode !== 'general') return;
            attachInput.click();
        });
        attachInput.addEventListener('change', e => {
            const file = e.target.files[0];
            if (!file) return;
            const previewUrl = URL.createObjectURL(file);
            pendingAttachment = { file, previewUrl };
            renderAttachPreview(file, previewUrl);
            attachBtn.classList.add('attach-active');
            attachInput.value = '';
        });
    }

    // History sidebar
    if (historyBtn) {
        historyBtn.addEventListener('click', () => {
            historySidebar.classList.add('open');
            historySidebar.setAttribute('aria-hidden', 'false');
            fetchSessionHistory();
        });
    }
    if (historyClose) {
        historyClose.addEventListener('click', () => {
            historySidebar.classList.remove('open');
            historySidebar.setAttribute('aria-hidden', 'true');
        });
    }

    initGraphPan();
}

function autoResizeInput() {
    messageInput.style.height = 'auto';
    messageInput.style.height = Math.min(messageInput.scrollHeight, 120) + 'px';
}

/* ── Mode Switch ──────────────────────────────────────────────── */
function setMode(mode) {
    currentMode = mode;
    btnGeneral.classList.toggle('active', mode === 'general');
    btnRealtime.classList.toggle('active', mode === 'realtime');
    modeSlider.classList.toggle('right', mode === 'realtime');
    modeLabel.textContent = mode === 'general' ? 'General Mode' : 'Realtime Mode';
}

/* ── View Tabs ────────────────────────────────────────────────── */
function switchView(view) {
    currentView = view;
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    $(`view-${view}`).classList.add('active');

    // Sync header tabs
    [tabChat, tabGraph, tabActivity].forEach(t => t.classList.remove('active'));
    $(`tab-${view}`).classList.add('active');

    tabSlider.className = 'view-tab-slider';
    if (view === 'graph')    tabSlider.classList.add('pos-1');
    if (view === 'activity') tabSlider.classList.add('pos-2');

    // Sync mobile bottom nav
    [mnavChat, mnavGraph, mnavActivity].forEach(b => b?.classList.remove('active'));
    if (view === 'chat')     mnavChat?.classList.add('active');
    if (view === 'graph')    mnavGraph?.classList.add('active');
    if (view === 'activity') mnavActivity?.classList.add('active');

    if (view === 'graph')    fetchGraph();
    if (view === 'activity') { fetchSoulState(); fetchUsageStats(); fetchReminders(); fetchSkills(); }
}

/* ── New Chat ─────────────────────────────────────────────────── */
function newChat() {
    if (ttsPlayer) ttsPlayer.stop();
    sessionId = null;
    chatMessages.innerHTML = '';
    chatMessages.appendChild(createWelcome());
    messageInput.value = '';
    autoResizeInput();
    setGreeting();
    if (searchResultsWidget) searchResultsWidget.classList.remove('open');
    if (searchResultsToggle) searchResultsToggle.style.display = 'none';
}

function createWelcome() {
    const h = new Date().getHours();
    let g = 'Good evening.';
    if (h < 12) g = 'Good morning.';
    else if (h < 17) g = 'Good afternoon.';
    else if (h >= 22) g = 'Burning the midnight oil?';
    const div = document.createElement('div');
    div.className = 'welcome-screen'; div.id = 'welcome-screen';
    div.innerHTML = `
        <div class="welcome-icon"><svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg></div>
        <h2 class="welcome-title">${g}</h2>
        <p class="welcome-sub">How may I assist you today?</p>
        <div class="welcome-chips">
            <button class="chip" data-msg="What can you do?">What can you do?</button>
            <button class="chip" data-msg="Open YouTube for me">Open YouTube</button>
            <button class="chip" data-msg="Tell me a fun fact">Fun fact</button>
            <button class="chip" data-msg="Play some music">Play music</button>
        </div>`;
    div.querySelectorAll('.chip').forEach(c => {
        c.addEventListener('click', () => { if (!isStreaming) sendMessage(c.dataset.msg); });
    });
    return div;
}

/* ══════════════════════════════════════════════════════════════════
   MESSAGE RENDERING
   ══════════════════════════════════════════════════════════════════ */
function isUrlLike(str) {
    if (!str || typeof str !== 'string') return false;
    const s = str.trim();
    return s.length > 40 && (/^https?:\/\//i.test(s) || /\%2f|\%3a|\.com\/|\.org\//i.test(s));
}
function friendlyUrlLabel(url) {
    if (!url || typeof url !== 'string') return 'View source';
    try {
        const u = new URL(url.startsWith('http') ? url : 'https://' + url);
        const host = u.hostname.replace(/^www\./, '');
        const path = u.pathname !== '/' ? u.pathname.slice(0, 20) + (u.pathname.length > 20 ? '…' : '') : '';
        return path ? host + path : host;
    } catch (_) { return url.length > 40 ? url.slice(0, 37) + '…' : url; }
}
function truncateSnippet(text, maxLen) {
    if (!text || typeof text !== 'string') return '';
    const t = text.trim();
    return t.length <= maxLen ? t : t.slice(0, maxLen).trim() + '…';
}
function renderSearchResults(payload) {
    if (!payload) return;
    if (searchResultsQuery) searchResultsQuery.textContent = (payload.query || '').trim() || 'Search';
    if (searchResultsAnswer) searchResultsAnswer.textContent = (payload.answer || '').trim() || '';
    if (!searchResultsList) return;
    searchResultsList.innerHTML = '';
    const results = payload.results || [];
    for (const r of results) {
        let title = (r.title || '').trim();
        let content = (r.content || '').trim();
        const url = (r.url || '').trim();
        if (isUrlLike(title)) title = friendlyUrlLabel(url) || 'Source';
        if (!title) title = friendlyUrlLabel(url) || 'Source';
        if (isUrlLike(content)) content = '';
        content = truncateSnippet(content, 220);
        const score = r.score != null ? Math.round((r.score || 0) * 100) : null;
        const card = document.createElement('div');
        card.className = 'search-result-card';
        const urlDisplay = url ? escapeHtml(friendlyUrlLabel(url)) : '';
        const urlSafe = url ? url.replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;') : '';
        card.innerHTML = `
            <div class="card-title">${escapeHtml(title)}</div>
            ${content ? `<div class="card-content">${escapeHtml(content)}</div>` : ''}
            ${url ? `<a href="${urlSafe}" target="_blank" rel="noopener" class="card-url" title="${escapeAttr(url)}">${urlDisplay}</a>` : ''}
            ${score != null ? `<div class="card-score">Relevance: ${escapeHtml(String(score))}%</div>` : ''}`;
        searchResultsList.appendChild(card);
    }
}
function escapeAttr(str) {
    if (typeof str !== 'string') return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML.replace(/"/g, '&quot;');
}
function escapeHtml(str) {
    if (typeof str !== 'string') return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}
function hideWelcome() { const w = document.getElementById('welcome-screen'); if (w) w.remove(); }

const AVATAR_ICON_USER = '<svg class="msg-avatar-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>';
const AVATAR_ICON_ASSISTANT = '<svg class="msg-avatar-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="2"/><path d="M12 7v4"/><circle cx="9" cy="16" r="1" fill="currentColor"/><circle cx="15" cy="16" r="1" fill="currentColor"/></svg>';

function addMessage(role, text) {
    hideWelcome();
    const msg = document.createElement('div');
    msg.className = `message ${role}`;
    const avatar = document.createElement('div');
    avatar.className = 'msg-avatar';
    avatar.innerHTML = role === 'assistant' ? AVATAR_ICON_ASSISTANT : AVATAR_ICON_USER;
    const body = document.createElement('div');
    body.className = 'msg-body';
    const label = document.createElement('div');
    label.className = 'msg-label';
    label.textContent = role === 'assistant' ? `Jarvis  (${currentMode === 'realtime' ? 'Realtime' : 'General'})` : 'You';
    const content = document.createElement('div');
    content.className = 'msg-content';
    content.textContent = text;
    body.appendChild(label);
    body.appendChild(content);
    msg.appendChild(avatar);
    msg.appendChild(body);
    chatMessages.appendChild(msg);
    scrollToBottom();
    return content;
}

function addTypingIndicator() {
    hideWelcome();
    const msg = document.createElement('div');
    msg.className = 'message assistant'; msg.id = 'typing-msg';
    const avatar = document.createElement('div');
    avatar.className = 'msg-avatar';
    avatar.innerHTML = AVATAR_ICON_ASSISTANT;
    const body = document.createElement('div');
    body.className = 'msg-body';
    const label = document.createElement('div');
    label.className = 'msg-label';
    label.textContent = `Jarvis  (${currentMode === 'realtime' ? 'Realtime' : 'General'})`;
    const content = document.createElement('div');
    content.className = 'msg-content';
    content.innerHTML = '<span class="typing-dots"><span></span><span></span><span></span></span>';
    const statusLine = document.createElement('div');
    statusLine.className = 'msg-status';
    statusLine.id = 'msg-status-current';
    body.appendChild(label);
    body.appendChild(content);
    body.appendChild(statusLine);
    msg.appendChild(avatar);
    msg.appendChild(body);
    chatMessages.appendChild(msg);
    scrollToBottom();
    return content;
}

function removeTypingIndicator() { const t = document.getElementById('typing-msg'); if (t) t.remove(); }
function scrollToBottom() { requestAnimationFrame(() => { chatMessages.scrollTop = chatMessages.scrollHeight; }); }

/* ══════════════════════════════════════════════════════════════════
   SEND MESSAGE + SSE STREAMING
   ══════════════════════════════════════════════════════════════════ */
async function sendMessage(textOverride) {
    const text = (textOverride || messageInput.value).trim();
    if (!text || isStreaming) return;
    messageInput.value = '';
    autoResizeInput();
    charCount.textContent = '';

    // Capture and clear attachment before anything async
    const attachment = pendingAttachment;
    clearAttachment();

    addMessage('user', text);
    addTypingIndicator();
    isStreaming = true;
    sendBtn.disabled = true;
    if (ttsPlayer) { ttsPlayer.reset(); ttsPlayer.unlock(); }

    const useAgent = currentMode === 'general';
    const useImage = useAgent && attachment !== null;
    addActivityLog('info', `User sent message in ${currentMode} mode${useImage ? ' (with image)' : ''}`);

    try {
        let res;
        if (useImage) {
            const form = new FormData();
            form.append('message', text);
            if (sessionId) form.append('session_id', sessionId);
            form.append('image', attachment.file);
            res = await fetch(`${API}/agent/stream-with-image`, { method: 'POST', body: form });
        } else {
            const endpoint = currentMode === 'realtime' ? '/chat/realtime/stream' : (useAgent ? '/agent/stream' : '/chat/stream');
            const body = useAgent
                ? { message: text, session_id: sessionId, tts: !!(ttsPlayer && ttsPlayer.enabled), approved: true }
                : { message: text, session_id: sessionId, tts: !!(ttsPlayer && ttsPlayer.enabled) };
            res = await fetch(`${API}${endpoint}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            });
        }

        if (!res.ok) {
            const err = await res.json().catch(() => null);
            throw new Error(err?.detail || `HTTP ${res.status}`);
        }

        removeTypingIndicator();
        const contentEl = addMessage('assistant', '');
        const placeholder = currentMode === 'realtime' ? 'Searching...' : 'Thinking...';
        contentEl.innerHTML = `<span class="msg-stream-text">${placeholder}</span>`;
        scrollToBottom();

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let sseBuffer = '';
        let fullResponse = '';
        let cursorEl = null;
        let streamDone = false;

        while (true) {
            const { done, value } = await reader.read();
            if (done || streamDone) break;
            sseBuffer += decoder.decode(value, { stream: true });
            const lines = sseBuffer.split('\n');
            sseBuffer = lines.pop();
            for (const line of lines) {
                if (!line.startsWith('data: ')) continue;
                try {
                    const data = JSON.parse(line.slice(6));
                    if (data.session_id) sessionId = data.session_id;
                    if (data.type === 'activity' && data.message) {
                        addActivityLog('info', data.message);
                        // Mirror live agent step into the typing bubble's status line
                        const statusEl = document.getElementById('msg-status-current');
                        if (statusEl) statusEl.textContent = data.message;
                    }
                    if (data.search_results) {
                        renderSearchResults(data.search_results);
                        if (searchResultsToggle) searchResultsToggle.style.display = '';
                        if (searchResultsWidget) searchResultsWidget.classList.add('open');
                        addActivityLog('success', 'Search results received');
                    }
                    if (data.chunk) {
                        fullResponse += data.chunk;
                        // Auto-collapse thinking panel when answer starts
                        const thinkBox = contentEl.querySelector('.thinking-steps');
                        if (thinkBox && thinkBox.open && fullResponse.length > 20) {
                            thinkBox.open = false;
                            const lbl = thinkBox.querySelector('.thinking-label');
                            if (lbl) lbl.textContent = 'Thought process';
                        }
                        const textSpan = contentEl.querySelector('.msg-stream-text');
                        if (textSpan) textSpan.textContent = fullResponse;
                        if (!cursorEl) {
                            cursorEl = document.createElement('span');
                            cursorEl.className = 'stream-cursor';
                            cursorEl.textContent = '|';
                            contentEl.appendChild(cursorEl);
                        }
                        scrollToBottom();
                    }
                    if (data.type === 'thinking' && data.title) {
                        let thinkBox = contentEl.querySelector('.thinking-steps');
                        if (!thinkBox) {
                            thinkBox = document.createElement('details');
                            thinkBox.className = 'thinking-steps';
                            thinkBox.open = true;
                            thinkBox._stepCount = 0;
                            const summary = document.createElement('summary');
                            summary.innerHTML = '<span class="thinking-label">Thinking</span><span class="thinking-count"></span>';
                            thinkBox.appendChild(summary);
                            contentEl.insertBefore(thinkBox, contentEl.firstChild);
                        }
                        thinkBox._stepCount = (thinkBox._stepCount || 0) + 1;
                        const countEl = thinkBox.querySelector('.thinking-count');
                        if (countEl) countEl.textContent = `${thinkBox._stepCount} step${thinkBox._stepCount > 1 ? 's' : ''}`;
                        const confClass = (data.confidence === 'high') ? 'conf-high' : (data.confidence === 'low') ? 'conf-low' : 'conf-med';
                        const step = document.createElement('div');
                        step.className = `thinking-step ${confClass}`;
                        step.innerHTML = `<strong>${escapeHtml(data.title)}</strong> <span>${escapeHtml(data.content)}</span>`;
                        thinkBox.appendChild(step);
                        scrollToBottom();
                    }
                    if (data.audio && ttsPlayer) ttsPlayer.enqueue(data.audio);
                    if (data.type === 'client_action' && data.action === 'open_url' && data.url) {
                        // Open the URL on THIS device's browser (phone, tablet, TV, etc.)
                        window.open(data.url, '_blank', 'noopener');
                        addActivityLog('success', `Opening ${data.url} on your device`);
                    }
                    if (data.type === 'client_action' && data.action === 'pc_auth_required') {
                        // Store the pending request and show the PC code dialog
                        _pendingPcRequest = data.original_request || messageInput.value;
                        _showPcAuthModal();
                    }
                    if (data.error) throw new Error(data.error);
                    if (data.done) { streamDone = true; break; }
                } catch (parseErr) {
                    if (parseErr.message && !parseErr.message.includes('JSON')) throw parseErr;
                }
            }
        }
        if (cursorEl) cursorEl.remove();
        const textSpan = contentEl.querySelector('.msg-stream-text');
        if (textSpan && !fullResponse) textSpan.textContent = '(No response)';
        addActivityLog('success', `Response received (${fullResponse.length} chars)`);
        fetchUsageStats();
    } catch (err) {
        removeTypingIndicator();
        addMessage('assistant', `Something went wrong: ${err.message}`);
        addActivityLog('error', `Error: ${err.message}`);
    } finally {
        isStreaming = false;
        sendBtn.disabled = false;
    }
}

/* ══════════════════════════════════════════════════════════════════
   ATTACHMENT
   ══════════════════════════════════════════════════════════════════ */
function clearAttachment() {
    if (pendingAttachment && pendingAttachment.previewUrl) {
        URL.revokeObjectURL(pendingAttachment.previewUrl);
    }
    pendingAttachment = null;
    if (attachPreview) { attachPreview.innerHTML = ''; attachPreview.classList.remove('visible'); }
    if (attachBtn) attachBtn.classList.remove('attach-active');
    if (attachInput) attachInput.value = '';
}

function renderAttachPreview(file, previewUrl) {
    if (!attachPreview) return;
    attachPreview.innerHTML = '';
    const chip = document.createElement('div');
    chip.className = 'attach-chip';
    const img = document.createElement('img');
    img.src = previewUrl;
    img.className = 'attach-chip-img';
    img.alt = file.name;
    const nameEl = document.createElement('span');
    nameEl.className = 'attach-chip-name';
    nameEl.textContent = file.name;
    const removeBtn = document.createElement('button');
    removeBtn.className = 'attach-remove';
    removeBtn.title = 'Remove attachment';
    removeBtn.textContent = '×';
    removeBtn.addEventListener('click', clearAttachment);
    chip.appendChild(img);
    chip.appendChild(nameEl);
    chip.appendChild(removeBtn);
    attachPreview.appendChild(chip);
    attachPreview.classList.add('visible');
}

/* ══════════════════════════════════════════════════════════════════
   CHAT EXPORT
   ══════════════════════════════════════════════════════════════════ */
async function exportCurrentChat() {
    if (!sessionId) { showToast('No active conversation to export.', 'warning'); return; }
    try {
        const r = await fetch(`${API}/chat/export/${sessionId}`);
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const data = await r.json();
        await navigator.clipboard.writeText(data.content);
        showToast('Conversation copied to clipboard as Markdown ✓', 'success');
        if (exportBtn) {
            exportBtn.style.opacity = '1';
            setTimeout(() => { exportBtn.style.opacity = '0.6'; }, 2000);
        }
    } catch (err) {
        // Fallback: build from DOM if API failed
        const msgs = document.querySelectorAll('.message');
        if (!msgs.length) { showToast('Nothing to export.', 'warning'); return; }
        const lines = ['# Jarvis Conversation\n'];
        msgs.forEach(m => {
            const isUser = m.classList.contains('user');
            const text = m.querySelector('.msg-stream-text, .message-text')?.innerText || '';
            lines.push(`**${isUser ? 'You' : 'Jarvis'}**: ${text}\n`);
        });
        try {
            await navigator.clipboard.writeText(lines.join('\n'));
            showToast('Conversation copied to clipboard ✓', 'success');
        } catch (_) {
            showToast('Export failed: ' + err.message, 'error');
        }
    }
}

/* ══════════════════════════════════════════════════════════════════
   HISTORY SIDEBAR
   ══════════════════════════════════════════════════════════════════ */
let _allSessions    = [];
// Default to own device; 'all' only after cross-device unlock
let _historyDeviceFilter = _DEVICE_ID;

// Colour palette cycling for device badges
const _DEVICE_COLORS = ['#7c6aef','#ef6a9b','#6aefcd','#efb06a','#6ab5ef','#b06aef'];
const _deviceColor = (() => {
    const map = {};
    let i = 0;
    return (id) => { if (!map[id]) map[id] = _DEVICE_COLORS[i++ % _DEVICE_COLORS.length]; return map[id]; };
})();

function _deviceIcon(name = '') {
    const n = name.toLowerCase();
    if (n.includes('phone') || n.includes('iphone') || n.includes('android phone')) return '📱';
    if (n.includes('ipad') || n.includes('tablet'))   return '📲';
    if (n.includes('tv'))                             return '📺';
    if (n.includes('mac'))                            return '💻';
    return '🖥️';
}

function _renderDeviceTabs() {
    const bar = document.getElementById('history-device-tabs');
    if (!bar) return;
    // Collect unique devices
    const devices = {};
    _allSessions.forEach(s => {
        const id = s.device_id || 'default';
        if (!devices[id]) devices[id] = { id, name: s.device_name || id, count: 0 };
        devices[id].count++;
    });
    const devList = Object.values(devices);
    if (devList.length <= 1) { bar.style.display = 'none'; return; }
    bar.style.display = 'flex';
    bar.innerHTML = '';

    // "All" tab
    const all = document.createElement('button');
    all.className = 'device-tab' + (_historyDeviceFilter === 'all' ? ' active' : '');
    all.textContent = `All (${_allSessions.length})`;
    all.addEventListener('click', () => { _historyDeviceFilter = 'all'; _renderDeviceTabs(); _renderSessionList(); });
    bar.appendChild(all);

    devList.forEach(d => {
        const btn = document.createElement('button');
        btn.className = 'device-tab' + (_historyDeviceFilter === d.id ? ' active' : '');
        btn.innerHTML = `<span style="color:${_deviceColor(d.id)}">${_deviceIcon(d.name)}</span> ${escapeHtml(d.name)} <span class="device-tab-count">${d.count}</span>`;
        btn.addEventListener('click', () => { _historyDeviceFilter = d.id; _renderDeviceTabs(); _renderSessionList(); });
        bar.appendChild(btn);
    });
}

function _isOwnDevice(s) {
    const sid = (s.device_id || 'default');
    return sid === _DEVICE_ID || sid === 'default';
}

function _renderSessionList(filter = '') {
    if (!historyList) return;
    const q = filter.trim().toLowerCase();

    // Always show ALL sessions — never filter by device.
    // Other devices' content is blurred unless unlocked.
    let sessions = _allSessions;

    // Text search only applies to own device (we can't search hidden content)
    const filtered = q
        ? sessions.filter(s => _isOwnDevice(s)
            ? (s.preview || '').toLowerCase().includes(q)
            : true)   // always show other devices even if they don't match search
        : sessions;

    historyList.innerHTML = '';
    if (!filtered.length) {
        historyList.innerHTML = `<p class="text-muted history-empty">${q ? 'No matches.' : 'No conversations yet.'}</p>`;
        return;
    }

    const frag = document.createDocumentFragment();
    for (const s of filtered) {
        const ownDevice = _isOwnDevice(s);
        const unlocked  = _xdevUnlocked || !_xdevLocked;
        const canSee    = ownDevice || unlocked;

        const item = document.createElement('div');
        item.className = 'history-item' + (s.session_id === sessionId ? ' active' : '') + (!canSee ? ' history-locked' : '');

        const date = s.modified
            ? new Date(s.modified * 1000).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
            : '';

        const devColor = _deviceColor(s.device_id || 'default');
        const devBadge = !ownDevice
            ? `<span class="device-badge" style="color:${devColor}">${_deviceIcon(s.device_name || '')} ${escapeHtml(s.device_name || 'Other')}</span>`
            : '';

        let previewHtml;
        if (canSee) {
            const raw = escapeHtml(s.preview || 'Empty session');
            previewHtml = q && ownDevice
                ? raw.replace(new RegExp(`(${escapeHtml(q)})`, 'gi'), '<mark>$1</mark>')
                : raw;
        } else {
            previewHtml = `<span class="history-preview-locked">🔒 ${escapeHtml(s.device_name || 'Other device')} — tap to unlock</span>`;
        }

        item.innerHTML = `
            <div class="history-preview">${previewHtml}</div>
            <div class="history-meta">
                ${devBadge}
                <span>${canSee ? s.message_count + ' msg' + (s.message_count !== 1 ? 's' : '') : '••• msgs'}</span>
                ${date ? `<span>${date}</span>` : ''}
            </div>`;

        if (canSee) {
            item.addEventListener('click', () => loadSession(s.session_id));
        } else {
            item.addEventListener('click', () => _xdevOpenModal());
            item.style.cursor = 'pointer';
        }
        frag.appendChild(item);
    }
    historyList.appendChild(frag);
}

/* ── Cross-device lock state ──────────────────────────────────────────────
   _xdevUnlocked: true once the secret code has been entered this session.
   Stored in sessionStorage so it resets when the tab is closed.
   _xdevLocked:   whether a CROSS_DEVICE_CODE is configured on the server.
   ──────────────────────────────────────────────────────────────────────── */
let _xdevLocked    = false;   // populated from server on first open
let _xdevUnlocked  = !!sessionStorage.getItem('jarvis_xdev_unlocked');

async function _initXdevStrip() {
    const strip = document.getElementById('xdev-strip');
    const label = document.getElementById('xdev-label');
    if (!strip) return;
    try {
        const r = await fetch(`${API}/auth/cross-device-status`);
        const d = await r.json();
        _xdevLocked = !!d.locked;
    } catch (_) { _xdevLocked = false; }

    // Always show the strip — even if unlocked, let user re-lock
    strip.style.display = 'flex';
    _updateXdevStrip();

    if (!document.getElementById('xdev-lock-btn').dataset.wired) {
        document.getElementById('xdev-lock-btn').dataset.wired = '1';
        document.getElementById('xdev-lock-btn').addEventListener('click', _xdevBtnClick);
        document.getElementById('xdev-cancel-btn')?.addEventListener('click', _xdevCloseModal);
        document.getElementById('xdev-confirm-btn')?.addEventListener('click', _xdevSubmitCode);
        document.getElementById('xdev-code-input')?.addEventListener('keydown', e => {
            if (e.key === 'Enter') _xdevSubmitCode();
            if (e.key === 'Escape') _xdevCloseModal();
        });
    }
}

function _updateXdevStrip() {
    const label = document.getElementById('xdev-label');
    const btn   = document.getElementById('xdev-lock-btn');
    if (!label || !btn) return;
    if (!_xdevLocked) {
        // No code configured — show all freely
        label.textContent = 'All devices visible';
        btn.style.opacity = '0.5'; btn.style.cursor = 'default';
        btn.onclick = null;
    } else if (_xdevUnlocked) {
        label.textContent = '🔓 Other devices unlocked — tap to lock';
        btn.style.opacity = '1'; btn.style.cursor = 'pointer';
    } else {
        label.textContent = '🔒 View other devices';
        btn.style.opacity = '1'; btn.style.cursor = 'pointer';
    }
}

function _xdevBtnClick() {
    if (!_xdevLocked) return;
    if (_xdevUnlocked) {
        // Re-lock
        _xdevUnlocked = false;
        sessionStorage.removeItem('jarvis_xdev_unlocked');
        _updateXdevStrip();
        _renderDeviceTabs();
        const q = document.getElementById('history-search');
        _renderSessionList(q ? q.value : '');
    } else {
        _xdevOpenModal();
    }
}

function _xdevOpenModal() {
    const m = document.getElementById('xdev-modal');
    if (m) { m.style.display = 'flex'; document.getElementById('xdev-code-input')?.focus(); }
    document.getElementById('xdev-error').textContent = '';
}
function _xdevCloseModal() {
    const m = document.getElementById('xdev-modal');
    if (m) m.style.display = 'none';
    if (document.getElementById('xdev-code-input')) document.getElementById('xdev-code-input').value = '';
}

async function _xdevSubmitCode() {
    const input = document.getElementById('xdev-code-input');
    const errEl = document.getElementById('xdev-error');
    const code  = (input?.value || '').trim();
    if (!code) return;
    try {
        const r = await fetch(`${API}/auth/cross-device`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ code }),
        });
        const d = await r.json();
        if (d.ok) {
            _xdevUnlocked = true;
            sessionStorage.setItem('jarvis_xdev_unlocked', '1');
            _xdevCloseModal();
            _updateXdevStrip();
            _renderDeviceTabs();
            const q = document.getElementById('history-search');
            _renderSessionList(q ? q.value : '');
        } else {
            errEl.textContent = 'Wrong code. Try again.';
            input.value = '';
            input.focus();
        }
    } catch (_) {
        errEl.textContent = 'Connection error.';
    }
}

/* ══════════════════════════════════════════════════════════════════
   PC COMMAND AUTH MODAL
   Shown when a mobile user asks to run something on the PC.
   ══════════════════════════════════════════════════════════════════ */
function _showPcAuthModal() {
    const overlay = document.getElementById('pc-auth-overlay');
    const preview = document.getElementById('pc-auth-request-preview');
    const input   = document.getElementById('pc-auth-input');
    const errEl   = document.getElementById('pc-auth-error');
    if (!overlay) return;
    if (preview) preview.textContent = `"${_pendingPcRequest.slice(0, 80)}${_pendingPcRequest.length > 80 ? '…' : ''}"`;
    if (errEl)   errEl.textContent = '';
    if (input)   input.value = '';
    overlay.style.display = 'flex';
    setTimeout(() => input?.focus(), 100);

    if (!overlay.dataset.wired) {
        overlay.dataset.wired = '1';
        document.getElementById('pc-auth-cancel')?.addEventListener('click', _closePcAuthModal);
        document.getElementById('pc-auth-confirm')?.addEventListener('click', _submitPcAuth);
        document.getElementById('pc-auth-input')?.addEventListener('keydown', e => {
            if (e.key === 'Enter')  _submitPcAuth();
            if (e.key === 'Escape') _closePcAuthModal();
        });
    }
}

function _closePcAuthModal() {
    const overlay = document.getElementById('pc-auth-overlay');
    if (overlay) overlay.style.display = 'none';
    _pendingPcRequest = '';
}

async function _submitPcAuth() {
    const input = document.getElementById('pc-auth-input');
    const errEl = document.getElementById('pc-auth-error');
    const code  = (input?.value || '').trim();
    if (!code) return;

    try {
        const r = await fetch(`${API}/auth/pc-command`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ code }),
        });
        const d = await r.json();
        if (d.ok) {
            _PC_OVERRIDE_TOKEN = d.token;
            sessionStorage.setItem('jarvis_pc_token', d.token);
            _closePcAuthModal();
            // Re-send the original request — it will now carry X-PC-Override header
            if (_pendingPcRequest) {
                const req = _pendingPcRequest;
                _pendingPcRequest = '';
                messageInput.value = req;
                await sendMessage();
            }
        } else {
            errEl.textContent = 'Wrong code. Try again.';
            input.value = '';
            input.focus();
        }
    } catch (_) {
        errEl.textContent = 'Connection error.';
    }
}

async function fetchSessionHistory() {
    if (!historyList) return;
    historyList.innerHTML = '<p class="text-muted" style="padding:16px 0">Loading...</p>';

    await _initXdevStrip();

    try {
        const r = await fetch(`${API}/chat/sessions`, { signal: AbortSignal.timeout(8000) });
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        _allSessions = await r.json();
        _renderDeviceTabs();
        const searchEl = document.getElementById('history-search');
        _renderSessionList(searchEl ? searchEl.value : '');
        // Wire search input
        if (searchEl && !searchEl.dataset.wired) {
            searchEl.dataset.wired = '1';
            searchEl.addEventListener('input', () => _renderSessionList(searchEl.value));
        }
    } catch (err) {
        historyList.innerHTML = `<p class="text-muted history-empty">Failed to load: ${escapeHtml(err.message)}</p>`;
    }
}

async function loadSession(id) {
    if (historySidebar) { historySidebar.classList.remove('open'); historySidebar.setAttribute('aria-hidden', 'true'); }
    if (ttsPlayer) ttsPlayer.stop();
    sessionId = id;
    chatMessages.innerHTML = '';
    if (searchResultsWidget) searchResultsWidget.classList.remove('open');
    if (searchResultsToggle) searchResultsToggle.style.display = 'none';
    try {
        const r = await fetch(`${API}/chat/history/${id}`, { signal: AbortSignal.timeout(8000) });
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const data = await r.json();
        const messages = data.messages || [];
        if (!messages.length) { chatMessages.appendChild(createWelcome()); return; }
        for (const msg of messages) {
            if (msg.content && msg.role) addMessage(msg.role, msg.content);
        }
        addActivityLog('info', `Loaded session: ${messages.length} messages`);
    } catch (err) {
        chatMessages.appendChild(createWelcome());
        addActivityLog('warning', `Session load failed: ${err.message}`);
    }
    scrollToBottom();
    // Switch to chat view if not already there
    if (currentView !== 'chat') switchView('chat');
}

/* ══════════════════════════════════════════════════════════════════
   KNOWLEDGE GRAPH
   ══════════════════════════════════════════════════════════════════ */
const NODE_COLORS = {
    person:  '#7c6aef',
    place:   '#51cf66',
    topic:   '#4ecdc4',
    ai:      '#fcc419',
    file:    '#ff6b6b',
    default: 'rgba(255,255,255,0.4)'
};
const NODE_RADIUS = 6;

async function fetchGraph() {
    if (graphLoading) graphLoading.classList.remove('hidden');
    try {
        const r = await fetch(`${API}/soul/graph`, { signal: AbortSignal.timeout(10000) });
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const data = await r.json();

        const nodeSet = new Set();
        const edges = [];
        const triples = data.relationships || [];

        for (const t of triples) {
            const s = t.subject || '';
            const o = t.object || '';
            if (s) nodeSet.add(s);
            if (o) nodeSet.add(o);
            if (s && o) edges.push({ source: s, target: o, label: t.relationship || '' });
        }

        graphState.nodes = [...nodeSet].map(label => ({
            id: label,
            label: label,
            type: guessNodeType(label),
            x: Math.random() * 800 - 400,
            y: Math.random() * 600 - 300,
            vx: 0, vy: 0
        }));
        graphState.edges = edges;

        const nodeCount = data.nodes || graphState.nodes.length;
        const edgeCount = data.edges || graphState.edges.length;
        if (graphStats) graphStats.textContent = `${nodeCount} nodes · ${edgeCount} edges`;
        runForceLayout();
        addActivityLog('info', `Graph loaded: ${nodeCount} nodes, ${edgeCount} edges`);
    } catch (err) {
        console.warn('Graph fetch failed:', err);
        if (graphStats) graphStats.textContent = 'Failed to load';
        addActivityLog('warning', `Graph load failed: ${err.message}`);
    } finally {
        if (graphLoading) graphLoading.classList.add('hidden');
    }
}

function guessNodeType(label) {
    const l = label.toLowerCase();
    if (['jarvis', 'ai', 'assistant', 'bot'].some(k => l.includes(k))) return 'ai';
    if (l.endsWith('.py') || l.endsWith('.js') || l.endsWith('.ts') || l.endsWith('.json')) return 'file';
    return 'topic';
}

function runForceLayout() {
    const nodes = graphState.nodes;
    const edges = graphState.edges;
    if (!nodes.length) { renderGraph(); return; }

    const nodeMap = {};
    nodes.forEach(n => { nodeMap[n.id] = n; });

    const totalIterations = 80;
    const chunkSize = 10; // yield to browser every 10 iterations
    const area = 600 * 600;
    const k = Math.sqrt(area / Math.max(nodes.length, 1));
    const temp0 = 80;

    function runChunk(startIter) {
        const end = Math.min(startIter + chunkSize, totalIterations);
        for (let iter = startIter; iter < end; iter++) {
            const temp = temp0 * (1 - iter / totalIterations);
            for (const n of nodes) { n.vx = 0; n.vy = 0; }

            for (let i = 0; i < nodes.length; i++) {
                for (let j = i + 1; j < nodes.length; j++) {
                    let dx = nodes[i].x - nodes[j].x;
                    let dy = nodes[i].y - nodes[j].y;
                    let dist = Math.sqrt(dx * dx + dy * dy) || 0.01;
                    let force = (k * k) / dist;
                    let fx = (dx / dist) * force;
                    let fy = (dy / dist) * force;
                    nodes[i].vx += fx;
                    nodes[i].vy += fy;
                    nodes[j].vx -= fx;
                    nodes[j].vy -= fy;
                }
            }

            for (const e of edges) {
                const s = nodeMap[e.source];
                const t = nodeMap[e.target];
                if (!s || !t) continue;
                let dx = t.x - s.x;
                let dy = t.y - s.y;
                let dist = Math.sqrt(dx * dx + dy * dy) || 0.01;
                let force = (dist * dist) / k;
                let fx = (dx / dist) * force;
                let fy = (dy / dist) * force;
                s.vx += fx * 0.5;
                s.vy += fy * 0.5;
                t.vx -= fx * 0.5;
                t.vy -= fy * 0.5;
            }

            for (const n of nodes) {
                let disp = Math.sqrt(n.vx * n.vx + n.vy * n.vy) || 0.01;
                let capped = Math.min(disp, temp);
                n.x += (n.vx / disp) * capped;
                n.y += (n.vy / disp) * capped;
            }
        }

        if (end < totalIterations) {
            requestAnimationFrame(() => runChunk(end));
        } else {
            renderGraph();
        }
    }

    requestAnimationFrame(() => runChunk(0));
}

function renderGraph() {
    if (!graphSvg) return;
    const svg = graphSvg;
    const ns = 'http://www.w3.org/2000/svg';
    while (svg.firstChild) svg.removeChild(svg.firstChild);

    const rect = graphContainer.getBoundingClientRect();
    const cx = rect.width / 2;
    const cy = rect.height / 2;
    const z = graphState.zoom;
    const px = graphState.panX;
    const py = graphState.panY;

    const g = document.createElementNS(ns, 'g');
    g.setAttribute('transform', `translate(${cx + px},${cy + py}) scale(${z})`);
    svg.appendChild(g);

    const nodeMap = {};
    graphState.nodes.forEach(n => { nodeMap[n.id] = n; });

    for (const e of graphState.edges) {
        const s = nodeMap[e.source];
        const t = nodeMap[e.target];
        if (!s || !t) continue;
        const line = document.createElementNS(ns, 'line');
        line.setAttribute('x1', s.x); line.setAttribute('y1', s.y);
        line.setAttribute('x2', t.x); line.setAttribute('y2', t.y);
        line.setAttribute('stroke', 'rgba(255,255,255,0.1)');
        line.setAttribute('stroke-width', '1');
        g.appendChild(line);

        if (e.label) {
            const txt = document.createElementNS(ns, 'text');
            txt.setAttribute('x', (s.x + t.x) / 2);
            txt.setAttribute('y', (s.y + t.y) / 2 - 4);
            txt.setAttribute('fill', 'rgba(255,255,255,0.2)');
            txt.setAttribute('font-size', '8');
            txt.setAttribute('text-anchor', 'middle');
            txt.textContent = e.label;
            g.appendChild(txt);
        }
    }

    for (const n of graphState.nodes) {
        const circle = document.createElementNS(ns, 'circle');
        circle.setAttribute('cx', n.x);
        circle.setAttribute('cy', n.y);
        circle.setAttribute('r', NODE_RADIUS);
        circle.setAttribute('fill', NODE_COLORS[n.type] || NODE_COLORS.default);
        circle.setAttribute('stroke', 'rgba(255,255,255,0.15)');
        circle.setAttribute('stroke-width', '1');
        circle.style.cursor = 'pointer';
        circle.style.transition = 'r 0.15s ease';

        circle.addEventListener('mouseenter', (ev) => {
            circle.setAttribute('r', NODE_RADIUS * 1.6);
            const screenX = ev.clientX + 12;
            const screenY = ev.clientY - 8;
            graphTooltip.textContent = `${n.label} (${n.type})`;
            graphTooltip.style.left = screenX + 'px';
            graphTooltip.style.top = screenY + 'px';
            graphTooltip.classList.add('visible');
        });
        circle.addEventListener('mouseleave', () => {
            circle.setAttribute('r', NODE_RADIUS);
            graphTooltip.classList.remove('visible');
        });

        g.appendChild(circle);

        const label = document.createElementNS(ns, 'text');
        label.setAttribute('x', n.x);
        label.setAttribute('y', n.y + NODE_RADIUS + 12);
        label.setAttribute('fill', 'rgba(255,255,255,0.5)');
        label.setAttribute('font-size', '9');
        label.setAttribute('text-anchor', 'middle');
        label.setAttribute('font-family', 'Poppins, sans-serif');
        label.textContent = n.label.length > 16 ? n.label.slice(0, 14) + '…' : n.label;
        g.appendChild(label);
    }
}

function initGraphPan() {
    if (!graphContainer) return;
    let dragging = false, lastX = 0, lastY = 0;

    graphContainer.addEventListener('mousedown', e => {
        dragging = true; lastX = e.clientX; lastY = e.clientY;
    });
    window.addEventListener('mousemove', e => {
        if (!dragging) return;
        graphState.panX += e.clientX - lastX;
        graphState.panY += e.clientY - lastY;
        lastX = e.clientX; lastY = e.clientY;
        renderGraph();
    });
    window.addEventListener('mouseup', () => { dragging = false; });

    graphContainer.addEventListener('wheel', e => {
        e.preventDefault();
        const delta = e.deltaY > 0 ? 0.9 : 1.1;
        graphState.zoom = Math.max(0.2, Math.min(5, graphState.zoom * delta));
        renderGraph();
    }, { passive: false });
}

/* ══════════════════════════════════════════════════════════════════
   REMINDERS
   ══════════════════════════════════════════════════════════════════ */
const BELL_SVG = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>`;

function _fmtRepeat(repeat) {
    if (!repeat) return '';
    const aliases = { daily: 'Daily', hourly: 'Every hour', weekly: 'Weekly' };
    if (aliases[repeat]) return aliases[repeat];
    // "every_Xs" custom interval
    const m = repeat.match(/^every_(\d+)s$/);
    if (m) {
        const secs = parseInt(m[1], 10);
        if (secs < 60)   return `Every ${secs}s`;
        if (secs < 3600) return `Every ${Math.round(secs/60)} min`;
        if (secs < 86400) return `Every ${Math.round(secs/3600)} hr`;
        return `Every ${Math.round(secs/86400)} day(s)`;
    }
    return repeat;
}

function _fmtReminderTime(isoStr) {
    try {
        const d = new Date(isoStr);
        const now = new Date();
        const diffMs = d - now;
        if (diffMs > 0 && diffMs < 60000)      return `in ${Math.round(diffMs/1000)}s`;
        if (diffMs > 0 && diffMs < 3600000)    return `in ${Math.round(diffMs/60000)} min`;
        const isToday    = d.toDateString() === now.toDateString();
        const isTomorrow = d.toDateString() === new Date(now.getTime()+86400000).toDateString();
        const timeStr = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        if (isToday)    return `Today at ${timeStr}`;
        if (isTomorrow) return `Tomorrow at ${timeStr}`;
        return d.toLocaleDateString([], { month: 'short', day: 'numeric' }) + ` at ${timeStr}`;
    } catch (_) { return isoStr; }
}

async function fetchReminders() {
    try {
        const r = await fetch(`${API}/reminders`, { signal: AbortSignal.timeout(5000) });
        if (!r.ok) return;
        const reminders = await r.json();
        renderReminderList(reminders);
    } catch (_) {}
}

function renderReminderList(reminders) {
    const el = document.getElementById('reminder-list');
    if (!el) return;
    if (!reminders.length) {
        el.innerHTML = '<p class="text-muted" style="font-size:0.73rem">No reminders set.</p>';
        return;
    }
    el.innerHTML = reminders.map(r => `
        <div class="reminder-item" data-id="${escapeHtml(r.id)}">
            <span class="reminder-bell">${BELL_SVG}</span>
            <div class="reminder-body">
                <div class="reminder-msg" title="${escapeHtml(r.message)}">${escapeHtml(r.message)}</div>
                <div class="reminder-time">
                    ${escapeHtml(_fmtReminderTime(r.scheduled_at))}
                    ${r.repeat ? `<span class="reminder-repeat">${escapeHtml(_fmtRepeat(r.repeat))}</span>` : ''}
                </div>
            </div>
            <button class="reminder-del" title="Delete reminder" data-id="${escapeHtml(r.id)}">×</button>
        </div>`).join('');
    el.querySelectorAll('.reminder-del').forEach(btn => {
        btn.addEventListener('click', async () => {
            const id = btn.dataset.id;
            await fetch(`${API}/reminders/${id}`, { method: 'DELETE' }).catch(() => {});
            fetchReminders();
        });
    });
}

function showToast(message, title = 'Reminder') {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = 'toast';
    toast.innerHTML = `
        <span class="toast-icon">${BELL_SVG.replace('14', '18').replace('14', '18')}</span>
        <div class="toast-body">
            <div class="toast-title">${escapeHtml(title)}</div>
            <div class="toast-msg">${escapeHtml(message)}</div>
        </div>
        <button class="toast-close" title="Dismiss">×</button>`;

    const dismiss = () => {
        toast.classList.add('dismissing');
        toast.addEventListener('animationend', () => toast.remove(), { once: true });
    };
    toast.querySelector('.toast-close').addEventListener('click', dismiss);
    toast.addEventListener('click', dismiss);
    container.appendChild(toast);
    // Auto-dismiss after 12 seconds
    setTimeout(dismiss, 12000);

    // Also add to chat as Jarvis message so it's in the history
    addMessage('assistant', `⏰ Reminder: ${message}`);
    addActivityLog('info', `Reminder fired: ${message}`);
}

async function pollReminders() {
    try {
        const r = await fetch(`${API}/reminders/check`, { signal: AbortSignal.timeout(5000) });
        if (!r.ok) return;
        const fired = await r.json();
        for (const rem of fired) {
            showToast(`\u23F0 ${rem.message}`);
            if (Notification && Notification.permission === 'granted') {
                new Notification('Jarvis Reminder', {
                    body: rem.message,
                    icon: '/icon-192.png',
                    tag: `reminder-${rem.id || Date.now()}`,
                    requireInteraction: true,
                });
            }
        }
        if (fired.length) fetchReminders();
    } catch (_) {}
}

/* ── Proactive Messages ─────────────────────────────────────────── */
const PROACTIVE_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" width="16" height="16"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>`;

function showProactiveMessage(text) {
    hideWelcome();

    // Create a distinctive proactive bubble
    const msg = document.createElement('div');
    msg.className = 'message assistant proactive-msg';

    const avatar = document.createElement('div');
    avatar.className = 'msg-avatar proactive-avatar';
    avatar.innerHTML = AVATAR_ICON_ASSISTANT;

    const body = document.createElement('div');
    body.className = 'msg-body';

    const label = document.createElement('div');
    label.className = 'msg-label proactive-label';
    label.innerHTML = `${PROACTIVE_ICON} Jarvis — noticed a pattern`;

    const content = document.createElement('div');
    content.className = 'msg-content';
    content.textContent = text;

    const badge = document.createElement('div');
    badge.className = 'proactive-badge';
    badge.textContent = 'Proactive';

    body.appendChild(label);
    body.appendChild(content);
    body.appendChild(badge);
    msg.appendChild(avatar);
    msg.appendChild(body);
    chatMessages.appendChild(msg);
    scrollToBottom();

    // Also show a subtle toast
    const container = document.getElementById('toast-container');
    if (container) {
        const toast = document.createElement('div');
        toast.className = 'toast proactive-toast';
        toast.innerHTML = `
            <span class="toast-icon">${PROACTIVE_ICON}</span>
            <div class="toast-body">
                <div class="toast-title">Jarvis noticed something</div>
                <div class="toast-msg">${escapeHtml(text)}</div>
            </div>
            <button class="toast-close" title="Dismiss">×</button>`;
        const dismiss = () => {
            toast.classList.add('dismissing');
            toast.addEventListener('animationend', () => toast.remove(), { once: true });
        };
        toast.querySelector('.toast-close').addEventListener('click', dismiss);
        container.appendChild(toast);
        setTimeout(dismiss, 15000);
    }

    // Browser notification if permission granted and page is hidden
    if (document.hidden && Notification && Notification.permission === 'granted') {
        new Notification('Jarvis', { body: text, icon: '/icons/icon-192.png' });
    }

    addActivityLog('info', `Proactive: ${text}`);
}

async function pollProactive() {
    try {
        const r = await fetch(`${API}/soul/proactive/pending`, { signal: AbortSignal.timeout(5000) });
        if (!r.ok) return;
        const data = await r.json();
        for (const item of (data.messages || [])) {
            showProactiveMessage(item.message);
        }
    } catch (_) {}
}

// Request browser notification permission once
(function requestNotifPermission() {
    if (Notification && Notification.permission === 'default') {
        // Wait for first user interaction to avoid browser blocking
        document.addEventListener('click', function askOnce() {
            Notification.requestPermission();
            document.removeEventListener('click', askOnce);
        }, { once: true });
    }
})();

function initReminderPanel() {
    const addBtn    = document.getElementById('add-reminder-btn');
    const form      = document.getElementById('reminder-form');
    const saveBtn   = document.getElementById('reminder-save-btn');
    const cancelBtn = document.getElementById('reminder-cancel-btn');
    const msgInput  = document.getElementById('reminder-msg');
    const whenInput = document.getElementById('reminder-when');
    if (!addBtn) return;

    addBtn.addEventListener('click', () => {
        form.style.display = form.style.display === 'none' ? 'flex' : 'none';
        if (form.style.display !== 'none') msgInput.focus();
    });
    cancelBtn.addEventListener('click', () => {
        form.style.display = 'none';
        msgInput.value = ''; whenInput.value = '';
    });
    saveBtn.addEventListener('click', async () => {
        const msg  = msgInput.value.trim();
        const when = whenInput.value.trim();
        if (!msg || !when) return;
        saveBtn.disabled = true;
        saveBtn.textContent = 'Setting…';
        try {
            const r = await fetch(`${API}/reminders`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: msg, when }),
            });
            if (r.ok) {
                msgInput.value = ''; whenInput.value = '';
                form.style.display = 'none';
                fetchReminders();
                addActivityLog('success', `Reminder set: "${msg}"`);
            } else {
                const err = await r.json().catch(() => ({}));
                addActivityLog('error', `Reminder failed: ${err.detail || 'unknown error'}`);
            }
        } catch (e) {
            addActivityLog('error', `Reminder error: ${e.message}`);
        } finally {
            saveBtn.disabled = false;
            saveBtn.textContent = 'Set Reminder';
        }
    });
    // Allow Enter in the "when" field to submit
    whenInput.addEventListener('keydown', e => { if (e.key === 'Enter') saveBtn.click(); });
}

/* ══════════════════════════════════════════════════════════════════
   TOKEN USAGE
   ══════════════════════════════════════════════════════════════════ */
function _fmtTokens(n) {
    if (n >= 1_000_000) return (n / 1_000_000).toFixed(2) + 'M';
    if (n >= 1_000)     return (n / 1_000).toFixed(1) + 'K';
    return String(n);
}
function _fmtCost(usd) {
    if (usd === 0) return '$0.000000';
    if (usd < 0.000001) return '<$0.000001';
    if (usd < 0.01)     return '$' + usd.toFixed(6);
    if (usd < 1)        return '$' + usd.toFixed(4);
    return '$' + usd.toFixed(2);
}

async function fetchUsageStats() {
    try {
        const r = await fetch(`${API}/stats/usage`, { signal: AbortSignal.timeout(5000) });
        if (!r.ok) return;
        const d = await r.json();
        const s  = d.session  || {};
        const dy = d.daily   || {};
        const lt = d.lifetime || {};

        // Update the Activity tab card
        const el = id => document.getElementById(id);
        if (el('usage-session-tokens'))  el('usage-session-tokens').textContent  = _fmtTokens(s.total_tokens  || 0);
        if (el('usage-session-cost'))    el('usage-session-cost').textContent    = _fmtCost(s.cost_usd  || 0);
        if (el('usage-session-req'))     el('usage-session-req').textContent     = `${s.requests || 0} requests`;
        
        // Daily stats
        if (el('usage-daily-tokens'))    el('usage-daily-tokens').textContent    = _fmtTokens(dy.total_tokens || 0);
        if (el('usage-daily-cost'))      el('usage-daily-cost').textContent      = _fmtCost(dy.cost_usd || 0);
        if (el('usage-daily-req'))       el('usage-daily-req').textContent       = `${dy.requests || 0} requests`;
        
        if (el('usage-lifetime-tokens')) el('usage-lifetime-tokens').textContent = _fmtTokens(lt.total_tokens || 0);
        if (el('usage-lifetime-cost'))   el('usage-lifetime-cost').textContent   = _fmtCost(lt.cost_usd || 0);
        if (el('usage-lifetime-req'))    el('usage-lifetime-req').textContent    = `${lt.requests || 0} requests`;

        // Model breakdown
        const modelsEl = el('usage-models');
        if (modelsEl) {
            const models = d.models || {};
            const entries = Object.entries(models).sort((a, b) => b[1].total_tokens - a[1].total_tokens || b[1].cost_usd - a[1].cost_usd);
            const maxTokens = entries.reduce((m, [, v]) => Math.max(m, (v.prompt_tokens||0)+(v.completion_tokens||0)), 1);
            modelsEl.innerHTML = entries.map(([name, v]) => {
                const total = (v.prompt_tokens || 0) + (v.completion_tokens || 0);
                const pct   = Math.round((total / maxTokens) * 100);
                return `<div class="usage-model-row">
                    <span class="usage-model-name" title="${escapeHtml(name)}">${escapeHtml(name)}</span>
                    <div class="usage-model-bar-wrap"><div class="usage-model-bar" style="width:${pct}%"></div></div>
                    <span class="usage-model-tokens">${_fmtTokens(total)}</span>
                    <span class="usage-model-cost">${_fmtCost(v.cost_usd || 0)}</span>
                </div>`;
            }).join('') || '<p class="text-muted" style="font-size:0.72rem">No data yet.</p>';
        }

        // Update inline counter in input bar
        const tcTokens = el('tc-tokens');
        const tcCost   = el('tc-cost');
        const tcWrap   = el('token-counter');
        if (tcTokens && tcCost && tcWrap) {
            if (s.total_tokens > 0) {
                tcTokens.textContent = _fmtTokens(s.total_tokens);
                tcCost.textContent   = _fmtCost(s.cost_usd || 0);
                tcWrap.style.display = '';
            }
        }
    } catch (_) {}
}

/* ══════════════════════════════════════════════════════════════════
   COST CONTROLS
   ══════════════════════════════════════════════════════════════════ */
async function fetchCostControls() {
    try {
        const r = await fetch(`${API}/stats/cost-controls`, { signal: AbortSignal.timeout(5000), headers: authHeader() });
        if (!r.ok) return;
        const d = await r.json();
        const el = id => document.getElementById(id);
        if (el('s-daily-limit') && d.daily_limit)   el('s-daily-limit').value = d.daily_limit;
        if (el('s-monthly-limit') && d.monthly_limit) el('s-monthly-limit').value = d.monthly_limit;
        if (el('cost-daily-bar')) {
            const pct = Math.min(d.daily_pct || 0, 100);
            el('cost-daily-bar').style.width = pct + '%';
            el('cost-daily-bar').style.background = pct > 80 ? '#ef4444' : pct > 50 ? '#f59e0b' : 'var(--accent)';
        }
        if (el('cost-daily-text'))   el('cost-daily-text').textContent = '$' + (d.daily_cost || 0).toFixed(4);
        if (el('cost-monthly-bar')) {
            const pct = Math.min(d.monthly_pct || 0, 100);
            el('cost-monthly-bar').style.width = pct + '%';
            el('cost-monthly-bar').style.background = pct > 80 ? '#ef4444' : pct > 50 ? '#f59e0b' : 'var(--accent)';
        }
        if (el('cost-monthly-text')) el('cost-monthly-text').textContent = '$' + (d.monthly_cost || 0).toFixed(4);

        if (d.downgraded && !document.querySelector('.cost-warn-toast')) {
            showToast('Cost control: using fast model to save budget', 'warning');
        }
    } catch (_) {}
}

/* ══════════════════════════════════════════════════════════════════
   GOALS PANEL
   ══════════════════════════════════════════════════════════════════ */
function initGoalsPanel() {
    const addBtn    = document.getElementById('add-goal-btn');
    const form      = document.getElementById('goal-form');
    const saveBtn   = document.getElementById('goal-save-btn');
    const cancelBtn = document.getElementById('goal-cancel-btn');
    if (!addBtn) return;

    addBtn.addEventListener('click', () => {
        form.style.display = form.style.display === 'none' ? 'flex' : 'none';
    });
    cancelBtn?.addEventListener('click', () => {
        form.style.display = 'none';
    });
    saveBtn?.addEventListener('click', async () => {
        const title = document.getElementById('goal-title')?.value?.trim();
        if (!title) return;
        saveBtn.disabled = true;
        saveBtn.textContent = 'Creating…';
        try {
            const milestones = (document.getElementById('goal-milestones')?.value || '')
                .split(',').map(s => s.trim()).filter(Boolean);
            const body = {
                title,
                description: document.getElementById('goal-desc')?.value?.trim() || '',
                deadline: document.getElementById('goal-deadline')?.value || null,
                milestones: milestones.length ? milestones : null,
            };
            const r = await fetch(`${API}/goals`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...authHeader() },
                body: JSON.stringify(body),
            });
            if (r.ok) {
                form.style.display = 'none';
                document.getElementById('goal-title').value = '';
                document.getElementById('goal-desc').value = '';
                document.getElementById('goal-deadline').value = '';
                document.getElementById('goal-milestones').value = '';
                fetchGoals();
                addActivityLog('success', `Goal created: "${title}"`);
            }
        } catch (e) {
            addActivityLog('error', `Goal error: ${e.message}`);
        } finally {
            saveBtn.disabled = false;
            saveBtn.textContent = 'Create Goal';
        }
    });
    fetchGoals();
}

async function fetchGoals() {
    try {
        const r = await fetch(`${API}/goals`, { signal: AbortSignal.timeout(5000), headers: authHeader() });
        if (!r.ok) return;
        const d = await r.json();
        const goals = d.goals || [];
        const countEl = document.getElementById('goals-count');
        if (countEl) countEl.textContent = `${goals.length} goal${goals.length !== 1 ? 's' : ''}`;
        const list = document.getElementById('goal-list');
        if (!list) return;
        if (!goals.length) { list.innerHTML = '<p class="text-muted" style="font-size:0.73rem">No goals set yet.</p>'; return; }
        list.innerHTML = goals.map(g => {
            const overdue = g.is_overdue ? ' goal-overdue' : '';
            const pctColor = g.progress >= 100 ? '#22c55e' : g.progress >= 50 ? '#f59e0b' : 'var(--accent)';
            const msHtml = (g.milestones || []).map(m =>
                `<label class="goal-ms${m.done ? ' done' : ''}" data-gid="${g.id}" data-mid="${m.id}">
                    <input type="checkbox" ${m.done ? 'checked' : ''}>
                    <span>${escapeHtml(m.title)}</span>
                </label>`
            ).join('');
            const deadlineStr = g.deadline ? `<span class="goal-deadline${overdue}">${g.days_remaining != null ? (g.days_remaining >= 0 ? g.days_remaining + 'd left' : Math.abs(g.days_remaining) + 'd overdue') : g.deadline}</span>` : '';
            return `<div class="goal-item${overdue}">
                <div class="goal-item-header">
                    <span class="goal-item-title">${escapeHtml(g.title)}</span>
                    ${deadlineStr}
                    <button class="btn-icon goal-delete-btn" data-gid="${g.id}" title="Delete goal" style="width:20px;height:20px">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                    </button>
                </div>
                <div class="goal-progress-bar"><div class="goal-progress-fill" style="width:${g.progress}%;background:${pctColor}"></div></div>
                <span class="goal-progress-text">${g.progress}%</span>
                ${msHtml ? '<div class="goal-milestones">' + msHtml + '</div>' : ''}
            </div>`;
        }).join('');

        // Milestone checkboxes
        list.querySelectorAll('.goal-ms input[type="checkbox"]').forEach(cb => {
            cb.addEventListener('change', async (e) => {
                if (!cb.checked) { cb.checked = true; return; }
                const label = cb.closest('.goal-ms');
                const gid = label.dataset.gid;
                const mid = label.dataset.mid;
                try {
                    await fetch(`${API}/goals/${gid}/milestones/${mid}/complete`, { method: 'POST', headers: authHeader() });
                    fetchGoals();
                } catch (_) {}
            });
        });

        // Delete buttons
        list.querySelectorAll('.goal-delete-btn').forEach(btn => {
            btn.addEventListener('click', async () => {
                const gid = btn.dataset.gid;
                if (!confirm('Delete this goal?')) return;
                try {
                    await fetch(`${API}/goals/${gid}`, { method: 'DELETE', headers: authHeader() });
                    fetchGoals();
                } catch (_) {}
            });
        });
    } catch (_) {}
}

/* ══════════════════════════════════════════════════════════════════
   ACTIVITY / SOUL STATE
   ══════════════════════════════════════════════════════════════════ */
async function fetchSoulState() {
    try {
        const [stateRes, learningsRes] = await Promise.allSettled([
            fetch(`${API}/soul/state`, { signal: AbortSignal.timeout(5000) }),
            fetch(`${API}/soul/learnings`, { signal: AbortSignal.timeout(5000) })
        ]);

        if (stateRes.status === 'fulfilled' && stateRes.value.ok) {
            const data = await stateRes.value.json();
            if ($('soul-mood'))         $('soul-mood').textContent = data.current_mood || 'neutral';
            if ($('soul-intensity'))    $('soul-intensity').style.width = ((data.mood_intensity || 0.5) * 100) + '%';
            if ($('soul-bond'))         $('soul-bond').style.width = ((data.relationship_depth || 0.05) * 100) + '%';
            if ($('soul-level'))        $('soul-level').textContent = data.relationship_level || 'brand_new';
            if ($('soul-interactions')) $('soul-interactions').textContent = `${data.total_interactions || 0} interactions`;

            const traits = data.personality_traits || {};
            const traitsEl = $('personality-traits');
            if (traitsEl) {
                traitsEl.innerHTML = '';
                for (const [name, value] of Object.entries(traits)) {
                    const pct = Math.round((value || 0) * 100);
                    const row = document.createElement('div');
                    row.className = 'trait-row';
                    row.innerHTML = `
                        <span class="trait-name">${escapeHtml(name)}</span>
                        <div class="trait-bar"><div class="trait-bar-fill" style="width:${pct}%"></div></div>
                        <span class="trait-value">${pct}%</span>`;
                    traitsEl.appendChild(row);
                }
            }
        }

        if (learningsRes.status === 'fulfilled' && learningsRes.value.ok) {
            const ldata = await learningsRes.value.json();
            const learnings = ldata.recent_learnings || [];
            const learnEl = $('recent-learnings');
            if (learnEl) {
                learnEl.innerHTML = '';
                if (learnings.length === 0) {
                    learnEl.innerHTML = '<p class="text-muted">No learnings yet.</p>';
                } else {
                    for (const l of learnings.slice(0, 20)) {
                        const item = document.createElement('div');
                        item.className = 'learning-item';
                        item.textContent = typeof l === 'string' ? l : (l.fact || l.text || JSON.stringify(l));
                        learnEl.appendChild(item);
                    }
                }
            }
        }

        addActivityLog('info', 'Soul state refreshed');
    } catch (err) {
        console.warn('Soul state fetch failed:', err);
        addActivityLog('warning', `Soul state fetch failed: ${err.message}`);
    }

    renderActivityLog();
}

function addActivityLog(type, text) {
    const now = new Date();
    const time = now.toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
    activityLogs.push({ type, text, time });
    if (activityLogs.length > 100) activityLogs.shift();
    if (currentView === 'activity') renderActivityLog();
}

function renderActivityLog() {
    const el = $('activity-log');
    if (!el) return;
    el.innerHTML = '';
    if (activityLogs.length === 0) {
        el.innerHTML = '<p class="text-muted">Activity will appear here during chat.</p>';
        return;
    }
    for (const log of [...activityLogs].reverse()) {
        const entry = document.createElement('div');
        entry.className = 'log-entry';
        entry.innerHTML = `
            <span class="log-dot ${log.type}"></span>
            <span class="log-text">${escapeHtml(log.text)}</span>
            <span class="log-time">${escapeHtml(log.time)}</span>`;
        el.appendChild(entry);
    }
}

/* ══════════════════════════════════════════════════════════════════
   SKILLS MANAGEMENT
   ══════════════════════════════════════════════════════════════════ */
let _allSkills = [];
let _skillEditingName = null; // null = new skill, string = editing existing

function _timeAgo(isoStr) {
    if (!isoStr) return '';
    const diff = Date.now() - new Date(isoStr).getTime();
    const m = Math.floor(diff / 60000);
    if (m < 1)   return 'just now';
    if (m < 60)  return `${m}m ago`;
    const h = Math.floor(m / 60);
    if (h < 24)  return `${h}h ago`;
    return `${Math.floor(h / 24)}d ago`;
}

function _renderSkills(filter = '') {
    const list = document.getElementById('skills-list');
    const countEl = document.getElementById('skills-count');
    if (!list) return;
    const q = filter.trim().toLowerCase();
    const shown = q
        ? _allSkills.filter(s =>
            (s.name || '').toLowerCase().includes(q) ||
            (s.description || '').toLowerCase().includes(q) ||
            (s.tags || []).some(t => t.toLowerCase().includes(q))
          )
        : _allSkills;

    if (countEl) countEl.textContent = `${_allSkills.length} skill${_allSkills.length !== 1 ? 's' : ''}`;
    list.innerHTML = '';

    if (!shown.length) {
        list.innerHTML = `<p class="text-muted" style="font-size:0.75rem">${q ? 'No matching skills.' : 'No skills saved yet.'}</p>`;
        return;
    }

    for (const skill of shown) {
        const el = document.createElement('div');
        el.className = 'skill-item';
        el.dataset.name = skill.name;

        const tags = (skill.tags || []).map(t => `<span class="skill-tag">${escapeHtml(t)}</span>`).join('');
        const stats = `Used ${skill.use_count || 0}× · ${_timeAgo(skill.last_used_at)}`;

        el.innerHTML = `
            <div class="skill-item-header">
                <div class="skill-name" title="${escapeHtml(skill.name)}">${escapeHtml(skill.name)}</div>
                <div class="skill-item-actions">
                    <button class="skill-action-btn run" data-action="run" title="Run now">
                        <svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"/></svg>
                    </button>
                    <button class="skill-action-btn edit" data-action="edit" title="Edit">
                        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                    </button>
                    <button class="skill-action-btn del" data-action="delete" title="Delete">
                        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>
                    </button>
                </div>
            </div>
            <div class="skill-desc">${escapeHtml(skill.description || '—')}</div>
            <div class="skill-meta">
                <div class="skill-tags">${tags}</div>
                <span class="skill-stats">${escapeHtml(stats)}</span>
            </div>`;

        el.querySelectorAll('.skill-action-btn').forEach(btn => {
            btn.addEventListener('click', e => {
                e.stopPropagation();
                const action = btn.dataset.action;
                if (action === 'run')    _runSkill(skill, el);
                if (action === 'edit')   _openSkillForm(skill);
                if (action === 'delete') _deleteSkill(skill.name, el);
            });
        });
        list.appendChild(el);
    }
}

async function fetchSkills() {
    try {
        const r = await fetch(`${API}/agent/skills`);
        if (!r.ok) return;
        _allSkills = await r.json();
        const q = (document.getElementById('skills-search') || {}).value || '';
        _renderSkills(q);
    } catch (_) {}
}

async function _runSkill(skill, el) {
    el.classList.add('running');
    const runBtn = el.querySelector('[data-action="run"]');
    if (runBtn) runBtn.disabled = true;

    // Remove old output
    el.querySelector('.skill-run-output')?.remove();

    try {
        const r = await fetch(`${API}/agent/skills/${encodeURIComponent(skill.name)}/run`, { method: 'POST' });
        const data = await r.json();
        const out = document.createElement('div');
        out.className = 'skill-run-output';
        if (data.status === 'ok' || data.status === 'success') {
            out.textContent = data.output || '✓ Done';
            showToast(`Skill "${skill.name}" ran successfully`, 'success');
        } else {
            out.textContent = data.error || data.output || 'Error running skill';
            showToast(`Skill "${skill.name}" failed`, 'error');
        }
        el.appendChild(out);
        // Update use count in cache
        const cached = _allSkills.find(s => s.name === skill.name);
        if (cached) { cached.use_count = (cached.use_count || 0) + 1; cached.last_used_at = new Date().toISOString(); }
    } catch (err) {
        showToast('Run failed: ' + err.message, 'error');
    } finally {
        el.classList.remove('running');
        if (runBtn) runBtn.disabled = false;
    }
}

async function _deleteSkill(name, el) {
    if (!confirm(`Delete skill "${name}"?`)) return;
    try {
        const r = await fetch(`${API}/agent/skills/${encodeURIComponent(name)}`, { method: 'DELETE' });
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        el.style.opacity = '0';
        el.style.transform = 'translateX(10px)';
        el.style.transition = 'all 0.2s';
        setTimeout(() => { el.remove(); _allSkills = _allSkills.filter(s => s.name !== name); _renderSkills((document.getElementById('skills-search') || {}).value || ''); }, 200);
        showToast(`Skill "${name}" deleted`, 'success');
    } catch (err) {
        showToast('Delete failed: ' + err.message, 'error');
    }
}

function _openSkillForm(skill = null) {
    const form = document.getElementById('skill-form');
    if (!form) return;
    _skillEditingName = skill ? skill.name : null;

    document.getElementById('sf-original-name').value = skill ? skill.name : '';
    document.getElementById('sf-name').value = skill ? skill.name : '';
    document.getElementById('sf-desc').value = skill ? (skill.description || '') : '';
    document.getElementById('sf-cmd').value = skill ? (skill.command_template || '') : '';
    document.getElementById('sf-tags').value = skill ? (skill.tags || []).join(', ') : '';

    document.getElementById('sf-save-btn').textContent = skill ? 'Update Skill' : 'Save Skill';
    form.style.display = 'flex';
    form.style.flexDirection = 'column';
    document.getElementById('sf-name').focus();
}

function _closeSkillForm() {
    const form = document.getElementById('skill-form');
    if (form) form.style.display = 'none';
    _skillEditingName = null;
}

async function _saveSkillForm() {
    const name = (document.getElementById('sf-name').value || '').trim();
    const desc = (document.getElementById('sf-desc').value || '').trim();
    const cmd  = (document.getElementById('sf-cmd').value || '').trim();
    const tags = (document.getElementById('sf-tags').value || '').split(',').map(t => t.trim()).filter(Boolean);
    const originalName = document.getElementById('sf-original-name').value;

    if (!name) { showToast('Skill name is required', 'warning'); return; }
    if (!cmd)  { showToast('Command is required', 'warning'); return; }

    try {
        let r;
        if (originalName) {
            // Update existing
            r = await fetch(`${API}/agent/skills/${encodeURIComponent(originalName)}`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, description: desc, command_template: cmd, tags }),
            });
        } else {
            // Create new
            r = await fetch(`${API}/agent/skills`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, description: desc, command_template: cmd, tags }),
            });
        }
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        showToast(originalName ? `Skill "${name}" updated` : `Skill "${name}" created`, 'success');
        _closeSkillForm();
        await fetchSkills();
    } catch (err) {
        showToast('Save failed: ' + err.message, 'error');
    }
}

function initSkillsCard() {
    const searchEl  = document.getElementById('skills-search');
    const addBtn    = document.getElementById('skills-add-btn');
    const refreshBtn = document.getElementById('skills-refresh-btn');
    const saveBtn   = document.getElementById('sf-save-btn');
    const cancelBtn = document.getElementById('sf-cancel-btn');

    if (searchEl) searchEl.addEventListener('input', () => _renderSkills(searchEl.value));
    if (addBtn)   addBtn.addEventListener('click', () => _openSkillForm(null));
    if (refreshBtn) refreshBtn.addEventListener('click', fetchSkills);
    if (saveBtn)  saveBtn.addEventListener('click', _saveSkillForm);
    if (cancelBtn) cancelBtn.addEventListener('click', _closeSkillForm);

    fetchSkills();
}

/* ══════════════════════════════════════════════════════════════════
   SETTINGS PANEL
   ══════════════════════════════════════════════════════════════════ */
let _settingsData   = {};
let _settingsSchema = {};
let _settingsSaveTimer = null;

const FONT_SIZE_MAP = { small: '13px', medium: '14px', large: '16px' };

function _applyAccent(color) {
    document.documentElement.style.setProperty('--accent', color);
    // Rebuild glow from the same hue at 35% opacity
    const r = parseInt(color.slice(1, 3), 16);
    const g = parseInt(color.slice(3, 5), 16);
    const b = parseInt(color.slice(5, 7), 16);
    document.documentElement.style.setProperty('--accent-glow', `rgba(${r},${g},${b},0.35)`);
}

function _applyFontSize(size) {
    document.documentElement.style.setProperty('--font-size-base', FONT_SIZE_MAP[size] || '14px');
    document.body.style.fontSize = FONT_SIZE_MAP[size] || '14px';
}

function _populateSelect(el, options, current) {
    el.innerHTML = '';
    options.forEach(v => {
        const o = document.createElement('option');
        o.value = v;
        o.textContent = v;
        if (v === current) o.selected = true;
        el.appendChild(o);
    });
}

function _renderSettings() {
    const d = _settingsData;
    const s = _settingsSchema;

    // Dropdowns
    const selectors = [
        ['s-tts-voice',      'tts_voice',      s.enums?.tts_voice],
        ['s-primary-model',  'primary_model',  s.enums?.primary_model],
        ['s-fast-model',     'fast_model',     s.enums?.fast_model],
    ];
    selectors.forEach(([id, key, opts]) => {
        const el = document.getElementById(id);
        if (el && opts) _populateSelect(el, opts, d[key]);
    });

    // Pre-populated selects (response_style, font_size already have <option> in HTML)
    ['s-response-style', 's-font-size'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.value = d[id === 's-response-style' ? 'response_style' : 'font_size'] || '';
    });

    // Ranges
    const capEl = document.getElementById('s-tts-cap');
    const capVal = document.getElementById('s-tts-cap-val');
    if (capEl) { capEl.value = d.tts_sentences_cap ?? 3; }
    if (capVal) capVal.textContent = d.tts_sentences_cap ?? 3;

    const histEl = document.getElementById('s-history-turns');
    const histVal = document.getElementById('s-history-turns-val');
    if (histEl) { histEl.value = d.max_history_turns ?? 8; }
    if (histVal) histVal.textContent = d.max_history_turns ?? 8;

    // Color
    const accentEl = document.getElementById('s-accent');
    if (accentEl) accentEl.value = d.accent_color || '#7c6aef';

    // Toggles
    const chipsEl  = document.getElementById('s-welcome-chips');
    const soundEl  = document.getElementById('s-notif-sound');
    if (chipsEl) chipsEl.checked = !!d.welcome_chips;
    if (soundEl) soundEl.checked = !!d.notification_sound;

    // Apply appearance immediately
    _applyAccent(d.accent_color || '#7c6aef');
    _applyFontSize(d.font_size || 'medium');
}

async function fetchSettings() {
    try {
        const res = await fetch(`${API}/settings`);
        if (!res.ok) return;
        const data = await res.json();
        _settingsData   = data.settings  || {};
        _settingsSchema = data.schema    || {};
        _renderSettings();
    } catch (_) {}
}

async function _saveSetting(key, value) {
    try {
        const res = await fetch(`${API}/settings`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ [key]: value }),
        });
        if (!res.ok) return;
        const data = await res.json();
        _settingsData = data.settings || _settingsData;

        const hint = document.getElementById('settings-save-hint');
        if (hint) {
            hint.textContent = 'Saved ✓';
            hint.style.opacity = '1';
            clearTimeout(_settingsSaveTimer);
            _settingsSaveTimer = setTimeout(() => { hint.style.opacity = '0'; }, 2000);
        }
    } catch (_) {}
}

function initSettingsPanel() {
    const panel      = document.getElementById('settings-panel');
    const openBtn    = document.getElementById('settings-btn');
    const closeBtn   = document.getElementById('settings-close');
    if (!panel || !openBtn) return;

    openBtn.addEventListener('click', () => {
        panel.classList.add('open');
        panel.setAttribute('aria-hidden', 'false');
        fetchSettings();
    });
    closeBtn?.addEventListener('click', () => {
        panel.classList.remove('open');
        panel.setAttribute('aria-hidden', 'true');
    });

    // ── Wire all controls ──────────────────────────────────────

    // Selects
    panel.querySelectorAll('select[data-key]').forEach(el => {
        el.addEventListener('change', () => {
            const key = el.dataset.key;
            _settingsData[key] = el.value;
            _saveSetting(key, el.value);
            if (key === 'accent_color') _applyAccent(el.value);
            if (key === 'font_size')    _applyFontSize(el.value);
        });
    });

    // Ranges — update hint label live, debounce save
    panel.querySelectorAll('input[type="range"][data-key]').forEach(el => {
        const hintId = el.id + '-val';
        el.addEventListener('input', () => {
            const hint = document.getElementById(hintId);
            if (hint) hint.textContent = el.value;
        });
        el.addEventListener('change', () => {
            const key = el.dataset.key;
            const val = parseInt(el.value, 10);
            _settingsData[key] = val;
            _saveSetting(key, val);
        });
    });

    // Color
    const accentEl = document.getElementById('s-accent');
    if (accentEl) {
        accentEl.addEventListener('input', () => _applyAccent(accentEl.value));
        accentEl.addEventListener('change', () => {
            _settingsData.accent_color = accentEl.value;
            _saveSetting('accent_color', accentEl.value);
        });
    }

    // Toggles
    panel.querySelectorAll('input[type="checkbox"][data-key]').forEach(el => {
        el.addEventListener('change', () => {
            const key = el.dataset.key;
            _settingsData[key] = el.checked;
            _saveSetting(key, el.checked);
            // Hide/show welcome chips immediately
            if (key === 'welcome_chips') {
                const chips = document.querySelector('.welcome-chips');
                if (chips) chips.style.display = el.checked ? '' : 'none';
            }
        });
    });

    // Cost controls
    const costSaveBtn = document.getElementById('cost-limits-save');
    if (costSaveBtn) {
        costSaveBtn.addEventListener('click', async () => {
            const daily = parseFloat(document.getElementById('s-daily-limit')?.value || 0);
            const monthly = parseFloat(document.getElementById('s-monthly-limit')?.value || 0);
            try {
                await fetch(`${API}/stats/cost-controls`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', ...authHeader() },
                    body: JSON.stringify({ daily_limit: daily, monthly_limit: monthly }),
                });
                addActivityLog('success', 'Cost limits saved');
                fetchCostControls();
            } catch (_) {}
        });
    }

    // Load on first open
    fetchSettings();
    fetchCostControls();
}

/* ══════════════════════════════════════════════════════════════════
   BOOT
   ══════════════════════════════════════════════════════════════════ */
document.addEventListener('DOMContentLoaded', () => {
    init();
});

// Register Service Worker for PWA
if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
        navigator.serviceWorker.register('/static/sw.js').catch(() => {});
    });
}
