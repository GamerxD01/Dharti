<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="branding/dharti-logo-dark.png">
    <img src="branding/dharti-logo.png" alt="Dharti Agri Rentals" width="460">
  </picture>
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
  <img alt="Tests" src="https://img.shields.io/badge/tests-66%20passing-2E5E4E?style=flat-square">
  <img alt="Languages" src="https://img.shields.io/badge/हिंदी%20%7C%20English-switch-8A4B2A?style=flat-square">
  <img alt="License" src="https://img.shields.io/badge/license-LGPL--3-4A433A?style=flat-square">
</p>

<p align="center">
  <a href="docs/TECHNICAL.md"><b>How it is built</b></a> (<a href="docs/Dharti-Technical.pdf">PDF</a>) ·
  <a href="docs/SETUP.md"><b>Set it up</b></a> ·
  <a href="TESTING.md"><b>Test every feature</b></a> ·
  <a href="docs/Dharti-Try-It.pdf"><b>Try it by phone</b></a> ·
  <a href="docs/Dharti-Demo-Run-Sheet.pdf"><b>Demo run sheet</b></a> ·
  <a href="docs/JUDGE-QA.md"><b>Judge Q&amp;A</b></a> (<a href="docs/Dharti-Judge-Questions.pdf">PDF</a>)
</p>

---

## The problem

Dharti hires out 8 tractors, 5 seed drills, 2 combine harvesters, 2 straw reapers and a store of small tools to
about 1,200 small farmers in 40 villages near Indore, with 10 operators. Today it runs on phone calls and a khata:
requests are forgotten, the schedule lives in one diary, bigha and acres are argued over at payment time, and the
owner can't tell which machine made money.

<img src="docs/screenshots/problem.jpg" alt="The business today: one fleet, one diary, a thousand calls">

## The whole loop, in seven steps

| | Who | What happens | What the phone gets |
|---|---|---|---|
| 📞 | Farmer | Calls **0731 462 5976** from any phone. Dharti asks name → village → machine → size → day, one at a time, says each answer back, then reads everything out: *"सही है तो 8 दबाइए"* | A Hindi call back with the queue number, and an SMS |
| 💬 | Farmer | Or sends a WhatsApp text or voice note: `मेरा नाम गोपाल वर्मा है, सीड ड्रिल 6 बीघा गुलावट परसों` | The same confirmation |
| 📋 | Office | The request is in **Requested** with name, machine, acres and village; Home counts it | |
| 🗓️ | Office | Picks an operator, presses **Find slot**: the earliest time a machine and that operator are both free, after the drive from his last village | Farmer: "booked for 27 Dec, 6 AM, operator Ramesh" (call + SMS). Operator: "new job, accept in the app" |
| 🚜 | Operator | `/operator` on his phone (Hindi or English, works offline): **Accept** → **Start** with the hour meter | Farmer: "Ramesh has taken your job, his number is …". Office: *In field*, machine *In a field* with Ramesh's name |
| ✅ | Operator | **Finish**: end meter, area, photo of the field. Shows the bill; the farmer reads out an **OTP** (or signs) | OTP with the amount |
| 🧾 | Automatic | The moment the farmer confirms (code or signature), the bill is made: Odoo invoice with UPI QR, no GST. Office only **Registers payment** (or turns on *Office makes bills by hand* in Settings) | A Hindi bill call + SMS with amount and UPI, right away |

No app, no smartphone and no typing are needed on the farmer's side. A keypad press or a missed call reaches the
same queue.

## See it work

Real footage from the hackathon test run: Gopal Varma books a seed drill by phone, Ravi Kishan uses the same phone on
WhatsApp, Ramesh Patidar does the job, and the bill arrives by itself.

