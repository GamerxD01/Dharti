# Dharti: setup and operations guide

Booking-to-payment system for a farm machinery rental business, built as an Odoo 19 Community module.
A farmer's WhatsApp voice note becomes a booking, the operator's phone records what was actually done,
and the bill comes from that record.

## What it does

| Problem in the field | What the system does |
|---|---|
| Calls, missed calls and voice notes get forgotten | WhatsApp text and voice notes, SMS and missed calls all land in one inbox. Hindi or Hinglish text is read for machine, size, unit, crop, village and date, and becomes a draft booking. Anything unclear goes to "Needs staff" instead of being guessed. |
| Bigha differs by district | Each district stores its own bigha size. Fields are saved once in acres and reused for returning farmers. |
| One machine promised to two farmers | Every machine and operator reservation is a row protected by a PostgreSQL `EXCLUDE USING gist` constraint. Overlaps are refused by the database, even if two staff click at the same moment. |
| Queue jumping | Requests are served oldest first. Moving one up needs a written reason, shown on the public board at `/dharti/queue`. |
| Drive time between villages | Road time from the machine's last job (OSRM), with a straight-line fallback when offline. |
| Operators on leave | Approved time off blocks the operator for the whole local day. |
| 100 mm rain rule | Each village's season rain is pulled from Open-Meteo every 6 hours. Seed-drill requests wait until the village crosses its threshold, then farmers are told. |
| Area and hours disputes | Operator app: hour meter with photos, area covered, optional GPS boundary walk, finished-field photo, stuck time (not billed unless the owner decides). The farmer confirms by OTP to their phone or by signing on the screen. Works offline. |
| Diesel going missing | Every fill is logged against the machine and the job, with litres, price and hour meter. |
| Tools kept late or returned broken | Check-out and check-in with condition and photos; only one holder at a time (database constraint). Late days are billed on their own line; damage is taken from the ₹1,000 deposit and the rest returned. Daily reminders for late tools. |
| Missed services, snapped belts | Service due by engine hours (from operator readings). Breakdown opens an urgent repair, alerts the mechanic, tells waiting farmers, and moves their jobs to another machine. |
| Stubble burning | When a harvest job closes, a straw reaper request is drafted and the farmer is asked to reply 1. |
| Khata and dues | Tax-exempt bills (farm machine hire carries no GST) with a UPI scan-to-pay QR, "pay after mandi" due dates, weekly reminders. |
| Owner's question | "Today" screen: billed, collected and owed for today / week / season; income, diesel, operator pay and busy % per machine; dues by village. Copy as text for WhatsApp, CSV, or print. Subsidy claims tracked separately. |

Nothing is pre-filled. The only shipped data is Dharti's published rate card (Tractor + Rotavator ₹1,000/hour,
Seed Drill ₹900/acre, Combine ₹2,000/acre, Small Tools ₹300/day with ₹1,000 deposit). The straw reaper has no
published rate, so it starts at ₹0 until the owner sets it.

## Farmers with keypad phones

Many farmers have a keypad phone: calls and SMS, no apps. Every step works for them:

| Need | Keypad farmer does | System does |
|---|---|---|
| Book | Sends an SMS like `ROTA 12 BIGHA SANWER KAL`, or **calls and speaks** | SMS is read like WhatsApp. A call plays a Hindi prompt, records up to 60 s, Sarvam transcribes it, and it becomes a draft booking. |
| Can't type or call long | Gives a missed call | Logged for a call-back; an SMS tells them the format |
| When is my machine coming? | SMS `कब` / `KAB` | Replies with date, time and field, or their queue position |
| What do I owe? | SMS `बाकी` / `BAKI` | Replies with the total due and how to pay |
| Cancel | SMS `रद्द` / `RADD` / `CANCEL` | Cancels their latest request that hasn't started |
| Which tools do I have? | SMS `औज़ार` / `TOOL` | Lists tools with due dates |
| Confirm a straw reaper suggestion | SMS `1` | Confirms it |
| Agree to the work done | Reads the code that comes by SMS to the operator | Same OTP as smartphones; or signs on the operator's phone |
| Pay without internet | Dials `*99#` (UPI 123PAY USSD) | The bill SMS includes the UPI ID and `*99#` |

