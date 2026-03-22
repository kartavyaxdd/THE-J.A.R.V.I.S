import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import desktop_live_stream_service as live_module
from app.services.desktop_live_stream_service import DesktopLiveStreamService


class FakeRTCSessionDescription:
    def __init__(self, *, sdp: str, type: str):
        self.sdp = sdp
        self.type = type


class FakePeer:
    def __init__(self):
        self.connectionState = "new"
        self.iceGatheringState = "complete"
        self.localDescription = None
        self.remoteDescription = None
        self.tracks = []
        self._handlers = {}
        self.closed = False

    def on(self, event_name):
        def decorator(callback):
            self._handlers[event_name] = callback
            return callback

        return decorator

    def addTrack(self, track):
        self.tracks.append(track)

    async def setRemoteDescription(self, description):
        self.remoteDescription = description

    async def createAnswer(self):
        return FakeRTCSessionDescription(sdp="fake-answer-sdp", type="answer")

    async def setLocalDescription(self, description):
        self.localDescription = description
        self.connectionState = "connected"
        callback = self._handlers.get("connectionstatechange")
        if callback:
            await callback()

    async def close(self):
        self.closed = True
        self.connectionState = "closed"


class FakeTrack:
    def __init__(self):
        self.stopped = False

    def stop(self):
        self.stopped = True


class DesktopLiveStreamServiceTests(unittest.TestCase):
    def setUp(self):
        self.original_rtc_session_description = live_module.RTCSessionDescription
        live_module.RTCSessionDescription = FakeRTCSessionDescription
        self.peer_instances = []
        self.track_instances = []
        self.service = DesktopLiveStreamService(
            available=True,
            peer_factory=self._make_peer,
            track_factory=self._make_track,
        )
        self.trusted_session = {
            "session_id": "desktop-session-1",
            "remote_control_token": "token-abc",
            "trusted_until": 4_102_444_800,
            "device_name": "Pixel 9 Pro",
        }

    def tearDown(self):
        live_module.RTCSessionDescription = self.original_rtc_session_description

    def _make_peer(self):
        peer = FakePeer()
        self.peer_instances.append(peer)
        return peer

    def _make_track(self):
        track = FakeTrack()
        self.track_instances.append(track)
        return track

    def test_create_or_resume_session_returns_same_live_session_for_same_device(self):
        first = self.service.create_or_resume_session(
            trusted_session=self.trusted_session,
            device_id="pixel-9",
            device_name="Pixel 9 Pro",
        )
        second = self.service.create_or_resume_session(
            trusted_session=self.trusted_session,
            device_id="pixel-9",
            device_name="Pixel 9 Pro",
        )

        self.assertEqual(first["live_session_id"], second["live_session_id"])
        self.assertEqual(first["session_id"], self.trusted_session["session_id"])
        self.assertTrue(first["live_supported"])

    def test_create_or_resume_session_replaces_consumed_offer_session(self):
        first = self.service.create_or_resume_session(
            trusted_session=self.trusted_session,
            device_id="pixel-9",
            device_name="Pixel 9 Pro",
        )
        asyncio.run(
            self.service.process_offer(
                trusted_session=self.trusted_session,
                device_id="pixel-9",
                live_session_id=first["live_session_id"],
                sdp="fake-offer-sdp",
                sdp_type="offer",
            )
        )

        second = self.service.create_or_resume_session(
            trusted_session=self.trusted_session,
            device_id="pixel-9",
            device_name="Pixel 9 Pro",
        )

        self.assertNotEqual(first["live_session_id"], second["live_session_id"])

    def test_process_offer_marks_session_live_and_blocks_offer_replay(self):
        session = self.service.create_or_resume_session(
            trusted_session=self.trusted_session,
            device_id="pixel-9",
            device_name="Pixel 9 Pro",
        )

        result = asyncio.run(
            self.service.process_offer(
                trusted_session=self.trusted_session,
                device_id="pixel-9",
                live_session_id=session["live_session_id"],
                sdp="fake-offer-sdp",
                sdp_type="offer",
            )
        )

        self.assertEqual(result["type"], "answer")
        self.assertEqual(result["connection_state"], "connected")
        status = self.service.get_status(trusted_session=self.trusted_session, device_id="pixel-9")
        self.assertEqual(status["state"], DesktopLiveStreamService.STATE_LIVE)

        with self.assertRaises(ValueError):
            asyncio.run(
                self.service.process_offer(
                    trusted_session=self.trusted_session,
                    device_id="pixel-9",
                    live_session_id=session["live_session_id"],
                    sdp="fake-offer-sdp",
                    sdp_type="offer",
                )
            )

    def test_stop_for_token_terminates_stream_and_clears_status(self):
        session = self.service.create_or_resume_session(
            trusted_session=self.trusted_session,
            device_id="pixel-9",
            device_name="Pixel 9 Pro",
        )
        asyncio.run(
            self.service.process_offer(
                trusted_session=self.trusted_session,
                device_id="pixel-9",
                live_session_id=session["live_session_id"],
                sdp="fake-offer-sdp",
                sdp_type="offer",
            )
        )

        stopped = self.service.stop_for_token("token-abc", reason="locked_by_user")

        self.assertTrue(stopped)
        self.assertTrue(self.peer_instances[-1].closed)
        self.assertTrue(self.track_instances[-1].stopped)
        status = self.service.get_status(trusted_session=self.trusted_session, device_id="pixel-9")
        self.assertFalse(status["active"])
        self.assertEqual(status["state"], DesktopLiveStreamService.STATE_IDLE)

    def test_stop_session_requires_matching_device(self):
        session = self.service.create_or_resume_session(
            trusted_session=self.trusted_session,
            device_id="pixel-9",
            device_name="Pixel 9 Pro",
        )

        with self.assertRaises(PermissionError):
            self.service.stop_session(
                trusted_session=self.trusted_session,
                device_id="other-device",
                live_session_id=session["live_session_id"],
                reason="client_stop",
            )

    def test_sanitize_answer_sdp_prefers_requested_lan_host(self):
        raw_sdp = (
            "v=0\r\n"
            "m=video 55596 UDP/TLS/RTP/SAVPF 96 97\r\n"
            "c=IN IP4 192.168.56.1\r\n"
            "a=candidate:1 1 udp 2130706431 192.168.56.1 55596 typ host\r\n"
            "a=candidate:2 1 udp 2130706431 192.168.1.13 55599 typ host\r\n"
            "a=candidate:3 1 udp 1694498815 106.219.145.49 12403 typ srflx raddr 192.168.1.13 rport 55599\r\n"
        )

        sanitized = self.service._sanitize_answer_sdp(raw_sdp, preferred_host="192.168.1.13")

        self.assertIn("c=IN IP4 192.168.1.13", sanitized)
        self.assertIn("192.168.1.13 55599 typ host", sanitized)
        self.assertIn("106.219.145.49 12403 typ srflx", sanitized)
        self.assertNotIn("192.168.56.1 55596 typ host", sanitized)


if __name__ == "__main__":
    unittest.main()
