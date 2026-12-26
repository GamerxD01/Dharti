# Dharti: questions judges may ask, with short answers

One Odoo 19 Community module (`dharti_rental`) plus a small voice service, for a farm machinery rental business
near Indore: 8 tractors, 5 seed drills, 2 combines, 2 straw reapers, small tools, 10 operators, about 1,200 farmers
in 40 villages. This brief has the questions a judge is likely to ask, grouped by topic, each with the answer to give.

---

## 1. The project in one minute

**What is Dharti, in one sentence?**
A farmer asks for a machine from any phone in Hindi, the request joins a fair queue, the scheduler books a free
machine and operator with drive time, the operator records the job on his phone, the farmer confirms with an OTP,
and the bill, payment, diesel, servicing and the owner's profit all follow from that one record.

**Who uses it?**
Four kinds of people: farmers (phone call, keypad, missed call, WhatsApp, SMS; no app needed), the office
(Home, Bookings, Machines, Money), operators (a phone app at `/operator`, Hindi or English) and visitors (a public
live page at `/dharti/live` with no farmer phone numbers).

**What is real and what is demo?**
The phone line (Exotel ExoPhone 0731 462 5976), WhatsApp (Meta Cloud API), Hindi speech (Sarvam), SMS (Fast2SMS),
drive time (OSRM) and rain (Open-Meteo) are all real. A one-button *demo season* adds ten weeks of activity
(farmers, jobs, bills, payments, diesel, repairs) so the dashboard has something to show. Demo farmers are flagged
and never contacted, and the whole season can be removed with one button.

**What did you build on top of Odoo, and what did you reuse?**
Reused: invoices and payments with Indian accounting (`account`, `l10n_in`), equipment and repair requests
(`maintenance`), employees and time off (`hr`, `hr_holidays`), contacts, products, the chatter and activity
history (`mail`), access rights, translations and the web client. Built: Hindi intake, the guided phone call,
the queue and scheduler, the field job record, the operator app, tool lending, spare parts, diesel, subsidy, the
owner's screens, the live page and the demo season.

---

## 2. Why Odoo, and why this way

**Why Odoo and not a custom app (Django, Node, Next.js)?**
The business needs invoices, payments, receivables, Indian accounting, employees with leave, equipment with
maintenance, contacts, access rights, an audit trail and translations. Odoo already has all of them, tested.
A custom app would have spent the 24 hours rebuilding accounting. We spent them on what is specific to Dharti.

**Why Community and not Enterprise?**
The Enterprise trial cannot install a custom module, and Community is free for a small rental business to run
for ever. Nothing we needed is Enterprise-only.

**Why one module and not several?**
It is one business process from request to payment, and judges and the owner install it in one step. The code is
still split by concern: `intake.py` (reading messages), `booking.py` (queue, scheduling, job record, billing),
`messaging.py` (every channel out), `voice_session.py` (the guided call), `equipment.py`, `tool_loan.py`,
`board.py` (owner screens), `demo.py`.

**Why not Odoo Studio?**
Studio is Enterprise-only, and it can't express what matters here: a database constraint against double booking,
webhooks from Exotel and Meta, a guided call, or an offline phone app.

**Why extend Odoo's own models instead of making new ones?**
A farmer is a `res.partner`, so bills, payments and the farmer's ledger work without glue. A machine is a
`maintenance.equipment`, so repairs and preventive service work. An operator is an `hr.employee`, so approved
leave blocks him from jobs. We add fields with `_inherit` and keep Odoo's behaviour.

**Which Odoo version, and does that matter?**
Odoo 19. We use what it changed: `models.Constraint` for SQL constraints, `jsonrpc` routes, the `group_ids` /
`all_group_ids` user groups, the `res.groups.privilege` category, and the new domain optimiser (one of our bugs
came from it handing a boolean search over as `in [True]`).

---

## 3. The Odoo framework: questions on the basics

**How is an Odoo module laid out?**
`__manifest__.py` (name, version, dependencies, data files, assets), `models/` (Python business logic),
`views/` (XML: list, form, kanban, search, graph, pivot, calendar, menus, actions), `security/` (access list CSV and
record rules), `data/` (crons, sequences, starting data), `controllers/` (HTTP routes), `static/` (JS, CSS,
SCSS, fonts), `wizard/` (transient dialogs), `i18n/` (translations) and `tests/`.

