# Twilio phone loop with a fake calendar

For the date/time clarification fix and current speech investigation, see
[clarification and speech notes](results/PHONE-CLARIFICATION-AND-SPEECH.md).
For callback-number confirmation and the separate interim logging endpoint, see
[number and speech logging notes](results/PHONE-NUMBER-AND-INTERIM-LOGGING.md).

Twilio collects a completed speech turn, posts its transcript to this app, and speaks
the engine's next reply with `<Say>`. The current Luna interpreter still makes one
structured, non-reasoning extraction per utterance. The existing engine owns scheduling,
prices, confirmation and writes. No separate voice agent decides what to book.

This is a private development POC: **one Python process and a shared in-memory fake
calendar**. The greeting identifies it as a test. Verification, staff transfers and
message delivery are not connected; requests needing them end with an explanation,
without disclosing existing appointments or promising a callback. No audio recording
is enabled.

## Connect the trial

Run commands from the repository root. This service needs no database, household login,
Google account, or outbound Twilio API calls.

1. Install locked development dependencies:

   ```sh
   uv sync --frozen --all-packages --default-index https://pypi.org/simple
   ```

2. Start an HTTPS tunnel to **port 8002**. For example, after installing and authenticating
   ngrok:

   ```sh
   ngrok http 8002
   ```

   Any tunnel that forwards paths/query strings and returns TwiML without an interstitial
   is suitable. Keep it running throughout calls.

3. Add [the phone environment settings](../../../apps/b2b-agent/.env.example) to your existing
   ignored `apps/b2b-agent/.env`, preserving `OPENAI_API_KEY`. Fill in:

   - `TWILIO_ACCOUNT_SID`: the project that owns the number.
   - `TWILIO_AUTH_TOKEN`: that project's actual Auth Token, not Test Credentials or an
     API-key secret. Keep it in the app-local `.env`; do not paste it into chat or a URL.
   - `TWILIO_PHONE_NUMBER`: your Twilio number, including `+` and country code.
   - `PHONE_PUBLIC_BASE_URL`: just the tunnel HTTPS origin, such as
     `https://your-tunnel.example`, without `/voice/incoming`.

   Optionally set `PHONE_ALLOWED_CALLERS` to your mobile number in E.164 format.
   Environment variables take precedence over `.env`.
   An API Key SID (`SK…`) and secret in `TWILIO_SID` / `TWILIO_SECRET` may remain for
   future REST API use, but they do not replace these webhook credentials. Find the
   Account SID (`AC…`) and Auth Token in the Console's Account Info.

4. Start the server in another terminal:

   ```sh
   .venv/bin/python -m uvicorn receptionist.phone:create_app --factory \
     --host 127.0.0.1 --port 8002 --workers 1 --no-access-log
   ```

   Use exactly **one worker**, without `--reload`. Restarting resets appointments and
   conversations. If the tunnel origin changes, update `apps/b2b-agent/.env`, the Twilio URLs, and
   restart the app.

5. On the Twilio number's Voice configuration, select **Webhook / HTTP POST**:

   | Setting | URL |
   | --- | --- |
   | A call comes in | `https://your-tunnel.example/voice/incoming` |
   | Primary handler fails / fallback, if available | `https://your-tunnel.example/voice/fallback` |
   | Call status changes / status callback | `https://your-tunnel.example/voice/status` |

   The app supplies `/voice/turn?turn=N` itself. The fallback also needs the app and
   tunnel to be reachable; it is not an independent outage fallback.

