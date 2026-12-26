"""Demo season: ten weeks of believable activity so every screen has something to show.

Everything made here is flagged `dharti_demo`, never sends an SMS, WhatsApp or call, and can be removed
with one button (Settings → Demo data). It is built through the same records and rules as real work:
reservations go through the no-overlap constraints, jobs move engine hours, bills are real posted
invoices with real payments, tools follow their loans, parts come out of the store for repairs.
"""
import json
import logging
import random
from datetime import datetime, timedelta, time

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from .booking import IST, to_utc_naive

_logger = logging.getLogger(__name__)
_PAYS = []
OPERATOR_PASSWORD = 'dharti2026'  # demo operator logins only; removed with the demo season

FIRST_M = ['Ramesh', 'Suresh', 'Mahesh', 'Dinesh', 'Rajesh', 'Mukesh', 'Rakesh', 'Ganesh', 'Kailash', 'Prakash',
           'Mohan', 'Sohan', 'Gopal', 'Hari', 'Shankar', 'Balram', 'Jagdish', 'Narayan', 'Bhagirath', 'Laxman',
           'Govind', 'Bharat', 'Kishore', 'Ashok', 'Vijay', 'Santosh', 'Rajendra', 'Mangilal', 'Kanhaiyalal',
           'Omprakash', 'Devendra', 'Pankaj', 'Sunil', 'Anil', 'Manoj', 'Radheshyam', 'Shivnarayan', 'Bherulal']
FIRST_F = ['Sunita', 'Kamla', 'Laxmi', 'Savitri', 'Rekha', 'Geeta', 'Sita', 'Pushpa', 'Shanti', 'Rukmani']
LAST = ['Patel', 'Patidar', 'Yadav', 'Chouhan', 'Thakur', 'Verma', 'Sharma', 'Malviya', 'Rathore', 'Solanki',
        'Dangi', 'Mukati', 'Choudhary', 'Meena', 'Panwar', 'Sisodiya', 'Jat', 'Mandloi', 'Kushwah', 'Gurjar']
HI_NAMES = {'Ramesh': 'रमेश', 'Suresh': 'सुरेश', 'Mahesh': 'महेश', 'Dinesh': 'दिनेश', 'Rajesh': 'राजेश',
            'Mukesh': 'मुकेश', 'Rakesh': 'राकेश', 'Ganesh': 'गणेश', 'Kailash': 'कैलाश', 'Prakash': 'प्रकाश',
            'Mohan': 'मोहन', 'Sohan': 'सोहन', 'Gopal': 'गोपाल', 'Hari': 'हरि', 'Shankar': 'शंकर', 'Balram': 'बलराम',
            'Jagdish': 'जगदीश', 'Narayan': 'नारायण', 'Bhagirath': 'भागीरथ', 'Laxman': 'लक्ष्मण', 'Govind': 'गोविंद',
            'Bharat': 'भरत', 'Kishore': 'किशोर', 'Ashok': 'अशोक', 'Vijay': 'विजय', 'Santosh': 'संतोष',
            'Rajendra': 'राजेंद्र', 'Mangilal': 'मांगीलाल', 'Kanhaiyalal': 'कन्हैयालाल', 'Omprakash': 'ओमप्रकाश',
            'Devendra': 'देवेंद्र', 'Pankaj': 'पंकज', 'Sunil': 'सुनील', 'Anil': 'अनिल', 'Manoj': 'मनोज',
            'Radheshyam': 'राधेश्याम', 'Shivnarayan': 'शिवनारायण', 'Bherulal': 'भेरूलाल', 'Sunita': 'सुनीता',
            'Kamla': 'कमला', 'Laxmi': 'लक्ष्मी', 'Savitri': 'सावित्री', 'Rekha': 'रेखा', 'Geeta': 'गीता',
            'Sita': 'सीता', 'Pushpa': 'पुष्पा', 'Shanti': 'शांति', 'Rukmani': 'रुक्मणी', 'Patel': 'पटेल',
            'Patidar': 'पाटीदार', 'Yadav': 'यादव', 'Chouhan': 'चौहान', 'Thakur': 'ठाकुर', 'Verma': 'वर्मा',
            'Sharma': 'शर्मा', 'Malviya': 'मालवीय', 'Rathore': 'राठौर', 'Solanki': 'सोलंकी', 'Dangi': 'दांगी',
            'Mukati': 'मुकाती', 'Choudhary': 'चौधरी', 'Meena': 'मीणा', 'Panwar': 'पंवार', 'Sisodiya': 'सिसोदिया',
            'Jat': 'जाट', 'Mandloi': 'मंडलोई', 'Kushwah': 'कुशवाह', 'Gurjar': 'गुर्जर'}
FIELD_NAMES = ['Main field', 'Nala wala khet', 'Road side field', 'Well field', 'Upper field', 'Lower field']
HOURS_PER_ACRE = {'svc_rotavator': 1.0, 'svc_seed_drill': 0.6, 'svc_harvester': 0.5, 'svc_straw_reaper': 0.5}
DEMO_STRAW_RATE = 1200.0  # the problem statement gives no straw reaper rate; demo only, restored on removal
PARTS = [  # name, fits (kind xmlids), cost each, bought, keep at least
    ('Harvester main drive belt', ['kind_harvester'], 6800, 2, 1),
    ('Tractor oil filter', ['kind_tractor'], 450, 12, 4),
    ('Engine oil 15W-40 (5 L)', ['kind_tractor', 'kind_harvester'], 1850, 10, 3),
    ('Rotavator blade set (42)', ['kind_rotavator'], 5200, 3, 1),
    ('Seed drill tube', ['kind_seed_drill'], 380, 10, 4),
    ('Sprayer battery 12V', ['kind_sprayer'], 1450, 4, 2),
    ('Pump impeller', ['kind_pump'], 950, 2, 1),
]