**What is the ORM, and why does it matter here?**
Python classes map to PostgreSQL tables; recordsets hold many rows and fields are read lazily and in batches
(prefetching). Every write goes through access rights, record rules, constraints and computed-field
recomputation, so a change made by the operator's phone, the office form or a webhook all follow the same rules.

**What kinds of inheritance does Odoo have, and which did you use?**
Three: classic `_inherit` (add fields and methods to an existing model in place; we do this on `res.partner`,
`hr.employee`, `maintenance.equipment`, `account.move`, `res.config.settings`), prototype inheritance (`_name` +
`_inherit` to copy a model into a new one; our `dharti.demo.mixin` adds a demo flag to many models this way) and
delegation (`_inherits`, a hidden one-to-one; we didn't need it). Views are inherited with XPath (`position="after"`,
`inside`, `attributes`).

**What field types did you use?**
`Char`, `Text`, `Integer`, `Float`, `Monetary`, `Boolean`, `Date`, `Datetime`, `Selection`, `Binary` (photos,
signature), `Many2one` (booking → farmer, field, service, operator), `One2many` (machine → its diesel fills,
operator → machines he has now), `Many2many` (booking → machines, operator → machine kinds he can run) and `Json`
answers stored as text.

**Computed fields: stored or not, and why?**
Compute with `@api.depends(...)`. We store what we sort, group, chart or search on: booking `amount`,
`billable_qty`, `unit_price`, the field's acres, a repair's parts cost. Values that change with time or many
records (a machine's revenue and profit, an operator's pay due, a tool's late days) are computed on read. A
non-stored field can still be searched with a `search=` method, like `is_late` on tool loans.

**How do you stop one machine being promised to two farmers?**
Each reservation is a row in `dharti.allocation` for one machine or one operator with a time range. A PostgreSQL
exclusion constraint, `EXCLUDE USING gist (equipment_id WITH =, tsrange(start_dt, end_dt) WITH &&)` (and the same
for operators), refuses any overlap. A Python check can be beaten by two clicks in the same second; the database
can't. A tool loan has the same idea: one `out` loan per tool.

**Python constraints or SQL constraints?**
Both. SQL (`models.Constraint`) for rules the database must always hold: no overlap, one tool holder, positive
days and amounts. Python (`@api.constrains`) for rules that need logic or a message: a 10-digit farmer phone, no two
farmers sharing a number unless they're marked as sharing a phone.

**What are record rules and access rights, and how do operators see only their jobs?**
Access rights (`ir.model.access.csv`) say which group may read, write, create or delete each model. Record rules
(`ir.rule`) filter rows. The *Operator* group has the rule `[('operator_id.user_id', '=', user.id)]` on bookings,
so an operator's login only ever sees and changes his own jobs. *Office staff* and *Owner / manager* imply the
operator group and have a rule that sees everything. Setup is for the owner only.

**When do you use `sudo()` and isn't that dangerous?**
Only after the check that matters. The operator app checks the job belongs to that operator (`check_access` and the
record rule), then runs the job with full rights, because starting a job also moves machines, writes diesel and
messages the farmer, which an operator shouldn't be able to do directly. Webhooks are public but check a shared token
with `hmac.compare_digest` before doing anything.

**What are `env`, context and recordsets, briefly?**
`self.env` is the database cursor, user and context. Context carries options down the call chain without new
arguments: we use it for the demo load (`dharti_demo_load`, never send anything), scheduled jobs (`dharti_bulk`),
the invoice date of a demo bill and a forced farmer on a shared phone. Recordsets are lists of records that methods
work on together (`for b in self`).

**What are transient models (wizards)?**
`models.TransientModel` rows are cleaned up automatically; they back dialogs. Ours: report a breakdown, fleet setup
(add machines in bulk), book for a farmer group, and *Start / Finish job* for the office or operator.

**How do the screens work: XML views or JavaScript?**
Both. Standard records use XML views: list, form, kanban grouped by status, calendar, pivot and graph, search panels
and grouped filters. The owner's Home, Machines and Day plan are **OWL** client actions (Odoo's own component
framework, like React), registered in the action registry, calling Python methods through the `orm` service. The
language switch is an OWL component in the systray. Public pages (`/dharti/live`, `/dharti/queue`) and the operator
app shell are **QWeb** templates rendered by controllers.

