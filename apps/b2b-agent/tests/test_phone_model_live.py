"""Opt-in real model requests through signed local Twilio webhooks; no phone calls."""

import os

import pytest
from fastapi.testclient import TestClient
from receptionist.phone import PhoneSettings, create_app
from test_receptionist_phone import (
    ACCOUNT,
    CALL,
    NUMBER,
    OTHER_CALL,
    PUBLIC,
    TOKEN,
    action,
    confirm_number,
    post,
    xml,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_MODEL_TESTS") != "1",
    reason="Set RUN_LIVE_MODEL_TESTS=1 to make billable model requests.",
)


def test_actual_model_can_quote_and_confirm_a_fake_booking_over_phone_webhooks(tmp_path):
    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        initial = post(client, "/voice/incoming")
        quote = post(
            client,
            action(initial),
            SpeechResult="What would I be out the door for a full detail on a minivan, "
            "and roughly how long are we talking?",
        )
        assert xml(quote).find("Hangup") is not None
        assert app.state.phone.sessions[CALL].call.reply.facts["price_cents"] == 22000
        assert app.state.phone.sessions[CALL].call.reply.facts["service_minutes"] == 240
        initial = post(client, "/voice/incoming", call=OTHER_CALL)
        proposal = post(
            client,
            action(initial),
            call=OTHER_CALL,
            SpeechResult="I'm Casey Park, 202-555-0105. Exterior for my sedan, "
            "routine dirt, January 9 at 1 p.m.",
        )
        proposal = confirm_number(client, proposal, call=OTHER_CALL)
        assert app.state.phone.sessions[OTHER_CALL].call.reply.kind == "confirm_booking"
        assert app.state.phone.calendar.effects == []
        done = post(client, action(proposal), call=OTHER_CALL, SpeechResult="Yes, book it.")
        assert xml(done).find("Hangup") is not None
        assert len(app.state.phone.calendar.effects) == 1
        assert app.state.phone.calendar.effects[0]["after"]["start"] == "2027-01-09T13:00:00-06:00"
        for session in app.state.phone.sessions.values():
            assert session.call.interpreter.metrics["reasoning_tokens"] == 0
            assert session.call.interpreter.metrics["failed_requests"] == 0


def test_actual_model_accepts_date_then_time_without_reasking_date(tmp_path):
    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        response = post(client, "/voice/incoming")
        response = post(
            client,
            action(response),
            SpeechResult="I'm Casey Park, 202-555-0105. Exterior for my sedan, routine dirt.",
        )
        response = confirm_number(client, response)
        response = post(client, action(response), SpeechResult="January 9, 2027.")
        spoken = " ".join(xml(response).itertext())
        assert "January 9, 2027" in spoken and "What time" in spoken
        response = post(client, action(response), SpeechResult="A.m.")
        call = app.state.phone.sessions[CALL].call
        assert call.slots["date"] == "2027-01-09"
        assert "time" not in call.slots
        assert call.reply.facts["missing_field"] == "time"
        response = post(client, action(response), SpeechResult="1 p.m.")
        assert call.reply.kind == "confirm_booking"
        assert call.reply.facts["start"] == "2027-01-09T13:00:00-06:00"
        assert app.state.phone.calendar.effects == []
        post(client, action(response), SpeechResult="Yes, book it.")
        assert len(app.state.phone.calendar.effects) == 1
        assert call.interpreter.metrics["reasoning_tokens"] == 0
        assert call.interpreter.metrics["failed_requests"] == 0


def test_actual_model_reconfirms_a_corrected_callback_number_before_booking(tmp_path):
    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        response = post(client, "/voice/incoming")
        response = post(
            client,
            action(response),
            SpeechResult="I'm Casey Park, 202-555-0105. "
            "Exterior for my sedan, routine dirt, January 9 at 1 p.m.",
        )
        call = app.state.phone.sessions[CALL].call
        assert call.reply.kind == "confirm_phone"
        response = post(client, action(response), SpeechResult="No, use 202-555-0106.")
        assert call.reply.kind == "confirm_phone"
        assert call.reply.facts["callback_phone"] == "+12025550106"
        response = confirm_number(client, response)
        assert call.reply.kind == "confirm_booking"
        assert call.reply.facts["phone"] == "+12025550106"
        assert app.state.phone.calendar.effects == []
        post(client, action(response), SpeechResult="Yes, book it.")
        assert len(app.state.phone.calendar.effects) == 1
        assert call.interpreter.metrics["reasoning_tokens"] == 0
        assert call.interpreter.metrics["failed_requests"] == 0


@pytest.mark.parametrize(
    "correction", ["Change.", "Change it.", "That's wrong.", "Please change the callback number."]
)
def test_actual_model_recollects_number_after_correction_without_digits(tmp_path, correction):
    settings = PhoneSettings(
        public_base_url=PUBLIC,
        account_sid=ACCOUNT,
        auth_token=TOKEN,
        phone_number=NUMBER,
        log_dir=tmp_path,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        response = post(client, "/voice/incoming")
        response = post(
            client,
            action(response),
            SpeechResult="I'm Casey Park, 202-555-0105. "
            "Exterior for my sedan, routine dirt, January 9 at 1 p.m.",
        )
        call = app.state.phone.sessions[CALL].call
        assert call.reply.kind == "confirm_phone"
        spoken = " ".join(xml(response).itertext())
        assert "plus" not in spoken.lower() and "+1" not in spoken
        assert "".join(char for char in spoken if char.isdigit()) == "2025550105"
        response = post(client, action(response), SpeechResult=correction)
        assert call.reply.kind == "ask_phone"
        assert call.task == "book"
        assert "callback_phone" not in call.slots
        assert call.slots["date"] == "2027-01-09"
        assert call.slots["time"] == "13:00"
        response = post(client, action(response), SpeechResult="202-555-0106")
        assert call.reply.kind == "confirm_phone"
        assert call.reply.facts["callback_phone"] == "+12025550106"
        response = confirm_number(client, response)
        assert call.reply.kind == "confirm_booking"
        assert call.reply.facts["phone"] == "+12025550106"
        assert app.state.phone.calendar.effects == []
        post(client, action(response), SpeechResult="Yes, book it.")
        assert len(app.state.phone.calendar.effects) == 1
        assert app.state.phone.calendar.effects[0]["after"]["phone"] == "+12025550106"
        assert call.interpreter.metrics["reasoning_tokens"] == 0
        assert call.interpreter.metrics["failed_requests"] == 0
