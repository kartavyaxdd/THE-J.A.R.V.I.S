import { jarvisApi, type DesktopLiveSessionResponse } from "./jarvis";

export type DesktopLiveMode = "idle" | "connecting" | "live" | "fallback_snapshot" | "error";

export interface DesktopLiveDebugStats {
  trackAttached: boolean;
  playbackConfirmed: boolean;
  lastVideoEvent: string;
  videoReadyState: number;
  videoWidth: number;
  videoHeight: number;
  bytesReceived: number;
  framesDecoded: number;
  keyFramesDecoded: number;
  packetsLost: number;
  decoderImplementation: string;
  candidatePair: string;
}

export interface DesktopLiveSnapshot {
  mode: DesktopLiveMode;
  liveSessionId: string;
  connectionState: string;
  reconnectAttempts: number;
  lastError: string;
  stream: MediaStream | null;
  status: DesktopLiveSessionResponse | null;
  debug: DesktopLiveDebugStats;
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
    debug: {
      trackAttached: false,
      playbackConfirmed: false,
      lastVideoEvent: "",
      videoReadyState: 0,
      videoWidth: 0,
      videoHeight: 0,
      bytesReceived: 0,
      framesDecoded: 0,
      keyFramesDecoded: 0,
      packetsLost: 0,
      decoderImplementation: "",
      candidatePair: "",
    },
  };
}

