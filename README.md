<p align="center">
  <img src="branding/dharti-logo.png" alt="Dharti Agri Rentals" width="460">
</p>

<h3 align="center">A farmer calls from a keypad phone, says what he needs in Hindi, and gets a call back when the tractor is booked.</h3>

<p align="center">
  The booking-to-payment backbone for a farm machinery rental business near Indore,<br>
  built as one Odoo 19 Community module with real phone lines, real WhatsApp and real Hindi speech.
</p>

<p align="center">
  <img alt="Odoo 19 Community" src="https://img.shields.io/badge/Odoo-19%20Community-8A4B2A?style=flat-square">
  <img alt="PostgreSQL 16" src="https://img.shields.io/badge/PostgreSQL-16-1E1A15?style=flat-square">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-2E5E4E?style=flat-square">
  <img alt="OWL" src="https://img.shields.io/badge/UI-OWL%20%2B%20QWeb-A8730C?style=flat-square">
  <img alt="Tests" src="https://img.shields.io/badge/tests-61%20passing-2E5E4E?style=flat-square">
  <img alt="Languages" src="https://img.shields.io/badge/हिंदी%20%7C%20English-switch-8A4B2A?style=flat-square">
  <img alt="License" src="https://img.shields.io/badge/license-LGPL--3-4A433A?style=flat-square">
</p>

<p align="center">
  <a href="docs/TECHNICAL.md"><b>How it is built</b></a> (<a href="docs/Dharti-Technical.pdf">PDF</a>) ·
  <a href="docs/SETUP.md"><b>Set it up</b></a> ·
  <a href="TESTING.md"><b>Test every feature</b></a> ·
  <a href="docs/Dharti-Try-It.pdf"><b>Try it by phone</b></a>
</p>

---

## The problem

Dharti hires out 8 tractors, 5 seed drills, 2 combine harvesters, 2 straw reapers and a store of small tools
to about 1,200 small farmers in 40 villages near Indore, run by 10 operators. Today everything runs on phone calls
and a khata (credit book): requests are forgotten, the schedule lives in one diary, bigha and acres are argued over at payment
time, and the owner has no idea which machine made money.

## What a farmer sees

```text
 📞  Calls the Dharti number from any phone
     "मेरा नाम रमेश पटेल है, गुलावट, सीड ड्रिल, आठ बीघा, कल"
 🔔  A Hindi call back: "आपकी माँग दर्ज हो गई है, कतार में आपका नंबर 3 है"
 🚜  A second call: "मशीन 27 दिसंबर को सुबह 6 बजे आपके खेत पर पहुँचेगी"
 ✍️   The operator records the hour meter; the farmer confirms by OTP
 🧾  One clear bill, payable by cash, UPI or after the crop is sold
```

No app, no smartphone, no typing. A WhatsApp text, a WhatsApp voice note, an SMS, a keypad press or even a missed
call all reach the same queue.

## How it fits together

```mermaid
flowchart TB
    KP["📞 Keypad phone"] -- "call · keypad · missed call" --> EXO
    SP["📱 Smartphone"] -- "text · voice note" --> META
    EXO["Exotel<br/>Indian number, keypad menu,<br/>Voicebot, outbound calls"]
    META["WhatsApp<br/>Cloud API"]
    EXO -- "live audio" --> VB["Voicebot service<br/>beep · voice detection · WAV"]
    EXO -- "webhooks" --> ODOO
    META -- "webhook + media" --> ODOO
    VB --> ODOO["Odoo 19 Community<br/>dharti_rental module"]
    ODOO --- DB[("PostgreSQL 16<br/>no-overlap constraints")]
    ODOO --> HELP["Sarvam: Hindi speech ⇄ text<br/>OSRM: drive time<br/>Open-Meteo: rain"]
    ODOO --- PEOPLE["Owner screens · Operator app<br/>Public live page"]
    ODOO -. "Hindi SMS" .-> F2S["Fast2SMS"]
    F2S -.-> KP
    ODOO -. "confirmation call" .-> EXO
    ODOO -. "reply" .-> META
```

## Every scene in the problem statement, solved

| Scene | What Dharti does |
|---|---|
| **Calls before the monsoon** | Calls, keypad presses, missed calls, WhatsApp texts and voice notes, and SMS all land in one inbox. Hindi or Hinglish is read for name, machine, bigha or acres, village, crop and day. Anything unclear gets a reply that quotes what was heard and asks for the missing part, so nothing is booked on a guess. |
| **Bigha differs by district** | Each district stores its own bigha (Indore: 0.4 acre). A field is saved once in acres and reused for every later booking. |
| **The sarpanch books for twenty families** | **Book for a group** creates one request per family at the same moment in the queue, and the group's agreed rate lands on every bill. |
| **After the 100 mm rain** | Each village's season rain comes from Open-Meteo every 6 hours. Seed drill requests wait until the village crosses 100 mm, then everyone is told. |
| **Twenty bookings, eight tractors** | Oldest request first. Moving someone up needs a written reason, which shows on a public board. The slot finder counts the drive between villages (road time from OSRM, with an offline fallback) and operators on leave. |
| **Never two farmers on one machine** | Every reservation is a PostgreSQL `EXCLUDE USING gist` row. The database itself refuses an overlap, even if two staff click at the same moment. |
| **Stuck in the black soil** | The operator's phone app (works offline) records the start and end hour meter with photos, the area covered, a photo of the finished field and stuck minutes. The farmer confirms by OTP or signature, and the bill comes from that record. |
| **Where did the diesel go** | Every fill is logged against the machine and the job. |
| **Whitefly in August** | Tools are checked out and in with their condition. Late days are billed on their own line, damage comes out of the ₹1,000 deposit, and the rest is refunded. The owner always sees who has what and who is late. |
| **Belt snaps mid-harvest** | Service is due by engine hours, and spare parts carry stock levels. **Broke down** opens an urgent repair, alerts the mechanic, tells the waiting farmers and moves their jobs to another machine. |
| **Stubble burning** | When a harvester job closes, the farmer is asked to reply `1` to book the straw reaper. |
| **The owner, after the wheat is sold** | One bill per job with acres and hours, no GST, a UPI QR and "pay after mandi" due dates, and weekly reminders until it is paid. The owner also gets operator pay by hours, the 40% subsidy claim, tractor loan EMIs, and income and running cost per machine, how busy each one is and dues by village for today, the week or the season. These can be shared on WhatsApp, as CSV or as a printout. |