**How do controllers work, and which auth types did you use?**
`@http.route` on a controller method. `auth='public'` for webhooks (Exotel, Meta, voicebot) and public pages,
protected by a token where they change data; `auth='user'` for the operator app and its API. HTTP routes return
pages or audio; `type='jsonrpc'` routes return JSON for the phone app.

**How do scheduled jobs work?**
`ir.cron` records in `data/crons.xml`: season rain per village every 6 hours, service due by engine hours,
late-tool reminders daily, payment reminders weekly. They run with `dharti_bulk` context so test mode never sends
those to demo farmers.

**How are settings stored?**
`res.config.settings` fields with `config_parameter=`, kept in `ir.config_parameter`. API keys, tokens, the public
URL, test mode and the call options live there, in the database, never in the code or Git.

**How is the audit trail done?**
`mail.thread` on bookings and loans gives the chatter: every state change with `tracking=True`, queue moves with
their reason, *Accepted by…*, breakdowns, notes. The chatter is Odoo's, so it already shows who did what and when.

**How is Hindi / English done?**
Python strings use `_()`, XML strings are picked up by Odoo's translation export; `i18n/hi.po` holds the Hindi.
Each user picks a language in the systray, and the whole client switches. Data that is itself bilingual (village,
service, farmer names) has a Hindi field next to the English one, and our screens pick by the user's language.
The operator app has its own EN / हिं switch.

**How are styles done without forking Odoo's CSS?**
SCSS variables prepended to Odoo's `web._assets_primary_variables` and `_secondary_variables` bundles (brand brown,
dark nav bar, the Mukta font), so every standard screen takes the Dharti look.

**How is it tested?**
65 automated tests (`TransactionCase`, tagged `post_install`), run with
`-u dharti_rental --test-tags /dharti_rental`. They cover parsing messages, the queue, no double booking, the
guided call (read-back, 8 / 9, noise not taken as a name, shared phone), the job record and bill, tools, the demo
safety rule, test mode, operator access and the owner's screens. External services are patched with `unittest.mock`.

**How do you upgrade without losing data?**
`odoo -u dharti_rental` updates the module in place: new fields become columns, views and translations reload,
data marked `noupdate` is left as the owner changed it.

---

## 4. The pipelines

**A farmer calls. What happens, step by step?**
Exotel answers 0731 462 5976 and opens a WebSocket to our voicebot (8 kHz, 16-bit audio in 20 ms frames). For each
question the voicebot asks Odoo what to say, plays it, beeps, records until a short pause (or a key), and sends the
answer back. Odoo turns speech to text with Sarvam, checks just that answer (is the village known? the machine?
the size?), says what it understood and asks the next question: name → village → machine → size → day. At the end
it reads everything back and asks the farmer to press 8 (or say हाँ) to confirm, or 9 to start again. After the
call, the answers become one request through the same intake as a WhatsApp message.

**Why ask one question at a time instead of one long sentence?**
Short answers are transcribed far better than one breath of five facts, and a wrong village can be asked again while
the farmer is still on the line, instead of becoming an SMS asking him to call back.

**What if the farmer speaks softly, there's noise, or speech-to-text gets it wrong?**
Voice detection adapts to the line's noise and keeps 300 ms before speech starts. An unclear answer is read back
("मैंने सुना: …") and asked once more; nothing heard means "speak a little closer". Noise words are never taken as
a name. The final read-back with 8 / 9 is the safety net. Villages are matched even when vowels are heard wrong
(consonant skeletons: गोलावाट → गुलावट).

**Why your own voicebot and not Exotel's IVR or an AI voice agent?**
Exotel's trial has no voicemail or recording applet, so a live stream was the only way to capture speech. A full
AI agent is slower per turn, costs per minute, and can't be explained line by line; our checks are rules that give
the same answer every time.

**How does a keypad phone with no speech work? And a missed call?**
A keypad menu (1 rotavator, 2 seed drill, …) uses the farmer's saved field. A missed call is logged and Dharti calls
back automatically, or Home lists it for a person to call. Nothing is lost.

**WhatsApp text or voice note: what happens?**
Meta posts to `/dharti/hook/whatsapp` (verified token). A voice note is downloaded and transcribed. The text goes
through intake: name ("मेरा नाम … है"), machine words in Hindi / Hinglish / English, size in bigha / acre / hectare,
village, crop and day (आज, कल, परसों, dates). Commands answer directly: बाकी (dues), कब (when), रद्द (cancel), help.

