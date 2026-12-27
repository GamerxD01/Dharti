# Testing Dharti, step by step

Each test says what to do and what you should see. Tick it off as you go. Tests marked **(phone)** need
your real phone and the live services (Exotel, Fast2SMS, Sarvam, WhatsApp); the rest work inside Odoo alone.

Before you start:

- Run the upgrade (see the bottom of this file), then reload the browser with Ctrl+Shift+R.
- The cloudflared tunnels for Odoo (8069) and the voicebot (8765) are running, and their URLs are the ones in
  Exotel and Meta.
- Dharti → Setup → Settings has your Exotel, Fast2SMS, Sarvam and WhatsApp keys, and **Test phone number**
  is your number.
- Your number is whitelisted in Exotel (the trial only calls whitelisted numbers).

---

## How the problem statement maps to the app

| The problem statement asks for | Where it is in Dharti | Test |
|---|---|---|
| Requests come by call, missed call, WhatsApp voice note, and get forgotten | Every call, keypad press, missed call, WhatsApp text or voice note and SMS lands in Bookings → Messages. Anything not understood goes to Home under "Messages a person must read". | 2–7 |
| Know who they are, village, field, size, crop, when | Read from the message ("seed drill 8 bigha Gulawat kal"). The farmer's name comes from WhatsApp, from "mera naam … hai", or from a reply when we ask. | 2–8 |
| No request lost, even a missed call | A missed call is saved and the farmer is called back or listed for staff. | 5 |
| Confirm in a simple Hindi message | Hindi SMS or WhatsApp, plus a Hindi call when the request joins the queue and when it is booked. | 2, 10 |
| Bigha differs by district; save the field once in acres; never repeat it | Setup → Bigha size. The field is stored in acres on the farmer and reused next time. | 9 |
| Sarpanch books for twenty families | Bookings → Book for a group | 11 |
| Sow only after 100 mm of rain | Each village's season rain comes from Open-Meteo; seed drill requests wait until 100 mm. | 12 |
| See which machine and operator is free, including drive time | Bookings → Day plan (the hatched part is the drive) | 13 |
| Fair order everyone can see; the cousin cannot jump the queue silently | Oldest request first. "Move up" needs a written reason, shown on the public queue and live page. | 14, 27 |
| Group rate | A farmer group's discount is applied on the bill. | 11 |
| Operators away sowing their own fields | Time off on the employee blocks them from being given jobs. | 15 |
| One machine never promised to two farmers | The database refuses overlapping bookings. | 16 |
| Operator records hour meter, area, field photo; farmer confirms on screen | Operator phone app at /dharti/app (OTP or signature) | 17 |
| Bill follows the record; stuck time | The bill is built from the job record. Stuck minutes are not billed unless the owner chooses. | 18 |
| Every diesel fill noted against machine and job | Machines → Diesel, and from the operator app | 19 |
| Tools checked out and in with condition, late days, damage from the ₹1,000 deposit, who has what, who is late | Machines → Tools given out | 20 |
| Service by engine hours, spares stocked, breakdown reaches mechanic, waiting farmers told | Home "Service due", Machines → Spare parts, "Broke down" button | 21–22 |
| Straw reaper after every harvest (stubble burning) | After a harvester job, the farmer gets a "reply 1" message to book the straw reaper. | 23 |
| One clear bill per job, reminder until paid, no GST, cash / UPI / after mandi | Money → Bills and dues; a weekly reminder until paid; UPI QR on the bill | 24 |
| Operators paid for their hours | Money → Operator pay | 25 |
| 40% subsidy claim for the new harvester | Money → Subsidy | 25 |
| Tractor loan EMIs | Machine record → loan EMI. Shown on Home and in Earnings report. | 26 |
| Owner: which machines made money, which sat idle, who owes, by village; today / week / season; share it | Money → Earnings report: copy for WhatsApp, CSV, print | 26 |

**Limits you should know about before the demo:**
- The Meta WhatsApp number is restricted until the business is verified. Incoming messages and voice notes
  work, but replies fail and go by SMS instead (test 3 shows this).
- The Exotel trial only calls whitelisted numbers.
- Fast2SMS only sends. A farmer can't SMS back unless the Android SMS gateway phone is set up. Keypad farmers
  answer by calling instead.

---

## A. Farmers asking for a machine

**1. Keypad call (phone)**
Call the ExoPhone 07314625976, wait for the greeting, and press 2 (seed drill).
→ Bookings → Messages shows "Keypad 2 …", and Home lists it under "Messages a person must read"
if the village is unknown.

