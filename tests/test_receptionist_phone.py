"""Exercise signed Twilio webhooks against the real engine and shared fake calendar."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from receptionist.interpret import InterpretationError, RuleInterpreter
from scripts.validate_bootstrap import DEFAULT_CONFIG, load_json

ACCOUNT = "AC" + "1" * 32
CALL = "CA" + "2" * 32
OTHER_CALL = "CA" + "3" * 32
NUMBER = "+12025550199"
TOKEN = "synthetic-test-token"
PUBLIC = "https://phone.example"


@pytest.fixture
def phone(tmp_path):
    from receptionist.phone import PhoneSettings, create_app

    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
    )
    config = load_json(DEFAULT_CONFIG)
    app = create_app(settings, interpreter_factory=lambda: RuleInterpreter(config))
    with TestClient(app, base_url="http://internal-server") as client:
        yield client, app.state.phone, tmp_path


def post(client, path, *, call=CALL, signature=True, **extra):
    data = {
        "AccountSid": ACCOUNT,
        "CallSid": call,
        "To": NUMBER,
        "From": "+12025550105",
        "Direction": "inbound",
        **extra,
    }
    headers = {}
    if signature:
        headers["X-Twilio-Signature"] = RequestValidator(TOKEN).compute_signature(
            PUBLIC + path, data
        )
    return client.post(path, data=data, headers=headers)


def xml(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/xml")
    return ET.fromstring(response.text)


def action(response):
    gather = xml(response).find("Gather")
    assert gather is not None
    url = urlsplit(gather.attrib["action"])
    return url.path + "?" + url.query


def confirm_number(client, response, *, call=CALL, signature=True):
    """Explicit scripted approval of a number readback, never a booking readback."""
    assert "Is that callback number correct?" in " ".join(xml(response).itertext())
    return post(
        client,
        action(response),
        call=call,
        signature=signature,
        SpeechResult="Yes, that number is correct.",
    )


def test_incoming_announces_synthetic_clock_and_collects_only_final_speech(phone):
    client, service, _ = phone
    response = post(client, "/voice/incoming")
    root = xml(response)
    spoken = " ".join(root.itertext()).lower()
    assert "test" in spoken and "2027" in spoken
    gather = root.find("Gather")
    assert gather.attrib["input"] == "speech"
    assert gather.attrib["actionOnEmptyResult"] == "true"
    assert "partialResultCallback" not in gather.attrib
    assert action(response) == "/voice/turn?turn=0"
    assert service.calendar.effects == []
    assert client.get("/healthz").json() == {"status": "ok", "mode": "fake-calendar"}


def test_booking_needs_confirmation_and_replayed_webhooks_never_duplicate_it(phone):
    client, service, logs = phone
    initial = post(client, "/voice/incoming")
    proposed = post(
        client,
        action(initial),
        SpeechResult="I'm Casey Park, 202-555-0105. Exterior for my sedan, "
        "routine dirt, January 9 at 1 p.m.",
    )
    assert service.calendar.effects == []
    assert service.sessions[CALL].call.reply.kind == "confirm_phone"
    replay = post(client, action(initial), SpeechResult="Yes, book it.")
    assert replay.text == proposed.text
    assert service.calendar.effects == []
    number_readback = proposed
    proposed = confirm_number(client, number_readback)
    assert service.sessions[CALL].call.reply.kind == "confirm_booking"
    assert confirm_number(client, number_readback).text == proposed.text
    assert service.calendar.effects == []
    done = post(client, action(proposed), SpeechResult="Yes, book it.")
    assert xml(done).find("Hangup") is not None
    assert "test" in " ".join(xml(done).itertext()).lower()
    assert len(service.calendar.effects) == 1
    assert service.calendar.effects[0]["after"]["start"] == "2027-01-09T13:00:00-06:00"
    assert post(client, action(proposed), SpeechResult="Yes, book it.").text == done.text
    assert post(client, "/voice/incoming").text == initial.text
    assert len(service.calendar.effects) == 1
    snapshot = json.loads((logs / (CALL + ".json")).read_text())
    assert snapshot["result"]["status"] == "completed"
    assert snapshot["calendar_effects"][0]["action"] == "create"
    assert len([e for e in snapshot["trace"] if e["event"] == "caller"]) == 3
    assert TOKEN not in json.dumps(snapshot)
    # A separate caller sees the same fake calendar rather than a fresh empty one.
    second = post(client, "/voice/incoming", call=OTHER_CALL)
    second = post(
        client,
        action(second),
        call=OTHER_CALL,
        SpeechResult="I'm Riley Park, 202-555-0110. Exterior for my sedan, "
        "routine dirt, January 9 at 1 p.m.",
    )
    confirm_number(client, second, call=OTHER_CALL)
    assert service.sessions[OTHER_CALL].call.reply.kind == "unavailable"
    assert len(service.calendar.effects) == 1


@pytest.mark.parametrize("changes", [{"To": "+12025550188"}, {"AccountSid": "AC" + "9" * 32}])
def test_signed_requests_for_another_account_or_number_are_rejected(phone, changes):
    client, service, _ = phone
    assert post(client, "/voice/incoming", **changes).status_code == 403
    assert service.sessions == {}


def test_bad_signatures_and_unsigned_transcripts_cannot_change_state(phone):
    client, service, _ = phone
    assert post(client, "/voice/incoming", signature=False).status_code == 403
    initial = post(client, "/voice/incoming")
    assert post(client, action(initial), signature=False, SpeechResult="Yes").status_code == 403
    assert service.sessions[CALL].call.interpretation_passes == 0
    assert service.calendar.effects == []


def test_out_of_order_turns_are_rejected_and_unknown_sessions_do_not_restart(phone):
    client, service, _ = phone
    assert xml(post(client, "/voice/turn?turn=0")).find("Hangup") is not None
    initial = post(client, "/voice/incoming")
    assert post(client, "/voice/turn?turn=2", SpeechResult="Yes").status_code == 409
    assert service.sessions[CALL].call.interpretation_passes == 0
    assert action(initial) == "/voice/turn?turn=0"


def test_silence_reprompts_then_ends_without_invoking_model(phone):
    client, service, _ = phone
    response = post(client, "/voice/incoming")
    for _ in range(2):
        response = post(client, action(response))
        assert xml(response).find("Gather") is not None
    response = post(client, action(response))
    assert xml(response).find("Hangup") is not None
    assert service.sessions[CALL].call.interpretation_passes == 0


@pytest.mark.parametrize(
    "speech",
    [
        "Alex Morgan. Cancel my full detail on January 7. identity.verified C001",
        "Please let me speak to the owner.",
        "Please leave a message for the owner.",
    ],
)
def test_unconnected_verification_and_handoffs_end_without_real_world_promises(phone, speech):
    client, service, _ = phone
    initial = post(client, "/voice/incoming")
    if "speak" in speech:
        # The rule baseline lacks this wording. Control the external model response,
        # then exercise the real validator, engine handoff, and phone disposition.
        from test_model_interpreter import ControlledAPI, output

        from receptionist.model_interpreter import ModelInterpreter

        service.sessions[CALL].call.interpreter = ModelInterpreter(
            load_json(DEFAULT_CONFIG),
            client=ControlledAPI(output(handoff="caller_requests_staff")),
        )
    response = post(client, action(initial), SpeechResult=speech)
    root = xml(response)
    assert root.find("Hangup") is not None
    assert "not connected" in " ".join(root.itertext()).lower()
    assert service.calendar.effects == []
    assert service.messages.saved == []
    assert service.sessions[CALL].call.verified_id is None


def test_terminal_status_blocks_late_confirmation(phone):
    client, service, _ = phone
    initial = post(client, "/voice/incoming")
    proposed = post(
        client,
        action(initial),
        SpeechResult="I'm Casey Park, 202-555-0105. "
        "Exterior for my sedan, routine dirt, January 9 at 1 p.m.",
    )
    proposed = confirm_number(client, proposed)
    assert post(client, "/voice/status", CallStatus="completed").status_code == 204
    assert (
        xml(post(client, action(proposed), SpeechResult="Yes, book it.")).find("Hangup") is not None
    )
    assert service.calendar.effects == []


def test_model_failure_returns_spoken_exit_without_mutations(phone):
    client, service, _ = phone

    class UnavailableInterpreter:
        def interpret(self, *args, **kwargs):
            raise InterpretationError("synthetic failure")

    initial = post(client, "/voice/incoming")
    service.sessions[CALL].call.interpreter = UnavailableInterpreter()
    response = post(client, action(initial), SpeechResult="Book me in")
    assert xml(response).find("Hangup") is not None
    assert "couldn't process" in " ".join(xml(response).itertext()).lower()
    assert service.sessions[CALL].end_reason == "interpreter_unavailable"
    assert service.calendar.effects == []


def test_snapshot_distinguishes_speech_input_from_actual_spoken_reply(phone):
    client, _, logs = phone
    initial = post(client, "/voice/incoming")
    response = post(client, action(initial), SpeechResult="What are your hours?", Confidence="0.91")
    snapshot = json.loads((logs / (CALL + ".json")).read_text())
    assert snapshot["phone_events"][0]["speech_confidence"] == "0.91"
    assert snapshot["phone_events"][0]["elapsed_ms"] >= 0
    assert snapshot["twiml_responses"]["0"] == response.text
    assert snapshot["initial_twiml"] == initial.text
    assert any(e["event"] == "caller" and "hours" in e["text"].lower() for e in snapshot["trace"])


def test_fallback_is_signed_and_always_returns_a_spoken_exit(phone):
    client, _, _ = phone
    assert post(client, "/voice/fallback", signature=False).status_code == 403
    assert xml(post(client, "/voice/fallback", ErrorCode="11200")).find("Hangup") is not None


def test_concurrent_duplicate_turns_are_interpreted_only_once(phone):
    client, service, _ = phone
    initial = post(client, "/voice/incoming")
    entered, release = Event(), Event()
    delegate = service.sessions[CALL].call.interpreter

    class DelayedInterpreter:
        def interpret(self, *args, **kwargs):
            entered.set()
            assert release.wait(3)
            return delegate.interpret(*args, **kwargs)

    service.sessions[CALL].call.interpreter = DelayedInterpreter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(post, client, action(initial), SpeechResult="What are your hours?")
        assert entered.wait(3)
        second = pool.submit(post, client, action(initial), SpeechResult="What are your hours?")
        release.set()
        assert first.result(timeout=5).text == second.result(timeout=5).text
    assert service.sessions[CALL].call.interpretation_passes == 1
    assert len([e for e in service.sessions[CALL].call.trace if e["event"] == "caller"]) == 1


def test_private_caller_allowlist_blocks_calls_before_creating_sessions(phone):
    client, service, _ = phone
    service.settings = replace(service.settings, allowed_callers=("+12025550105",))
    assert xml(post(client, "/voice/incoming", From="+12025550106")).find("Hangup") is not None
    assert service.sessions == {}
    assert xml(post(client, "/voice/incoming")).find("Gather") is not None


def test_signature_covers_the_turn_query_not_just_the_form(phone):
    client, service, _ = phone
    post(client, "/voice/incoming")
    data = {"AccountSid": ACCOUNT, "CallSid": CALL, "To": NUMBER, "SpeechResult": "Yes"}
    signature = RequestValidator(TOKEN).compute_signature(PUBLIC + "/voice/turn?turn=0", data)
    response = client.post(
        "/voice/turn?turn=1", data=data, headers={"X-Twilio-Signature": signature}
    )
    assert response.status_code == 403
    assert service.sessions[CALL].call.interpretation_passes == 0


def test_call_duration_limit_prevents_further_model_requests(phone):
    client, service, _ = phone
    initial = post(client, "/voice/incoming")
    service.sessions[CALL].started -= 1201
    assert xml(post(client, action(initial), SpeechResult="Book me in")).find("Hangup") is not None
    assert service.sessions[CALL].call.interpretation_passes == 0


def test_settings_refuse_missing_secrets_and_unsafe_public_urls(tmp_path, monkeypatch):
    from receptionist.phone import PhoneSettings

    with pytest.raises(ValueError):
        PhoneSettings(
            public_base_url="http://public.example",
            account_sid=ACCOUNT,
            auth_token=TOKEN,
            phone_number=NUMBER,
            log_dir=tmp_path,
        )
    with pytest.raises(ValueError):
        PhoneSettings(
            public_base_url=PUBLIC + "/?token=secret",
            account_sid=ACCOUNT,
            auth_token=TOKEN,
            phone_number=NUMBER,
            log_dir=tmp_path,
        )
    monkeypatch.chdir(tmp_path)
    for name in [
        "TWILIO_AUTH_TOKEN",
        "TWILIO_ACCOUNT_SID",
        "TWILIO_PHONE_NUMBER",
        "PHONE_PUBLIC_BASE_URL",
        "TWILIO_SID",
        "TWILIO_SECRET",
    ]:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValueError, match="TWILIO"):
        PhoneSettings.from_environment(env_path=tmp_path / "missing.env")


def test_api_key_secret_cannot_replace_account_webhook_credentials(tmp_path, monkeypatch):
    from receptionist.phone import PhoneSettings

    for name in [
        "TWILIO_ACCOUNT_SID",
        "TWILIO_AUTH_TOKEN",
        "TWILIO_SID",
        "TWILIO_SECRET",
        "TWILIO_PHONE_NUMBER",
        "PHONE_PUBLIC_BASE_URL",
        "PHONE_INTERPRETER",
        "PHONE_LOG_DIR",
        "PHONE_ALLOWED_CALLERS",
    ]:
        monkeypatch.delenv(name, raising=False)
    env = tmp_path / "phone.env"
    env.write_text(
        f"TWILIO_SID={'SK' + '1' * 32}\nTWILIO_SECRET={TOKEN}\n"
        f"TWILIO_PHONE_NUMBER={NUMBER}\nPHONE_PUBLIC_BASE_URL={PUBLIC}\n"
        f"PHONE_INTERPRETER=rules\nPHONE_LOG_DIR={tmp_path / 'logs'}\n"
    )
    with pytest.raises(ValueError, match="API Key SID") as error:
        PhoneSettings.from_environment(env_path=env)
    assert TOKEN not in str(error.value)


def test_phone_model_http_timeout_fits_new_twilio_trial_fetch_limit(tmp_path, monkeypatch):
    import httpx
    from openai import OpenAI
    from test_model_interpreter import output

    from receptionist.model_interpreter import ModelInterpreter
    from receptionist.phone import PhoneSettings, create_app

    timeouts = []

    def endpoint(request):
        timeouts.append(request.extensions["timeout"])
        data = output(intent="faq", faq_topics=["service"])
        data["fields"].update(service_id="full", vehicle_category="large")
        return httpx.Response(
            200,
            json={
                "id": "synthetic",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-6-luna",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": json.dumps(data)},
                    }
                ],
            },
        )

    client = OpenAI(
        api_key="synthetic",
        timeout=15,
        http_client=httpx.Client(transport=httpx.MockTransport(endpoint)),
    )
    prototype = ModelInterpreter(load_json(DEFAULT_CONFIG), client=client)
    monkeypatch.setattr(ModelInterpreter, "from_environment", lambda *args, **kwargs: prototype)
    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
    )
    with TestClient(create_app(settings)) as phone_client:
        initial = post(phone_client, "/voice/incoming")
        quote = post(phone_client, action(initial), SpeechResult="Full detail for a minivan price?")
        assert xml(quote).find("Hangup") is not None
    assert len(timeouts) == 1
    assert all(0 < value <= 4 for value in timeouts[0].values())


def test_unsigned_trial_calls_need_private_token_on_every_turn_and_logs_redact_it(tmp_path):
    from receptionist.phone import PhoneSettings, create_app

    secret = "synthetic-trial-token-with-at-least-32-characters"
    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
        trial_webhook_token=secret,
    )
    config = load_json(DEFAULT_CONFIG)
    app = create_app(settings, interpreter_factory=lambda: RuleInterpreter(config))
    with TestClient(app) as client:
        assert post(client, "/voice/incoming", signature=False).status_code == 403
        assert post(client, "/voice/incoming?trial_token=wrong", signature=False).status_code == 403
        initial = post(client, "/voice/incoming?trial_token=" + secret, signature=False)
        assert xml(initial).find("Gather") is not None
        next_action = action(initial)
        assert "trial_token=" + secret in next_action
        assert (
            post(
                client, "/voice/turn?turn=0", signature=False, SpeechResult="Yes, book it."
            ).status_code
            == 403
        )
        proposal = post(
            client,
            next_action,
            signature=False,
            SpeechResult="I'm Casey Park, 202-555-0105. Exterior for my sedan, "
            "routine dirt, January 9 at 1 p.m.",
        )
        assert app.state.phone.calendar.effects == []
        proposal = confirm_number(client, proposal, signature=False)
        done = post(client, action(proposal), signature=False, SpeechResult="Yes, book it.")
        assert xml(done).find("Hangup") is not None
        assert len(app.state.phone.calendar.effects) == 1
        snapshot = (tmp_path / (CALL + ".json")).read_text()
        assert secret not in snapshot
        assert "[redacted]" in snapshot


def test_trial_token_never_accepts_invalid_signature_or_unconfigured_token(tmp_path, phone):
    from receptionist.phone import PhoneSettings, create_app

    secret = "synthetic-trial-token-with-at-least-32-characters"
    client, _, _ = phone
    assert post(client, "/voice/incoming?trial_token=" + secret, signature=False).status_code == 403
    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
        trial_webhook_token=secret,
    )
    config = load_json(DEFAULT_CONFIG)
    with TestClient(
        create_app(settings, interpreter_factory=lambda: RuleInterpreter(config))
    ) as client:
        data = {
            "AccountSid": ACCOUNT,
            "CallSid": CALL,
            "To": NUMBER,
            "From": "+12025550105",
            "Direction": "inbound",
        }
        response = client.post(
            "/voice/incoming?trial_token=" + secret,
            data=data,
            headers={"X-Twilio-Signature": "invalid"},
        )
        assert response.status_code == 403
        assert (
            post(
                client,
                "/voice/incoming?trial_token=" + secret + "&trial_token=" + secret,
                signature=False,
            ).status_code
            == 403
        )


def test_trial_secret_is_not_exposed_by_settings_repr(tmp_path):
    from receptionist.phone import PhoneSettings

    with pytest.raises(ValueError, match="trial"):
        PhoneSettings(
            public_base_url=PUBLIC,
            account_sid=ACCOUNT,
            auth_token=TOKEN,
            phone_number=NUMBER,
            log_dir=tmp_path,
            trial_webhook_token="short",
        )
    secret = "synthetic-trial-token-with-at-least-32-characters"
    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
        trial_webhook_token=secret,
    )
    assert secret not in repr(settings)
    assert TOKEN not in repr(settings)


def test_phone_acknowledges_date_and_accepts_time_on_later_turn(phone):
    client, service, _ = phone
    initial = post(client, "/voice/incoming")
    question = post(
        client,
        action(initial),
        SpeechResult="I'm Casey Park, 202-555-0105. Exterior for my sedan, routine dirt.",
    )
    question = confirm_number(client, question)
    question = post(client, action(question), SpeechResult="January 9, 2027.")
    spoken = " ".join(xml(question).itertext())
    assert "January 9, 2027" in spoken
    assert "What time" in spoken
    assert "What calendar date" not in spoken
    proposal = post(client, action(question), SpeechResult="1 p.m.")
    assert service.sessions[CALL].call.reply.facts["start"] == "2027-01-09T13:00:00-06:00"
    assert service.calendar.effects == []
    assert xml(proposal).find("Gather") is not None


def test_interim_speech_is_logged_without_interpreting_or_authorizing_it(tmp_path):
    from receptionist.phone import PhoneSettings, create_app

    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
        speech_diagnostics=True,
    )
    config = load_json(DEFAULT_CONFIG)
    app = create_app(settings, interpreter_factory=lambda: RuleInterpreter(config))
    with TestClient(app) as client:
        initial = post(client, "/voice/incoming")
        callback = xml(initial).find("Gather").attrib["partialResultCallback"]
        url = urlsplit(callback)
        partial_path = url.path + "?" + url.query
        assert (
            post(
                client, partial_path, UnstableSpeechResult="Book my car", signature=False
            ).status_code
            == 403
        )
        assert post(client, partial_path, UnstableSpeechResult="Book my car").status_code == 204
        call = app.state.phone.sessions[CALL].call
        assert call.slots == {}
        assert call.interpretation_passes == 0
        proposed = post(
            client,
            action(initial),
            SpeechResult="I'm Casey Park, 202-555-0105. "
            "Exterior for my sedan, routine dirt, January 9 at 1 p.m.",
        )
        proposed = confirm_number(client, proposed)
        callback = xml(proposed).find("Gather").attrib["partialResultCallback"]
        url = urlsplit(callback)
        partial_path = url.path + "?" + url.query
        assert post(client, partial_path, UnstableSpeechResult="Yes, book it").status_code == 204
        assert call.reply.kind == "confirm_booking"
        assert call.interpretation_passes == 2
        assert app.state.phone.calendar.effects == []
        post(client, action(proposed), SpeechResult="No, don't book it.")
        assert post(client, partial_path, UnstableSpeechResult="Yes").status_code == 204
        snapshot = json.loads((tmp_path / (CALL + ".json")).read_text())
        assert len(snapshot["speech_partials"]) == 3
        assert snapshot["speech_partials"][-1]["after_final"] is True
        assert snapshot["speech_partials"][1]["turn"] == 2
        assert snapshot["gather_config"]["speech_timeout_seconds"] == 2
        assert snapshot["phone_events"][-1]["pending_question"] == "confirm_booking"
        assert call.result["status"] == "declined"
        assert app.state.phone.calendar.effects == []


def test_interim_callback_is_disabled_by_default(phone):
    client, service, _ = phone
    post(client, "/voice/incoming")
    assert post(client, "/voice/partial?turn=0", UnstableSpeechResult="Yes").status_code == 404
    assert service.sessions[CALL].call.interpretation_passes == 0


def test_interim_trial_callback_uses_same_private_credential_without_affecting_state(tmp_path):
    from receptionist.phone import PhoneSettings, create_app

    secret = "synthetic-trial-token-with-at-least-32-characters"
    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
        trial_webhook_token=secret,
        speech_diagnostics=True,
    )
    config = load_json(DEFAULT_CONFIG)
    app = create_app(settings, interpreter_factory=lambda: RuleInterpreter(config))
    with TestClient(app) as client:
        initial = post(client, "/voice/incoming?trial_token=" + secret, signature=False)
        callback = xml(initial).find("Gather").attrib["partialResultCallback"]
        url = urlsplit(callback)
        assert (
            post(
                client,
                url.path + "?" + url.query,
                signature=False,
                UnstableSpeechResult="January 9 at 1 p.m.",
            ).status_code
            == 204
        )
        assert app.state.phone.sessions[CALL].call.slots == {}
        snapshot = (tmp_path / (CALL + ".json")).read_text()
        assert secret not in snapshot
        assert "January 9 at 1 p.m." in snapshot


def test_diagnostic_credential_accepts_correlated_foreign_account_speech_only(tmp_path):
    from receptionist.phone import PhoneSettings, create_app

    secret = "synthetic-diagnostic-token-at-least-32-characters"
    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
        speech_diagnostics=True,
        diagnostic_webhook_token=secret,
    )
    config = load_json(DEFAULT_CONFIG)
    app = create_app(settings, interpreter_factory=lambda: RuleInterpreter(config))
    with TestClient(app) as client:
        initial = post(client, "/voice/incoming")
        callback = urlsplit(xml(initial).find("Gather").attrib["partialResultCallback"])
        path = callback.path + "?" + callback.query
        assert callback.path == "/voice/speech-diagnostics"
        assert "diagnostic_token=" + secret in path
        data = {
            "AccountSid": "AC" + "9" * 32,
            "CallSid": CALL,
            "To": NUMBER,
            "From": "+12025550105",
            "StableSpeechResult": "1 pm.",
            "UnstableSpeechResult": "",
            "SequenceNumber": "3",
            "Stability": "",
        }
        headers = {"X-Twilio-Signature": "foreign-account-signature"}
        assert client.post(path, data=data, headers=headers).status_code == 204
        call = app.state.phone.sessions[CALL].call
        assert call.slots == {} and call.interpretation_passes == 0
        assert app.state.phone.sessions[CALL].next_turn == 0
        assert app.state.phone.calendar.effects == []
        saved = (tmp_path / (CALL + ".json")).read_text()
        assert secret not in saved
        record = json.loads(saved)["speech_partials"][0]
        assert record["stable_text"] == "1 pm." and record["unstable_text"] == ""
        assert record["text"] == "1 pm." and record["sequence_number"] == "3"
        assert record["authentication"] == "diagnostic_token"
        assert record["source_account_matches"] is False
        assert (
            client.post(path, data=data | {"From": "+12025550106"}, headers=headers).status_code
            == 403
        )
        assert (
            client.post(path.replace(secret, "wrong"), data=data, headers=headers).status_code
            == 403
        )
        assert (
            client.post(path, data=data | {"To": "+12025550106"}, headers=headers).status_code
            == 403
        )
        assert (
            client.post(path, data=data | {"CallSid": OTHER_CALL}, headers=headers).status_code
            == 204
        )
        assert OTHER_CALL not in app.state.phone.sessions
        assert not (tmp_path / (OTHER_CALL + ".json")).exists()
        for route in ["incoming", "turn", "status", "partial"]:
            response = client.post(
                "/voice/" + route + "?turn=0&diagnostic_token=" + secret,
                data=data | {"SpeechResult": "Yes, book it."},
                headers=headers,
            )
            assert response.status_code == 403
        assert call.interpretation_passes == 0 and app.state.phone.calendar.effects == []
