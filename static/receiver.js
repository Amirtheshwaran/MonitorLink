(function() {
    const loc = window.location;
    const wsProto = loc.protocol === "https:" ? "wss:" : "ws:";
    const streamUrl = `${wsProto}//${loc.host}/stream`;
    const controlUrl = `${wsProto}//${loc.host}/control`;

    const canvas = document.getElementById("display-canvas");
    const ctx = canvas.getContext("2d");
    const overlay = document.getElementById("overlay");
    const overlayMsg = document.getElementById("overlay-msg");
    const spinner = document.getElementById("spinner");
    const retryBtn = document.getElementById("retry-btn");
    const fullscreenBtn = document.getElementById("fullscreen-btn");
    const delinkBtn = document.getElementById("delink-btn");
    const fpsStat = document.getElementById("fps-stat");
    const pingStat = document.getElementById("ping-stat");
    const hud = document.getElementById("hud");

    let streamWs = null;
    let controlWs = null;
    let pingTimer = null;
    let pingSeq = 0;
    const pendingPings = new Map();
    let frameCount = 0;
    let lastFpsTime = performance.now();
    let lastFpsAt = null;
    let lastRttAt = null;
    const STALE_AFTER_MS = 3500;
    let img = new Image();

    function resetStats() {
        frameCount = 0;
        lastFpsTime = performance.now();
        lastFpsAt = null;
        lastRttAt = null;
        pendingPings.clear();
        fpsStat.textContent = "Measuring...";
        pingStat.textContent = "RTT --";
    }

    function connect() {
        disconnectAll();
        resetStats();
        overlay.style.display = "flex";
        spinner.style.display = "block";
        retryBtn.style.display = "none";
        overlayMsg.textContent = "Connecting to PC screen...";

        controlWs = new WebSocket(controlUrl);
        controlWs.onopen = () => {
            console.log("Control connected");
            startPing();
        };

        controlWs.onmessage = (event) => {
            try {
                const msg = JSON.parse(event.data);
                if (msg.type === "delink" || msg.type === "delink_ack") {
                    overlayMsg.textContent = "Disconnected (Delinked by host or client)";
                    overlay.style.display = "flex";
                    spinner.style.display = "none";
                    retryBtn.style.display = "inline-block";
                    disconnectAll();
                } else if (msg.type === "pong") {
                    const sentAt = pendingPings.get(String(msg.time));
                    if (sentAt !== undefined) {
                        pendingPings.delete(String(msg.time));
                        const rtt = Math.round(performance.now() - sentAt);
                        if (rtt >= 0 && Number.isFinite(rtt)) {
                            lastRttAt = performance.now();
                            pingStat.textContent = `RTT ${rtt} ms`;
                        }
                    }
                }
            } catch (e) {}
        };

        streamWs = new WebSocket(streamUrl);
        streamWs.binaryType = "blob";

        streamWs.onopen = () => {
            console.log("Stream connected");
            overlay.style.display = "none";
        };

        streamWs.onmessage = (event) => {
            if (event.data instanceof Blob) {
                const url = URL.createObjectURL(event.data);
                img.onload = () => {
                    if (canvas.width !== img.width || canvas.height !== img.height) {
                        canvas.width = img.width;
                        canvas.height = img.height;
                    }
                    ctx.drawImage(img, 0, 0);
                    URL.revokeObjectURL(url);
                    frameCount++;
                };
                img.src = url;
            }
        };

        streamWs.onclose = () => {
            resetStats();
            overlayMsg.textContent = "Screen stream closed.";
            overlay.style.display = "flex";
            spinner.style.display = "none";
            retryBtn.style.display = "inline-block";
        };

        streamWs.onerror = () => {
            overlayMsg.textContent = "Connection error.";
            overlay.style.display = "flex";
            spinner.style.display = "none";
            retryBtn.style.display = "inline-block";
        };
    }

    function disconnectAll() {
        if (pingTimer !== null) { clearInterval(pingTimer); pingTimer = null; }
        if (streamWs) { streamWs.close(); streamWs = null; }
        if (controlWs) { controlWs.close(); controlWs = null; }
        resetStats();
    }

    function startPing() {
        if (pingTimer !== null) { clearInterval(pingTimer); }
        pingTimer = setInterval(() => {
            if (controlWs && controlWs.readyState === WebSocket.OPEN) {
                pingSeq += 1;
                const token = String(pingSeq);
                if (pendingPings.size >= 16) {
                    const oldest = pendingPings.keys().next().value;
                    pendingPings.delete(oldest);
                }
                pendingPings.set(token, performance.now());
                controlWs.send(JSON.stringify({ type: "ping", time: token }));
            }
        }, 1000);
    }

    // FPS & staleness loop
    setInterval(() => {
        const now = performance.now();
        if (streamWs && streamWs.readyState === WebSocket.OPEN) {
            const elapsed = now - lastFpsTime;
            if (elapsed > 0) {
                const fps = Math.round((frameCount * 1000) / elapsed);
                fpsStat.textContent = `${fps} FPS`;
                lastFpsAt = now;
            }
        } else {
            fpsStat.textContent = "Measuring...";
        }
        if (lastRttAt !== null && (now - lastRttAt) > STALE_AFTER_MS) {
            pingStat.textContent = "RTT --";
        }
        if (lastFpsAt !== null && (now - lastFpsAt) > STALE_AFTER_MS) {
            fpsStat.textContent = "Measuring...";
        }
        frameCount = 0;
        lastFpsTime = now;
    }, 1000);

    // Fullscreen toggle
    fullscreenBtn.onclick = () => {
        if (!document.fullscreenElement) {
            document.documentElement.requestFullscreen().catch(() => {});
        } else {
            document.exitFullscreen().catch(() => {});
        }
    };

    // Delink button
    delinkBtn.onclick = () => {
        if (controlWs && controlWs.readyState === WebSocket.OPEN) {
            controlWs.send(JSON.stringify({ type: "delink", reason: "web_client_exit" }));
        }
        disconnectAll();
        overlayMsg.textContent = "Delinked from PC.";
        overlay.style.display = "flex";
        spinner.style.display = "none";
        retryBtn.style.display = "inline-block";
        if (document.fullscreenElement) {
            document.exitFullscreen().catch(() => {});
        }
    };

    retryBtn.onclick = () => {
        connect();
    };

    // Mouse movement passthrough
    canvas.addEventListener("mousemove", (e) => {
        if (controlWs && controlWs.readyState === WebSocket.OPEN) {
            const rect = canvas.getBoundingClientRect();
            const normX = (e.clientX - rect.left) / rect.width;
            const normY = (e.clientY - rect.top) / rect.height;
            controlWs.send(JSON.stringify({ type: "mouse_move", x: normX, y: normY }));
        }
    });

    connect();
})();