Each farmer has a **Phone type**. Keypad phones only ever get SMS; a farmer is switched to smartphone
automatically the first time they write on WhatsApp. Hindi SMS fit only 70 characters per part, so every
message has a short SMS version, and the inbox shows how many parts each one used.

### Exotel (Indian number, recommended in India)

Farmers call your Indian **ExoPhone**. A normal local call. An Exotel flow plays a Hindi greeting, records the
request and passes the recording to Dharti, which transcribes it and makes a draft booking. The same flow is used
when Dharti calls a farmer back ("Call farmer now", or a farmer's "call me" message).

1. Sign up for the Exotel trial. Settings → Whitelist Numbers: add the phones you will demo with (OTP).
2. Settings → API Settings: copy the **API key**, **API token** and **Account SID**; note whether your dashboard is
   `my.exotel.com` (Singapore) or `my.in.exotel.com` (Mumbai).
3. App Bazaar → create a flow named **Dharti**:
   **Greeting** (Hindi: "धरती एग्री रेंटल्स। बीप के बाद बताइए: मशीन, कितने बीघा, गाँव और दिन।") →
   **Voicemail** (record, up to 60 s) →
   **Passthru**, URL `https://YOUR-TUNNEL/dharti/hook/exotel/recorded?token=TOKEN`, tick *Make Passthru Async* →
   **Hangup**. Save, and note the flow's **app ID** in its URL.
4. Assign the flow to your trial ExoPhone (ExoPhones → your number → connect to flow).
5. Odoo Settings → Exotel: Voice provider **Exotel**, region, SID, key, token, ExoPhone, flow ID.

### Fast2SMS (SMS without a SIM)

Sign up at fast2sms.com (₹50 free credit), turn on Quick API access on the API Key page, copy the key into
Settings → Fast2SMS. Quick SMS costs about ₹5 per message and needs no DLT registration; it only sends.
SMS go out through the Android gateway if one is set up, otherwise Fast2SMS, otherwise Twilio.

### Call-and-speak line (Twilio)

The farmer gives a **missed call** to Dharti's own Indian number (the Android phone running the SMS gateway).
The missed-call webhook fires, Dharti **calls the farmer back through Twilio**, plays a Hindi prompt and records
up to 60 seconds. The recording is transcribed and becomes a draft booking. The farmer pays nothing and needs no
smartphone. Staff can also press **Call back** on any inbox message.

Setup:
1. Twilio console: note the **Account SID**, **Auth token** and your Twilio **phone number**.
2. Trial accounts can only call **verified** numbers: Phone Numbers → Verified Caller IDs → add each phone you
   will demo with. Voice → Settings → Geo permissions: allow **India**. Trial calls start with a short Twilio
   notice and ask the listener to press a key; upgrading removes this.
3. Odoo Settings → Call and speak: Public URL (your tunnel address), Twilio number, SID and auth token.
   Press **Generate tokens** if the missed-call token is empty.
4. Optional, for people who call the Twilio number directly: set the number's *A call comes in* webhook to
   `https://YOUR-TUNNEL/dharti/hook/voice/answer?token=TOKEN`.

**No spare SIM?** Use the Twilio number itself as the missed-call line: set its *A call comes in* webhook to
`https://YOUR-TUNNEL/dharti/hook/voice/missed?token=TOKEN`. Twilio rejects the call, so the caller is not charged
for an unanswered call, and Dharti calls back six seconds later. Tick **Send SMS through Twilio** to send
confirmations from the Twilio number, and set *A message comes in* to
`https://YOUR-TUNNEL/dharti/hook/twilio/sms?token=TOKEN` for replies. Indian carriers may filter SMS from numbers
without DLT registration, so test delivery first; for real use, a dedicated SIM in the Android gateway is better.

## Run it on your laptop

1. Install Docker Desktop.
2. In this folder: `docker compose up -d`
3. Open http://localhost:8069, create a database (Country: **India**, so Indian accounting and ₹ are used).
4. Apps → remove the "Apps" filter → search **Dharti Agri Rentals** → Activate.
5. Dharti → Setup:
   - **Districts and bigha**: add your district and how many acres one local bigha is.
   - **Villages**: add villages with latitude/longitude (needed for rain and drive time).
   - **Add machines in bulk**: e.g. 8 tractors, 5 seed drills, 2 combines, 2 straw reapers, and your rotavators.
   - **Rates**: set *Planning: hours per acre* for each service, and the straw reaper rate.
6. Employees: add each operator, tick **Machine operator**, set pay per hour, and link a user with the
   **Dharti Rentals / Operator** role. Operators open `http://<laptop-ip>:8069/dharti/app` on their phone
   and can add it to the home screen.

Run the tests: `docker compose run --rm odoo odoo -d <db> -u dharti_rental --test-tags /dharti_rental --stop-after-init`

## Farmers speak their request (Exotel Voicebot)

The Exotel trial has no Voicemail applet, so `voicebot/` (started by docker compose) takes the call audio
itself: it beeps, records until the farmer stops talking or presses #, hangs up the stream so the flow
continues, and posts the WAV to Odoo, which transcribes it with Sarvam and makes the draft booking.

1. `docker compose up -d --build`
2. A second tunnel for the voice service: `cloudflared tunnel --url http://localhost:8765`
3. **Guided call (recommended).** Exotel flow: **Voicebot** with URL
   `wss://VOICE-TUNNEL/media?token=TOKEN&mode=guided` (sample rate 8000) → **Hangup**. No greeting clip is needed:
   the call itself says the welcome and asks, one at a time and in Hindi, for the name (skipped for a known farmer),
   the village, the machine, the field size and the day. Each answer is transcribed and checked while the farmer is
   still on the line. A village or machine that wasn't understood is asked again once, and what was understood is
   said back ("गुलावट। कौन सी मशीन चाहिए?"). Press **Prepare call questions** in Settings once, so the first
   caller doesn't wait for the voice to be made.
4. One-breath call (older way): Greeting clip → Voicebot with `…&mode=listen` → thank-you clip → Hangup. The farmer
   says everything after a single beep.

The keypad menu (`/dharti/hook/exotel/menu`, Gather applet) still works as a no-speech fallback.

### Confirmation calls (Exotel + Sarvam voice)

When a request joins the queue and again when the machine is booked, Dharti calls the farmer from the ExoPhone
and reads the news in Hindi (Sarvam text-to-speech, said twice). Unanswered calls are followed by the same SMS.
Make a second Exotel flow: **Voicebot** with `wss://VOICE-TUNNEL/media?token=TOKEN&mode=confirm` → **Hangup**,
and put its ID in Settings → Confirmation calls.

## Make the webhooks reachable (free tunnel)

Meta and the SMS app must reach your laptop over HTTPS:

```
cloudflared tunnel --url http://localhost:8069
```

It prints a `https://….trycloudflare.com` address. Use it below as `YOUR-TUNNEL`. The address changes each time
you restart cloudflared, so update the webhook URLs if you restart it.

## WhatsApp Cloud API

1. developers.facebook.com → My Apps → Create app → Business → add **WhatsApp**.
2. WhatsApp → API Setup: copy the **Phone number ID** and a **temporary access token** (valid 24 h).
   Add the phones you will demo with under "To" (the test number can only message verified numbers, up to 5).
3. App settings → Basic: copy the **App secret**.
4. In Odoo: Dharti → Setup → Settings → WhatsApp: paste the three values. Press **Generate tokens** to
   create a verify token.
5. Meta → WhatsApp → Configuration → Webhook: Callback URL `https://YOUR-TUNNEL/dharti/hook/whatsapp`,
   Verify token = the one shown in Odoo. Then subscribe to **messages**.
6. Send a text or voice note from a verified phone to the test number. It appears in Dharti → Bookings → Inbox.

WhatsApp only allows free text within 24 hours of the farmer's last message. For messages outside that window,
create a **Utility** template named `dharti_update` in Hindi with the body `धरती एग्री रेंटल्स: {{1}}`, wait for
approval, and enter its name in Settings. Until then, those messages go by SMS.

## SMS and missed calls (Android phone)

1. Install **SMS Gateway for Android** (sms-gate.app) on a phone with a SIM. Choose Cloud or Local server and
   note the username and password it shows.
2. Odoo Settings → SMS gateway: URL `https://api.sms-gate.app/3rdparty/v1` (cloud) or `http://PHONE-IP:8080`
   (local, same Wi-Fi), plus username and password. Set a signing key in the app and the same one in Odoo.
3. Register the incoming-SMS webhook (cloud mode):
   ```
   curl -u USER:PASS -H "Content-Type: application/json" \
     -d '{"url":"https://YOUR-TUNNEL/dharti/hook/sms","event":"sms:received"}' \
     https://api.sms-gate.app/3rdparty/v1/webhooks
   ```
4. Missed calls: the SMS app does not report calls. Use a phone automation app (e.g. MacroDroid: trigger
   *Call missed*, action *HTTP request* GET) to call
   `https://YOUR-TUNNEL/dharti/hook/missed-call?token=TOKEN&from=[call_number]`, where TOKEN is the
   missed-call token from Settings. Twilio/Exotel can call the same URL with `From`/`CallFrom`.

## Hindi voice notes

Create an API key at dashboard.sarvam.ai and paste it under Settings → Hindi voice notes. Voice notes are
downloaded from WhatsApp, transcribed in Hindi, and read like text. If transcription fails, the note waits in
the inbox with a "Transcribe again" button.

## UPI on bills

Settings → Companies → your company → **UPI Id**. Odoo's Indian accounting prints a scan-to-pay QR on every bill;
Dharti adds the same UPI ID and the `*99#` keypad-phone option to bill SMS and reminders.

## For the owner: Home, Machines, Hindi / English

Open Dharti and the first screen is **Home**: three numbers (requests waiting for a date, jobs today, money
farmers owe) and a to-do list with one button per job: give the next farmer in line a date, call back a
farmer whose message could not be read, make bills for finished jobs, mark a broken machine fixed or a
service done, call a farmer who has not returned a tool, and the loan payments due this week.

**Machines** shows every machine and tool as a card: ready, in a field (with whom, till when), broken,
or service due, with the button for what to do next. The full Odoo records are still under
Machines → All machines → Full records.

The **English | हिंदी** switch in the top bar changes the whole app for that user (menus, lists, forms,
the Home and Machines → All machiness, machine names). Hindi is switched on when the module is installed.

## Show it to judges: the live page

`https://<your odoo tunnel>/dharti/live` needs no login. It shows the logo, how farmers book, live numbers,
the fleet right now, rates, today's machines and the waiting queue, in English or Hindi, refreshed every minute.
Farmers appear by first name and initial only, and phone numbers are never shown. Put the WhatsApp number farmers
write to in Settings → "WhatsApp number farmers write to" to show it there.

## Farmer names

WhatsApp gives the profile name. On calls and SMS the farmer can say "मेरा नाम … है" / "mera naam … hai" in the
request. If no name came, the farmer is marked **Name not given yet**: WhatsApp replies ask for it, a reply with
just the name is saved, and Home lists them with a box to type the name after a call.

Full test steps: [TESTING.md](../TESTING.md).

## Where things are

```
addons/dharti_rental/
  models/booking.py      bookings, reservations with EXCLUDE constraints, slot finder, job record, billing
  models/intake.py       Hindi / Hinglish message reading
  models/messaging.py    WhatsApp Cloud API, SMS gateway, Sarvam, Hindi templates
  models/village.py      districts, bigha, Open-Meteo rain gate
  models/tool_loan.py    tools, deposits, late days
  models/equipment.py    machines, engine-hour servicing, diesel
  models/board.py        owner and machine board numbers
  controllers/           operator app API, webhooks, public queue
  static/src/app/        operator phone app (offline, service worker)
  static/src/backend/    Home, Machines, business numbers, day plan, language switch (OWL)
  i18n/hi.po             Hindi for menus, fields, buttons
  tests/                 automated tests (50)
```
