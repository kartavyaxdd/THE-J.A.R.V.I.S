import { jarvisApi, type DesktopLiveSessionResponse } from "./jarvis";

export type DesktopLiveMode = "idle" | "connecting" | "live" | "fallback_snapshot" | "error";

export interface DesktopLiveSnapshot {
  mode: DesktopLiveMode;
  liveSessionId: string;
  connectionState: string;
  reconnectAttempts: number;
  lastError: string;
  stream: MediaStream | null;
  status: DesktopLiveSessionResponse | null;
}

interface DesktopLiveCallbacks {
  onState?: (snapshot: DesktopLiveSnapshot) => void;
}

function createSnapshot(): DesktopLiveSnapshot {
  return {
    mode: "idle",
    liveSessionId: "",
    connectionState: "new",
    reconnectAttempts: 0,
    lastError: "",
    stream: null,
    status: null,
  };
}

async function waitForIceGatheringComplete(peer: RTCPeerConnection, timeoutMs = 5000) {
  if (peer.iceGatheringState === "complete") {
    return;
  }

  await new Promise<void>((resolve) => {
    const timeout = window.setTimeout(() => {
      peer.removeEventListener("icegatheringstatechange", listener);
      resolve();
    }, timeoutMs);

    const listener = () => {
      if (peer.iceGatheringState === "complete") {
        window.clearTimeout(timeout);
        peer.removeEventListener("icegatheringstatechange", listener);
        resolve();
      }
    };

    peer.addEventListener("icegatheringstatechange", listener);
  });
}

export function createDesktopLiveRuntime(callbacks: DesktopLiveCallbacks = {}) {
  let snapshot = createSnapshot();
  let peer: RTCPeerConnection | null = null;
  let connectTimer: number | null = null;
  let generation = 0;
  let stopped = false;

  function emit() {
    callbacks.onState?.({ ...snapshot });
  }

  function clearConnectTimer() {
    if (connectTimer !== null) {
      window.clearTimeout(connectTimer);
      connectTimer = null;
    }
  }

  function closePeer() {
    clearConnectTimer();
    if (peer) {
      try {
        peer.ontrack = null;
        peer.onconnectionstatechange = null;
        peer.oniceconnectionstatechange = null;
        peer.close();
      } catch {
        // ignore close failures
      }
      peer = null;
    }
    if (snapshot.stream) {
      snapshot.stream.getTracks().forEach((track) => track.stop());
      snapshot.stream = null;
    }
  }

  async function stop(reason = "client_stop", notifyServer = true) {
    stopped = true;
    generation += 1;
    closePeer();
    const liveSessionId = snapshot.liveSessionId;
    snapshot.mode = "idle";
    snapshot.connectionState = "closed";
    snapshot.lastError = reason === "client_stop" ? "" : reason;
    snapshot.liveSessionId = "";
    snapshot.status = null;
    emit();
    if (notifyServer && liveSessionId) {
      try {
        await jarvisApi.desktopLiveStop(liveSessionId);
      } catch {
        // server cleanup is best-effort
      }
    }
  }

  async function connect(attempt = 0) {
    const currentGeneration = ++generation;
    stopped = false;
    snapshot.mode = "connecting";
    snapshot.connectionState = "connecting";
    snapshot.lastError = "";
    snapshot.reconnectAttempts = attempt;
    emit();

    try {
      const status = await jarvisApi.desktopLiveSession();
      if (generation !== currentGeneration || stopped) {
        return;
      }
      if (!status.live_supported) {
        throw new Error("Live desktop streaming is unavailable on this host.");
      }

      snapshot.status = status;
      snapshot.liveSessionId = status.live_session_id;
      emit();

      const nextPeer = new RTCPeerConnection({
        iceServers: (status.ice_servers || []) as RTCIceServer[],
      });
      peer = nextPeer;

      nextPeer.ontrack = (event) => {
        if (generation !== currentGeneration || stopped) {
          return;
        }
        snapshot.stream = event.streams?.[0] || new MediaStream([event.track]);
        emit();
      };

      nextPeer.onconnectionstatechange = () => {
        if (generation !== currentGeneration || stopped) {
          return;
        }
        snapshot.connectionState = nextPeer.connectionState || "new";
        if (nextPeer.connectionState === "connected") {
          clearConnectTimer();
          snapshot.mode = "live";
          snapshot.lastError = "";
          emit();
          return;
        }
        if (nextPeer.connectionState === "failed" || nextPeer.connectionState === "disconnected") {
          void fallback(`peer_${nextPeer.connectionState}`, attempt, currentGeneration);
        } else {
          emit();
        }
      };

      nextPeer.oniceconnectionstatechange = () => {
        if (generation !== currentGeneration || stopped) {
          return;
        }
        const state = nextPeer.iceConnectionState || "";
        if (state === "failed" || state === "disconnected") {
          void fallback(`ice_${state}`, attempt, currentGeneration);
        }
      };

      nextPeer.addTransceiver("video", { direction: "recvonly" });
      const offer = await nextPeer.createOffer();
      await nextPeer.setLocalDescription(offer);
      await waitForIceGatheringComplete(nextPeer, 5000);
      if (generation !== currentGeneration || stopped) {
        return;
      }

      const local = nextPeer.localDescription;
      if (!local?.sdp || !local.type) {
        throw new Error("Failed to gather local desktop live offer.");
      }

      const answer = await jarvisApi.desktopLiveOffer(status.live_session_id, local.sdp, local.type);
      if (generation !== currentGeneration || stopped) {
        return;
      }

      await nextPeer.setRemoteDescription(
        new RTCSessionDescription({
          sdp: answer.sdp,
          type: answer.type as RTCSdpType,
        }),
      );

      clearConnectTimer();
      connectTimer = window.setTimeout(() => {
        void fallback("connect_timeout", attempt, currentGeneration);
      }, 8000);
    } catch (error) {
      if (generation !== currentGeneration || stopped) {
        return;
      }
      await fallback(error instanceof Error ? error.message : String(error || "desktop_live_failed"), attempt, currentGeneration);
    }
  }

  async function fallback(reason: string, attempt: number, sourceGeneration: number) {
    if (generation !== sourceGeneration || stopped) {
      return;
    }
    closePeer();
    snapshot.stream = null;
    snapshot.lastError = reason;
    snapshot.connectionState = "closed";
    emit();

    if (attempt < 2 && !stopped) {
      await new Promise((resolve) => window.setTimeout(resolve, 1200));
      if (generation !== sourceGeneration || stopped) {
        return;
      }
      await connect(attempt + 1);
      return;
    }

    snapshot.mode = "fallback_snapshot";
    emit();
  }

  return {
    getSnapshot: () => ({ ...snapshot }),
    connect: () => connect(0),
    stop,
  };
}
