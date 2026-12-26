from collections import defaultdict
from datetime import datetime, timedelta, date

from odoo import api, fields, models

from .booking import IST, to_ist, to_utc_naive, DAY_START, DAY_END

WORK_HOURS_PER_DAY = 13.0  # 6 AM to 7 PM


class DhartiBoard(models.AbstractModel):
    _name = 'dharti.board'
    _description = 'Numbers for the owner and the machine board'

    @api.model
    def _period(self, period):
        today = datetime.now(IST).date()
        if period == 'today':
            start = today
        elif period == 'week':
            start = today - timedelta(days=today.weekday())
        else:  # season: kharif from June, rabi from November
            if today.month >= 11:
                start = date(today.year, 11, 1)
            elif today.month >= 6:
                start = date(today.year, 6, 1)
            else:
                start = date(today.year - 1, 11, 1)
        end = today + timedelta(days=1)
        return start, end

    @api.model
    def owner_data(self, period='week'):
        start, end = self._period(period)
        s_utc, e_utc = to_utc_naive(datetime.combine(start, datetime.min.time())), \
            to_utc_naive(datetime.combine(end, datetime.min.time()))
        Move = self.env['account.move']
        base = [('move_type', '=', 'out_invoice'), ('state', '=', 'posted'), ('partner_id.is_farmer', '=', True)]
        billed = Move.search(base + [('invoice_date', '>=', start), ('invoice_date', '<', end)])
        unpaid = Move.search(base + [('payment_state', 'in', ('not_paid', 'partial'))])
        payments = self.env['account.payment'].search([('partner_type', '=', 'customer'), ('state', 'in', ('in_process', 'paid')),
                                                      ('date', '>=', start), ('date', '<', end)])

        Booking = self.env['dharti.booking']
        jobs = Booking.search([('job_ended_at', '>=', s_utc), ('job_ended_at', '<', e_utc),
                               ('state', 'in', ('done', 'billed'))])
        days = max((end - start).days, 1)

        machines = self.env['maintenance.equipment'].search([('is_dharti_machine', '=', True), ('dharti_is_tool', '=', False)])
        per = {m.id: {'id': m.id, 'name': m.name, 'kind': m.dharti_kind_id.name, 'status': m.dharti_status,
                      'income': 0.0, 'diesel': 0.0, 'operator': 0.0, 'hours': 0.0, 'jobs': 0,
                      'emi': round(m.dharti_emi * days / 30.44, 2) if m.dharti_emi else 0.0,
                      'service_due': m.dharti_service_due, 'to_service': round(m.dharti_hours_to_service, 1),
                      'has_interval': bool(m.dharti_service_interval)}
               for m in machines}
        for j in jobs:
            n = len(j.equipment_ids) or 1
            hours = (j.job_ended_at - j.job_started_at).total_seconds() / 3600 if j.job_started_at else 0
            for m in j.equipment_ids:
                if m.id in per:
                    per[m.id]['income'] += j.amount / n
                    per[m.id]['operator'] += j.operator_pay / n
                    per[m.id]['hours'] += hours
                    per[m.id]['jobs'] += 1
        for d in self.env['dharti.diesel'].search([('filled_at', '>=', s_utc), ('filled_at', '<', e_utc)]):
            if d.equipment_id.id in per:
                per[d.equipment_id.id]['diesel'] += d.amount
        rows = []
        for r in per.values():
            r['cost'] = r['diesel'] + r['operator'] + r['emi']
            r['net'] = r['income'] - r['cost']
            r['busy_pct'] = round(min(r['hours'] / (WORK_HOURS_PER_DAY * days) * 100, 100), 0)
            rows.append(r)
        rows.sort(key=lambda r: -r['net'])

        by_village = defaultdict(lambda: {'owed': 0.0, 'farmers': set()})
        for m in unpaid:
            v = m.partner_id.dharti_village_id.name or 'No village'
            by_village[v]['owed'] += m.amount_residual
            by_village[v]['farmers'].add(m.partner_id.id)
        villages = sorted(({'village': k, 'owed': round(v['owed'], 2), 'farmers': len(v['farmers'])}
                           for k, v in by_village.items()), key=lambda x: -x['owed'])

        today = datetime.now(IST).date()
        emis = []
        for m in machines.filtered('dharti_emi'):
            due = m._dharti_next_emi(today)
            if due and (due - today).days <= 30:
                emis.append({'id': m.id, 'name': self._eq_label(m)[0], 'date': due.isoformat(), 'days': (due - today).days,
                             'amount': m.dharti_emi})
        emis.sort(key=lambda e: e['date'])

        msgs = self.env['dharti.message']
        return {
            'period': period, 'start': start.isoformat(), 'end': (end - timedelta(days=1)).isoformat(),
            'billed': round(sum(billed.mapped('amount_total')), 2),
            'collected': round(sum(payments.mapped('amount')), 2),
            'owed': round(sum(unpaid.mapped('amount_residual')), 2),
            'owed_farmers': len(unpaid.mapped('partner_id')),
            'jobs': len(jobs),
            'acres': round(sum(j.area_done_acres for j in jobs), 2),
            'machines': rows,
            'villages': villages,
            'emis': emis,
            'emis_total': round(sum(e['amount'] for e in emis), 2),
            'attention': {
                'queue': Booking.search_count([('state', '=', 'request')]),
                'in_field': Booking.search_count([('state', '=', 'in_progress')]),
                'to_bill': Booking.search_count([('state', '=', 'done')]),
                'down': machines.filtered(lambda m: m.dharti_status == 'down').mapped('name'),
                'service_due': machines.filtered('dharti_service_due').mapped('name'),
                'emi_week': len([e for e in emis if e['days'] <= 7]),
                'parts_low': self.env['dharti.spare.part'].search_count([('is_low', '=', True)]),
                'tools_late': self.env['dharti.tool.loan'].search_count([('is_late', '=', True)]),
                'needs_staff': msgs.search_count([('state', '=', 'needs_staff')]),
                'not_delivered': msgs.search_count([('direction', '=', 'out'), ('state', 'in', ('failed', 'no_channel'))]),
            },
        }

    @api.model
    def _eq_label(self, eqs):
        """'Tractor 3' reads 'ट्रैक्टर 3' in Hindi: a name made from the kind is shown with the kind's word."""
        out = []
        for e in eqs:
            kind = e.dharti_kind_id.with_env(self.env)
            en = kind.with_context(lang='en_US').name if kind else ''
            if en and e.name.startswith(en + ' ') and kind.name != en:
                out.append(kind.name + e.name[len(en):])
            else:
                out.append(e.name)
        return out

    @api.model
    def owner_home(self):
        """Everything the owner has to act on now, in the order it matters. Each item carries the ids its
        button needs; the page shows at most a handful of rows per item and links to the full list."""
        from .partner import phone_key
        today = datetime.now(IST).date()
        s_utc = to_utc_naive(datetime.combine(today, datetime.min.time()))
        e_utc = s_utc + timedelta(days=1)
        Booking, Msg = self.env['dharti.booking'], self.env['dharti.message']
        hi = (self.env.user.lang or '').startswith('hi')

        def svc(b):
            p = b.service_id
            return (p.dharti_name_hi or p.name) if hi else p.name

        def village(rec):
            v = rec.village_id if 'village_id' in rec._fields else rec.dharti_village_id
            return ((v.name_hi or v.name) if hi else v.name) if v else ''

        msgs = Msg.search([('state', '=', 'needs_staff')], order='create_date desc', limit=3)
        queue = Booking.search([('state', '=', 'request')])
        to_bill = Booking.search([('state', '=', 'done')])
        machines = self.env['maintenance.equipment'].search([('is_dharti_machine', '=', True), ('dharti_is_tool', '=', False)])
        late = self.env['dharti.tool.loan'].search([('is_late', '=', True)], order='due_date', limit=6)
        jobs = Booking.search([('start_dt', '<', e_utc), ('end_dt', '>', s_utc),
                               ('state', 'in', ('scheduled', 'in_progress', 'done', 'billed'))], order='start_dt')
        unpaid = self.env['account.move'].search([('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
                                                  ('partner_id.is_farmer', '=', True),
                                                  ('payment_state', 'in', ('not_paid', 'partial'))])
        emis = []
        for m in machines.filtered('dharti_emi'):
            due = m._dharti_next_emi(today)
            if due and (due - today).days <= 7:
                emis.append({'id': m.id, 'name': self._eq_label(m)[0], 'date': due.isoformat(), 'days': (due - today).days,
                             'amount': m.dharti_emi})
        nxt = queue[:1]
        return {
            'today': today.isoformat(),
            'lang': 'hi' if hi else 'en',
            'owed': round(sum(unpaid.mapped('amount_residual')), 2),
            'owed_farmers': len(unpaid.partner_id),
            'queue_count': len(queue),
            'jobs_today': len(jobs),
            'messages': [{'id': m.id, 'who': m.partner_id.name or '', 'phone': phone_key(m.phone),
                          'note': m.error or '', 'said': (m.transcript or m.body or '')[:140],
                          'channel': m.channel, 'kind': m.kind} for m in msgs],
            'messages_count': Msg.search_count([('state', '=', 'needs_staff')]),
            'next': nxt and {'id': nxt.id, 'ref': nxt.name, 'farmer': nxt.farmer_id.name,
                             'phone': phone_key(nxt.farmer_id.phone), 'service': svc(nxt), 'village': village(nxt),
                             'acres': nxt.field_id.area_acres, 'waiting_days': (today - nxt.request_at.date()).days,
                             'needed': nxt.needed_from and nxt.needed_from.isoformat()} or False,
            'to_bill': to_bill.ids,
            'down': [{'id': m.id, 'name': self._eq_label(m)[0]} for m in machines.filtered(lambda m: m.dharti_status == 'down')],
            'service_due': [{'id': m.id, 'name': self._eq_label(m)[0], 'over': round(-m.dharti_hours_to_service, 1)}
                            for m in machines.filtered(lambda m: m.dharti_service_due and m.dharti_status != 'down')],
            'late_tools': [{'id': l.id, 'tool': self._eq_label(l.equipment_id)[0], 'farmer': l.farmer_id.name,
                            'phone': phone_key(l.farmer_phone), 'days': (today - l.due_date).days} for l in late],
            'late_count': self.env['dharti.tool.loan'].search_count([('is_late', '=', True)]),
            'emis': emis,
            'jobs': [{'id': b.id, 'time': to_ist(b.start_dt).strftime('%H:%M'), 'service': svc(b),
                      'farmer': b.farmer_id.name, 'village': village(b), 'state': b.state,
                      'machines': ', '.join(self._eq_label(b.equipment_ids)), 'operator': b.operator_id.name or ''}
                     for b in jobs],
        }

    @api.model
    def machines_simple(self):
        """One line per machine and tool, in words an owner uses: ready, in a field (whose), broken, service due."""
        from .partner import phone_key
        now = fields.Datetime.now()
        today = datetime.now(IST).date()
        hi = (self.env.user.lang or '').startswith('hi')
        eqs = self.env['maintenance.equipment'].search([('is_dharti_machine', '=', True)], order='dharti_kind_id, name')
        Alloc = self.env['dharti.allocation']
        out = []
        for e in eqs:
            row = {'id': e.id, 'name': self._eq_label(e)[0], 'kind': e.dharti_kind_id.name, 'tool': e.dharti_is_tool,
                   'status': e.dharti_status, 'service_due': e.dharti_service_due,
                   'to_service': round(e.dharti_hours_to_service, 1) if e.dharti_service_interval else None,
                   'hours': round(e.dharti_engine_hours, 1), 'with': '', 'phone': '', 'where': '', 'until': '',
                   'late_days': 0}
            if e.dharti_is_tool:
                loan = e.dharti_current_loan_id
                if loan:
                    row.update({'with': loan.farmer_id.name, 'phone': phone_key(loan.farmer_phone),
                                'until': loan.due_date and loan.due_date.isoformat(),
                                'late_days': max((today - loan.due_date).days, 0) if loan.due_date else 0})
            else:
                a = Alloc.search([('equipment_id', '=', e.id), ('active', '=', True),
                                  ('start_dt', '<=', now), ('end_dt', '>', now)], limit=1)
                if a:
                    b = a.booking_id
                    v = b.village_id
                    row.update({'with': b.farmer_id.name, 'phone': phone_key(b.farmer_id.phone),
                                'where': ((v.name_hi or v.name) if hi else v.name) if v else '',
                                'until': to_ist(a.end_dt).strftime('%H:%M')})
            out.append(row)
        return {'lang': 'hi' if hi else 'en', 'machines': out}

    @api.model
    def set_language(self, code):
        """The Hindi / English switch: install Hindi the first time it is picked, then switch this user."""
        code = 'hi_IN' if code == 'hi' else 'en_US'
        Lang = self.env['res.lang'].sudo().with_context(active_test=False)
        lang = Lang.search([('code', '=', code)], limit=1)
        if code == 'hi_IN' and (not lang or not lang.active):
            wizard = self.env['base.language.install'].sudo().create({'lang_ids': [(6, 0, lang.ids)]}) if lang else None
            if wizard:
                wizard.lang_install()
            else:
                self.env['res.lang'].sudo()._activate_lang(code)
        self.env.user.sudo().lang = code
        return code

    @api.model
    def machine_day(self, day=None):
        d = fields.Date.to_date(day) if day else datetime.now(IST).date()
        s = to_utc_naive(datetime.combine(d, DAY_START))
        e = to_utc_naive(datetime.combine(d, DAY_END))
        machines = self.env['maintenance.equipment'].search([('is_dharti_machine', '=', True), ('dharti_is_tool', '=', False)],
                                                           order='dharti_kind_id, name')
        allocs = self.env['dharti.allocation'].search([('equipment_id', 'in', machines.ids), ('active', '=', True),
                                                       ('start_dt', '<', e), ('end_dt', '>', s)])
        span = (e - s).total_seconds()
        by_m = defaultdict(list)
        for a in allocs:
            b = a.booking_id
            a0, a1 = max(a.start_dt, s), min(a.end_dt, e)
            travel_end = min(a.start_dt + timedelta(minutes=a.travel_minutes), e)
            by_m[a.equipment_id.id].append({
                'booking_id': b.id, 'ref': b.name, 'farmer': b.farmer_id.name, 'village': b.village_id.name,
                'service': b.service_id.name, 'state': b.state, 'operator': b.operator_id.name or '',
                'left': round((a0 - s).total_seconds() / span * 100, 3),
                'width': round((a1 - a0).total_seconds() / span * 100, 3),
                'travel': round(max((travel_end - a0).total_seconds(), 0) / max((a1 - a0).total_seconds(), 1) * 100, 2),
                'start': to_ist(a.start_dt + timedelta(minutes=a.travel_minutes)).strftime('%H:%M'),
                'end': to_ist(a.end_dt).strftime('%H:%M'),
            })
        now = datetime.utcnow()
        return {
            'day': d.isoformat(),
            'label': d.strftime('%a %d %b'),
            'now': round((now - s).total_seconds() / span * 100, 2) if s <= now <= e else None,
            'hours': list(range(DAY_START.hour, DAY_END.hour + 1)),
            'rows': [{'id': m.id, 'name': m.name, 'kind': m.dharti_kind_id.name, 'status': m.dharti_status,
                      'blocks': by_m.get(m.id, [])} for m in machines],
            'queue': [{'id': b.id, 'ref': b.name, 'farmer': b.farmer_id.name, 'village': b.village_id.name,
                       'service': b.service_id.name, 'pos': b.queue_position, 'rain': b.waiting_for_rain}
                      for b in self.env['dharti.booking'].search([('state', '=', 'request')], limit=40)],
        }