**Why rules for reading messages and not an LLM?**
The vocabulary is small and known. Rules run in milliseconds, cost nothing, give the same result every time and can
be explained to a judge. Where speech recognition makes mistakes (village names) we fixed it with matching, not by
guessing.

**What does the farmer receive, and how?**
Every key moment is a Hindi call plus the same in writing (WhatsApp, or SMS if WhatsApp can't deliver): request
received with queue place, booked (date, time, operator), operator accepted (who is coming and his number), job done,
OTP, bill with amount and UPI, dues. A keypad phone only ever gets SMS. If the call isn't picked up, the SMS is the
record.

**Your WhatsApp is restricted. Does the system still work?**
Yes. Meta delivers incoming messages; replies are refused until business verification, and each refused reply is
re-sent as SMS automatically. Messages shows "sent by SMS instead".

**How is the queue fair?**
Oldest request first (`request_at`, set once, never edited). Moving someone up needs a written reason, which is
kept in the booking history and shown on the public queue and live page. Seed drill requests wait until the village
has had 100 mm of season rain (Open-Meteo).

**How does scheduling choose a slot?**
For each machine kind the service needs (tractor + rotavator, harvester, …) it looks at ready machines and at
operators who can run them and aren't on leave. It walks forward from now through working hours, up to 14 days, and
takes the earliest start where a machine and an operator are both free after driving from the previous job's
village (OSRM road time, or a labelled straight-line estimate). The owner can pick a specific operator.

**What happens on the operator's phone?**
`/operator` signs him in to a progressive web app that works offline: every action is saved on the phone and sent
in order when there is signal. He accepts a new job (farmer gets "operator X is coming" by call and SMS), starts it
with the hour meter and a photo (machine shows *In a field* with his name), marks stuck time, logs diesel, walks the
field boundary with GPS if wanted, finishes with the end meter, area and a photo of the finished field, shows the
bill and gets the farmer's OTP or signature.

**How is the bill made, and why can't it be argued?**
From the confirmed record: hours = end meter − start meter − stuck time (stuck time not billed unless the owner
decides), or the acres the farmer confirmed, × the published rate. One invoice per job, no GST line (hire of farm
machinery is exempt), UPI QR, pay-by date after the mandi if agreed. The farmer has already agreed to these numbers
on the spot.

**How does a payment get in, and how are dues chased?**
The office registers it on the invoice (cash or bank / UPI), Odoo reconciles it, and Home, the chart and the
farmer's dues update. A weekly reminder goes until it's paid; the office can press *Dharti calls them* for a Hindi
dues call; the farmer can send बाकी any time.

**How do one change and every screen stay in step?**
Nothing is copied between screens. Each number is read from the record that owns it: a machine's status from the
job that started, its revenue from its jobs' bills, its costs from diesel, operator pay and parts fitted in repairs;
an operator's hours and pay from his jobs; Home's dues from posted invoices. Graph and pivot views group stored
amounts by machine, operator, village or week.

**How are tools, breakdowns and servicing handled?**
Tools: out with condition, ₹1,000 deposit and due date; back with condition and photo; rent and late days on the
bill; damage taken from the deposit; a damaged tool opens a repair. Machines are serviced every 250 engine hours
(from the operator's meter readings); a breakdown opens an urgent repair, takes the part from the spare store, and
waiting farmers' jobs move to another machine with a message.

**Many families share one phone. How do you handle that?**
If a known number gives a different name on a call or in "मेरा नाम … है", that person becomes their own farmer,
linked as *Uses the phone of* the owner, with their own fields, bookings and bills. The same name again (even heard
slightly differently) is the same person, so there are no duplicates. Messages go to the shared number.

**How do you demo everything with one phone?**
Test mode sends every call and message, to any farmer, demo farmer or operator, to one test phone, with
`[टेस्ट: name]` at the start so you know who it was for. Scheduled reminders and bulk billing never go to demo
farmers.

---

## 5. Data and money

**Why store field size in acres?**
A bigha is 0.4 acre in Indore and different elsewhere. Each district stores its bigha; the farmer's field is saved
once in acres and reused, so every bill uses one unit and a returning farmer never repeats it.

**How is profit per machine computed?**
Each job's bill is split across the machines it used; from that we subtract the operator pay for those hours, the
diesel filled into the machine and the spare parts fitted to it in repairs. EMIs and depreciation are shown
separately (Home: EMIs due; Earnings report), not inside this figure.

**Where do EMIs, operator pay and subsidy fit?**
The machine record holds its loan EMI and day of the month (reminded on Home). Operator pay is job hours × his rate,
frozen when the job is recorded, paid from Money → Operator pay. The 40% harvester subsidy is a claim with stages
(documents, applied, inspection, sanctioned, received).

---

## 6. Why not that?

| Option | Why not |
|---|---|
| Odoo Enterprise / Studio | The trial can't install custom modules; Studio can't do constraints, webhooks or an offline app |
| A separate React front end | Needs its own login and API; OWL runs inside Odoo's login and access rights |
| A native Android app | Can't be built and shipped in a day; a PWA installs from a link and works offline |
| Twilio for calls | Indian numbers couldn't be bought on the account; Exotel gives a real Indore number. Twilio code stays as an option |
| Unofficial WhatsApp Web bots | Break Meta's terms and get the number banned in the middle of the season |
| A SIM in an Android phone for SMS | The owner's SIM carries their bank and WhatsApp; Fast2SMS sends Hindi SMS from an API key |
| An LLM to read messages | Slower, costs per message, not repeatable; rules + fuzzy village matching do the job |
| Google Maps for drive time | Needs a paid key; OSRM is free, with a labelled fallback |
| Overlap checks in Python | Two staff clicking at once can both pass; the database constraint can't be beaten |
| A priority score for the queue | Farmers trust "you asked at 9:38, you are third"; a score can't be explained on the phone |

---

## 7. Security and privacy

**How are webhooks protected?**
Every webhook that changes data checks a shared token in constant time (`hmac.compare_digest`) and returns 403
otherwise; Meta's messages can also be checked against the app secret. Duplicate deliveries are ignored by their
message id.

**Where are the secrets?**
Only in Odoo settings, in the database. Never in the code or Git. Settings is owner-only.

**What can an operator see?**
Only his own jobs (record rule), with the farmer's name, village, field and phone for the job. No money screens,
no other farmers.

**What do visitors see on the live page?**
First names with an initial ("Ramesh P."), villages, machines and the queue. No phone numbers, no amounts per farmer.

**Can a farmer delete their data?**
Yes: "delete" on WhatsApp (or मेरी जानकारी हटाओ) goes to staff to remove messages and recordings, and the farmer
record once nothing is owed. `/dharti/privacy` explains what is kept and why, as Meta requires.

---

## 8. Scale, limits and next steps

**Will it scale beyond 1,200 farmers?**
The heavy parts are database work: indexed lookups by phone key, the exclusion constraints, stored amounts for
charts. Odoo runs with workers behind a proxy for more load. Voice is one WebSocket per call, light on CPU.

**What breaks if the internet drops?**
The operator app keeps working offline and sends later. The office needs Odoo; calls and WhatsApp need the tunnels.
In production you'd run Odoo on a small server or a fixed Cloudflare tunnel on your own domain instead of quick
tunnels.

**What is limited today?**
WhatsApp replies wait for Meta business verification (SMS meanwhile). The Exotel trial calls only whitelisted numbers.
Fast2SMS can't receive, so keypad farmers reply by calling. UPI payments are registered by the office, not matched
automatically.

**What would you add next?**
UPI payment links with automatic matching, a fixed domain for the tunnels, approved WhatsApp templates after
verification, operator location on the day plan, and a season forecast of demand per village from past bookings.

---

## 9. Quick answers to tricky questions

**"What if two staff book the same tractor at the same time?"** The second insert is refused by PostgreSQL; the
screen says the machine is already promised.

**"What if the operator types a lower hour meter than last time?"** The app warns him; if he goes ahead it's noted
on the job for the office.

**"What if the farmer doesn't pick up the confirmation call?"** He has the same message by SMS already.

**"What if the farmer disputes the bill?"** He confirmed the hours or acres with an OTP or signature on the spot, and
the meter and field photos are on the job.

**"Can the sarpanch's cousin jump the queue?"** Only with a written reason that everyone can see on the public queue.

**"What happens if a machine breaks mid-season?"** Repair opened, part taken from the store, mechanic told, waiting
jobs moved to another machine of the same kind and the farmers informed.

**"Why is there no GST on the bill?"** Hiring out agricultural machinery for farming is exempt from GST, so the bill
carries no GST line.
