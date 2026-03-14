import base64
import hashlib
import hmac
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.phone_call_service import PhoneCallService


class _FakeAgentService:
    def __init__(self, response: str = "Jarvis response ready."):
        self.response = response
        self.calls = []

    def execute(
        self,
        session_id,
        user_request,
        approved=True,
        notify_on_complete=False,
        timeout_seconds=180,
        activity_queue=None,
    ):
        self.calls.append(
            {
                "session_id": session_id,
                "user_request": user_request,
                "approved": approved,
                "notify_on_complete": notify_on_complete,
                "timeout_seconds": timeout_seconds,
            }
        )
        return {"response": self.response}


class _FakeSttService:
    def transcribe_file(self, file_path):
        return "transcribed speech", "en", 100.0


class _FakeVoiceService:
    def __init__(self, audio: bytes = b"mp3-bytes"):
        self.audio = audio
        self.requests = []

    async def get_tts_audio(self, text: str) -> bytes:
        self.requests.append(text)
        return self.audio


class _FakeOsintService:
    def __init__(self, profile=None):
        self.profile = profile or {
            "caller_name": "Kartavya",
            "line_type": "mobile",
            "web_summary": "Known personal number.",
            "source_summary": ["cache"],
        }
        self.calls = []

    async def lookup_number(self, phone_number: str):
        self.calls.append(phone_number)
        return dict(self.profile)


class PhoneCallServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.tempdir.name)
        self.agent = _FakeAgentService()
        self.stt = _FakeSttService()
        self.voice = _FakeVoiceService()
        self.osint = _FakeOsintService()
        self.service = PhoneCallService(
            agent_service=self.agent,
            stt_service=self.stt,
            voice_service=self.voice,
            osint_service=self.osint,
            public_base_url="https://example.ngrok.app",
            twilio_auth_token="secret-token",
            twilio_account_sid="AC123",
            caller_allowlist=["+919999999999"],
        )
        self.service._sessions = {}
        self.service._sessions_path = self.temp_path / "sessions.json"
        self.service._audio_dir = self.temp_path / "audio"

    def tearDown(self):
        self.tempdir.cleanup()

    def test_validate_twilio_signature(self):
        form_data = {"CallSid": "CA123", "From": "+919999999999"}
        url = "https://example.ngrok.app/phone/twilio/voice/incoming"
        payload = url + "CallSidCA123From+919999999999"
        digest = hmac.new(b"secret-token", payload.encode("utf-8"), hashlib.sha1).digest()
        signature = base64.b64encode(digest).decode("utf-8")
        self.assertTrue(self.service.validate_twilio_signature(url, form_data, signature))
        self.assertFalse(self.service.validate_twilio_signature(url, form_data, "bad-signature"))

    async def test_start_inbound_call_blocks_unlisted_number(self):
        twiml = await self.service.start_inbound_call(
            call_sid="CA_BLOCKED",
            from_number="+918888888888",
            to_number="+911234567890",
        )
        self.assertIn("<Hangup/>", twiml)
        session = self.service.get_session("CA_BLOCKED")
        self.assertEqual(session["status"], "blocked")

    async def test_process_text_turn_generates_audio_and_updates_session(self):
        self.service.get_or_create_session("CA_OK", "+919999999999", "+911234567890")
        twiml = await self.service.process_text_turn(
            call_sid="CA_OK",
            user_text="What is on my schedule?",
            from_number="+919999999999",
            to_number="+911234567890",
            source="recording",
        )

        self.assertIn("<Play>https://example.ngrok.app/phone/audio/", twiml)
        self.assertEqual(len(self.agent.calls), 1)
        self.assertEqual(self.agent.calls[0]["notify_on_complete"], False)
        self.assertEqual(self.agent.calls[0]["timeout_seconds"], int(self.service.AGENT_TIMEOUT_SEC))
        session = self.service.get_session("CA_OK")
        self.assertEqual(session["status"], "responded")
        self.assertEqual(session["turn_count"], 1)
        self.assertTrue(session["last_audio_id"])
        self.assertTrue((self.service._audio_dir / f"{session['last_audio_id']}.mp3").exists())

    async def test_process_text_turn_falls_back_to_say_when_tts_fails(self):
        self.service = PhoneCallService(
            agent_service=self.agent,
            stt_service=self.stt,
            voice_service=_FakeVoiceService(audio=b""),
            osint_service=self.osint,
            public_base_url="https://example.ngrok.app",
            twilio_auth_token="secret-token",
            twilio_account_sid="AC123",
            caller_allowlist=["+919999999999"],
        )
        self.service._sessions = {}
        self.service._sessions_path = self.temp_path / "sessions-fallback.json"
        self.service._audio_dir = self.temp_path / "audio-fallback"
        self.service.get_or_create_session("CA_FALLBACK", "+919999999999")

        twiml = await self.service.process_text_turn(
            call_sid="CA_FALLBACK",
            user_text="Say hello",
            from_number="+919999999999",
            source="interrupt",
        )

        self.assertIn("<Say voice=\"Polly.Matthew\">Jarvis response ready.</Say>", twiml)
        self.assertNotIn("<Play>", twiml)

    async def test_process_recording_turn_handles_empty_transcript(self):
        async def fake_transcribe(_recording_url):
            return ""

        self.service._transcribe_recording = fake_transcribe
        twiml = await self.service.process_recording_turn(
            call_sid="CA_EMPTY",
            recording_url="https://api.twilio.com/recordings/1",
            from_number="+919999999999",
        )
        self.assertIn("I didn't catch that", twiml)

    async def test_blank_interrupt_returns_record_prompt(self):
        twiml = await self.service.process_interrupt_turn(
            call_sid="CA_INTERRUPT",
            speech_result="   ",
            from_number="+919999999999",
        )
        self.assertIn("<Record ", twiml)

    def test_resolve_audio_path_rejects_invalid_id(self):
        with self.assertRaises(FileNotFoundError):
            self.service.resolve_audio_path("../secret")


if __name__ == "__main__":
    unittest.main()
