from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import threading
import time
import uuid
from fractions import Fraction
from typing import Any, Callable, Dict, List, Optional

import numpy as np
from PIL import Image, ImageOps

from app.services.desktop_companion_service import DESKTOP_AUDIT_LOG

logger = logging.getLogger("J.A.R.V.I.S")

try:
    from aiortc import RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
    from aiortc.rtcrtpsender import RTCRtpSender
    from av import VideoFrame
    import mss

    DESKTOP_LIVE_AVAILABLE = True
except Exception:
    RTCPeerConnection = None  # type: ignore[assignment]
    RTCSessionDescription = None  # type: ignore[assignment]
    VideoStreamTrack = object  # type: ignore[assignment]
    RTCRtpSender = None  # type: ignore[assignment]
    VideoFrame = None  # type: ignore[assignment]
    mss = None  # type: ignore[assignment]
    DESKTOP_LIVE_AVAILABLE = False


class DesktopVideoTrack(VideoStreamTrack):  # type: ignore[misc]
    def __init__(self, *, width: int = 1280, height: int = 720, fps: int = 10) -> None:
        super().__init__()
        self.width = width
        self.height = height
        self.fps = fps
        self._frame_interval = 1.0 / max(1, fps)
        self._next_frame_at = time.perf_counter()
        self._capture = mss.mss() if mss else None
        self._monitor = self._capture.monitors[0] if self._capture else None

    async def recv(self):  # type: ignore[override]
        if not self._capture or not self._monitor or not VideoFrame:
            raise RuntimeError("Desktop live stream dependencies unavailable")

        now = time.perf_counter()
        if now < self._next_frame_at:
            await asyncio.sleep(self._next_frame_at - now)
        self._next_frame_at = max(self._next_frame_at + self._frame_interval, time.perf_counter())

        capture = self._capture.grab(self._monitor)
        frame_image = Image.frombytes("RGB", capture.size, capture.bgra, "raw", "BGRX")
        contained = ImageOps.contain(frame_image, (self.width, self.height), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (self.width, self.height), (10, 10, 15))
        x = max(0, (self.width - contained.width) // 2)
        y = max(0, (self.height - contained.height) // 2)
        canvas.paste(contained, (x, y))

        pts, time_base = await self.next_timestamp()
        video_frame = VideoFrame.from_ndarray(np.asarray(canvas), format="rgb24")
        video_frame.pts = pts
        video_frame.time_base = time_base or Fraction(1, max(1, self.fps))
        return video_frame

    def stop(self) -> None:  # type: ignore[override]
        if self._capture:
            try:
                self._capture.close()
            except Exception:
                pass
        super().stop()


class DesktopLiveStreamService:
    STATE_IDLE = "idle"
    STATE_CONNECTING = "connecting"
    STATE_LIVE = "live"
    STATE_FALLBACK = "fallback"
    STATE_ERROR = "error"
    DEFAULT_WIDTH = 1280
    DEFAULT_HEIGHT = 720
    DEFAULT_FPS = 10

    def __init__(
        self,
        *,
        peer_factory: Optional[Callable[[], Any]] = None,
        track_factory: Optional[Callable[[], Any]] = None,
        available: Optional[bool] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._token_index: Dict[str, str] = {}
        self._device_index: Dict[str, str] = {}
        self._peer_factory = peer_factory or self._default_peer_factory
        self._track_factory = track_factory or self._default_track_factory
        self._available = DESKTOP_LIVE_AVAILABLE if available is None else bool(available)

    @property
    def available(self) -> bool:
        return self._available

    def create_or_resume_session(self, *, trusted_session: Dict[str, Any], device_id: str, device_name: str) -> Dict[str, Any]:
        if not self._available:
            raise RuntimeError("Desktop live streaming dependencies are unavailable")

        remote_token = str(trusted_session.get("remote_control_token") or "").strip()
        trusted_session_id = str(trusted_session.get("session_id") or "").strip()
        if not remote_token or not trusted_session_id:
            raise PermissionError("Trusted desktop session required")

        with self._lock:
            existing_id = self._device_index.get(device_id)
            if existing_id and existing_id in self._sessions:
                existing = self._sessions[existing_id]
                if existing.get("remote_control_token") != remote_token:
                    self._terminate_locked(existing, reason="token_replaced")
                else:
                    if existing.get("offer_consumed"):
                        self._terminate_locked(existing, reason="session_replaced")
                    else:
                        existing["device_name"] = device_name or existing.get("device_name") or "Unknown device"
                        existing["trusted_until"] = trusted_session.get("trusted_until")
                        existing["updated_at"] = self._now()
                        self._audit(
                            "live_session_resumed",
                            existing["live_session_id"],
                            {
                                "device_id": device_id,
                                "token_hash_prefix": self._token_hash(remote_token),
                            },
                        )
                        return self._session_response(existing, trusted_session=trusted_session)

            live_session_id = f"dlive_{uuid.uuid4().hex[:16]}"
            session = {
                "live_session_id": live_session_id,
                "session_id": trusted_session_id,
                "remote_control_token": remote_token,
                "device_id": device_id,
                "device_name": device_name or "Unknown device",
                "created_at": self._now(),
                "updated_at": self._now(),
                "trusted_until": trusted_session.get("trusted_until"),
                "state": self.STATE_IDLE,
                "connection_state": "new",
                "width": self.DEFAULT_WIDTH,
                "height": self.DEFAULT_HEIGHT,
                "fps": self.DEFAULT_FPS,
                "offer_consumed": False,
                "last_error": "",
                "peer": None,
                "track": None,
            }
            self._sessions[live_session_id] = session
            self._token_index[remote_token] = live_session_id
            self._device_index[device_id] = live_session_id
            self._audit(
                "live_session_created",
                live_session_id,
                {
                    "device_id": device_id,
                    "token_hash_prefix": self._token_hash(remote_token),
                },
            )
            return self._session_response(session, trusted_session=trusted_session)

    async def process_offer(
        self,
        *,
        trusted_session: Dict[str, Any],
        device_id: str,
        live_session_id: str,
        sdp: str,
        sdp_type: str,
        preferred_host: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not self._available:
            raise RuntimeError("Desktop live streaming dependencies are unavailable")

        session = self._require_session(
            trusted_session=trusted_session,
            device_id=device_id,
            live_session_id=live_session_id,
        )

        with self._lock:
            if session.get("offer_consumed"):
                raise ValueError("Offer already consumed for this live session")
            session["offer_consumed"] = True
            session["state"] = self.STATE_CONNECTING
            session["updated_at"] = self._now()

        peer = self._peer_factory()
        track = self._track_factory()
        session["peer"] = peer
        session["track"] = track
        self._attach_peer_observers(session, peer)
        peer.addTrack(track)
        self._prefer_mobile_safe_codecs(peer)

        await peer.setRemoteDescription(RTCSessionDescription(sdp=sdp, type=sdp_type))
        answer = await peer.createAnswer()
        await peer.setLocalDescription(answer)
        await self._wait_for_ice(peer)

        local = peer.localDescription
        answer_sdp = str(getattr(local, "sdp", ""))
        answer_sdp = self._sanitize_answer_sdp(answer_sdp, preferred_host=preferred_host)
        self._audit(
            "live_offer_accepted",
            session["live_session_id"],
            {
                "device_id": session["device_id"],
                "token_hash_prefix": self._token_hash(session["remote_control_token"]),
                "offer_type": sdp_type,
                "sdp_length": len(sdp or ""),
            },
        )

        with self._lock:
            session["updated_at"] = self._now()
            connection_state = str(getattr(peer, "connectionState", "connecting") or "connecting")
            session["connection_state"] = connection_state

        return {
            "live_session_id": session["live_session_id"],
            "session_id": session["session_id"],
            "sdp": answer_sdp,
            "type": str(getattr(local, "type", "answer")),
            "state": session["state"],
            "connection_state": session["connection_state"],
        }

    def get_status(self, *, trusted_session: Optional[Dict[str, Any]], device_id: str) -> Dict[str, Any]:
        if not trusted_session:
            return {
                "active": False,
                "trusted": False,
                "live_session_id": "",
                "session_id": "",
                "state": self.STATE_IDLE,
                "connection_state": "closed",
                "device_name": "",
                "trusted_until": None,
                "seconds_remaining": 0,
                "fallback_mode": "snapshot",
                "live_supported": self._available,
                "last_error": "",
            }

        with self._lock:
            live_session_id = self._device_index.get(device_id)
            session = self._sessions.get(live_session_id or "")
            if not session or session.get("remote_control_token") != trusted_session.get("remote_control_token"):
                return {
                    "active": False,
                    "trusted": True,
                    "live_session_id": "",
                    "session_id": str(trusted_session.get("session_id") or ""),
                    "state": self.STATE_IDLE,
                    "connection_state": "closed",
                    "device_name": str(trusted_session.get("device_name") or ""),
                    "trusted_until": trusted_session.get("trusted_until"),
                    "seconds_remaining": int(max(0, float(trusted_session.get("trusted_until") or 0) - time.time())),
                    "fallback_mode": "snapshot",
                    "live_supported": self._available,
                    "last_error": "",
                }
            return self._status_payload(session, trusted_session=trusted_session)

    def stop_session(
        self,
        *,
        trusted_session: Dict[str, Any],
        device_id: str,
        live_session_id: str = "",
        reason: str = "client_stop",
    ) -> Dict[str, Any]:
        session = self._require_session(
            trusted_session=trusted_session,
            device_id=device_id,
            live_session_id=live_session_id or None,
        )
        with self._lock:
            self._terminate_locked(session, reason=reason)
        return self.get_status(trusted_session=trusted_session, device_id=device_id)

    def stop_for_token(self, remote_control_token: str, *, reason: str) -> bool:
        with self._lock:
            live_session_id = self._token_index.get(str(remote_control_token or "").strip())
            session = self._sessions.get(live_session_id or "")
            if not session:
                return False
            self._terminate_locked(session, reason=reason)
            return True

    def _require_session(
        self,
        *,
        trusted_session: Dict[str, Any],
        device_id: str,
        live_session_id: Optional[str],
    ) -> Dict[str, Any]:
        remote_token = str(trusted_session.get("remote_control_token") or "").strip()
        if not remote_token:
            raise PermissionError("Trusted desktop session required")
        with self._lock:
            mapped_id = self._token_index.get(remote_token)
            session = self._sessions.get(mapped_id or "")
            if not session:
                raise PermissionError("Live desktop session not found")
            if session.get("device_id") != device_id:
                raise PermissionError("Live desktop session does not belong to this device")
            if live_session_id and session.get("live_session_id") != live_session_id:
                raise PermissionError("Live desktop session mismatch")
            return session

    def _default_peer_factory(self) -> Any:
        if not RTCPeerConnection:
            raise RuntimeError("aiortc is not installed")
        return RTCPeerConnection()

    def _default_track_factory(self) -> Any:
        return DesktopVideoTrack(width=self.DEFAULT_WIDTH, height=self.DEFAULT_HEIGHT, fps=self.DEFAULT_FPS)

    def _prefer_mobile_safe_codecs(self, peer: Any) -> None:
        if not RTCRtpSender or not hasattr(peer, "getTransceivers"):
            return

        capabilities = RTCRtpSender.getCapabilities("video")
        if not capabilities or not getattr(capabilities, "codecs", None):
            return

        codecs = list(capabilities.codecs)

        def _codec_priority(codec: Any) -> tuple[int, int, str]:
            mime = str(getattr(codec, "mimeType", "") or "").lower()
            parameters = getattr(codec, "parameters", {}) or {}
            packetization_mode = str(parameters.get("packetization-mode", ""))
            profile_level_id = str(parameters.get("profile-level-id", "")).lower()

            if mime == "video/h264":
                profile_rank = 0 if profile_level_id in {"42e01f", "42c01f", "42001f"} else 1
                packetization_rank = 0 if packetization_mode in {"1", "0"} else 1
                return (0, packetization_rank + profile_rank, mime)
            if mime == "video/rtx":
                return (1, 0, mime)
            if mime == "video/vp8":
                return (2, 0, mime)
            if mime == "video/vp9":
                return (3, 0, mime)
            return (4, 0, mime)

        preferred = sorted(codecs, key=_codec_priority)

        for transceiver in peer.getTransceivers():
            if str(getattr(transceiver, "kind", "") or "").lower() != "video":
                continue
            if hasattr(transceiver, "setCodecPreferences"):
                transceiver.setCodecPreferences(preferred)

    def _attach_peer_observers(self, session: Dict[str, Any], peer: Any) -> None:
        if not hasattr(peer, "on"):
            return

        @peer.on("connectionstatechange")
        async def _on_connectionstatechange() -> None:
            state = str(getattr(peer, "connectionState", "") or "")
            with self._lock:
                session["connection_state"] = state
                session["updated_at"] = self._now()
                if state == "connected":
                    session["state"] = self.STATE_LIVE
                    session["last_error"] = ""
                    self._audit(
                        "live_stream_connected",
                        session["live_session_id"],
                        {
                            "device_id": session["device_id"],
                            "token_hash_prefix": self._token_hash(session["remote_control_token"]),
                        },
                    )
                elif state in {"failed", "disconnected"}:
                    session["state"] = self.STATE_FALLBACK
                    session["last_error"] = f"peer_{state}"
                    self._audit(
                        "live_stream_failed",
                        session["live_session_id"],
                        {
                            "device_id": session["device_id"],
                            "token_hash_prefix": self._token_hash(session["remote_control_token"]),
                            "reason": state,
                        },
                    )
                elif state == "closed":
                    session["state"] = self.STATE_IDLE

    def _sanitize_answer_sdp(self, sdp: str, *, preferred_host: Optional[str]) -> str:
        normalized_host = str(preferred_host or "").strip().lower()
        if not sdp or not normalized_host or normalized_host in {"127.0.0.1", "localhost"}:
            return sdp

        lines = sdp.splitlines()
        candidate_lines = [line for line in lines if line.startswith("a=candidate:")]
        if not candidate_lines:
            return sdp

        preferred_candidates = []
        fallback_candidates = []
        for line in candidate_lines:
            lowered = line.lower()
            if " typ srflx" in lowered or " typ relay" in lowered:
                preferred_candidates.append(line)
                continue
            if f" {normalized_host} " in lowered:
                preferred_candidates.append(line)
                continue
            fallback_candidates.append(line)

        retained_candidates = preferred_candidates or candidate_lines
        sanitized = []
        c_line_rewritten = False
        for line in lines:
            if line.startswith("a=candidate:"):
                if line in retained_candidates:
                    sanitized.append(line)
                continue
            if line.startswith("c=IN IP4 ") and not c_line_rewritten:
                sanitized.append(f"c=IN IP4 {normalized_host}")
                c_line_rewritten = True
                continue
            sanitized.append(line)

        return "\r\n".join(sanitized) + ("\r\n" if sanitized else "")

    async def _wait_for_ice(self, peer: Any, timeout_seconds: float = 5.0) -> None:
        if str(getattr(peer, "iceGatheringState", "complete")) == "complete":
            return
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            if str(getattr(peer, "iceGatheringState", "")) == "complete":
                return
            await asyncio.sleep(0.05)

    def _status_payload(self, session: Dict[str, Any], *, trusted_session: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "active": bool(session and session.get("state") in {self.STATE_CONNECTING, self.STATE_LIVE, self.STATE_FALLBACK, self.STATE_ERROR}),
            "trusted": True,
            "live_session_id": session.get("live_session_id") or "",
            "session_id": session.get("session_id") or str(trusted_session.get("session_id") or ""),
            "state": session.get("state") or self.STATE_IDLE,
            "connection_state": session.get("connection_state") or "new",
            "device_name": session.get("device_name") or str(trusted_session.get("device_name") or ""),
            "trusted_until": trusted_session.get("trusted_until"),
            "seconds_remaining": int(max(0, float(trusted_session.get("trusted_until") or 0) - time.time())),
            "fallback_mode": "snapshot",
            "live_supported": self._available,
            "last_error": session.get("last_error") or "",
        }

    def _session_response(self, session: Dict[str, Any], *, trusted_session: Dict[str, Any]) -> Dict[str, Any]:
        payload = self._status_payload(session, trusted_session=trusted_session)
        payload.update(
            {
                "ice_servers": [
                    {"urls": ["stun:stun.l.google.com:19302"]},
                    {"urls": ["stun:stun.cloudflare.com:3478"]},
                ],
                "width": session.get("width") or self.DEFAULT_WIDTH,
                "height": session.get("height") or self.DEFAULT_HEIGHT,
                "fps": session.get("fps") or self.DEFAULT_FPS,
            }
        )
        return payload

    def _terminate_locked(self, session: Dict[str, Any], *, reason: str) -> None:
        live_session_id = session.get("live_session_id") or ""
        peer = session.get("peer")
        track = session.get("track")
        session["state"] = self.STATE_IDLE
        session["connection_state"] = "closed"
        session["updated_at"] = self._now()
        if track is not None:
            try:
                track.stop()
            except Exception:
                pass
        if peer is not None:
            try:
                close_result = peer.close()
                if asyncio.iscoroutine(close_result):
                    try:
                        loop = asyncio.get_running_loop()
                        loop.create_task(close_result)
                    except RuntimeError:
                        asyncio.run(close_result)
            except Exception:
                pass
        self._sessions.pop(live_session_id, None)
        token = session.get("remote_control_token")
        device_id = session.get("device_id")
        if token:
            self._token_index.pop(token, None)
        if device_id:
            self._device_index.pop(device_id, None)
        self._audit(
            "live_stream_stopped" if reason not in {"peer_failed", "trust_expired_during_stream"} else "live_stream_failed",
            live_session_id,
            {
                "device_id": device_id,
                "token_hash_prefix": self._token_hash(token),
                "reason": reason,
            },
        )

    def _audit(self, event: str, live_session_id: str, payload: Dict[str, Any]) -> None:
        record = {
            "timestamp": time.time(),
            "event": event,
            "session_id": live_session_id,
            "payload": payload,
        }
        try:
            with DESKTOP_AUDIT_LOG.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=True) + "\n")
        except Exception as exc:
            logger.warning("Could not write desktop live audit log: %s", exc)

    @staticmethod
    def _token_hash(token: Any) -> str:
        raw = str(token or "")
        if not raw:
            return ""
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]

    @staticmethod
    def _now() -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