6. Verify the mobile number you will call **from** in the trial, then call the Twilio
   number. Trials restrict inbound callers to verified numbers. See
   [Try out Twilio Voice](https://www.twilio.com/docs/usage/trials/try-out-voice).

   New trials may provide a trial number through **Try out Voice**, rather than an
   owned number in the IncomingPhoneNumbers API. In that panel, select **Inbound**,
   your verified caller, and **Custom**. If it accepts a webhook URL, use the incoming
   URL above with POST. If it asks for custom TwiML instead, use:

   ```xml
   <Response>
     <Redirect method="POST">https://your-tunnel.example/voice/incoming</Redirect>
   </Response>
   ```

   Save the configuration before calling. New trials also impose a 5-second TwiML
   fetch limit, 10 action/redirect hops, and a 10-minute call limit; these may end a
   call before the application's own limits.

## First calls

After collecting a callback number, the phone agent reads its ten US digits and asks for
confirmation. Callers do not need to supply the assumed country code, and it is not spoken
in the readback. Say yes only if the number is correct, supply a replacement, or say
“Change” to have it ask for the number again. Number approval is separate from the later
appointment confirmation. Stored numbers retain their normalized `+1` prefix for integrations.

The test clock is frozen at **January 5, 2027, 8 a.m. America/Chicago**, matching the
fixtures. The greeting announces it. “Tomorrow” means January 6, 2027, not the day
after today's real date. A business pilot will need the real clock.

- “What would I be out the door for a full detail on a minivan, and roughly how long
  are we talking?” Expect **$220 and 240 minutes**.
- “What are your hours and where are you located?” Expect both configured answers.
- “I'm Casey Park, 202-555-0105. Exterior for my sedan, routine dirt, January 9 at
  1 p.m.” Expect a **$60, 60-minute** readback. Say “Yes, book it” to make a fake booking.
- Call again and request the same slot: the shared calendar should report it unavailable
  and offer alternatives. Restart the server to reset it.
- Request a cancellation or staff callback: expect an explicit not-connected explanation,
  with no appointment disclosure or arranged callback.

Speak a complete answer after each question. Recognition ends after two seconds of
silence, so long pauses inside an answer may split it. Silence causes two reprompts,
then an exit. Calls are bounded to 31 Gather results or 20 minutes, checked per result.
This turn-based POC still needs real phone testing for speech accuracy, pauses,
interruptions and audible prompts.

## Logs and boundaries

`GET /healthz` returns only service health and `mode: fake-calendar`. There is no public
transcript, calendar, debug, or synthetic-verification endpoint.

Per-call snapshots are saved as `.local/receptionist-phone/CA….json`, named by Twilio
Call SID. The directory is gitignored and snapshot files have owner-only permissions.
They include completed transcripts, normalized interpretations, engine replies/results,
actual returned TwiML, speech confidence when supplied, turn latency, end reason,
per-call calendar effects, and model usage/cost. Credentials and auth headers are excluded.
Set `PHONE_SPEECH_DIAGNOSTICS=1` to request interim speech callbacks. Snapshots then
include `speech_partials` and the configured recognition settings, plus the pending
question/missing field for each final turn. Interim text never reaches the interpreter
or authorizes an action. Some trial flows may omit these callbacks.
With `PHONE_DIAGNOSTIC_WEBHOOK_TOKEN` configured, Gather uses a separate log-only
endpoint for trial ASR callbacks that originate under a different Twilio account.
This endpoint requires its own credential and a matching existing call/caller; that
credential cannot authenticate call-control endpoints. It stores stable and unstable
speech components, sequence and stability without interpreting them. See the number
and speech logging notes above for the authentication boundary.
Private trial tokens are redacted from saved TwiML. Snapshots contain caller-supplied
names/numbers: keep them local. They are diagnostic
files, not a recoverable session database; restarting restores the original fake fixtures.

By default, every webhook is checked using the official Twilio SDK against the configured public
origin, path, query and form. Account SID and destination number must also match. Proxy
Host headers are not trusted. See [webhook security](https://www.twilio.com/docs/usage/webhooks/webhooks-security).
In the observed new-trial Custom flow, two real incoming requests omitted
`X-Twilio-Signature` entirely and were correctly rejected. For this fake-calendar test,
`PHONE_TRIAL_WEBHOOK_TOKEN` optionally enables a separate URL credential for unsigned
requests. It must be 32-256 URL-safe characters; generate it randomly, not from an account
token. Include it as `?trial_token=...` in the incoming URL; the app carries it into each
Gather action. Missing/wrong tokens still fail, and a supplied invalid Twilio signature
is always rejected. Account/number checks and all engine permissions remain in force.
This credential authenticates possession of the private URL, not Twilio's identity.
Keep it private and use this mode only for the synthetic trial. Leave it unset for
normal signed webhooks and real business integrations. Start Uvicorn with
`--no-access-log` so the private query credential is not printed in access logs.
The local `.local/receptionist-phone/trial-webhook-url.txt`, if provisioned, contains
the full private URL for copying into the trial UI. Do not paste it into chat.
Turn numbers serialize state and cache responses; retries and concurrent duplicates do
not repeat model calls or writes. Out-of-order turns are rejected, missing sessions end,
and terminal status callbacks block later unprocessed confirmations. An in-flight action
is serialized before its status callback; disconnecting does not retract a confirmation
already being processed.

The phone adapter uses a **4-second SDK timeout and zero retries**, leaving room under
the new trial's **5-second TwiML fetch limit** (ordinary voice webhooks allow 15 seconds).
The SDK timeout is not a global wall-clock
guarantee under load. Model failure ends without acting on that answer. See
[connection limits](https://www.twilio.com/docs/usage/webhooks/webhooks-connection-overrides).
This is for a few manual trial calls, not a load-tested deployment. Sessions are retained
for replay protection up to one hour from call start, capped at 200; new calls at capacity
receive a busy message. Snapshot files remain until removed.

## Troubleshooting and checks

- **Startup configuration error:** fill the four required phone variables. Errors list
  variable names, never their secret values.
- **403:** check the Account SID/Auth Token, exact public origin, destination number,
  and POST settings. Keep signature validation enabled.
- **No webhook:** check the verified trial caller, number routing, tunnel and server.
  Check both `http://127.0.0.1:8002/healthz` and the public `/healthz`.
- **Unexpected exit:** inspect the local trace; `interpreter_unavailable` indicates a
  failed API request or rejected model output.
- **Isolate wiring:** set `PHONE_INTERPRETER=rules` and restart. This avoids model API
  requests; Twilio phone/speech usage still applies. Rules support fewer phrasings than
  Luna, so switch back to `model` for realistic tests.

Offline tests make no external requests:

```sh
.venv/bin/python -m pytest -q apps/b2b-agent/tests/test_receptionist_phone.py
```

An opt-in local test exercises the actual model through signed synthetic webhooks. It
makes billable OpenAI requests but no real phone calls:

```sh
RUN_LIVE_MODEL_TESTS=1 .venv/bin/python -m pytest -q apps/b2b-agent/tests/test_phone_model_live.py
```

Local tests validate the adapter and engine. Trial entitlements, public connectivity,
Twilio speech recognition and voice playback require the real test call. Durable state,
real scheduling, verification, staff transfer and email delivery are later milestones.

Initial implementation validation: 24 phone webhook tests and the broader 210-test
offline suite passed. The opt-in live model smoke test passed the minivan quote and
confirmed fake booking with three model requests and zero reported reasoning tokens.
The documented Uvicorn factory also passed a loopback HTTP startup, health, signed-call,
and unsigned-request rejection check. A real Twilio phone call has not yet been tested.