<table>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/phone-call.jpg" alt="1 · Gopal calls from an ordinary phone. Dharti asks one thing at a time and reads it all back"><br><sub>1 · Gopal calls from an ordinary phone. Dharti asks one thing at a time and reads it all back</sub></td>
<td width="50%" valign="top"><img src="docs/screenshots/whatsapp-voice-note.jpg" alt="2 · Same phone, new name: a WhatsApp voice note becomes its own farmer"><br><sub>2 · Same phone, new name: a WhatsApp voice note becomes its own farmer</sub></td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/find-slot.jpg" alt="3 · The office picks Ramesh and presses Find slot: machine + operator + drive time, no overlaps"><br><sub>3 · The office picks Ramesh and presses Find slot: machine + operator + drive time, no overlaps</sub></td>
<td width="50%" valign="top"><img src="docs/screenshots/operator-accepts.jpg" alt="4 · Ramesh accepts in the operator app (Hindi or English, works offline)"><br><sub>4 · Ramesh accepts in the operator app (Hindi or English, works offline)</sub></td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/bill-on-operator-phone.jpg" alt="5 · The bill is on his screen before he leaves: 2.40 acres × ₹900, no GST"><br><sub>5 · The bill is on his screen before he leaves: 2.40 acres × ₹900, no GST</sub></td>
<td width="50%" valign="top"><img src="docs/screenshots/billed-automatically.jpg" alt="6 · Gopal agrees with the OTP and the job is billed automatically"><br><sub>6 · Gopal agrees with the OTP and the job is billed automatically</sub></td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/invoice-paid.jpg" alt="7 · A real Odoo invoice, made by Dharti. The office only records the payment"><br><sub>7 · A real Odoo invoice, made by Dharti. The office only records the payment</sub></td>
<td width="50%" valign="top"><img src="docs/screenshots/owner-home.jpg" alt="8 · The owner's Home: waiting, today's jobs, dues, and profit after costs"><br><sub>8 · The owner's Home: waiting, today's jobs, dues, and profit after costs</sub></td>
</tr>
</table>

## How it fits together

<img src="docs/screenshots/how-it-works.jpg" alt="How Dharti works: one record, end to end">

```mermaid
flowchart TB
    KP["📞 Any phone"] -- "call · keypad · missed call" --> EXO
    SP["📱 Smartphone"] -- "text · voice note" --> META
    EXO["Exotel<br/>Indore ExoPhone"]
    META["WhatsApp<br/>Cloud API"]
    EXO -- "live audio (WebSocket)" --> VB["Voicebot<br/>beep · voice detection<br/>keys 8 / 9"]
    VB -- "one answer at a time" --> ODOO
    META -- "webhook + media" --> ODOO
    ODOO["Odoo 19 Community<br/>dharti_rental"]
    ODOO --- DB[("PostgreSQL 16<br/>EXCLUDE: no double booking")]
    ODOO --> HELP["Sarvam: Hindi speech ⇄ text<br/>OSRM: drive time · Open-Meteo: rain"]
    ODOO --- APP["Operator PWA /operator<br/>offline · EN / हिं"]
    ODOO --- OWNER["Owner: Home · Bookings · Machines · Money"]
    ODOO --- LIVE["Public /dharti/live"]
    ODOO -. "Hindi calls" .-> EXO
    ODOO -. "Hindi SMS" .-> F2S["Fast2SMS"]
    ODOO -. "replies" .-> META
```

## What's inside

**🗣️ A phone call that listens properly**
- One question at a time, each answer checked the moment it arrives, so a wrong village is asked again while the farmer is on the line.
- Unclear answers are read back (*"मैंने सुना: …"*). Nothing heard means "speak a little closer". Noise is never saved as a name.
- At the end, the full read-back. **8** (or "हाँ") confirms, **9** starts again, and keys work while Dharti is still speaking.
- Village names survive vowel slips by matching consonants: गोलावाट → गुलावट.

**👨‍👩‍👧 One phone, a whole family**
- A new name from a known number becomes its own farmer, *Uses the phone of* the owner, with their own fields, bookings and bills.
- The same name again, even heard a little differently, is the same person, so there are no duplicates.

**⚖️ A queue nobody can quietly jump**
- Oldest request first. Moving someone up needs a written reason, shown on the public board.
- Seed drill requests wait until the village has had 100 mm of rain, checked from Open-Meteo every 6 hours.
- Operators on leave are never given a job.
- A PostgreSQL exclusion constraint makes it impossible to promise one machine or one operator twice.

