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
                emis.append({'id': m.id, 'name': m.name, 'date': due.isoformat(), 'days': (due - today).days,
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