## Built for a person who is not technical

- **Home** is a to-do list, not a dashboard: give the next farmer a date, call back a message we couldn't read,
  make the bills, mark a machine fixed, type in a farmer's name. One button per job.
- **English | हिंदी** in the top bar switches the whole app: menus, lists, forms and machine names (ट्रैक्टर 3).
- **Five short menus** with plain names: Bookings, Farmers, Machines, Money, Setup.
- **Machines** are cards (ready, in a field, broken, service due) with a kind picker and search, so 8 or 80
  machines stay easy to read.
- **Search everywhere**: every list has a side panel by kind, service, village, status or channel.

## Show it

`/dharti/live` is a public page with no login: how farmers book, live numbers, the fleet right now,
rates, today's machines in the fields and the fair queue, in English or Hindi, refreshed every minute. Farmers appear
as "Ramesh P." and phone numbers are never shown.

## Real pipelines, plus a demo season you can switch off

- **Real data model.** The module ships with what the problem statement gives: the four published rates, the
  8 + 5 + 2 + 2 fleet, the Indore district and 40 real villages near Indore with their coordinates.
- **Demo season, one button.** Dharti → Setup → Settings → *Load demo season* fills ten weeks of work so every screen
  has something to show: 140 farmers in the 40 villages, 10 operators, a few hundred jobs that went through the real
  scheduler rules (no machine or operator is ever double-booked), engine hours, diesel fills, posted bills with cash and
  bank payments, tool loans (some late, some damaged), repairs with parts taken from the store, one machine broken
  today, one tractor overdue for service, a subsidy claim and an inbox of calls, WhatsApps and SMS.
  Demo farmers have made-up numbers and are **never** sent an SMS, WhatsApp or call: their messages are logged as
  *Demo farmer: not sent*. *Remove demo data* deletes all of it and puts engine hours, loans and prices back.
- **Operator app.** `/operator` signs an operator in to a Hindi / English phone app: accept a job, start it with the
  hour meter, finish it with photos, area and diesel, and get the farmer's OTP. The office sees each step live.
- **One test phone.** Test mode sends every call and message to one phone, so a whole season can be shown with it.
- **Real providers.** An Indian Exotel number answers calls, Meta's WhatsApp Cloud API delivers messages and voice notes,
  Sarvam turns Hindi speech into text and back, and Fast2SMS sends Unicode Hindi SMS. Real farmers and live calls work
  alongside the demo season.
- **Honest fallbacks.** If WhatsApp can't deliver, the same message goes by SMS. If the farmer misses the
  confirmation call, an SMS follows. If the road router is down, a straight-line estimate is used and labelled as one.

## Run it

```bash
git clone https://github.com/GamerxD01/Dharti.git && cd Dharti
docker compose up -d                       # Odoo 19 + PostgreSQL 16 + voicebot
# open http://localhost:8069, create a database (country: India), install "Dharti Agri Rentals"
```

The fleet, rates, operators and villages are loaded on install. Phone lines, WhatsApp, SMS and speech keys go in
**Setup → Settings**, and nothing secret lives in the code. Step-by-step provider setup is in [docs/SETUP.md](docs/SETUP.md).

```bash
# upgrade after pulling
docker compose exec odoo odoo -c /etc/odoo/odoo.conf --db_host db --db_user odoo --db_password odoo \
  -d dharti -u dharti_rental --stop-after-init --no-http && docker compose restart odoo

# run the 61 automated tests
docker compose exec odoo odoo -c /etc/odoo/odoo.conf --db_host db --db_user odoo --db_password odoo \
  -d dharti -u dharti_rental --test-tags /dharti_rental --stop-after-init --no-http
```

## Inside the repo

```text
addons/dharti_rental/
  models/        booking & scheduler · intake (Hindi parsing) · messaging (WhatsApp, SMS, calls, speech)
                 village & rain · tool loans · equipment & servicing · spare parts · subsidy · board numbers
  controllers/   webhooks (Exotel, WhatsApp, SMS, voicebot) · operator app API · live page · fair queue
  static/src/    backend/ (Home, Machines, Day plan, Earnings, language switch)  app/ (operator PWA)
                 live/ (public page)  theme/ (Dharti colours on every Odoo screen)
  i18n/hi.po     Hindi for menus, fields and buttons
  tests/         61 automated tests
voicebot/        WebSocket bridge: Exotel audio in, beep, voice detection, WAV to Odoo; plays confirmation calls
docs/            TECHNICAL.md (why every choice) · SETUP.md (provider setup)
TESTING.md       30 hands-on test steps mapped to the problem statement
```

<p align="center"><sub>Built solo in 24 hours for the Odoo hackathon grand finale, December 2026.</sub></p>
