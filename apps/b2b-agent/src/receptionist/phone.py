"""Single-process Twilio speech loop against the synthetic Maple Street calendar."""

import json
import logging
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from secrets import compare_digest
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic
from urllib.parse import parse_qsl, urlencode, urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import VoiceResponse

from .bootstrap import DEFAULT_CONFIG, PACKAGE_DIR, load_json
from .calendar import FakeCalendar
from .engine import Receptionist
from .interpret import RuleInterpreter
from .messages import MemoryMessages
from .model_interpreter import ModelInterpreter
from .paths import REPO_ROOT, environment_values

ROOT = REPO_ROOT
LOG = logging.getLogger(__name__)
CALL_ID = re.compile(r"CA[0-9a-fA-F]{32}")
TERMINAL_STATUSES = {"completed", "busy", "failed", "no-answer", "canceled"}
SPEECH_MODEL = "default"
SPEECH_TIMEOUT_SECONDS = 2
INPUT_TIMEOUT_SECONDS = 6


@dataclass(frozen=True)
class PhoneSettings:
    public_base_url: str
    account_sid: str
    auth_token: str = field(repr=False)
    phone_number: str
    log_dir: Path = ROOT / ".local/receptionist-phone"
    interpreter: str = "model"
    allowed_callers: tuple[str, ...] = ()
    trial_webhook_token: str | None = field(default=None, repr=False)
    speech_diagnostics: bool = False
    diagnostic_webhook_token: str | None = field(default=None, repr=False)

    def __post_init__(self):
        url = urlsplit(self.public_base_url)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.path not in {"", "/"}
            or url.query
            or url.fragment
        ):
            raise ValueError("PHONE_PUBLIC_BASE_URL must be an HTTPS origin, without a path.")
        if not re.fullmatch(r"AC[0-9a-fA-F]{32}", self.account_sid):
            raise ValueError("TWILIO_ACCOUNT_SID must be an Account SID.")
        if not self.auth_token.strip():
            raise ValueError("TWILIO_AUTH_TOKEN is required.")
        for number in (self.phone_number, *self.allowed_callers):
            if not re.fullmatch(r"\+[1-9][0-9]{6,14}", number):
                raise ValueError("Twilio number and allowed callers must use E.164 format.")
        if self.interpreter not in {"model", "rules"}:
            raise ValueError("PHONE_INTERPRETER must be model or rules.")
        if self.trial_webhook_token and not re.fullmatch(
            r"[A-Za-z0-9_-]{32,256}", self.trial_webhook_token
        ):
            raise ValueError("The private trial webhook token must be 32-256 URL-safe characters.")
        if self.diagnostic_webhook_token and not re.fullmatch(
            r"[A-Za-z0-9_-]{32,256}", self.diagnostic_webhook_token
        ):
            raise ValueError("The diagnostic webhook token must be 32-256 URL-safe characters.")

    @classmethod
    def from_environment(cls, env_path=None):
        values = environment_values(env_path)
        required = [
            "PHONE_PUBLIC_BASE_URL",
            "TWILIO_ACCOUNT_SID",
            "TWILIO_AUTH_TOKEN",
            "TWILIO_PHONE_NUMBER",
        ]
        missing = [name for name in required if not values.get(name)]
        if missing:
            hint = ""
            if (values.get("TWILIO_SID") or "").startswith("SK"):
                hint = (
                    ". TWILIO_SID is an API Key SID; webhook validation needs "
                    "TWILIO_ACCOUNT_SID and the account TWILIO_AUTH_TOKEN."
                )
            raise ValueError("Missing phone configuration: " + ", ".join(missing) + hint)
        diagnostics = values.get("PHONE_SPEECH_DIAGNOSTICS") or "0"
        if diagnostics not in {"0", "1"}:
            raise ValueError("PHONE_SPEECH_DIAGNOSTICS must be 0 or 1.")
        log_dir = Path(values.get("PHONE_LOG_DIR") or ROOT / ".local/receptionist-phone")
        if not log_dir.is_absolute():
            log_dir = ROOT / log_dir
        return cls(
            public_base_url=values["PHONE_PUBLIC_BASE_URL"].rstrip("/"),
            account_sid=values["TWILIO_ACCOUNT_SID"],
            auth_token=values["TWILIO_AUTH_TOKEN"],
            phone_number=values["TWILIO_PHONE_NUMBER"],
            log_dir=log_dir,
            interpreter=values.get("PHONE_INTERPRETER", "model"),
            trial_webhook_token=values.get("PHONE_TRIAL_WEBHOOK_TOKEN") or None,
            speech_diagnostics=diagnostics == "1",
            diagnostic_webhook_token=values.get("PHONE_DIAGNOSTIC_WEBHOOK_TOKEN") or None,
            allowed_callers=tuple(
                n.strip()
                for n in (values.get("PHONE_ALLOWED_CALLERS") or "").split(",")
                if n.strip()
            ),
        )