**📱 An operator app that works in a field**
- `/operator`: Hindi or English, installable, offline-first (actions queue on the phone and sync in order).
- Accept, start with the meter and a photo, mark stuck time, log diesel, walk the field boundary by GPS, finish with photos, and get the OTP or a signature.
- The owner can open it as any operator from `/dharti/app`.

**🧾 Bills nobody argues about**
- Hours from the meters minus stuck time, or confirmed acres, times the published rate. One invoice per job, no GST line.
- **Billed automatically**: the moment the farmer agrees with the OTP or a signature, the Odoo invoice is posted and the farmer gets a Hindi call + SMS with the amount and the UPI ID. The office only records the payment. (Prefer to check first? Tick *Office makes bills by hand* in Settings.)
- UPI QR and "pay after mandi" due dates.
- Weekly reminders until paid. The farmer can ask with `बाकी`, and the office can press **Dharti calls them** for a Hindi dues call.

**🛠️ Machines, tools and money**
- Machines show live status: *Ready*, *In a field* with the operator, *With a farmer*, *Broken*, *Service due*.
- Every machine and operator is linked to its jobs, diesel, repairs and parts.
- Servicing is due every 250 engine hours. A breakdown opens a repair, takes the part from the store, tells waiting farmers and moves their jobs.
- Tools carry a ₹1,000 deposit, late days on their own line and damage taken from the deposit.
- Also tracked: operator pay by hours, loan EMIs and the 40% harvester subsidy claim.

**📊 An owner's Home, not a dashboard**
- Today's to-do list with one button per job.
- Four numbers: waiting, jobs today, farmers owe, profit.
- Money per week (billed vs collected), what each machine leaves after costs, work brought in by each operator, and who owes the most.
- **English | हिंदी** switches the whole app. Every list opens grouped and searchable.

**🎬 Built to demo**
- **Demo season**: one button adds ten weeks of farmers, jobs, bills, payments, diesel, tools and repairs, all through the real rules. Demo farmers are never contacted, and **Remove demo data** takes it all out.
- **Test mode** sends every call and message to one phone, marked `[टेस्ट: name]`, so the whole loop can be shown with a single phone.
- `/dharti/live` is a public showcase with no login and no phone numbers.

## The owner's side

<table>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/day-plan.jpg" alt="Day plan: every machine's day, drive time hatched, one booking per machine"><br><sub>Day plan: every machine's day, drive time hatched, one booking per machine</sub></td>
<td width="50%" valign="top"><img src="docs/screenshots/machines.jpg" alt="Machines: where each one is right now, servicing every 250 engine hours"><br><sub>Machines: where each one is right now, servicing every 250 engine hours</sub></td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/tools.jpg" alt="Tools given out: ₹1,000 deposit, late days in red"><br><sub>Tools given out: ₹1,000 deposit, late days in red</sub></td>
<td width="50%" valign="top"><img src="docs/screenshots/public-queue.jpg" alt="Public queue board: every farmer sees exactly where they stand"><br><sub>Public queue board: every farmer sees exactly where they stand</sub></td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/hindi.jpg" alt="The whole app in Hindi with one tap"><br><sub>The whole app in Hindi with one tap</sub></td>
<td width="50%" valign="top"></td>
</tr>
</table>

## Every scene in the problem statement

| Scene | Dharti |
|---|---|
| Calls, missed calls and voice notes get forgotten | Every call, keypad press, missed call, WhatsApp text or voice note and SMS lands in one inbox; anything unclear goes to Home for a person |
| Bigha differs by district | Each district stores its bigha; a field is saved once in acres and reused |
| The sarpanch books for twenty families | **Book for a group**: one request per family at the same place in the queue, the group rate on every bill |
| Sow after 100 mm of rain | Per-village season rain from Open-Meteo; seed drill requests wait, then everyone is told |
| Twenty bookings, eight tractors | Fair queue, drive time between villages, operators on leave excluded |
| Never two farmers on one machine | `EXCLUDE USING gist` on machine and on operator reservations |
| Stuck in black soil, "12 bigha or 3 acres?" | The operator's record with meters, photos and stuck time; the farmer confirms by OTP or signature |
| Where did the diesel go | Every fill against the machine and the job |
| Who has the sprayer | Tool loans with condition, deposit, late days and damage |
| Belt snaps mid-harvest | Engine-hour servicing, spare stock, **Broke down** moves the waiting jobs |
| Stubble burning | After a harvest, the farmer is asked to reply `1` to book the straw reaper |
| The owner after the wheat is sold | Bills with UPI and pay-after-mandi, reminders, operator pay, subsidy, EMIs, profit per machine, dues by village; shareable on WhatsApp, as CSV or printed |