**2. Speak the request (phone)**
Call the ExoPhone. The call asks five questions one at a time, each followed by a beep. Answer them:
"रमेश पटेल" → "गुलावट" → "सीड ड्रिल" → "आठ बीघा" → "कल". Try saying a village it can't know: it asks again.
The guided call needs the Exotel Voicebot URL to end in `&mode=guided`.
→ Within about 20 s a new message appears with the text. A request is in Bookings → Waiting list, and a
farmer **Ramesh Patel** exists (not "Farmer 1234"). You get a Hindi confirmation call. If you don't answer it,
an SMS follows.

**3. WhatsApp text (phone)**
From your WhatsApp, send to the test number: `rotavator 5 bigha Gulawat parso`
→ A request is created, and the farmer's name is your WhatsApp profile name. The reply goes by SMS (the
WhatsApp account is restricted), and the message record says "sent by SMS instead".

**4. WhatsApp voice note (phone)**
Send a voice note: "सीड ड्रिल चाहिए, आठ बीघा, गुलावट, कल".
→ The message shows the written text under "Voice note text", and a request is created.

**5. Missed call (phone)**
Call the ExoPhone and hang up before it answers.
→ A "Missed call" message appears. Home shows it with a **Call** button.

**6. Something we can't understand (phone)**
Send on WhatsApp: `tractor chahiye kal`, with no village.
→ The SMS reply quotes what was heard and asks for the village. Home lists the message.
Then send: `seed drill 8 bigha Xyzpur kal` (a village that doesn't exist).
→ The reply asks for the village again. Nothing is booked on a guess.

**7. A voice note with no words (phone)**
Send a 2-second silent voice note.
→ The reply asks the farmer to send it again ("audio not clear").

**8. Farmer name when none was given**
Call and speak a request without saying your name. (Or, in Odoo, create a message from an unknown number
with the text `seed drill 8 bigha Gulawat kal`.)
→ The farmer is created with **Name not given yet** ticked. Home shows them under "Farmers without a name"
with a box. Type a name and press **Save**: the row disappears and the farmer has the name.
On WhatsApp, the reply also asks "अपना नाम भेज दीजिए". Reply `Mohan Lal` → you get "धन्यवाद Mohan Lal जी"
and the farmer is renamed.
Farmers → filter **Name not given yet** lists all of them.

**9. Bigha saved once in acres**
Setup → Bigha size: Indore shows 1 bigha = 0.4 acre.
Open the farmer from test 2 → Fields: 8 bigha is saved as 3.2 acres.
Send the same request again: no second field is created, and the same field is used.

**10. Booked: second call and SMS (phone)**
Home → **Give a date** on the next request.
→ The booking moves to Scheduled. You get a Hindi call saying the date, time and operator (an SMS if it's
unanswered).

**10b. Choose the operator yourself**
Setup → Operators lists every operator, with phone, pay per hour and the machines they can run. Add one with **New**.
On Home, the next request has an **Operator** box: pick someone (or leave "Any free operator"), then **Give a date**.
The date is the first time that operator and a machine are free. The same choice is on the booking itself
("Send this operator"). If the operator can't run that machine, you're told why.

**11. Book for twenty families**
Farmers → Farmer groups: create "Sarpanch group, Pipliya" with a 10 % discount, and add three farmers who have fields.
Bookings → Book for a group → pick the group and the service → **Make the bookings**.
→ One request per family, all with the same time in the queue. The bill later shows the 10 % group rate.

**12. Rain gate**
Open a village → **Check rain now**. A seed drill request in a village under 100 mm shows "waiting for rain"
on the Day plan queue and on the live page, and **Give a date** is not offered for it.

## B. Scheduling

**13. Day plan**
Bookings → Day plan.
- Pick **Tractor** in the Machine box. Only tractors are shown.
- Type a farmer's name in **Find**. Only machines working for that farmer stay.
- Tick **Only machines with work**.
- Press **Calendar** at the top to see the same bookings as a calendar; press **Day** to come back.
- Use ‹ Today › to move between days. The hatched start of each block is the drive from the yard to the village.

**14. Fair queue and moving someone up**
Bookings → Waiting list is oldest first. Open one → **Move up (with reason)** → type "Sarpanch request".
→ It moves up. Open `/dharti/queue` and `/dharti/live`: it shows "moved up, reason recorded".

**15. Operator away**
Setup → Operators → pick one → Time off for tomorrow. Give a date to a request for tomorrow.
→ That operator is not chosen.

**16. Never two farmers on one machine**
Open a scheduled booking, change its time to overlap another booking on the same tractor, and save.
→ Odoo refuses with an overlap error.

## C. In the field

**17. Operator phone app**
Create a user with the role **Dharti Rentals / Operator**, linked to an operator. On a phone, open
`https://<odoo tunnel>/dharti/app` and log in as that user.
→ Today's job is listed. Start it with a photo of the hour meter, then finish it with the end reading, area
covered, a photo of the finished field and stuck minutes. The farmer confirms with the OTP SMS, or signs on
the screen.

**18. Bill from the record**
The bill is made by itself when the farmer confirms (code or signature), and the bill call + SMS with the UPI ID goes out at once. (If *Office makes bills by hand* is ticked in Settings, open the booking → **Create bill**.)
→ The bill shows the hour meter from → to (or acres covered). Stuck minutes are not charged unless **Bill idle
time** is ticked. There is no GST line.

**19. Diesel**
In the operator app, or Machines → Diesel → New: add litres and ₹ against the tractor and the job.
→ It appears in the diesel list, and Earnings report counts it as that machine's running cost.

## D. Tools

**20a. A farmer asks for a sprayer**
A small-tools request in the Waiting list shows **Hand over the tool** instead of Give a date, on Home, on the Day
plan and on the booking. Press it, pick the sprayer and take the deposit. The request leaves the waiting list, and
it is marked billed when the loan is settled, so it is never billed twice.

**20. Sprayer out and back**
Machines → Tools given out → New: pick a sprayer, a farmer, 2 days, condition Good, ₹1,000 deposit cash.
→ The Machines → All machines card says "With farmers".
Later, **Check in**: set condition Damaged and damage ₹400, with the return 3 days late.
→ Late days are charged on their own (₹300 a day), the damage comes out of the deposit, and the rest shows as
refund. **Settle deposit and bill** makes the bill.
Make one loan already past its due date → Home shows it under "Tools not returned", with **Call**.

## E. Machines

**21. Service by engine hours**
Machines → All machines → a tractor over 250 h shows **Service due** (Tractor 1 in the test data). Home lists it.
Press **Serviced** → it goes back to "service in 250 h".

**22. Breakdown**
Machines → All machines → **Broke down** on a working tractor → write "Belt snapped" → pick the part (Machines → Spare
parts) → **Report and alert**.
→ A repair is opened, the mechanic is alerted, and farmers booked on it are moved to another machine or told.
The card turns red ("Broken"). Press **It is fixed** on Home or on the card to put it back.
Spare parts below their minimum appear in "Buy before the season".

**23. Straw reaper after harvest**
Finish a Combine Harvester job (test 17 on a harvester booking).
→ The farmer gets "पराली न जलाएं … 1 लिखकर भेजें". Replying `1` on WhatsApp creates the straw reaper request.

## F. Money

**24. Bills and reminders**
Home → **Make the bills** for finished jobs. Money → Bills and dues: one bill per job, with acres or hours.
Print one: the UPI QR is on it once the company UPI ID is set (Settings → Companies).
Register a cash or UPI payment. The weekly reminder (turn on developer mode, then Settings → Technical → Scheduled actions → "Dharti:
weekly payment reminders" → Run manually) sends the dues SMS to anyone who still owes.

**25. Operator pay and subsidy**
Money → Operator pay: hours × rate per job. Select jobs → Actions → **Mark operator paid**.
Money → Subsidy → New: harvester, 40 %, status Applied → Sanctioned.

**26. Owner's numbers**
Money → Earnings report: switch Today / This week / This season. You see income, diesel, EMI and the result
per machine, how busy each machine was, money owed by village, and EMIs in the next 30 days.
Try **Copy summary for WhatsApp**, **Download CSV** and **Print**.

## G. For the owner and for judges

**26a. Demo season**
Setup → Settings → Demo data → **Load demo season** (takes 3 to 5 minutes; the page reloads when done).
→ Home shows money charts (billed vs collected per week, what each machine leaves after costs, work per operator).
Machines → All machines shows tractors *In a field* with the operator's name, tools *With a farmer*, one tractor *Broken*.
Bookings → All bookings shows columns Waiting / Scheduled / In the field / Work done / Billed / Cancelled.
Open Messages: demo farmers' replies say **Demo farmer: not sent**. No real phone gets anything.
**Remove demo data** deletes all of it and leaves your real farmers and bookings alone.

**26a-2. Operator logins (made by the demo season)**
Every operator gets a login when the demo season loads. Password for all of them: `dharti2026`.
Logins are the first name in small letters: `bhagwan`, `lakhan`, `suresh`, `dilip`, `santosh`, `nandkishore`,
`kamal`, `ajay`, `hukum`, `rameshwar` (Setup → Operators shows each one). *Remove demo data* switches them off.
- On a phone (or a private window) open `https://<odoo tunnel>/operator` → sign in → the operator app opens.
- **EN | हिं** at the top switches the whole app.
- A scheduled job marked **New job** → open it → **Accept the job**. The office sees *✓ Operator accepted* on the
  booking card and on Home's Today's jobs, and the farmer gets a call + SMS: who is coming, when, and his number.
- Then **Start the job** → meter → the owner's Machines page shows the machine *In a field* with that operator.
- As the owner you can also open `/dharti/app` and pick any operator (no second login needed).

**26a-3. Test everything with one phone**
Setup → Settings → Check messages: put your phone in **Test phone number** and tick **Test mode**.
Now every call, SMS and WhatsApp, to any farmer, demo farmer or operator, rings or reaches your phone, and each SMS
starts with `[टेस्ट: name]` so you know who it was for. Scheduled reminders never go to demo farmers.
Try: Home → *Owe the most* → **Dharti calls them** (a Hindi dues call + SMS); schedule a request (farmer call + SMS,
operator SMS); accept the job in the operator app (farmer call + SMS). Untick Test mode after the demo.

**26a-4. Guided call: read-back and 8 / 9**
Call the ExoPhone. After the last question Dharti reads everything back: *"मैंने यह लिखा है। नाम …, गाँव …, मशीन …,
खेत …, दिन …। सही है तो 8 दबाइए … बदलना है तो 9 दबाइए"*. Press **8** (or say हाँ) → request made. Press **9** → it asks
again from the village. If an answer is unclear it says *"मैंने सुना: …"* and asks again; if nothing was heard it
asks you to speak closer and louder. You can press the key while it is still speaking.

**26b. Menus**
Each top menu has only a few items:
- Bookings: All bookings, Day plan, Book for a group
- Farmers: Farmers, Farmer groups, Messages
- Machines: All machines, Tools given out, Repairs, Diesel, Spare parts
- Money: Bills and dues, Earnings report, Operator pay, Subsidy
- Setup (owner only): Rates, Operators, Villages, Bigha size, Add machines, Settings
- My jobs (operators only): their scheduled jobs with **Start job** and **Finish job**

Every list opens grouped (bookings by status, farmers by village, machines by kind, tools by state, bills by
payment, diesel by machine, messages by channel, subsidy by stage). Open each one: none should show an error.

**26c. Operator login**
Settings → Users: make a user for one operator, give it the *Dharti operator* role and link it to the employee.
Log in as them: only **My jobs** shows. Press **Start job** on a scheduled job → enter the hour meter → the
machine shows *In a field* with that operator on the owner's Machines page. **Finish job** → hour meter, photo,
area, diesel → the job moves to *Work done*, the machine back to *Ready*, and the diesel appears under Machines → Diesel.

**27. Home and Machines**
Dharti opens on Home. Check that every row's button works: Give a date, Call, Done, Make the bills, It is
fixed, Serviced, Save name.
Machines → All machines: use the **Kind** box, type in **Find**, and switch the tabs All / Ready / With farmers / Broken.

**28. Hindi / English**
Press **हिंदी** in the top bar. Menus, lists, forms, Home and the machine names (ट्रैक्टर 1) switch. Press
**English** to come back.

**29. Search in every list**
In Bookings, Farmers, Messages, Tools given out and Full records, the left panel filters by service,
status, village, channel or kind. The search box finds by name, phone, village or booking number.

**30. Public live page for judges**
Open `https://<odoo tunnel>/dharti/live` in a private window (not logged in).
→ The logo, how farmers book, live numbers, fleet right now, rates, today's machines with a kind picker, and
the waiting queue appear. Farmers are shown as "Ramesh P." and no phone numbers appear. The English | हिंदी
switch works. The page refreshes every minute.

## H. Automated tests

```
docker compose exec odoo odoo -c /etc/odoo/odoo.conf --db_host db --db_user odoo --db_password odoo -d dharti -u dharti_rental --test-tags /dharti_rental --stop-after-init --no-http
```
→ The last line should say `0 failed, 0 error(s) of 61 tests`.

---

## Upgrade after pulling new code

```
docker compose exec odoo odoo -c /etc/odoo/odoo.conf --db_host db --db_user odoo --db_password odoo -d dharti -u dharti_rental --stop-after-init --no-http
docker compose restart odoo
```
If voicebot files changed: `docker compose up -d --build`.