@dataclass
class Session:
    call: Receptionist
    caller_phone: str = ""
    initial_xml: str = ""
    responses: dict[int, str] = field(default_factory=dict)
    phone_events: list[dict] = field(default_factory=list)
    speech_partials: list[dict] = field(default_factory=list)
    next_turn: int = 0
    silence_count: int = 0
    ended: bool = False
    end_reason: str | None = None
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    started: float = field(default_factory=monotonic)
    lock: Lock = field(default_factory=Lock)


class PhoneLoop:
    """One worker only: call state and fake appointments intentionally live in memory."""

    def __init__(self, settings, config, fixtures, interpreter_factory):
        self.settings, self.config = settings, config
        self.calendar, self.messages = FakeCalendar(fixtures), MemoryMessages()
        self.now = datetime.fromisoformat(fixtures["clock"]["now"])
        self.interpreter_factory = interpreter_factory
        self.sessions = {}
        self.lock = Lock()
        settings.log_dir.mkdir(parents=True, exist_ok=True, mode=0o700)

    @staticmethod
    def goodbye(text):
        response = VoiceResponse()
        response.say(text, language="en-US")
        response.hangup()
        return str(response)

    def gather(self, text, turn):
        response = VoiceResponse()
        query = {"turn": turn}
        if self.settings.trial_webhook_token:
            query["trial_token"] = self.settings.trial_webhook_token
        diagnostics = {}
        if self.settings.speech_diagnostics:
            partial_query = query
            partial_route = "partial"
            if self.settings.diagnostic_webhook_token:
                partial_query = {
                    "turn": turn,
                    "diagnostic_token": self.settings.diagnostic_webhook_token,
                }
                partial_route = "speech-diagnostics"
            diagnostics = {
                "partial_result_callback": self.settings.public_base_url.rstrip("/")
                + "/voice/"
                + partial_route
                + "?"
                + urlencode(partial_query),
                "partial_result_callback_method": "POST",
            }
        gather = response.gather(
            input="speech",
            action=self.settings.public_base_url.rstrip("/") + "/voice/turn?" + urlencode(query),
            method="POST",
            action_on_empty_result=True,
            timeout=INPUT_TIMEOUT_SECONDS,
            speech_timeout=SPEECH_TIMEOUT_SECONDS,
            speech_model=SPEECH_MODEL,
            language="en-US",
            **diagnostics,
        )
        gather.say(text, language="en-US")
        return str(response)

    def snapshot(self, sid, session):
        data = {
            "mode": "fake-calendar",
            "call_sid": sid,
            "started_at": session.started_at,
            "updated_at": datetime.now(UTC).isoformat(),
            "fixture_clock": self.now.isoformat(),
            "next_turn": session.next_turn,
            "ended": session.ended,
            "end_reason": session.end_reason,
            "initial_twiml": session.initial_xml,
            "twiml_responses": session.responses,
            "phone_events": session.phone_events,
            "speech_partials": session.speech_partials,
            "gather_config": {
                "speech_model": SPEECH_MODEL,
                "language": "en-US",
                "speech_timeout_seconds": SPEECH_TIMEOUT_SECONDS,
                "input_timeout_seconds": INPUT_TIMEOUT_SECONDS,
                "interim_callbacks_enabled": self.settings.speech_diagnostics,
            },
            "trace": session.call.trace,
            "result": session.call.result,
            "calendar_effects": [
                e for e in self.calendar.effects if e["operation_id"] == session.call.operation_id
            ],
            "model_metrics": getattr(session.call.interpreter, "metrics", None),
        }
        # Atomic replacement keeps the last complete snapshot; files are owner-readable only.
        # Never include auth headers, credentials, or entire Twilio request bodies.
        temporary = None
        try:
            with NamedTemporaryFile(mode="w", dir=self.settings.log_dir, delete=False) as file:
                temporary = Path(file.name)
                encoded = json.dumps(data, indent=2)
                for token in [
                    self.settings.trial_webhook_token,
                    self.settings.diagnostic_webhook_token,
                ]:
                    if token:
                        encoded = encoded.replace(token, "[redacted]")
                file.write(encoded + "\n")
            temporary.replace(self.settings.log_dir / (sid + ".json"))
        except OSError:
            LOG.error("phone_snapshot_failed call_sid=%s", sid)
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    LOG.error("phone_snapshot_cleanup_failed call_sid=%s", sid)

    def start(self, params):
        sid = params["CallSid"]
        if (
            self.settings.allowed_callers
            and params.get("From") not in self.settings.allowed_callers
        ):
            return self.goodbye("This private test number is not enabled for this caller.")
        if params.get("Direction") != "inbound":
            raise HTTPException(403, "Inbound calls only.")
        with self.lock:
            # Keep ended sessions for replay protection, but bound process memory.
            self.sessions = {
                key: value
                for key, value in self.sessions.items()
                if monotonic() - value.started < 3600
            }
            if sid in self.sessions:
                return self.sessions[sid].initial_xml
            if len(self.sessions) >= 200:
                return self.goodbye("This test service is busy. Please try again later.")
            call = Receptionist(
                self.config,
                self.calendar,
                self.messages,
                self.now,
                interpreter=self.interpreter_factory(),
                confirm_callback_phone=True,
            )
            session = Session(call, caller_phone=params.get("From", ""))
            date = self.now.strftime("%B %d, %Y")
            session.initial_xml = self.gather(
                "This is a test receptionist using a fake calendar. No real appointments "
                "will be made. Staff transfers and message delivery are not connected. "
                f"The test calendar date is {date}. " + call.reply.text,
                0,
            )
            self.sessions[sid] = session
            self.snapshot(sid, session)
            LOG.info("phone_started call_sid=%s mode=fake-calendar", sid)
            return session.initial_xml

    def end(self, session, reason, text):
        session.ended, session.end_reason = True, reason
        return self.goodbye(text)

    def turn(self, params, turn):
        started = monotonic()
        received_at = datetime.now(UTC).isoformat()
        sid = params["CallSid"]
        session = self.sessions.get(sid)
        if session is None:
            return self.goodbye("This test session has expired. Please call again.")
        with session.lock:
            if turn in session.responses:
                return session.responses[turn]
            if session.ended:
                return self.goodbye("This test call has ended. Goodbye.")
            if turn != session.next_turn:
                raise HTTPException(409, "Out-of-order turn.")
            previous = session.call.reply
            session.next_turn += 1
            text = params.get("SpeechResult", "").strip()
            if turn >= 30 or monotonic() - session.started > 1200:
                response = self.end(
                    session, "call_limit", "This test call has reached its limit. Goodbye."
                )
            elif not text:
                session.silence_count += 1
                if session.silence_count >= 3:
                    response = self.end(session, "silence", "I couldn't hear an answer. Goodbye.")
                else:
                    response = self.gather(
                        "I didn't catch that. " + session.call.reply.text, session.next_turn
                    )
            else:
                session.silence_count = 0
                reply = session.call.receive(text)
                if session.call.handoff_reason == "interpreter_unavailable":
                    response = self.end(
                        session,
                        "interpreter_unavailable",
                        "The test receptionist couldn't process that request. "
                        "No action was taken on that answer. Please call again.",
                    )
                elif reply.kind == "verify":
                    response = self.end(
                        session,
                        "verification_not_connected",
                        "Real verification is not connected in this test. "
                        "I cannot discuss or change existing appointments. Goodbye.",
                    )
                elif reply.kind == "callback" or session.call.task == "message":
                    response = self.end(
                        session,
                        "handoff_not_connected",
                        "Staff transfers and message delivery are not connected "
                        "in this test. No callback has been arranged. Goodbye.",
                    )
                elif session.call.result is not None:
                    response = self.end(
                        session,
                        "engine_finished",
                        reply.text + " This was a test using a fake calendar. Goodbye.",
                    )
                else:
                    response = self.gather(reply.text, session.next_turn)
            session.responses[turn] = response
            session.phone_events.append(
                {
                    "turn": turn,
                    "received_at": received_at,
                    "pending_question": previous.kind,
                    "missing_field": previous.facts.get("missing_field"),
                    "speech_confidence": params.get("Confidence"),
                    "elapsed_ms": round((monotonic() - started) * 1000, 3),
                    "reply_kind": session.call.reply.kind,
                    "end_reason": session.end_reason,
                }
            )
            self.snapshot(sid, session)
            LOG.info(
                "phone_turn call_sid=%s turn=%s reply=%s ended=%s",
                sid,
                turn,
                session.call.reply.kind,
                session.ended,
            )
            return response

    def partial(self, params, turn, *, authentication="voice_webhook"):
        if not self.settings.speech_diagnostics:
            raise HTTPException(404, "Interim diagnostics are disabled.")
        received_at = datetime.now(UTC).isoformat()
        session = self.sessions.get(params["CallSid"])
        if session is None:
            return
        with session.lock:
            if params.get("From", "") != session.caller_phone:
                raise HTTPException(403, "Diagnostic caller mismatch.")
            # Late delivery remains useful evidence, but can never advance a turn.
            if turn > session.next_turn or len(session.speech_partials) >= 200:
                return
            stable = params.get("StableSpeechResult", "")[:2000]
            unstable = params.get("UnstableSpeechResult", "")[:2000]
            if stable or unstable:
                session.speech_partials.append(
                    {
                        "turn": turn,
                        "received_at": received_at,
                        "text": (stable.strip() + " " + unstable.strip()).strip()[:2000],
                        "stable_text": stable,
                        "unstable_text": unstable,
                        "sequence_number": params.get("SequenceNumber", "")[:64],
                        "stability": params.get("Stability", "")[:64],
                        "authentication": authentication,
                        "source_account_matches": params.get("AccountSid")
                        == self.settings.account_sid,
                        "after_final": turn in session.responses,
                    }
                )
                self.snapshot(params["CallSid"], session)

    def status(self, params):
        session = self.sessions.get(params["CallSid"])
        if session and params.get("CallStatus") in TERMINAL_STATUSES:
            with session.lock:
                session.ended = True
                session.end_reason = session.end_reason or params["CallStatus"]
                self.snapshot(params["CallSid"], session)