function preferMobileSafeVideoCodecs(transceiver: RTCRtpTransceiver) {
  if (typeof transceiver.setCodecPreferences !== "function" || typeof RTCRtpReceiver === "undefined") {
    return;
  }

  const capabilities = RTCRtpReceiver.getCapabilities?.("video");
  if (!capabilities?.codecs?.length) {
    return;
  }

  const priority = (mimeType: string) => {
    switch (mimeType.toLowerCase()) {
      case "video/h264":
        return 0;
      case "video/rtx":
        return 1;
      case "video/vp8":
        return 2;
      case "video/vp9":
        return 3;
      case "video/av1":
        return 4;
      default:
        return 5;
    }
  };

  const codecDetailScore = (codec: RTCRtpCodecCapability) => {
    const mime = codec.mimeType.toLowerCase();
    if (mime !== "video/h264") {
      return 0;
    }

    const packetizationMode = String(codec.sdpFmtpLine || "").includes("packetization-mode=1") ? 0 : 1;
    const baselineProfile = /profile-level-id=(42e01f|42c01f|42001f)/i.test(codec.sdpFmtpLine || "") ? 0 : 1;
    return packetizationMode + baselineProfile;
  };

  const preferred = [...capabilities.codecs].sort((left, right) => {
    const mimeDelta = priority(left.mimeType) - priority(right.mimeType);
    if (mimeDelta !== 0) {
      return mimeDelta;
    }
    const detailDelta = codecDetailScore(left) - codecDetailScore(right);
    if (detailDelta !== 0) {
      return detailDelta;
    }
    return left.mimeType.localeCompare(right.mimeType);
  });

  transceiver.setCodecPreferences(preferred);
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
  let disconnectTimer: number | null = null;
  let statsTimer: number | null = null;
  let generation = 0;
  let stopped = false;
  let hasReceivedTrack = false;

  function emit() {
    callbacks.onState?.({
      ...snapshot,
      debug: { ...snapshot.debug },
    });
  }

  function logDebug(event: string, details?: Record<string, unknown>) {
    try {
      console.info("[desktop-live]", event, JSON.stringify(details || {}));
    } catch {
      // logging is best effort
    }
  }

  function clearConnectTimer() {
    if (connectTimer !== null) {
      window.clearTimeout(connectTimer);
      connectTimer = null;
    }
  }

  function clearDisconnectTimer() {
    if (disconnectTimer !== null) {
      window.clearTimeout(disconnectTimer);
      disconnectTimer = null;
    }
  }

  function clearStatsTimer() {
    if (statsTimer !== null) {
      window.clearInterval(statsTimer);
      statsTimer = null;
    }
  }

  function promoteToLive(reasonState?: string) {
    clearConnectTimer();
    clearDisconnectTimer();
    snapshot.mode = "live";
    snapshot.lastError = "";
    snapshot.debug.playbackConfirmed = true;
    if (reasonState) {
      snapshot.connectionState = reasonState;
    } else if (!snapshot.connectionState || snapshot.connectionState === "new" || snapshot.connectionState === "connecting") {
      snapshot.connectionState = "connected";
    }
    emit();
  }

  function closePeer() {
    clearConnectTimer();
    clearDisconnectTimer();
    clearStatsTimer();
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
    hasReceivedTrack = false;
    closePeer();
    const liveSessionId = snapshot.liveSessionId;
    snapshot.mode = "idle";
    snapshot.connectionState = "closed";
    snapshot.lastError = reason === "client_stop" ? "" : reason;
    snapshot.liveSessionId = "";
    snapshot.status = null;
    snapshot.debug = createSnapshot().debug;
    emit();
    if (notifyServer && liveSessionId) {
      try {
        await jarvisApi.desktopLiveStop(liveSessionId);
      } catch {
        // server cleanup is best-effort
      }
    }
  }

  async function pollStats(activePeer: RTCPeerConnection, sourceGeneration: number) {
    if (generation !== sourceGeneration || stopped || peer !== activePeer) {
      return;
    }
    try {
      const report = await activePeer.getStats();
      let bytesReceived = 0;
      let framesDecoded = 0;
      let keyFramesDecoded = 0;
      let packetsLost = 0;
      let decoderImplementation = "";
      let frameWidth = 0;
      let frameHeight = 0;
      let selectedPair = "";
      let selectedLocalId = "";
      let selectedRemoteId = "";

      report.forEach((stat) => {
        const statType = String((stat as { type?: string }).type || "");
        const mediaKind = String(
          (stat as { kind?: string; mediaType?: string }).kind ||
            (stat as { mediaType?: string }).mediaType ||
            "",
        ).toLowerCase();
        if (statType === "inbound-rtp" && mediaKind === "video") {
          bytesReceived = Number((stat as { bytesReceived?: number }).bytesReceived || 0);
          framesDecoded = Number((stat as { framesDecoded?: number }).framesDecoded || 0);
          keyFramesDecoded = Number((stat as { keyFramesDecoded?: number }).keyFramesDecoded || 0);
          packetsLost = Number((stat as { packetsLost?: number }).packetsLost || 0);
          decoderImplementation = String((stat as { decoderImplementation?: string }).decoderImplementation || "");
          frameWidth = Number((stat as { frameWidth?: number }).frameWidth || 0);
          frameHeight = Number((stat as { frameHeight?: number }).frameHeight || 0);
        }
        if (statType === "transport" && (stat as { selectedCandidatePairId?: string }).selectedCandidatePairId) {
          selectedPair = String((stat as { selectedCandidatePairId?: string }).selectedCandidatePairId || "");
        }
      });

      if (selectedPair) {
        const candidatePairStat = report.get(selectedPair as string) as
          | { localCandidateId?: string; remoteCandidateId?: string }
          | undefined;
        selectedLocalId = String(candidatePairStat?.localCandidateId || "");
        selectedRemoteId = String(candidatePairStat?.remoteCandidateId || "");
      }

      let candidatePair = "";
      if (selectedLocalId || selectedRemoteId) {
        const local = (selectedLocalId ? report.get(selectedLocalId) : null) as
          | { candidateType?: string; ip?: string; address?: string }
          | null;
        const remote = (selectedRemoteId ? report.get(selectedRemoteId) : null) as
          | { candidateType?: string; ip?: string; address?: string }
          | null;
        const localAddress = String(local?.ip || local?.address || "");
        const remoteAddress = String(remote?.ip || remote?.address || "");
        candidatePair = [localAddress, remoteAddress].filter(Boolean).join(" -> ");
      }

      snapshot.debug.bytesReceived = bytesReceived;
      snapshot.debug.framesDecoded = framesDecoded;
      snapshot.debug.keyFramesDecoded = keyFramesDecoded;
      snapshot.debug.packetsLost = packetsLost;
      snapshot.debug.decoderImplementation = decoderImplementation;
      snapshot.debug.candidatePair = candidatePair;
      if (bytesReceived > 0 && !snapshot.debug.trackAttached) {
        snapshot.debug.trackAttached = true;
      }
      if (frameWidth > 0) {
        snapshot.debug.videoWidth = frameWidth;
      }
      if (frameHeight > 0) {
        snapshot.debug.videoHeight = frameHeight;
      }

      if (framesDecoded > 0 && hasReceivedTrack) {
        logDebug("stats-promote-live", {
          bytesReceived,
          framesDecoded,
          keyFramesDecoded,
          candidatePair,
        });
        promoteToLive(activePeer.connectionState || "connected");
        return;
      }

      logDebug("stats-sample", {
        bytesReceived,
        framesDecoded,
        keyFramesDecoded,
        packetsLost,
        candidatePair,
        trackAttached: snapshot.debug.trackAttached,
        hasReceivedTrack,
      });
      emit();
    } catch {
      // stats collection is best effort
    }
  }

  function startStatsPolling(activePeer: RTCPeerConnection, sourceGeneration: number) {
    clearStatsTimer();
    statsTimer = window.setInterval(() => {
      void pollStats(activePeer, sourceGeneration);
    }, 1000);
  }

  async function connect(attempt = 0) {
    const currentGeneration = ++generation;
    stopped = false;
    hasReceivedTrack = false;
    snapshot.mode = "connecting";
    snapshot.connectionState = "connecting";
    snapshot.lastError = "";
    snapshot.reconnectAttempts = attempt;
    snapshot.debug = createSnapshot().debug;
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
        logDebug("ontrack", {
          kind: event.track?.kind || "",
          streams: event.streams?.length || 0,
          id: event.track?.id || "",
        });
        hasReceivedTrack = true;
        snapshot.stream = event.streams?.[0] || new MediaStream([event.track]);
        snapshot.debug.trackAttached = true;
        snapshot.debug.lastVideoEvent = "track_attached";
        emit();
      };

      nextPeer.onconnectionstatechange = () => {
        if (generation !== currentGeneration || stopped) {
          return;
        }
        snapshot.connectionState = nextPeer.connectionState || "new";
        logDebug("connectionstatechange", {
          state: nextPeer.connectionState || "new",
          iceState: nextPeer.iceConnectionState || "",
        });
        if (nextPeer.connectionState === "failed") {
          void fallback("peer_failed", attempt, currentGeneration);
          return;
        }
        if (nextPeer.connectionState === "disconnected") {
          clearDisconnectTimer();
          disconnectTimer = window.setTimeout(() => {
            void fallback("peer_disconnected", attempt, currentGeneration);
          }, hasReceivedTrack ? 6000 : 4000);
          emit();
          return;
        }
        if (nextPeer.connectionState === "closed" && snapshot.mode !== "idle") {
          emit();
          return;
        }
        clearDisconnectTimer();
        emit();
      };

      nextPeer.oniceconnectionstatechange = () => {
        if (generation !== currentGeneration || stopped) {
          return;
        }
        const state = nextPeer.iceConnectionState || "";
        logDebug("iceconnectionstatechange", {
          state,
          peerState: nextPeer.connectionState || "",
        });
        if (state === "failed") {
          void fallback("ice_failed", attempt, currentGeneration);
          return;
        }
        if (state === "disconnected") {
          clearDisconnectTimer();
          disconnectTimer = window.setTimeout(() => {
            void fallback("ice_disconnected", attempt, currentGeneration);
          }, hasReceivedTrack ? 6000 : 4000);
          return;
        }
        clearDisconnectTimer();
      };

      const videoTransceiver = nextPeer.addTransceiver("video", { direction: "recvonly" });
      preferMobileSafeVideoCodecs(videoTransceiver);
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
      logDebug("offer-accepted", {
        liveSessionId: status.live_session_id,
        answerType: answer.type,
        answerLength: answer.sdp?.length || 0,
      });

      await nextPeer.setRemoteDescription(
        new RTCSessionDescription({
          sdp: answer.sdp,
          type: answer.type as RTCSdpType,
        }),
      );

      startStatsPolling(nextPeer, currentGeneration);
      clearConnectTimer();
      connectTimer = window.setTimeout(() => {
        void fallback("connect_timeout", attempt, currentGeneration);
      }, 15000);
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
    if (
      hasReceivedTrack &&
      snapshot.debug.playbackConfirmed &&
      reason !== "peer_failed" &&
      reason !== "ice_failed"
    ) {
      snapshot.mode = "live";
      snapshot.lastError = "";
      emit();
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

  function reportVideoEvent(event: {
    type: string;
    readyState?: number;
    videoWidth?: number;
    videoHeight?: number;
    error?: string;
  }) {
    logDebug("video-event", {
      type: event.type,
      readyState: event.readyState,
      videoWidth: event.videoWidth,
      videoHeight: event.videoHeight,
      error: event.error || "",
    });
    snapshot.debug.lastVideoEvent = event.type;
    if (typeof event.readyState === "number") {
      snapshot.debug.videoReadyState = event.readyState;
    }
    if (typeof event.videoWidth === "number" && event.videoWidth > 0) {
      snapshot.debug.videoWidth = event.videoWidth;
    }
    if (typeof event.videoHeight === "number" && event.videoHeight > 0) {
      snapshot.debug.videoHeight = event.videoHeight;
    }
    if (event.error) {
      snapshot.lastError = event.error;
    }
    if (
      hasReceivedTrack &&
      (event.type === "playing" ||
        event.type === "canplay" ||
        (typeof event.readyState === "number" && event.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA))
    ) {
      promoteToLive(peer?.connectionState || "connected");
      return;
    }
    emit();
  }

  return {
    getSnapshot: () => ({
      ...snapshot,
      debug: { ...snapshot.debug },
    }),
    connect: () => connect(0),
    stop,
    reportVideoEvent,
  };
}
