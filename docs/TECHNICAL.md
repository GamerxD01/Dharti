# Dharti Agri Rentals: how it is built and why

This document explains every part of Dharti: the tech stack and why each piece was chosen, how each pipeline
works from the farmer's phone to the owner's screen, the decisions behind the design, how the services were set
up, how it is tested, and what is still limited. It covers everything built so far for the Odoo hackathon grand
finale (December 2026).

---

## 1. What we built, in one paragraph

Dharti is one Odoo 19 Community module (`dharti_rental`) plus a small voice service. It takes a farm machinery
rental business from the farmer's first call to the last payment after harvest. Farmers ask for a machine by
phone call (spoken or keypad), missed call, WhatsApp text, WhatsApp voice note or SMS. The request is read in
Hindi or Hinglish and joins a fair queue. A scheduler finds a free machine and operator, counting the drive between
villages, and the database itself makes double booking impossible. The farmer hears the booking in a Hindi phone
call. The operator records the job on a phone app that works offline, and the bill comes from that record.
Tools, deposits, servicing, breakdowns, dues, operator pay, loan EMIs, subsidy and the owner's numbers are all in
the same place. The owner's screens are simple, switch between Hindi and English, and there is a public live page
to show the business to visitors.

---

## 2. System at a glance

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

Everything that holds data runs on one laptop in Docker. The providers are reached over HTTPS, and the providers
reach the laptop through two free cloudflared tunnels.

---

## 3. Tech stack, and why each piece