def create_app(settings=None, *, interpreter_factory=None):
    settings = settings or PhoneSettings.from_environment()
    config, fixtures = load_json(DEFAULT_CONFIG), load_json(PACKAGE_DIR / "fixtures.json")
    model_client = None
    if interpreter_factory is None:
        if settings.interpreter == "rules":

            def interpreter_factory():
                return RuleInterpreter(config)
        else:
            prototype = ModelInterpreter.from_environment(config)
            # New trials allow 5 seconds to fetch TwiML (ordinary voice webhooks: 15).
            # Keep a margin for the tunnel and application, without a repair/retry loop.
            model_client = prototype.client.with_options(timeout=4.0, max_retries=0)

            def interpreter_factory():
                return ModelInterpreter(config, client=model_client)

    service = PhoneLoop(settings, config, fixtures, interpreter_factory)
    validator = RequestValidator(settings.auth_token)

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            if model_client:
                model_client.close()

    app = FastAPI(
        title="Receptionist phone POC",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.phone = service

    async def form_parameters(request):
        if (
            request.headers.get("content-type", "").split(";")[0]
            != "application/x-www-form-urlencoded"
        ):
            raise HTTPException(415, "Expected a Twilio form webhook.")
        body = await request.body()
        if len(body) > 16384:
            raise HTTPException(413, "Webhook too large.")
        try:
            pairs = parse_qsl(
                body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=64
            )
        except (UnicodeError, ValueError):
            raise HTTPException(400, "Invalid webhook form.") from None
        params = dict(pairs)
        if len(params) != len(pairs):
            raise HTTPException(400, "Duplicate webhook parameters.")
        return params

    async def validated(request):
        params = await form_parameters(request)
        # Use the configured public origin, never an untrusted Host/forwarded header.
        query = request.url.query
        url = (
            settings.public_base_url.rstrip("/") + request.url.path + ("?" + query if query else "")
        )
        signature = request.headers.get("X-Twilio-Signature", "")
        if signature:
            if not validator.validate(url, params, signature):
                raise HTTPException(403, "Invalid Twilio signature.")
        else:
            # Some new-trial Custom requests have been observed without a signature.
            # Accept those only with a separately provisioned private URL credential.
            supplied = request.query_params.getlist("trial_token")
            if (
                not settings.trial_webhook_token
                or len(supplied) != 1
                or not compare_digest(settings.trial_webhook_token.encode(), supplied[0].encode())
            ):
                raise HTTPException(403, "Missing webhook authentication.")
        if (
            params.get("AccountSid") != settings.account_sid
            or params.get("To") != settings.phone_number
        ):
            raise HTTPException(403, "Webhook account or number mismatch.")
        if not CALL_ID.fullmatch(params.get("CallSid", "")):
            raise HTTPException(400, "Invalid CallSid.")
        return params

    def twiml(text):
        return Response(text, media_type="application/xml")

    @app.get("/healthz")
    def health():
        return {"status": "ok", "mode": "fake-calendar"}

    @app.post("/voice/incoming")
    async def incoming(request: Request):
        return twiml(await run_in_threadpool(service.start, await validated(request)))

    @app.post("/voice/turn")
    async def turn(request: Request, turn: int):
        params = await validated(request)
        if turn < 0 or turn > 30:
            raise HTTPException(400, "Invalid turn.")
        return twiml(await run_in_threadpool(service.turn, params, turn))

    @app.post("/voice/status")
    async def status(request: Request):
        await run_in_threadpool(service.status, await validated(request))
        return Response(status_code=204)

    @app.post("/voice/partial")
    async def partial(request: Request, turn: int):
        params = await validated(request)
        if turn < 0 or turn > 30:
            raise HTTPException(400, "Invalid turn.")
        await run_in_threadpool(service.partial, params, turn)
        return Response(status_code=204)

    @app.post("/voice/speech-diagnostics")
    async def speech_diagnostics(request: Request, turn: int):
        # Separate, log-only ingress: some trial ASR callbacks use Twilio's own account.
        # Authenticate this diagnostic stream with its own credential, not that account's
        # unverified signature. This credential is never accepted by action endpoints.
        if not settings.speech_diagnostics or not settings.diagnostic_webhook_token:
            raise HTTPException(404, "Diagnostic ingress is disabled.")
        supplied = request.query_params.getlist("diagnostic_token")
        if len(supplied) != 1 or not compare_digest(
            settings.diagnostic_webhook_token.encode(), supplied[0].encode()
        ):
            raise HTTPException(403, "Invalid diagnostic credential.")
        params = await form_parameters(request)
        if params.get("To") != settings.phone_number:
            raise HTTPException(403, "Diagnostic destination mismatch.")
        if not CALL_ID.fullmatch(params.get("CallSid", "")) or not 0 <= turn <= 30:
            raise HTTPException(400, "Invalid diagnostic call or turn.")
        await run_in_threadpool(service.partial, params, turn, authentication="diagnostic_token")
        return Response(status_code=204)

    @app.post("/voice/fallback")
    async def fallback(request: Request):
        params = await validated(request)
        await run_in_threadpool(service.status, params | {"CallStatus": "failed"})
        return twiml(
            service.goodbye("The test receptionist is unavailable. Please try again later.")
        )

    return app