## Odoo, used the way it's meant to be

| Odoo feature | Used for |
|---|---|
| `_inherit` on `res.partner`, `hr.employee`, `maintenance.equipment`, `account.move` | Farmers, operators, machines and bills are Odoo's own records, so accounting, leave and repairs work as usual |
| `models.Constraint` (SQL `EXCLUDE`) and `@api.constrains` | No double booking, one holder per tool, valid phones |
| Stored computes with `@api.depends` | Amounts and acres for pivot and graph views; live money per machine and operator |
| Groups, access rights, record rules | Operators see only their own jobs; Setup is for the owner only |
| OWL client actions and QWeb | Home, Machines, Day plan, the language switch; the public pages and operator app shell |
| Kanban, calendar, pivot, graph, search panels | Bookings by status, the day plan, money by machine, operator, village and week |
| `ir.cron` | Rain checks, service due, late tools, payment reminders |
| `res.config.settings` + `ir.config_parameter` | Every provider key and switch, kept in the database, never in Git |
| `mail.thread` tracking | Every state change, queue move, acceptance and breakdown in the record's history |
| `i18n/hi.po` | The whole client in Hindi |
| `TransactionCase` tests | **66 tests**: parsing, queue, no double booking, guided call, shared phone, billing, tools, demo safety, test mode, operator access |

## Run it

```bash
git clone https://github.com/GamerxD01/Dharti.git && cd Dharti
docker compose up -d                       # Odoo 19 + PostgreSQL 16 + voicebot
# open http://localhost:8069, create a database (country: India), install "Dharti Agri Rentals"
```

The fleet, rates, operators and villages load on install. Provider keys go in **Setup → Settings** (step by step in
[docs/SETUP.md](docs/SETUP.md)). For a full dashboard, press **Load demo season** in the same place.

```bash
# upgrade after pulling
docker compose exec odoo odoo -c /etc/odoo/odoo.conf --db_host db --db_user odoo --db_password odoo \
  -d dharti -u dharti_rental --stop-after-init --no-http && docker compose restart odoo

# run the 66 automated tests
docker compose exec odoo odoo -c /etc/odoo/odoo.conf --db_host db --db_user odoo --db_password odoo \
  -d dharti -u dharti_rental --test-tags /dharti_rental --stop-after-init --no-http
```

## Inside the repo

```text
addons/dharti_rental/
  models/        booking & scheduler · intake (Hindi / Hinglish) · messaging (calls, SMS, WhatsApp, test mode)
                 voice_session (guided call, read-back, 8 / 9) · equipment · tool loans · spare parts · subsidy
                 employee (operator stats, logins) · partner (shared phones) · board (owner screens) · demo season
  controllers/   webhooks (Exotel, WhatsApp, SMS, voicebot) · operator app + API (/operator) · live page · queue
  static/src/    backend/ (Home, charts, Machines, Day plan, language switch) · app/ (operator PWA, EN / हिं)
                 live/ (public page) · theme/ (Dharti colours on every Odoo screen)
  wizard/        breakdown · fleet setup · group booking · start / finish job
  i18n/hi.po     Hindi for the whole client
  tests/         66 automated tests
voicebot/        Exotel audio in: beep, voice detection, keys, WAV to Odoo; plays the confirmation calls
docs/            TECHNICAL (why every choice, PDF) · SETUP · JUDGE-QA (PDF) · demo run sheet · try-it guide · screenshots/
TESTING.md       hands-on test steps mapped to the problem statement
```


<p align="center"><sub>Built solo in 24 hours for the Odoo hackathon grand finale, December 2026.</sub></p>