class DhartiDemoMixin(models.AbstractModel):
    _name = 'dharti.demo.mixin'
    _description = 'Marks records made by the demo season'

    dharti_demo = fields.Boolean('Demo record', index=True, copy=False)


class ResPartner(models.Model):
    _name = 'res.partner'
    _inherit = ['res.partner', 'dharti.demo.mixin']


for _model in ('dharti.booking', 'dharti.tool.loan', 'dharti.diesel', 'dharti.message', 'dharti.spare.part',
               'dharti.subsidy.claim', 'dharti.farmer.group', 'maintenance.request', 'account.move', 'hr.employee'):
    type(f'DemoFlag_{_model.replace(".", "_")}', (models.Model,), {
        '_name': _model, '_inherit': [_model, 'dharti.demo.mixin'], '__module__': __name__})


class DhartiDemo(models.AbstractModel):
    _name = 'dharti.demo'
    _description = 'Demo season'

    # ------------------------------------------------------------------ helpers
    def _ref(self, xmlid):
        return self.env.ref(f'dharti_rental.{xmlid}')

    @staticmethod
    def _at(day, hour, minute=0):
        return to_utc_naive(datetime.combine(day, time(int(hour), int(minute))))

    def _has_demo(self):
        return bool(self.env['res.partner'].sudo().search_count([('dharti_demo', '=', True)]))

    # ------------------------------------------------------------------ load
    @api.model
    def _load(self, weeks=10, seed=26):
        if self._has_demo():
            raise UserError(_("Demo data is already loaded. Remove it first to load it again."))
        env = self.env(context=dict(self.env.context, dharti_demo_load=True, tracking_disable=True,
                                    mail_notrack=True, mail_create_nolog=True))
        self = self.with_env(env)
        rng = random.Random(seed)
        today = datetime.now(IST).date()
        start_day = today - timedelta(weeks=weeks)
        Partner, Field, Booking = env['res.partner'], env['dharti.field'], env['dharti.booking']
        Alloc, Diesel, Msg = env['dharti.allocation'], env['dharti.diesel'], env['dharti.message']
        Eq, Emp = env['maintenance.equipment'], env['hr.employee']

        # what we change on existing records, so removal can put it back
        restore = {'engine': {}, 'service': {}, 'emi': {}, 'status': {}, 'straw_rate': None}
        machines = Eq.search([('is_dharti_machine', '=', True)])
        for m in machines:
            restore['engine'][m.id] = m.dharti_engine_hours
            restore['service'][m.id] = m.dharti_last_service_hours
            restore['status'][m.id] = m.dharti_status
            restore['emi'][m.id] = [m.dharti_emi, m.dharti_emi_day, m.dharti_loan_end and m.dharti_loan_end.isoformat(),
                                    m.dharti_cost_price]
        straw = self._ref('svc_straw_reaper')
        if not straw.lst_price:
            restore['straw_rate'] = straw.lst_price
            straw.lst_price = DEMO_STRAW_RATE

        villages = env['dharti.village'].search([])
        if not villages:
            raise UserError(_("Add villages first."))
        # the problem statement has 10 operators: add made-up ones up to that number
        existing = Emp.search([('is_dharti_operator', '=', True)])
        k = lambda *x: [(6, 0, [self._ref(i).id for i in x])]
        crew = [('Bhagwan Singh', k('kind_tractor', 'kind_rotavator', 'kind_seed_drill', 'kind_straw_reaper'), 140),
                ('Lakhan Patel', k('kind_tractor', 'kind_rotavator', 'kind_seed_drill'), 130),
                ('Rameshwar Yadav', k('kind_harvester', 'kind_tractor', 'kind_straw_reaper'), 170),
                ('Dilip Chouhan', k('kind_tractor', 'kind_rotavator', 'kind_straw_reaper'), 130),
                ('Santosh Malviya', k('kind_tractor', 'kind_seed_drill', 'kind_rotavator'), 125),
                ('Hukum Singh Thakur', k('kind_harvester', 'kind_tractor'), 170),
                ('Nandkishore Verma', k('kind_tractor', 'kind_rotavator', 'kind_seed_drill', 'kind_straw_reaper'), 135),
                ('Ajay Solanki', k('kind_tractor', 'kind_rotavator'), 120),
                ('Kamal Rathore', k('kind_tractor', 'kind_seed_drill', 'kind_straw_reaper'), 125),
                ('Pappu Mandloi', k('kind_tractor', 'kind_rotavator', 'kind_seed_drill'), 120)]
        for i, (name, kinds, rate) in enumerate(crew[:max(10 - len(existing), 0)]):
            Emp.create({'name': name, 'is_dharti_operator': True, 'dharti_kind_ids': kinds, 'dharti_hourly_rate': rate,
                        'is_dharti_mechanic': i == 3, 'mobile_phone': f'+91 90000 {90000 + i:05d}', 'dharti_demo': True})
        operators = Emp.search([('is_dharti_operator', '=', True)])
        operators._dharti_make_logins(OPERATOR_PASSWORD, demo=True)

        # --- groups and farmers
        groups = env['dharti.farmer.group']
        for name, pct in (('Sarpanch group, Pipliya', 10), ('Kisan club, Sanwer', 8), ('Mahila samooh, Betma', 12)):
            groups |= groups.create({'name': name, 'discount_pct': pct, 'dharti_demo': True,
                                     'village_id': villages[rng.randrange(len(villages))].id})
        farmers = Partner
        used = set()
        for i in range(140):
            while True:
                first = rng.choice(FIRST_F if rng.random() < 0.12 else FIRST_M)
                last = rng.choice(LAST)
                if (first, last) not in used or len(used) > 600:
                    used.add((first, last))
                    break
            v = villages[rng.randrange(len(villages))]
            farmers |= Partner.create({
                'name': f'{first} {last}', 'dharti_name_hi': f'{HI_NAMES[first]} {HI_NAMES[last]}',
                'phone': f'+91 90000 {10000 + i:05d}', 'is_farmer': True, 'dharti_demo': True,
                'dharti_village_id': v.id, 'dharti_lang': 'hi',
                'dharti_phone_kind': 'smartphone' if rng.random() < 0.45 else 'keypad',
                'dharti_group_id': groups[i % 3].id if i < 24 else False,
            })
        for g in groups:
            g.leader_id = g.member_ids[:1]
        fields_by_farmer = {}
        for f in farmers:
            n = 1 if rng.random() < 0.7 else 2
            recs = Field.create([{
                'farmer_id': f.id, 'village_id': f.dharti_village_id.id, 'name': FIELD_NAMES[k],
                'entered_value': rng.choice([3, 4, 5, 6, 8, 10, 12, 15, 20]) if rng.random() < 0.8 else rng.choice([2, 3, 5]),
                'entered_unit': 'bigha' if rng.random() < 0.8 else 'acre',
                'crop': rng.choice(['soybean', 'wheat', 'wheat', 'gram']),
            } for k in range(n)])
            fields_by_farmer[f.id] = recs

        # --- loans and purchase cost on the fleet (only where none is set)
        for m, emi, cost in ((self._ref_machine('kind_tractor', 1), 14500, 820000),
                             (self._ref_machine('kind_tractor', 2), 14500, 820000),
                             (self._ref_machine('kind_tractor', 5), 13800, 790000),
                             (self._ref_machine('kind_harvester', 2), 52000, 2650000)):
            if m and not m.dharti_emi:
                m.write({'dharti_emi': emi, 'dharti_emi_day': rng.choice([5, 10, 15]),
                         'dharti_loan_end': today + timedelta(days=rng.randint(400, 1400)), 'dharti_cost_price': cost})

        # --- spare parts
        Part, PMove = env['dharti.spare.part'], env['dharti.spare.move']
        parts = {}
        for name, kinds, cost, bought, keep in PARTS:
            p = Part.create({'name': name, 'unit_cost': cost, 'min_qty': keep, 'dharti_demo': True,
                             'kind_ids': [(6, 0, [self._ref(k).id for k in kinds])]})
            PMove.create({'part_id': p.id, 'qty': bought, 'date': start_day, 'note': _('Bought before the season')})
            parts[name] = p

        # --- the season: which work, week by week (Oct harvest → Nov/Dec sowing)
        svc = {k: self._ref(k) for k in HOURS_PER_ACRE}
        def mix(day):
            w = (day - start_day).days / 7.0
            if w < 3.5:
                return [('svc_harvester', 5), ('svc_straw_reaper', 3), ('svc_rotavator', 2)]
            if w < 7:
                return [('svc_rotavator', 5), ('svc_seed_drill', 4), ('svc_straw_reaper', 1)]
            return [('svc_rotavator', 3), ('svc_seed_drill', 2)]

        def pick(weighted):
            total = sum(w for _k, w in weighted)
            x = rng.uniform(0, total)
            for k, w in weighted:
                x -= w
                if x <= 0:
                    return k
            return weighted[-1][0]

        kind_machines = {}
        for m in machines.filtered(lambda e: not e.dharti_is_tool):
            kind_machines.setdefault(m.dharti_kind_id.id, Eq)
            kind_machines[m.dharti_kind_id.id] |= m
        engine = {m.id: m.dharti_engine_hours or 0.0 for m in machines}
        down_until = {}  # machine id -> date it is back

        def able(service):
            kinds = service.dharti_kind_ids
            return operators.filtered(lambda o: not o.dharti_kind_ids or kinds <= o.dharti_kind_ids)

        created = Booking
        started_today = []
        for d in range((today - start_day).days + 4):
            day = start_day + timedelta(days=d)
            past, is_today = day < today, day == today
            if d % 7 == 0:
                _logger.info("Demo season: week %s of %s", d // 7 + 1, weeks)
            free_m = {m.id: 6.0 for ms in kind_machines.values() for m in ms}   # next free hour of the day
            free_o = {o.id: 6.0 for o in operators}
            # real bookings already on this day come first: start after them
            day_s, day_e = self._at(day, 0), self._at(day, 23, 59)
            for a in Alloc.search([('start_dt', '<', day_e), ('end_dt', '>', day_s), ('active', '=', True)]):
                end_h = (a.end_dt - day_s).total_seconds() / 3600.0 + 0.25
                if a.equipment_id.id in free_m:
                    free_m[a.equipment_id.id] = max(free_m[a.equipment_id.id], end_h)
                if a.employee_id.id in free_o:
                    free_o[a.employee_id.id] = max(free_o[a.employee_id.id], end_h)
            n_jobs = rng.randint(4, 7) if past else (rng.randint(6, 8) if is_today else rng.randint(4, 6))
            for _j in range(n_jobs):
                key = pick(mix(day))
                service = svc[key]
                farmer = farmers[rng.randrange(len(farmers))]
                field = fields_by_farmer[farmer.id][rng.randrange(len(fields_by_farmer[farmer.id]))]
                hours = round(max(field.area_acres * HOURS_PER_ACRE[key], 0.8), 1)
                travel = rng.choice([10, 15, 20, 25, 30, 40])
                # a machine of every kind the service needs, and an operator, all free from the same time
                chosen, ok = [], True
                for kind in service.dharti_kind_ids:
                    cands = [m for m in kind_machines.get(kind.id, Eq) if down_until.get(m.id, day) <= day]
                    if not cands:
                        ok = False
                        break
                    chosen.append(min(cands, key=lambda m: free_m[m.id]))
                ops = [o for o in able(service)]
                rng.shuffle(ops)  # spread the work: ties go to a random free operator
                if not ok or not ops:
                    continue
                op = min(ops, key=lambda o: free_o[o.id])
                start_h = max([free_m[m.id] for m in chosen] + [free_o[op.id]]) + travel / 60.0
                if start_h + hours > 18.5:
                    continue
                start_h = round(start_h * 2) / 2  # half hours, like a real plan
                s_dt, e_dt = self._at(day, start_h // 1, (start_h % 1) * 60), None
                e_dt = s_dt + timedelta(hours=hours)
                env.flush_all()
                for m in chosen:
                    free_m[m.id] = start_h + hours + 0.25
                free_o[op.id] = start_h + hours + 0.25
                asked = s_dt - timedelta(days=rng.randint(1, 4), hours=rng.randint(1, 9))
                channel = rng.choice(['call', 'voice_call', 'voice_call', 'whatsapp', 'voice_note', 'sms',
                                      'missed_call', 'walk_in'])
                b = Booking.create({
                    'farmer_id': farmer.id, 'field_id': field.id, 'service_id': service.id, 'channel': channel,
                    'needed_from': day, 'planned_hours': hours, 'dharti_demo': True,
                    'operator_pref_id': False,
                })
                b.write({'request_at': asked})
                Alloc.create([{'booking_id': b.id, 'equipment_id': m.id, 'travel_minutes': travel,
                               'start_dt': s_dt - timedelta(minutes=travel), 'end_dt': e_dt} for m in chosen] +
                             [{'booking_id': b.id, 'employee_id': op.id, 'travel_minutes': travel,
                               'start_dt': s_dt - timedelta(minutes=travel), 'end_dt': e_dt}])
                b.write({'state': 'scheduled', 'start_dt': s_dt, 'end_dt': e_dt, 'operator_id': op.id,
                         'equipment_ids': [(6, 0, [m.id for m in chosen])], 'travel_minutes': travel,
                         'travel_source': 'osrm'})
                if day <= today or rng.random() < 0.6:  # upcoming jobs: some not yet accepted by the operator
                    b.operator_accepted_at = min(asked + timedelta(hours=rng.randint(1, 20)), s_dt)
                self._demo_message_in(b, channel, rng)
                created |= b
                now_utc = fields.Datetime.now()
                if past:
                    self._demo_job_done(b, chosen, engine, rng, hours)
                elif is_today and s_dt <= now_utc:
                    started_today.append((b, chosen, hours))
                # breakdown now and then: a harvester belt in harvest weeks, a rotavator later
                if past and rng.random() < 0.012 and chosen:
                    m = chosen[-1]
                    self._demo_breakdown(m, day, parts, rng)
                    down_until[m.id] = day + timedelta(days=rng.randint(1, 3))

        _logger.info('Demo season: # jobs going on right now')
        # today: jobs still running are in the field; the rest are done. Loaded after working hours, the last
        # two of the day are kept running late so the fleet page always shows machines out with their operator
        now_utc = fields.Datetime.now()
        started_today.sort(key=lambda r: r[0].end_dt)
        live = [r for r in started_today if r[0].end_dt > now_utc]
        busy = {m.id for r in live for m in r[1]}
        ops_busy = {r[0].operator_id.id for r in live}
        for r in reversed(started_today):
            if len(live) >= 2:
                break
            if r not in live and not busy & {m.id for m in r[1]} and r[0].operator_id.id not in ops_busy:
                live.append(r)
                busy |= {m.id for m in r[1]}
                ops_busy.add(r[0].operator_id.id)
        for r in started_today:
            if r not in live:
                self._demo_job_done(r[0], r[1], engine, rng, r[2])
        for b, chosen, _h in live:
            meter = max(engine[m.id] for m in chosen)
            b.write({'state': 'in_progress', 'job_started_at': b.start_dt, 'hour_meter_start': round(meter, 1)})
            for m in chosen:
                m.write({'dharti_status': 'working', 'dharti_current_operator_id': b.operator_id.id,
                         'dharti_current_booking_id': b.id})

        _logger.info('Demo season: # billing: older jobs billed')
        self._analyze()
        # billing: older jobs billed, most paid; the last two days still waiting for a bill
        self._demo_billing(created.filtered(lambda b: b.state == 'done'), today, rng)

        # operator pay: everything older than two weeks is paid
        old = created.filtered(lambda b: b.state in ('done', 'billed') and b.job_ended_at
                               and b.job_ended_at.date() < today - timedelta(days=14))
        old.write({'operator_paid_on': today - timedelta(days=7)})

        # engine hours and services: serviced every 250 h, one tractor left overdue on purpose
        for m in machines.filtered(lambda e: not e.dharti_is_tool):
            hours = round(engine[m.id], 1)
            vals = {'dharti_engine_hours': hours}
            if m.dharti_service_interval:
                last = (hours // m.dharti_service_interval) * m.dharti_service_interval
                vals['dharti_last_service_hours'] = last
                if last:
                    env['maintenance.request'].create({
                        'name': _("Service at %s engine hours", last), 'equipment_id': m.id,
                        'maintenance_type': 'preventive', 'dharti_service_hours': last, 'dharti_demo': True,
                        'stage_id': self._done_stage().id,
                        'schedule_date': self._at(today - timedelta(days=rng.randint(3, 40)), 9)})
            m.write(vals)
        overdue = self._ref_machine('kind_tractor', 4)
        if overdue and overdue.dharti_service_interval:
            overdue.dharti_last_service_hours = max(overdue.dharti_engine_hours - overdue.dharti_service_interval - 18, 0)

        # one machine broken right now, waiting for a part that is not in the store
        broken = self._ref_machine('kind_tractor', 7)
        if broken and broken.dharti_status in ('ready',):
            req = env['maintenance.request'].create({
                'name': _("BREAKDOWN %s: clutch plate slipping", broken.name), 'equipment_id': broken.id,
                'maintenance_type': 'corrective', 'priority': '3', 'dharti_demo': True,
                'schedule_date': fields.Datetime.now() - timedelta(hours=5), 'description': _("Clutch plate slipping")})
            broken.write({'dharti_status': 'down'})
            req.message_post(body=_("Clutch plate is NOT in the store. Ordered from Indore."))

        # requests waiting in line, and a few cancelled
        for _i in range(12):
            farmer = farmers[rng.randrange(len(farmers))]
            field = fields_by_farmer[farmer.id][0]
            key = rng.choice(['svc_rotavator', 'svc_rotavator', 'svc_seed_drill', 'svc_harvester'])
            channel = rng.choice(['voice_call', 'whatsapp', 'voice_note', 'sms', 'missed_call'])
            b = Booking.create({'farmer_id': farmer.id, 'field_id': field.id, 'service_id': svc[key].id,
                                'channel': channel, 'needed_from': today + timedelta(days=rng.randint(1, 6)),
                                'dharti_demo': True, 'planned_hours': round(field.area_acres * HOURS_PER_ACRE[key], 1)})
            b.write({'request_at': fields.Datetime.now() - timedelta(hours=rng.randint(2, 60))})
            self._demo_message_in(b, channel, rng)
        cancelled_why = [_('Farmer hired a private tractor'), _('Rain, field too wet'), _('Farmer asked to cancel'),
                         _('Crop not ready yet'), _('Duplicate request')]
        for _i in range(8):
            farmer = farmers[rng.randrange(len(farmers))]
            b = Booking.create({'farmer_id': farmer.id, 'field_id': fields_by_farmer[farmer.id][0].id,
                                'service_id': svc[rng.choice(list(svc))].id, 'channel': 'call', 'dharti_demo': True,
                                'needed_from': today - timedelta(days=rng.randint(1, 60))})
            b.write({'state': 'cancelled'})
            b.message_post(body=rng.choice(cancelled_why))

        _logger.info('Demo season: self._demo_tools(farmers, star')
        self._demo_tools(farmers, start_day, today, rng)
        self._demo_extra_messages(farmers, rng)

        harvester = self._ref_machine('kind_harvester', 2)
        if harvester:
            env['dharti.subsidy.claim'].create({
                'name': 'SMAM: Sub-Mission on Agricultural Mechanization', 'equipment_id': harvester.id,
                'subsidy_pct': 40, 'stage': 'sanctioned', 'applied_on': today - timedelta(days=50),
                'application_ref': 'MP/SMAM/2026/INDORE/0418', 'next_follow_up': today + timedelta(days=9),
                'dharti_demo': True})

        env['ir.config_parameter'].sudo().set_param('dharti.demo_restore', json.dumps(restore))
        _logger.info("Demo season loaded: %s farmers, %s bookings", len(farmers), Booking.search_count([('dharti_demo', '=', True)]))
        return True

    # ------------------------------------------------------------------ pieces
    def _ref_machine(self, kind_xmlid, n):
        kind = self._ref(kind_xmlid)
        return self.env['maintenance.equipment'].search([('dharti_kind_id', '=', kind.id), ('is_dharti_machine', '=', True)],
                                                         order='id', offset=n - 1, limit=1)

    def _done_stage(self):
        return self.env['maintenance.stage'].search([('done', '=', True)], limit=1)

    def _demo_job_done(self, b, chosen, engine, rng, hours):
        """What the operator's phone would have recorded, then the farmer's confirmation."""
        meter_start = round(max(engine[m.id] for m in chosen), 1)
        idle = rng.choice([0, 0, 0, 0, 0, 20, 35, 60])
        run = round(hours + rng.uniform(-0.2, 0.4) + idle / 60.0, 1)
        unit = b.service_id.dharti_unit
        area = round(b.field_id.area_acres * rng.uniform(0.9, 1.0), 2) if unit == 'acre' else 0.0
        started = b.start_dt + timedelta(minutes=rng.randint(-5, 15))
        ended = started + timedelta(hours=run)
        b.write({'state': 'done', 'job_started_at': started, 'job_ended_at': ended,
                 'hour_meter_start': meter_start, 'hour_meter_end': round(meter_start + run, 1),
                 'area_done_acres': area, 'idle_minutes': idle,
                 'idle_reason': rng.choice(['Stuck in wet black soil', 'Waited for the farmer', 'Chain came off'])
                 if idle else False,
                 'farmer_confirmed_at': ended + timedelta(minutes=5),
                 'farmer_confirm_method': rng.choice(['otp', 'otp', 'signature'])})
        for m in chosen:
            engine[m.id] = max(engine[m.id], meter_start + run) if m.dharti_kind_id.code in ('tractor', 'harvester') else engine[m.id] + run
        power = [m for m in chosen if m.dharti_kind_id.code in ('tractor', 'harvester')]
        if power and rng.random() < 0.8:
            m = power[0]
            per_hour = 9.0 if m.dharti_kind_id.code == 'harvester' else 3.4
            self.env['dharti.diesel'].create({
                'equipment_id': m.id, 'booking_id': b.id, 'filled_at': ended,
                'litres': round(run * per_hour * rng.uniform(0.9, 1.15), 1),
                'price_per_litre': rng.choice([89.5, 90.2, 91.0, 91.6]),
                'hour_meter': round(meter_start + run, 1), 'filled_by_id': b.operator_id.id, 'dharti_demo': True})
        # farmer was told the job is done
        self._demo_out(b, 'done')

    def _demo_billing(self, jobs, today, rng):
        full = {}
        for b in jobs.sorted('job_ended_at'):
            day = b.job_ended_at.date()
            if day >= today - timedelta(days=2) and rng.random() < 0.7:
                continue  # the last few days' work still to bill
            bill_day = min(day + timedelta(days=rng.randint(0, 2)), today)
            mandi = rng.random() < 0.3
            if mandi:
                b.pay_by = bill_day + timedelta(days=rng.randint(20, 60))
            b.with_context(dharti_invoice_date=bill_day).action_create_invoice()
            move = b.invoice_id
            move.dharti_demo = True
            roll = rng.random()
            if mandi and roll < 0.75:
                continue  # waits for the crop to be sold
            if roll < 0.62 or (mandi and roll >= 0.75):
                amount = move.amount_total
            elif roll < 0.8:
                amount = round(move.amount_total * rng.choice([0.4, 0.5, 0.6]), 0)
            else:
                continue  # not paid yet
            pay_day = min(bill_day + timedelta(days=rng.randint(0, 12)), today)
            jtype = 'bank' if rng.random() < 0.45 else 'cash'
            if amount < move.amount_total:
                self._demo_pay(move, pay_day, jtype, amount)
            else:  # farmers settle a few bills at once: one payment per farmer, way and week
                key = (move.partner_id.id, jtype, pay_day.isocalendar()[:2])
                g = full.setdefault(key, [self.env['account.move'], pay_day])
                g[0] |= move
                g[1] = max(g[1], pay_day)
        for (_partner, jtype, _week), (moves, pay_day) in full.items():
            self._demo_pay(moves, pay_day, jtype)

    def _analyze(self):
        """Refresh PostgreSQL's table statistics. The whole season is one transaction; without this the planner
        still thinks the accounting tables are empty and every payment gets slower than the last."""
        self.env.flush_all()
        self.env.cr.execute("ANALYZE account_move, account_move_line, account_payment, account_partial_reconcile, "
                            "account_full_reconcile, dharti_booking, dharti_allocation, dharti_message, res_partner")

    def _demo_pay(self, moves, pay_day, jtype, amount=None):
        """A farmer pays at the counter: a posted customer payment matched to the bills, as Odoo's own
        reconciliation does it (the payment wizard re-reads every payment each time, too slow for a whole season)."""
        Journal = self.env['account.journal']
        company = moves[:1].company_id
        journal = (Journal.search([('type', '=', jtype), ('company_id', '=', company.id)], limit=1)
                   or Journal.search([('type', 'in', ('cash', 'bank')), ('company_id', '=', company.id)], limit=1))
        pay = self.env['account.payment'].create({
            'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': moves[:1].partner_id.id,
            'amount': amount if amount is not None else sum(moves.mapped('amount_residual')),
            'date': pay_day, 'journal_id': journal.id, 'memo': ', '.join(moves.mapped('name'))})
        pay.action_post()
        _PAYS.append(1)
        if len(_PAYS) % 25 == 0:
            _logger.info("Demo season: %s payments", len(_PAYS))
            self._analyze()
        lines = (moves.line_ids | pay.move_id.line_ids).filtered(
            lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled)
        lines.reconcile()

    def _demo_breakdown(self, machine, day, parts, rng):
        env = self.env
        what, part = (('Main drive belt snapped mid-field', 'Harvester main drive belt')
                      if machine.dharti_kind_id.code == 'harvester'
                      else ('Blades worn, three broken', 'Rotavator blade set (42)')
                      if machine.dharti_kind_id.code == 'rotavator' else ('Oil leak from filter', 'Tractor oil filter'))
        req = env['maintenance.request'].create({
            'name': _("BREAKDOWN %(m)s: %(w)s", m=machine.name, w=what), 'equipment_id': machine.id,
            'maintenance_type': 'corrective', 'priority': '3', 'dharti_demo': True,
            'schedule_date': self._at(day, 14), 'description': what})
        p = parts.get(part)
        if p and p.qty_on_hand >= 1:
            env['dharti.spare.move'].create({'part_id': p.id, 'qty': -1, 'request_id': req.id, 'date': day,
                                             'note': machine.name})
        req.write({'stage_id': self._done_stage().id})

    def _demo_tools(self, farmers, start_day, today, rng):
        env = self.env
        Loan = env['dharti.tool.loan']
        tools = env['maintenance.equipment'].search([('is_dharti_machine', '=', True), ('dharti_is_tool', '=', True),
                                                     ('dharti_status', '=', 'ready')])
        tools -= Loan.search([('state', '=', 'out')]).equipment_id  # never two holders at once
        svc = self._ref('svc_small_tools')
        busy_until = {t.id: start_day for t in tools}
        paid = {}
        for _i in range(45):
            t = tools[rng.randrange(len(tools))]
            out_day = busy_until[t.id] + timedelta(days=rng.randint(0, 6))
            if out_day >= today - timedelta(days=1):
                continue
            farmer = farmers[rng.randrange(len(farmers))]
            days = rng.choice([1, 1, 2, 2, 3])
            late = rng.choice([0, 0, 0, 0, 0, 1, 2, 3])
            back = out_day + timedelta(days=days + late)
            if back >= today:
                continue
            loan = Loan.create({'equipment_id': t.id, 'farmer_id': farmer.id, 'service_id': svc.id,
                                'days_agreed': days, 'deposit': 1000.0, 'deposit_method': rng.choice(['cash', 'upi']),
                                'condition_out': 'good', 'dharti_demo': True})
            loan.write({'out_at': self._at(out_day, 8)})
            cond = 'damaged' if rng.random() < 0.08 else ('worn' if rng.random() < 0.15 else 'good')
            loan.write({'condition_in': cond, 'damage_amount': 400.0 if cond == 'damaged' else 0.0,
                        'condition_in_note': _('Cracked tank') if cond == 'damaged' else False,
                        'photo_in': b'iVBORw0KGgo=' if cond != 'good' else False})
            loan.action_check_in()
            loan.write({'returned_at': self._at(back, 17)})
            if t.dharti_status == 'service':
                t.dharti_status = 'ready'  # mended the same week
            loan.with_context(dharti_invoice_date=back).action_settle()
            loan.invoice_id.dharti_demo = True
            if rng.random() < 0.85:  # rent is mostly taken in cash when the tool comes back
                g = paid.setdefault((farmer.id, back.isocalendar()[:2]), [env['account.move'], back])
                g[0] |= loan.invoice_id
                g[1] = max(g[1], back)
            busy_until[t.id] = back + timedelta(days=1)
            env.flush_all()  # the DB constraint sees the return before the next loan of the same tool
        for moves, day in paid.values():
            self._demo_pay(moves, day, 'cash')
        # tools out right now, two of them late
        free_now = tools.filtered(lambda x: x.dharti_status == 'ready') - Loan.search([('state', '=', 'out')]).equipment_id
        for k, t in enumerate(free_now[:7]):
            farmer = farmers[rng.randrange(len(farmers))]
            days = 2 if k > 1 else 1
            loan = Loan.create({'equipment_id': t.id, 'farmer_id': farmer.id, 'service_id': svc.id, 'days_agreed': days,
                                'deposit': 1000.0, 'deposit_method': 'cash', 'condition_out': 'good', 'dharti_demo': True})
            loan.write({'out_at': self._at(today - timedelta(days=(days + 3) if k < 2 else 1), 8)})

    def _demo_message_in(self, b, channel, rng):
        """The message the request came from, as the inbox would have logged it."""
        ch = {'call': 'voice', 'voice_call': 'voice', 'whatsapp': 'whatsapp', 'voice_note': 'whatsapp',
              'sms': 'sms', 'missed_call': 'missed_call'}.get(channel)
        if not ch:
            return
        f = b.farmer_id
        svc_hi = b.service_id.dharti_name_hi or b.service_id.name
        bigha = b.field_id.entered_value
        said = f"मेरा नाम {f.dharti_name_hi} है, {b.village_id.name_hi or b.village_id.name}, {svc_hi}, {bigha:g} बीघा, कल"
        kind = 'audio' if channel in ('voice_note', 'voice_call') else ('call' if ch == 'missed_call' else 'text')
        m = self.env['dharti.message'].create({
            'direction': 'in', 'channel': ch, 'kind': kind, 'phone': f.phone, 'partner_id': f.id,
            'body': _('Missed call') if ch == 'missed_call' else (f"{b.service_id.name.lower()} {bigha:g} bigha "
                                                                    f"{b.village_id.name} kal" if kind == 'text' else ''),
            'transcript': said if kind == 'audio' else False, 'state': 'parsed', 'booking_id': b.id, 'dharti_demo': True})
        m.write({'create_date': b.request_at})
        b.inbound_id = m.id
        self._demo_out(b, 'received')

    def _demo_out(self, b, key):
        Msg = self.env['dharti.message']
        text = Msg._render(b.farmer_id, key, booking=b, channel='sms')
        Msg.create({'direction': 'out', 'channel': 'sms', 'phone': b.farmer_id.phone, 'partner_id': b.farmer_id.id,
                    'body': text, 'booking_id': b.id, 'state': 'demo', 'dharti_demo': True})

    def _demo_extra_messages(self, farmers, rng):
        """A few messages that need a person, as there would be on any morning."""
        Msg = self.env['dharti.message']
        samples = [('whatsapp', 'text', 'tractor chahiye kal', _('Village not understood.')),
                   ('voice', 'audio', 'हाँ भैया वो मशीन कब आएगी', _('Message did not look like a booking.')),
                   ('missed_call', 'call', 'Missed call', _('Missed call: call the farmer back.')),
                   ('sms', 'text', 'BAKI', False)]
        for ch, kind, text, note in samples:
            f = farmers[rng.randrange(len(farmers))]
            Msg.create({'direction': 'in', 'channel': ch, 'kind': kind, 'phone': f.phone, 'partner_id': f.id,
                        'body': text if kind != 'audio' else False, 'transcript': text if kind == 'audio' else False,
                        'state': 'needs_staff' if note else 'done', 'error': note or False, 'dharti_demo': True})

    # ------------------------------------------------------------------ remove
    @api.model
    def _remove(self):
        env = self.env(context=dict(self.env.context, tracking_disable=True, mail_notrack=True))
        self = self.with_env(env)
        Move = env['account.move']
        moves = Move.search([('dharti_demo', '=', True)]) | Move.search([('partner_id.dharti_demo', '=', True)])
        payments = env['account.payment'].search([('partner_id.dharti_demo', '=', True)])
        for p in payments:
            if p.state != 'draft':
                p.action_draft()
        payments.unlink()
        moves = moves.exists()
        for m in moves.filtered(lambda x: x.state == 'posted'):
            m.button_draft()
        moves.with_context(force_delete=True).unlink()
        bookings = env['dharti.booking'].search([('dharti_demo', '=', True)])
        eqs = env['maintenance.equipment'].search([('dharti_current_booking_id', 'in', bookings.ids)])
        eqs.write({'dharti_current_booking_id': False, 'dharti_current_operator_id': False})
        bookings.allocation_ids.unlink()
        env['dharti.diesel'].search([('dharti_demo', '=', True)]).unlink()
        env['dharti.message'].search(['|', ('dharti_demo', '=', True), ('partner_id.dharti_demo', '=', True)]).unlink()
        bookings.write({'invoice_id': False, 'inbound_id': False})
        bookings.unlink()
        env['dharti.tool.loan'].search([('dharti_demo', '=', True)]).write({'invoice_id': False})
        env['dharti.tool.loan'].search([('dharti_demo', '=', True)]).unlink()
        reqs = env['maintenance.request'].search([('dharti_demo', '=', True)])
        env['dharti.spare.move'].search([('request_id', 'in', reqs.ids)]).unlink()
        reqs.unlink()
        env['dharti.spare.part'].search([('dharti_demo', '=', True)]).unlink()
        env['dharti.subsidy.claim'].search([('dharti_demo', '=', True)]).unlink()
        partners = env['res.partner'].search([('dharti_demo', '=', True)])
        env['account.payment.register'].search([('partner_id', 'in', partners.ids)]).unlink()  # leftover wizards
        env['account.move.line'].search([('partner_id', 'in', partners.ids)]).move_id.with_context(
            force_delete=True).filtered(lambda m: m.state == 'draft').unlink()
        env['dharti.field'].search([('farmer_id', 'in', partners.ids)]).unlink()
        groups = env['dharti.farmer.group'].search([('dharti_demo', '=', True)])
        groups.write({'leader_id': False})
        partners.write({'dharti_group_id': False})
        partners.unlink()
        groups.unlink()
        demo_users = env['res.users'].with_context(active_test=False).search([('dharti_demo', '=', True)])
        for e in env['hr.employee'].search([('user_id', 'in', demo_users.ids)]):
            e.write({'user_id': False})  # one at a time: Odoo syncs each employee's contact
        for u in demo_users:
            u.write({'active': False, 'login': f'removed-{u.id}-{u.login}'})
        emps = env['hr.employee'].search([('dharti_demo', '=', True)])
        contacts = emps.work_contact_id
        env['maintenance.equipment'].search([('dharti_current_operator_id', 'in', emps.ids)]).write(
            {'dharti_current_operator_id': False})
        env['dharti.booking'].search([('operator_pref_id', 'in', emps.ids)]).write({'operator_pref_id': False})
        emps.unlink()
        contacts.exists().with_context(active_test=False).filtered(lambda c: not c.user_ids).unlink()
        restore = json.loads(env['ir.config_parameter'].sudo().get_param('dharti.demo_restore') or '{}')
        Eq = env['maintenance.equipment']
        for mid, hours in (restore.get('engine') or {}).items():
            m = Eq.browse(int(mid)).exists()
            if m:
                emi = (restore.get('emi') or {}).get(mid) or [0, 10, False, 0]
                m.write({'dharti_engine_hours': hours,
                         'dharti_last_service_hours': (restore.get('service') or {}).get(mid, 0),
                         'dharti_status': (restore.get('status') or {}).get(mid, 'ready'),
                         'dharti_emi': emi[0], 'dharti_emi_day': emi[1], 'dharti_loan_end': emi[2] or False,
                         'dharti_cost_price': emi[3]})
        if restore.get('straw_rate') is not None:
            self._ref('svc_straw_reaper').lst_price = restore['straw_rate']
        env['ir.config_parameter'].sudo().set_param('dharti.demo_restore', False)
        return True


class ResUsers(models.Model):
    _name = 'res.users'
    _inherit = ['res.users', 'dharti.demo.mixin']