| Layer | Choice | Why this | What we did not pick, and why |
|---|---|---|---|
| Business platform | **Odoo 19 Community** | Gives us invoices and payments, Indian accounting (`l10n_in`), contacts, employees with time off, maintenance requests, a message history on every record, access rights, translations and a web UI. We only build what is specific to Dharti. | **Odoo Enterprise**: the trial cannot install custom modules. A **custom Django or Node app** would spend the 24 hours rebuilding invoicing and accounting. |
| Database | **PostgreSQL 16** with `btree_gist` | `EXCLUDE USING gist (equipment_id WITH =, tsrange(start, end) WITH &&)` makes overlapping reservations impossible at the database level. | Checking overlaps only in Python code is racy: two staff clicking at once can both pass the check. |
| Packaging | **Docker Compose** (Odoo, Postgres, voicebot) | One command to start on any laptop, the same for judges, and upgrades are repeatable. | A manual install takes hours and breaks differently on every machine. |
| Owner screens | **OWL client actions** (Odoo's own component framework) and QWeb | Home, Machines, Day plan and Earnings are plain pages built for a non-technical owner, inside Odoo's login and access rights. | A separate React front end would need its own login and API layer. |
| Operator app | **Progressive web app** at `/dharti/app`, with a service worker | Opens from a link, installs to the home screen, keeps working offline in a field and syncs later. | A native Android app can't be built and distributed in a day. |
| Phone line | **Exotel** with an Indian ExoPhone (an Indore landline number) | A real local number that farmers can call from any phone. It gives keypad menus (Gather), webhooks (Passthru), a WebSocket audio stream (Voicebot), and outbound calls through its Connect API. | **Twilio**: Indian numbers could not be bought on the account ("Purchase failed"), and trial WhatsApp needed approved templates. Twilio code is kept as an optional provider. |
| Live voice | **Voicebot service** (Python 3.12, aiohttp) | Exotel's Voicebot applet streams raw 8 kHz, 16-bit audio over a WebSocket. Our service plays a beep, detects when the farmer stops speaking, and hands Odoo one WAV file. The same service plays the confirmation calls. | Exotel's trial has no voicemail or recording applet, so a live stream was the only way to capture speech. |
| Hindi speech | **Sarvam AI**: `saaras:v3` speech-to-text and text-to-speech (`hi-IN`, 8 kHz) | Built for Indian languages and accents, handles Hinglish, and returns phone-quality 8 kHz audio directly. | General speech models are weaker on rural Hindi and need resampling for phone lines. |
| Recorded prompts | **ElevenLabs**, voice "Reva" | A warm, natural Hindi voice for the fixed greeting, keypad menu and thank-you clips uploaded to Exotel. | Robotic text-to-speech for the first thing a farmer hears. |
| WhatsApp | **Meta WhatsApp Cloud API** | Official API. It receives texts and voice notes (media download), shows the farmer's profile name and is free to start. | Unofficial WhatsApp Web bots break Meta's terms and get the number banned. |
| SMS | **Fast2SMS** Quick SMS, Unicode | Sends Hindi SMS to any Indian number from an API key, with no SIM, no Android phone and no wait for DLT template approval. | An Android SMS-gateway phone was considered, but the only spare phone has no SIM. That code path is kept for receiving SMS. |
| Public HTTPS | **cloudflared quick tunnels** | Exotel and Meta must call a public HTTPS URL. A tunnel gives one from the laptop in seconds, for free, with no router setup. | ngrok's free plan limits sessions. A cloud VM costs money and moves the data off the laptop. |
| Rain | **Open-Meteo** archive + forecast | Free, no key, daily rainfall per latitude and longitude, used for the 100 mm sowing rule per village. | Government rainfall feeds are district-level and not available as an API. |
| Drive time | **OSRM** public router, with a straight-line fallback | Real road time between villages. If it is down, the fallback (1.3 × straight-line distance at 20 km/h) is used and labelled as an estimate. | Google Maps needs a paid key. |
| Village data | **OpenStreetMap / Open-Meteo geocoder** | Real names and coordinates of 40 villages near Indore, with Hindi names, shipped as a CSV. | Made-up villages. |
| Type | **Mukta** (Devanagari + Latin), **IBM Plex Mono** for numbers | Hindi that reads well at small sizes, and figures that line up in tables. | System fonts render Devanagari unevenly. |

---

## 4. The pipelines

### 4.1 A farmer calls and is asked one question at a time (guided call)

```mermaid
sequenceDiagram
    autonumber
    actor F as Farmer (any phone)
    participant E as Exotel (Voicebot applet)
    participant V as Voicebot service
    participant O as Odoo
    participant S as Sarvam
    F->>E: Calls the ExoPhone
    E->>V: WebSocket /media?mode=guided
    V->>O: turn: start
    O-->>V: "नमस्ते… आपका नाम क्या है?" (cached Hindi speech)
    loop name → village → machine → size → day
        V->>F: Question, then a beep
        F->>V: Answer (voice detection ends it after a 1.3 s pause, or #)
        V->>O: turn: this answer (WAV)
        O->>S: Speech to text
        O->>O: Check just this answer (village known? machine known? size and unit?)
        alt understood
            O-->>V: Echo + next question ("गुलावट। कौन सी मशीन चाहिए?")
        else not understood (first time)
            O-->>V: "माफ़ कीजिए, गाँव का नाम समझ नहीं आया…" (same question again)
        end
    end
    O-->>V: "धन्यवाद। आपकी सीड ड्रिल की माँग दर्ज हो गई है…"
    V->>E: Hangs up the stream (flow ends)
    V->>O: turn: finish (a few seconds later)
    O->>O: Answers → one request through the same intake (4.5)
    O->>E: Confirmation call (4.6)
```

**Why one question at a time?** A farmer saying five things in one breath often leaves one out or mumbles the
village. Asking each question on its own gives short answers that speech-to-text gets right. Each answer is checked
the moment it arrives, so a village or machine that wasn't understood is asked again while the farmer is still on the
line, instead of becoming an SMS asking them to call again. A known caller isn't asked their name. Hearing what was
understood said back ("गुलावट।") tells the farmer it went in right.

**Why our own silence detection?** Farmers pause, and phone lines are noisy. A simple energy threshold over 20 ms
frames works reliably on 8 kHz audio without a model. Answers end after a 1.3 s pause, a 15 s limit, or #.

**Voice for the questions.** Sarvam text-to-speech makes each question once, and it is kept as an attachment, so
later calls play it instantly. **Prepare call questions** in Settings makes them all ahead of time. The older
"say everything after one beep" mode (`mode=listen`) is still there.

### 4.2 A farmer presses keys (keypad menu)

```mermaid
flowchart LR
    A[Call the ExoPhone] --> B[Hindi menu clip:<br/>1 rotavator, 2 seed drill,<br/>3 harvester, 4 straw reaper,<br/>5 tools, 9 call me back]
    B --> C[Exotel Gather<br/>collects the digit]
    C --> D[Passthru webhook<br/>/dharti/hook/exotel/menu]
    D --> E{{Known caller<br/>with a field?}}
    E -- yes --> F[Request for that machine<br/>on their saved field]
    E -- no --> G[Saved for staff,<br/>shown on Home:<br/>call the farmer]
    D -- 9 --> H[Call-back request on Home]
```

This works on the oldest keypad phone. The machine is known from the key, and the field and village come from the
farmer's record. If the caller is new, a person calls them back. Nothing is booked on a guess.

### 4.3 A missed call

```mermaid
flowchart LR
    A[Farmer rings and hangs up] --> B[Exotel missed-call webhook]
    B --> C[Message saved: Missed call]
    C --> D{{Automatic call-back<br/>set up?}}
    D -- yes --> E[Dharti calls the farmer back<br/>to take the request by voice]
    D -- no --> F[Home: Messages a person must read,<br/>with a Call button]
```

"No request should be lost, even a missed call." Every missed call becomes a record that someone has to close.

### 4.4 WhatsApp text or voice note, with SMS fallback

```mermaid
sequenceDiagram
    autonumber
    actor F as Farmer (WhatsApp)
    participant M as Meta Cloud API
    participant O as Odoo
    participant S as Sarvam
    participant X as Fast2SMS
    F->>M: "rotavator 5 bigha Gulawat parso" or a voice note
    M->>O: POST /dharti/hook/whatsapp (verified token)
    alt voice note
        O->>M: Download the media by id
        O->>S: Speech to text
    end
    O->>O: Intake (4.5). The WhatsApp profile name becomes the farmer's name.
    O->>M: Hindi reply on WhatsApp
    M-->>O: Status webhook: failed (for example, account restricted)
    O->>X: Same message as a short Hindi SMS
    Note over O: The outgoing message records<br/>"sent by SMS instead"
```

**Why the fallback?** Until a business is verified, Meta can refuse to send replies while still delivering incoming
messages. Every outgoing message carries a short SMS version, so a failed WhatsApp reply is re-sent once by SMS.
The farmer always gets an answer.

### 4.5 Intake: turning words into a booking

```mermaid
flowchart TB
    A[Text, or speech turned into text] --> B{{Says a name?<br/>मेरा नाम … है / mera naam … hai}}
    B -- yes --> B1[Keep the name]
    B --> C{{Command?<br/>कब, बाकी, रद्द, औज़ार, 1, help, delete}}
    C -- yes --> C1[Answer it: when, dues,<br/>cancel, tools, confirm,<br/>how to book, delete data]
    C -- no --> D[Read the message:<br/>machine words in Hindi, Hinglish, English<br/>number + bigha / acre / hectare<br/>crop · day: aaj, kal, parso, dates]
    D --> E[Village: exact name, Hindi name,<br/>fuzzy match, or consonant skeleton<br/>गोलावाट → गलवट = गुलावट]
    E --> F{{Booking-like?}}
    F -- no --> F1{{Name pending and the reply<br/>is just a name?}}
    F1 -- yes --> F2[Save the name, thank them]
    F1 -- no --> F3[How-to-book reply]
    F -- yes --> G{{Known farmer?}}
    G -- no --> G1{{Village found?}}
    G1 -- no --> R1[Reply: village not understood,<br/>quote what was heard]
    G1 -- yes --> G2[New farmer. If no name:<br/>Name not given yet]
    G --> H{{Machine found?}}
    G2 --> H
    H -- no --> R2[Reply: which machine?]
    H -- yes --> I[Field: same size on file → reuse,<br/>else save new field in acres<br/>using the district's bigha]
    I -- size missing --> R3[Reply: field size?]
    I --> J[Request in the queue<br/>+ Hindi confirmation]
```

**Design choices**

- **Rules, not a language model.** The words farmers use for machines, units and days are a small, known set. Rules
  are fast and free, give the same answer every time, and can be explained to a judge line by line. Speech mistakes
  are handled where they happen, in village names.
- **Consonant skeletons for villages.** Speech-to-text often gets Hindi vowels wrong ("गोलावाट" for "गुलावट").
  Removing the vowel signs and comparing the consonants matches the right village. A match counts only when the
  skeleton points to exactly one village, so two similar villages are never confused.
- **Specific error replies.** "Village not understood", "which machine?" and "field size?" each quote back what was
  heard, so the farmer knows exactly what to say again.
- **Names.** WhatsApp gives a profile name. On calls and SMS, "मेरा नाम … है" is picked up. If nothing came, the
  farmer is greeted as "किसान जी" (never "Farmer 4088"), WhatsApp asks for the name, and Home lists them for the
  office to fill in after a call.

### 4.6 Confirmation calls, with SMS when unanswered

```mermaid
sequenceDiagram
    autonumber
    participant O as Odoo
    participant S as Sarvam TTS
    participant E as Exotel Connect API
    participant V as Voicebot (confirm mode)
    actor F as Farmer
    O->>S: Hindi sentence, for example "आपकी सीड ड्रिल बुक हो गई है… 27 दिसंबर सुबह 6 बजे"
    S-->>O: 8 kHz WAV
    O->>O: Store the audio as an attachment for this call
    O->>E: Calls/connect (farmer, ExoPhone, confirm flow, CustomField = message id)
    E->>F: Rings the farmer
    F->>E: Answers
    E->>V: Voicebot applet, mode=confirm
    V->>O: GET /dharti/hook/voicebot/confirm-audio
    V->>F: Plays the message twice, then hangs up
    E->>O: Status callback (completed, no-answer, busy)
    alt not completed
        O->>F: The same message by Hindi SMS (sent once)
    end
```

Two calls per booking, as asked: one when the request joins the queue, and one when a machine is booked with the
date, time and operator. A farmer who can't read still hears it, and a farmer who misses the call still gets it
in writing.

### 4.7 Scheduling: fair queue, free slot, no double booking

```mermaid
flowchart TB
    Q[Waiting list: oldest request first<br/>queue_priority desc, request_at, id] --> R{{Seed drill and village<br/>under 100 mm of rain?}}
    R -- yes --> R1[Waits for rain. Farmers are told<br/>when the village crosses 100 mm]
    R -- no --> S[Give a date]
    S --> T[Planned hours = acres × hours per acre<br/>or the hours entered]
    T --> U[For each needed machine kind: ready machines<br/>Operators who can run it, not on leave]
    U --> V[Walk forward from now, 06:00 to 19:00, up to 14 days:<br/>earliest start where a machine and an operator are free,<br/>after driving from the previous job's village]
    V --> W[Drive time: OSRM road time × 2 for a tractor,<br/>else 1.3 × straight-line at 20 km/h]
    W --> X[(Insert reservations)]
    X -->|EXCLUDE USING gist on machine and operator| Y{{Overlap?}}
    Y -- yes --> Z[Refused by PostgreSQL. Nothing is promised twice]
    Y -- no --> OK[Booked: Hindi call and SMS<br/>Day plan shows it with the drive hatched]
```

- **Fair and visible.** The order is "who asked first". Moving someone up needs a written reason, which is
  recorded and shown on `/dharti/queue` and `/dharti/live`. The sarpanch's cousin can still be moved up, but
  everyone can see why.
- **Group rate.** Farmer groups carry a discount that lands on each family's bill. **Book for a group** creates
  one request per family at the same moment in the queue.
- **Operators sowing their own fields.** Approved time off in Odoo's leave app blocks the whole day.
- **The database is the final word.** Two tables of reservations (machine and operator) each have an `EXCLUDE`
  constraint. Even two staff pressing the button at the same second can't double book.

### 4.8 In the field: the operator's record makes the bill

```mermaid
sequenceDiagram
    autonumber
    actor P as Operator (phone, maybe offline)
    participant A as /dharti/app (PWA)
    participant O as Odoo
    actor F as Farmer
    P->>A: Today's jobs (cached for offline use)
    P->>A: Start: hour meter reading + photo
    Note over A: Stuck in wet soil: minutes and reason
    P->>A: Finish: end reading + photo, area covered,<br/>photo of the finished field, diesel filled
    A->>O: Sync when there is signal
    O->>F: OTP by SMS
    F->>P: Reads out the OTP (or signs on the screen)
    P->>A: Enter the OTP → job confirmed
    O->>O: Bill = hours (end − start) or confirmed acres × rate<br/>stuck time not billed unless the owner says so<br/>no GST line (farm machine hire is exempt)
```

The argument "12 bigha or 3 acres?" ends because the bill is built from what the farmer confirmed on the spot.
Diesel fills are logged against the machine and the job, so running cost per machine is real.

### 4.9 Small tools, deposits and late returns

```mermaid
flowchart LR
    A[Check out: tool, farmer, days,<br/>condition + photo, ₹1,000 deposit<br/>cash or UPI] --> B[Tools given out:<br/>who has what, due date]
    B --> C{{Past the due date?}}
    C -- yes --> C1[Daily SMS reminder<br/>Home: Tools not returned, with Call]
    B --> D[Check in: condition + photo,<br/>damage amount]
    D --> E[Rent = ₹300 × agreed days<br/>Late = ₹300 × late days, its own line<br/>Damage from the deposit<br/>Refund = deposit − damage]
    E --> F[Settle: bill + refund recorded]
```

Only one person can hold a tool at a time (a database constraint), so "which farmer has the pump?" always has one
answer.

### 4.10 Machines: servicing, breakdowns, spare parts

```mermaid
flowchart TB
    A[Operator hour meter readings] --> B[Engine hours per machine]
    B --> C{{"Hours since last service<br/>≥ interval, 250 h for<br/>tractors and harvesters?"}}
    C -- yes --> D[Service due: Home and the Machines card,<br/>a maintenance request is opened]
    D --> E[Serviced button: count restarts]
    F[Broke down button] --> G[Wizard: what happened, mechanic, part needed]
    G --> H[Urgent repair + mechanic alerted]
    G --> I[Spare part taken from stock]
    G --> J[Waiting farmers told,<br/>their jobs moved to another machine]
    K[Spare parts below minimum] --> L[Buy before the season list]
```

### 4.11 Money: bills, dues, operator pay, EMIs, subsidy, the owner's report

```mermaid
flowchart LR
    J[Confirmed jobs] --> B[Bills: one per job,<br/>acres or hours shown,<br/>UPI QR, pay after mandi]
    B --> R[Weekly Hindi reminders<br/>until paid]
    B --> P[Payments: cash, UPI, later]
    J --> OP[Operator pay =<br/>job hours × rate,<br/>frozen when recorded]
    M[Machine record] --> EMI[Loan EMI + day of month]
    S[Subsidy claim:<br/>40% for the new harvester]
    B & P & OP & EMI & DZ[Diesel] --> E[Earnings report:<br/>today / week / season<br/>income, running cost and result per machine<br/>how busy each one is<br/>dues by village · EMIs in next 30 days]
    E --> SH[Copy for WhatsApp · CSV · Print]
```

---

## 5. Data model

```mermaid
erDiagram
    DISTRICT ||--o{ VILLAGE : has
    VILLAGE ||--o{ FARMER : "lives in"
    FARMER_GROUP ||--o{ FARMER : "members"
    FARMER ||--o{ FIELD : owns
    FIELD }o--|| VILLAGE : "in"
    FARMER ||--o{ BOOKING : asks
    FIELD ||--o{ BOOKING : "for"
    SERVICE ||--o{ BOOKING : "of"
    BOOKING ||--o{ ALLOCATION : reserves
    MACHINE ||--o{ ALLOCATION : "machine slot"
    OPERATOR ||--o{ ALLOCATION : "operator slot"
    BOOKING ||--o| INVOICE : billed
    BOOKING ||--o{ DIESEL : "fills"
    MACHINE ||--o{ DIESEL : "fills"
    MACHINE_KIND ||--o{ MACHINE : "kind of"
    MACHINE ||--o{ TOOL_LOAN : "lent"
    FARMER ||--o{ TOOL_LOAN : borrows
    MACHINE ||--o{ REPAIR : needs
    SPARE_PART ||--o{ SPARE_MOVE : stock
    MESSAGE }o--o| FARMER : "from / to"
    MESSAGE }o--o| BOOKING : "made"
    MACHINE ||--o{ SUBSIDY : "claimed for"
    OPERATOR ||--o{ MACHINE : "has it now"
    BOOKING ||--o{ MACHINE : "running now"
    REPAIR ||--o{ SPARE_MOVE : "parts fitted"
    BOOKING ||--o| TOOL_LOAN : "answered by"
```

| Odoo model | What it holds |
|---|---|
| `res.partner` (farmer) | Phone, village, group, phone type (keypad or smartphone), message language, "Name not given yet" |
| `dharti.district`, `dharti.village` | Bigha in acres per district. Villages with Hindi names, coordinates and season rain |
| `dharti.field` | Entered as bigha, acre or hectare; stored in acres |
| `dharti.booking` | Request → scheduled → in field → done → billed. Queue position, rain wait, job record, OTP |
| `dharti.allocation` | One row per machine or operator reservation, guarded by `EXCLUDE` |
| `maintenance.equipment` | Machines and tools: kind, status, engine hours, service interval, loan EMI |
| `dharti.tool.loan` | Out and back, condition, deposit, late days, refund |
| `dharti.message` | Every message in and out: channel, text, voice note text, state, errors, SMS fallback |
| `dharti.spare.part`, `dharti.subsidy`, `dharti.diesel` | Spares and their stock moves, subsidy claims, diesel fills |

### 5.1 One change, every screen

Nothing is copied between screens; each number is read from the record that owns it.

| When this happens | These change by themselves |
|---|---|
| Operator presses **Start job** (My jobs, or the phone app) | Booking → *In field*; its machines → *In a field* with that operator; Home "Today's jobs"; Machines page; live page |
| Operator presses **Finish job** | Engine hours on each machine; diesel fill linked to the job and machine; service-due warning; operator's job hours and pay due; booking → *Work done* |
| Office presses **Create bill** | Posted invoice; Home "Farmers owe"; money chart; machine *Earned* and *profit*; operator *Brought in* |
| Farmer pays (Odoo payment) | Bill → paid / partly paid; Home "Farmers owe"; collected bar in the chart |
| Tool goes out / comes back | Tool → *With a farmer* / *Ready* (or *At service* if damaged, which opens a repair); request leaves the waiting list |
| Breakdown reported | Machine → *Broken*; waiting jobs moved to a free machine of the same kind; repair opened |
| Part fitted in a repair | Store stock; the machine's *parts cost* and profit |

Money per machine is computed from its jobs (each job's bill split across the machines it used), minus operator
pay, diesel and parts fitted. Graph and pivot views on bookings and diesel use stored amounts, so they group by
machine, operator, village, service or week.

### 5.2 Demo season

`dharti.demo` (Settings → Demo data) builds ten weeks of activity through the same models and rules: the
`EXCLUDE` constraints refuse any double booking, jobs move engine hours, bills are posted invoices and payments are
reconciled the way Odoo does it. Every record it makes carries `dharti_demo = True`; demo farmers' messages are logged
as *Demo farmer: not sent* and never reach a provider. *Remove demo data* deletes those records and restores engine
hours, loans and the straw-reaper price it set.

---

## 6. Why this and not that

**Why build on Odoo instead of from scratch?** Invoices, payments, Indian accounting, employees with time off,
maintenance and a full message history on every record already exist and are tested. The 24 hours went into what
is specific to Dharti: Hindi intake, the scheduler, the field record, tools, servicing and the owner's screens.

**Why Community and not Enterprise?** The Enterprise trial cannot install custom modules, and Community is free
for the owner to run forever.

**Why does the database prevent double booking, not the code?** A check in code can be beaten by two clicks at
the same moment. A PostgreSQL `EXCLUDE` constraint on time ranges can't. "One machine must never be promised to two
farmers" is a rule of the business, so it lives in the database.

**Why save fields in acres?** A bigha is 0.4 acre in Indore and something else in the next district. Saving acres
once and converting with the farmer's district means a returning farmer never repeats it, and every bill is in one
unit.

**Why first-come with a written reason, and not a priority score?** Farmers trust what they can see. A score
can't be explained to a farmer on the phone; "you asked at 9:38, you are third" can.

**Why phone calls for confirmation, not only SMS?** Many farmers can't read comfortably, and Hindi SMS fit only 70
characters per part. A call in Hindi is understood by everyone. The SMS that follows an unanswered call is the record.

**Why rules for reading messages instead of an AI model?** The vocabulary is small and known. Rules run in
milliseconds at no cost, give the same answer every time, and can be explained. Where speech recognition makes
mistakes, in village names, we fixed it with consonant matching.

**Why not an unofficial WhatsApp bot?** Those break Meta's terms and get the number banned in the middle of
the season. We used the official Cloud API and send by SMS whenever WhatsApp can't deliver.

**Why Fast2SMS and not a SIM in a phone?** The owner's personal SIM carries their bank and WhatsApp, and the
spare phone has no SIM. Fast2SMS sends Hindi SMS from an API key alone.

**Why a public live page?** Judges and visitors should see the real system without a login, and without seeing
farmers' phone numbers. It shows first names with an initial only, and no amounts per farmer.

**Why simple pages for the owner?** Odoo's standard screens show every field. The owner needs to know what to do
next. Home is a to-do list with one button per job, and the menus have five plain sections.

**Why a Hindi / English switch and not only Hindi?** The owner may read English, the staff may not. Each person
picks their own, and it changes the whole app through Odoo's translation system (`i18n/hi.po`), not just one page.

**Why a demo season, and why it can be removed?** The install loads only what the problem statement gives: the fleet,
the 4 published rates and 40 villages near Indore. An empty dashboard can't show a judge what a season looks like, so
one button fills ten weeks of activity through the same rules, and one button takes it out again. Demo farmers are
flagged and are never sent anything, so the real phone line, WhatsApp and SMS stay live beside it.

---

## 7. How it was set up

```mermaid
flowchart LR
    A[docker compose up -d] --> B[Create database: India]
    B --> C[Install Dharti:<br/>fleet, rates, operators,<br/>40 villages, Hindi loaded]
    C --> D[cloudflared tunnels<br/>for :8069 and :8765]
    D --> E[Exotel: ExoPhone, greeting clips,<br/>keypad flow, Voicebot flow,<br/>confirm flow, webhook URLs]
    D --> F[Meta: app, webhook verify token,<br/>subscribe messages,<br/>phone number id]
    C --> G[Fast2SMS key · Sarvam key<br/>in Setup → Settings]
    E & F & G --> H[Test buttons in Settings:<br/>test SMS, test WhatsApp,<br/>test confirmation call]
```

1. **Odoo and the database**: `docker compose up -d`, create a database with country India, and install the module.
   Installing loads the fleet, rates and villages, and turns on Hindi. Settings → Demo data adds a demo season.
2. **Tunnels**: run `cloudflared tunnel --url http://localhost:8069` and `--url http://localhost:8765`. The two
   HTTPS URLs go into Exotel and Meta. Quick tunnels get a new URL after a restart.
3. **Exotel**:
   - Upload the ElevenLabs Hindi clips.
   - Build three flows:
     - **inbound speech**: Greeting → Voicebot pointed at the voicebot tunnel → thank you;
     - **keypad**: Greeting → Gather → Passthru to `/dharti/hook/exotel/menu`;
     - **confirm**: Voicebot in `mode=confirm`.
   - Copy the account SID, API key, token, ExoPhone and flow ids into Settings.
4. **Meta WhatsApp**:
   - Create the app, add the WhatsApp product and set the webhook to `/dharti/hook/whatsapp` with the verify token.
   - Subscribe to `messages`, press **Send WhatsApp messages to Dharti** (subscribed_apps) and enter the phone number id.
5. **Fast2SMS and Sarvam**: paste the API keys into Settings.
6. **Check**: the test buttons in Settings send a test SMS, a test WhatsApp and a test confirmation call to the test
   phone number.

Secrets are kept only in Odoo's settings, in the database, never in the code or the repository. Webhooks check a
shared token, and the token can be changed in Settings at any time.

---

## 8. Privacy and safety

- Phone numbers are matched on their last 10 digits and never shown on public pages.
- A farmer can send "delete my data" (or मेरी जानकारी हटाओ). This goes to staff to remove the records.
- `/dharti/privacy` explains what is stored and why, as Meta requires for a WhatsApp business app.
- Only staff and owners log in to Odoo. Operators only see their own jobs in the app. The Setup menu is for the owner only.
- Stuck time, queue moves and breakdowns are all written in each record's history, so nothing changes silently.

---

## 9. How it is tested

- **56 automated tests** (Odoo test framework) cover:
  - fair queue order, the double-booking refusal, operator leave, the rain gate and rain sums;
  - bigha conversion, Hindi and Hinglish intake, keypad menus, village vowel slips, voice-note replies;
  - group bookings and group rates, the bill following the job record, tool deposits and late days;
  - servicing, spare parts, operator pay, EMIs, the WhatsApp-to-SMS fallback and confirmation calls;
  - farmer names, the Home page and the language switch.
- **Browser checks** (Playwright): every menu was opened in English and Hindi with no client errors, and the
  Home, Machines, Day plan and live pages were captured and reviewed.
- **Live tests on real phones**:
  - a keypad call delivered "Keypad 2" to the inbox;
  - a WhatsApp voice note was transcribed by Sarvam;
  - a Hindi SMS arrived on an iPhone;
  - the WhatsApp-to-SMS fallback worked;
  - the Exotel confirmation call rang and spoke.
- **[TESTING.md](../TESTING.md)**: 30 hands-on steps, each mapped to a line of the problem statement.

---

## 10. Limits today, and what comes next

| Limit | Why | Next step |
|---|---|---|
| WhatsApp replies fall back to SMS | Meta restricts unverified business accounts | Verify the business with Meta, or use an approved Indian business solution provider |
| The Exotel trial only calls whitelisted numbers | Trial account rule | Paid Exotel plan with a KYC'd number |
| Farmers can't SMS back with Fast2SMS | Fast2SMS only sends | An inbound virtual number, or the Android gateway once a spare SIM exists |
| The tunnel URL changes on restart | Quick tunnels are temporary | A named Cloudflare tunnel on a domain, or a small cloud VM |
| Not everything is in Hindi yet | 271 of about 720 module phrases are translated | Translate the remaining field help and error messages |
| Unused machines aren't moved between yards | Each machine has one home yard | A suggestion to move idle machines to busy villages |

---

*Repository: https://github.com/GamerxD01/Dharti · Module: `addons/dharti_rental` · Odoo 19 Community · LGPL-3*
