import logging
import math
import random
from datetime import datetime, timedelta, time

import pytz
import requests

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

IST = pytz.timezone('Asia/Kolkata')
DAY_START = time(6, 0)
DAY_END = time(19, 0)
STEP = timedelta(minutes=30)
OSRM_URL = "https://router.project-osrm.org/route/v1/driving/{a};{b}"
TRACTOR_KMPH = 20.0  # used only when road routing is unreachable

STATES = [
    ('request', 'Requested'),
    ('scheduled', 'Scheduled'),
    ('in_progress', 'In field'),
    ('done', 'Done, awaiting bill'),
    ('billed', 'Billed'),
    ('cancelled', 'Cancelled'),
]
CHANNELS = [
    ('call', 'Phone call'), ('missed_call', 'Missed call'), ('whatsapp', 'WhatsApp'),
    ('voice_note', 'WhatsApp voice note'), ('voice_call', 'Called and spoke'), ('sms', 'SMS'), ('walk_in', 'Walk-in'),
    ('group', 'Group booking'), ('auto', 'Follow-up suggestion'),
]


def to_utc_naive(local_dt):
    return IST.localize(local_dt).astimezone(pytz.utc).replace(tzinfo=None)


def to_ist(utc_naive):
    return pytz.utc.localize(utc_naive).astimezone(IST)


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


class DhartiAllocation(models.Model):
    """One row per machine or operator reserved by a booking, including drive time.

    The database refuses two overlapping rows for the same machine or the same operator,
    so a machine can never be promised to two farmers even if two staff click at once.
    """
    _name = 'dharti.allocation'
    _description = 'Machine / operator reservation'
    _order = 'start_dt'

    booking_id = fields.Many2one('dharti.booking', required=True, ondelete='cascade', index=True)
    equipment_id = fields.Many2one('maintenance.equipment', index=True)
    employee_id = fields.Many2one('hr.employee', index=True)
    start_dt = fields.Datetime(required=True)
    end_dt = fields.Datetime(required=True)
    travel_minutes = fields.Integer()
    active = fields.Boolean(default=True)

    _valid_range = models.Constraint('CHECK (end_dt > start_dt)', 'A reservation must end after it starts.')
    _one_resource = models.Constraint(
        'CHECK ((equipment_id IS NULL) <> (employee_id IS NULL))',
        'A reservation holds either one machine or one operator.')
    _no_machine_overlap = models.Constraint(
        """EXCLUDE USING gist (equipment_id WITH =, tsrange(start_dt, end_dt, '[)') WITH &&)
           WHERE (active AND equipment_id IS NOT NULL)""",
        'This machine is already promised to another farmer for part of that time.')
    _no_operator_overlap = models.Constraint(
        """EXCLUDE USING gist (employee_id WITH =, tsrange(start_dt, end_dt, '[)') WITH &&)
           WHERE (active AND employee_id IS NOT NULL)""",
        'This operator is already on another job for part of that time.')


class DhartiBooking(models.Model):
    _name = 'dharti.booking'
    _description = 'Machine booking and field job'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'queue_priority desc, request_at, id'

    name = fields.Char(default=lambda self: _('New'), readonly=True, copy=False)
    state = fields.Selection(STATES, default='request', required=True, tracking=True, index=True, group_expand=True)
    channel = fields.Selection(CHANNELS, default='call', required=True)
    request_at = fields.Datetime('Asked on', default=fields.Datetime.now, required=True, readonly=True,
                                 help="Queue order is by this time. It is set once and never edited.")
    inbound_id = fields.Many2one('dharti.message', 'From message', readonly=True)

    farmer_id = fields.Many2one('res.partner', required=True, domain=[('is_farmer', '=', True)], tracking=True)
    farmer_phone = fields.Char(related='farmer_id.phone')
    group_id = fields.Many2one('dharti.farmer.group', tracking=True)
    parent_id = fields.Many2one('dharti.booking', 'Group booking', index=True)
    child_ids = fields.One2many('dharti.booking', 'parent_id', 'Family bookings')
    field_id = fields.Many2one('dharti.field', required=True, domain="[('farmer_id', '=', farmer_id)]", tracking=True)
    village_id = fields.Many2one(related='field_id.village_id', store=True, index=True)
    field_acres = fields.Float(related='field_id.area_acres')
    crop = fields.Selection(related='field_id.crop', readonly=False)
    service_id = fields.Many2one('product.product', required=True, tracking=True,
                                 domain=[('is_dharti_service', '=', True)])
    service_unit = fields.Selection(related='service_id.dharti_unit')
    service_needs_operator = fields.Boolean(related='service_id.dharti_needs_operator')
    needed_from = fields.Date('Needed from', required=True, default=fields.Date.context_today)
    farmer_note = fields.Text('What the farmer said')

    # Fair queue
    queue_priority = fields.Integer(default=0, readonly=True, tracking=True)
    queue_reason = fields.Char('Moved up because', readonly=True, tracking=True)
    queue_position = fields.Integer(compute='_compute_queue_position')
    waiting_for_rain = fields.Boolean(compute='_compute_waiting_for_rain')

    # Plan
    planned_hours = fields.Float('Planned hours', digits=(6, 2))
    start_dt = fields.Datetime('Starts', tracking=True)
    end_dt = fields.Datetime('Ends', tracking=True)
    travel_minutes = fields.Integer('Drive before job (min)', readonly=True)
    travel_source = fields.Selection([('osrm', 'Road route'), ('straight', 'Straight-line estimate')], readonly=True)
    equipment_ids = fields.Many2many('maintenance.equipment', string='Machines', tracking=True,
                                     domain=[('is_dharti_machine', '=', True), ('dharti_is_tool', '=', False)])
    operator_id = fields.Many2one('hr.employee', domain=[('is_dharti_operator', '=', True)], tracking=True)
    operator_pref_id = fields.Many2one('hr.employee', 'Send this operator', tracking=True,
                                       domain=[('is_dharti_operator', '=', True)],
                                       help="Leave empty to send the first free operator who can run this machine. "
                                            "Pick one to send only them: the date is the first time they are free.")
    allocation_ids = fields.One2many('dharti.allocation', 'booking_id')

    # Field record (filled by the operator on the phone)
    job_started_at = fields.Datetime(readonly=True)
    operator_accepted_at = fields.Datetime('Operator accepted', readonly=True, tracking=True, copy=False,
                                           help="When the operator said yes to this job on their phone.")
    job_ended_at = fields.Datetime(readonly=True)
    hour_meter_start = fields.Float(digits=(10, 1), tracking=True)
    hour_meter_end = fields.Float(digits=(10, 1), tracking=True)
    meter_start_photo = fields.Binary(attachment=True)
    meter_end_photo = fields.Binary(attachment=True)
    field_photo = fields.Binary('Finished field photo', attachment=True)
    area_done_acres = fields.Float('Area covered (acres)', digits=(8, 2), tracking=True)
    gps_acres = fields.Float('GPS boundary (acres)', digits=(8, 2), readonly=True)
    idle_minutes = fields.Integer('Stuck / idle minutes', tracking=True)
    idle_reason = fields.Char()
    idle_billable = fields.Boolean('Bill idle time', tracking=True,
                                   help="Off by default: time stuck in the field is not charged unless the owner decides.")
    farmer_confirmed_at = fields.Datetime(readonly=True, tracking=True)
    farmer_confirm_method = fields.Selection([('otp', 'OTP to farmer phone'), ('signature', 'Signed on operator phone'),
                                              ('office', 'Told the office by phone')],
                                             readonly=True)
    farmer_signature = fields.Binary(attachment=True, readonly=True)
    confirm_otp = fields.Char(groups='base.group_system', copy=False)
    confirm_otp_expiry = fields.Datetime(groups='base.group_system', copy=False)
    diesel_ids = fields.One2many('dharti.diesel', 'booking_id')

    billable_qty = fields.Float(compute='_compute_billable', store=True, digits=(8, 2))
    unit_price = fields.Float(compute='_compute_billable', store=True, digits=(10, 2))
    amount = fields.Float('Amount (₹)', compute='_compute_billable', store=True, digits=(10, 2))
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    payment_state = fields.Selection(related='invoice_id.payment_state')
    pay_by = fields.Date('Farmer will pay by', help="e.g. after the crop is sold at the mandi")
    operator_hours = fields.Float('Operator hours', compute='_compute_operator_pay', store=True, digits=(8, 2))
    operator_pay = fields.Float(compute='_compute_operator_pay', store=True, digits=(10, 2),
                                help="Job hours × the operator's rate when the job was recorded; later rate changes do not rewrite it.")
    operator_paid_on = fields.Date('Operator paid on', copy=False, tracking=True)
    follow_up_of_id = fields.Many2one('dharti.booking', 'Suggested after', readonly=True)

    _hour_meter_order = models.Constraint(
        'CHECK (hour_meter_end = 0 OR hour_meter_end >= hour_meter_start)',
        'End hour meter reading cannot be lower than the start reading.')

    # ------------------------------------------------------------------ computes
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('dharti.booking') or _('New')
            if vals.get('farmer_id') and not vals.get('group_id'):
                farmer = self.env['res.partner'].browse(vals['farmer_id'])
                vals['group_id'] = farmer.dharti_group_id.id
        records = super().create(vals_list)
        for b in records:
            if not b.planned_hours:
                b.planned_hours = b._estimate_hours()
        return records

    def _compute_queue_position(self):
        for b in self:
            if b.state != 'request':
                b.queue_position = 0
                continue
            ahead = self.search_count([
                ('state', '=', 'request'), ('service_id', '=', b.service_id.id), ('id', '!=', b.id),
                '|', ('queue_priority', '>', b.queue_priority),
                '&', ('queue_priority', '=', b.queue_priority),
                '|', ('request_at', '<', b.request_at), '&', ('request_at', '=', b.request_at), ('id', '<', b.id)])
            b.queue_position = ahead + 1

    @api.depends('service_id', 'village_id.sowing_open')
    def _compute_waiting_for_rain(self):
        for b in self:
            b.waiting_for_rain = bool(b.service_id.dharti_wait_for_rain and b.village_id and not b.village_id.sowing_open)

    @api.depends('hour_meter_start', 'hour_meter_end', 'idle_minutes', 'idle_billable', 'area_done_acres',
                 'service_id', 'group_id.discount_pct', 'job_started_at', 'job_ended_at')
    def _compute_billable(self):
        for b in self:
            unit = b.service_id.dharti_unit
            qty = 0.0
            if unit == 'hour':
                run = max(b.hour_meter_end - b.hour_meter_start, 0.0) if b.hour_meter_end else 0.0
                if not b.idle_billable:
                    run = max(run - (b.idle_minutes or 0) / 60.0, 0.0)
                qty = run
            elif unit == 'acre':
                qty = b.area_done_acres
            elif unit == 'day' and b.job_started_at and b.job_ended_at:
                qty = max(math.ceil((b.job_ended_at - b.job_started_at).total_seconds() / 86400.0), 1)
            price = b.service_id.lst_price * (1 - (b.group_id.discount_pct or 0) / 100.0)
            b.billable_qty = round(qty, 2)
            b.unit_price = round(price, 2)
            b.amount = round(qty * price, 2)

    @api.depends('operator_id', 'job_started_at', 'job_ended_at')
    def _compute_operator_pay(self):
        for b in self:
            hours = 0.0
            if b.job_started_at and b.job_ended_at:
                hours = (b.job_ended_at - b.job_started_at).total_seconds() / 3600.0
            b.operator_hours = round(hours, 2)
            b.operator_pay = round(hours * (b.operator_id.dharti_hourly_rate or 0.0), 2)

    def action_mark_operator_paid(self):
        todo = self.filtered(lambda b: b.operator_pay and not b.operator_paid_on)
        todo.write({'operator_paid_on': fields.Date.context_today(self)})
        for op in todo.operator_id:
            jobs = todo.filtered(lambda b: b.operator_id == op)
            op.message_post(body=_("Paid ₹%(a)s for %(h)s job hours (%(n)s jobs).", a=round(sum(jobs.mapped('operator_pay')), 2),
                                   h=round(sum(jobs.mapped('operator_hours')), 2), n=len(jobs)))

    def _estimate_hours(self):
        self.ensure_one()
        per_acre = self.service_id.dharti_hours_per_acre
        if per_acre and self.field_id.area_acres:
            return round(self.field_id.area_acres * per_acre, 2)
        return 0.0

    @api.onchange('field_id', 'service_id')
    def _onchange_plan(self):
        if not self.planned_hours or self.state == 'request':
            est = self._estimate_hours()
            if est:
                self.planned_hours = est

    # ------------------------------------------------------------------ travel
    def _job_point(self):
        f = self.field_id
        if f.latitude and f.longitude:
            return f.latitude, f.longitude
        v = f.village_id
        return (v.latitude, v.longitude) if v.latitude and v.longitude else None

    def _previous_point(self, equipment, before_dt):
        prev = self.env['dharti.allocation'].search([
            ('equipment_id', '=', equipment.id), ('active', '=', True),
            ('end_dt', '<=', before_dt), ('booking_id', '!=', self.id)], order='end_dt desc', limit=1)
        if prev and prev.booking_id._job_point():
            return prev.booking_id._job_point()
        v = equipment.dharti_base_village_id
        return (v.latitude, v.longitude) if v and v.latitude and v.longitude else None

    @api.model
    def _drive_minutes(self, a, b):
        if not a or not b:
            return 0, 'straight'
        try:
            url = OSRM_URL.format(a=f"{a[1]},{a[0]}", b=f"{b[1]},{b[0]}")
            r = requests.get(url, params={'overview': 'false'}, timeout=8)
            r.raise_for_status()
            secs = r.json()['routes'][0]['duration']
            # OSRM times are for cars; a tractor on village roads is roughly half as fast.
            return int(math.ceil(secs * 2.0 / 60.0)), 'osrm'
        except Exception as e:
            _logger.info("OSRM unreachable, using straight-line estimate: %s", e)
            km = haversine_km(a[0], a[1], b[0], b[1]) * 1.3
            return int(math.ceil(km / TRACTOR_KMPH * 60)), 'straight'

    # ------------------------------------------------------------------ scheduling
    def _busy(self, domain):
        return [(a.start_dt, a.end_dt) for a in self.env['dharti.allocation'].search(
            domain + [('active', '=', True), ('booking_id', '!=', self.id)])]

    @staticmethod
    def _free(busy, start, end):
        return all(end <= s or start >= e for s, e in busy)

    def _candidate_machines(self, kind):
        return self.env['maintenance.equipment'].search([
            ('is_dharti_machine', '=', True), ('dharti_kind_id', '=', kind.id), ('dharti_status', 'in', ('ready', 'working'))])

    def _candidate_operators(self):
        kinds = self.service_id.dharti_kind_ids
        ops = self.env['hr.employee'].search([('is_dharti_operator', '=', True)])
        able = ops.filtered(lambda o: not o.dharti_kind_ids or kinds <= o.dharti_kind_ids)
        if self.operator_pref_id:
            if self.operator_pref_id not in able:
                raise UserError(_("%(o)s is not set up to run %(s)s. Pick another operator, or add the machine "
                                  "under Setup → Operators.", o=self.operator_pref_id.name, s=self.service_id.name))
            return self.operator_pref_id
        return able

    @api.model
    def operators_for(self, booking_id):
        """Operators who can run this request's machines, for the owner's pick list."""
        b = self.browse(booking_id)
        kinds = b.service_id.dharti_kind_ids
        ops = self.env['hr.employee'].search([('is_dharti_operator', '=', True)], order='name')
        return [{'id': o.id, 'name': o.name} for o in ops if not o.dharti_kind_ids or kinds <= o.dharti_kind_ids]

    def _find_slot(self, horizon_days=14):
        """Earliest start inside working hours where every needed machine kind and an operator are free,
        counting the drive from wherever each machine was before."""
        self.ensure_one()
        if not self.service_id.dharti_kind_ids:
            raise UserError(_("Service %s has no machine kinds set.", self.service_id.name))
        hours = self.planned_hours or self._estimate_hours()
        if not hours:
            raise UserError(_("Enter planned hours (or set hours per acre on the service) before scheduling."))
        duration = timedelta(hours=hours)
        machines_by_kind = {k: self._candidate_machines(k) for k in self.service_id.dharti_kind_ids}
        for k, ms in machines_by_kind.items():
            if not ms:
                raise UserError(_("No %s is ready right now.", k.name))
        operators = self._candidate_operators() if self.service_id.dharti_needs_operator else self.env['hr.employee']
        if self.service_id.dharti_needs_operator and not operators:
            raise UserError(_("No operator can run this service."))

        busy_m = {m.id: self._busy([('equipment_id', '=', m.id)]) for ms in machines_by_kind.values() for m in ms}
        busy_o = {o.id: self._busy([('employee_id', '=', o.id)]) for o in operators}
        point = self._job_point()
        now_ist = datetime.now(IST).replace(tzinfo=None)
        first_day = max(self.needed_from, now_ist.date())
        travel_cache = {}

        for d in range(horizon_days):
            day = first_day + timedelta(days=d)
            t = datetime.combine(day, DAY_START)
            if day == now_ist.date():
                t = max(t, (now_ist + timedelta(minutes=60 - now_ist.minute % 30)).replace(second=0, microsecond=0))
            last = datetime.combine(day, DAY_END) - duration
            while t <= last:
                start = to_utc_naive(t)
                end = start + duration
                pick, travel_max = [], 0
                for kind, ms in machines_by_kind.items():
                    chosen = None
                    for m in ms:
                        key = (m.id, start)
                        if key not in travel_cache:
                            travel_cache[key] = self._drive_minutes(self._previous_point(m, start), point)
                        mins, _src = travel_cache[key]
                        if self._free(busy_m[m.id], start - timedelta(minutes=mins), end):
                            chosen = (m, mins, _src)
                            break
                    if not chosen:
                        break
                    pick.append(chosen)
                    travel_max = max(travel_max, chosen[1])
                if len(pick) == len(machines_by_kind):
                    op = None
                    if operators:
                        win_start = start - timedelta(minutes=travel_max)
                        for o in operators:
                            if self._free(busy_o[o.id], win_start, end) and not o._dharti_on_leave(win_start, end):
                                op = o
                                break
                        if not op:
                            t += STEP
                            continue
                    return {'start': start, 'end': end, 'machines': pick, 'operator': op,
                            'travel': travel_max, 'source': 'osrm' if any(p[2] == 'osrm' for p in pick) else 'straight'}
                t += STEP
        if self.operator_pref_id:
            raise UserError(_("%(o)s has no free time in the next %(d)s days. Pick another operator or leave it empty.",
                              o=self.operator_pref_id.name, d=horizon_days))
        raise UserError(_("No free slot in the next %s days for this service.", horizon_days))

    def action_schedule(self):
        for b in self:
            if b.state != 'request':
                raise UserError(_("Only requests can be scheduled."))
            if b.waiting_for_rain:
                raise UserError(_("%(v)s has had %(mm)s mm of %(t)s mm rain needed for sowing. "
                                  "Requests wait in the queue until then.",
                                  v=b.village_id.name, mm=b.village_id.season_rain_mm, t=b.village_id.rain_threshold_mm))
            ahead = self.search([('state', '=', 'request'), ('service_id', '=', b.service_id.id), ('id', '!=', b.id)])
            ahead = ahead.filtered(lambda x: (x.queue_priority, -x.request_at.timestamp(), -x.id) >
                                   (b.queue_priority, -b.request_at.timestamp(), -b.id) and not x.waiting_for_rain)
            if ahead and not self.env.context.get('dharti_skip_queue_check'):
                raise UserError(_("%(n)s earlier request(s) for this service are still waiting (first: %(f)s). "
                                  "Schedule them first, or move this one up with a reason.",
                                  n=len(ahead), f=ahead[0].name))
            slot = b._find_slot()
            b._reserve(slot)
            b._send_farmer('scheduled')
            if b.operator_id:
                self.env['dharti.message']._send_operator(b.operator_id, 'op_assigned', b)
        return True

    def _reserve(self, slot):
        self.ensure_one()
        travel = slot['travel']
        rows = [{'booking_id': self.id, 'equipment_id': m.id, 'travel_minutes': mins,
                 'start_dt': slot['start'] - timedelta(minutes=mins), 'end_dt': slot['end']}
                for m, mins, _src in slot['machines']]
        if slot['operator']:
            rows.append({'booking_id': self.id, 'employee_id': slot['operator'].id, 'travel_minutes': travel,
                         'start_dt': slot['start'] - timedelta(minutes=travel), 'end_dt': slot['end']})
        self.allocation_ids.unlink()
        self.env['dharti.allocation'].create(rows)  # the EXCLUDE constraints are the final word
        self.write({
            'state': 'scheduled', 'start_dt': slot['start'], 'end_dt': slot['end'],
            'equipment_ids': [(6, 0, [m.id for m, _a, _b in slot['machines']])],
            'operator_id': slot['operator'].id if slot['operator'] else False,
            'travel_minutes': travel, 'travel_source': slot['source'],
        })

    @api.constrains('start_dt', 'end_dt')
    def _check_dates(self):
        for b in self:
            if b.start_dt and b.end_dt and b.end_dt <= b.start_dt:
                raise ValidationError(_("A job must end after it starts."))

    def action_hand_over_tool(self):
        """Small tools are not scheduled with an operator: the farmer collects one against a deposit."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _("Hand over the tool"), 'res_model': 'dharti.tool.loan',
            'view_mode': 'form', 'views': [[False, 'form']], 'target': 'current',
            'context': {'default_farmer_id': self.farmer_id.id, 'default_service_id': self.service_id.id,
                        'default_booking_id': self.id, 'default_deposit': 1000.0},
        }

    def _job_entry(self, mode):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'dharti.job.entry', 'view_mode': 'form',
                'views': [[False, 'form']], 'target': 'new',
                'name': _("Start the job") if mode == 'start' else _("Finish the job"),
                'context': {'default_booking_id': self.id, 'default_mode': mode}}

    def action_job_start_entry(self):
        return self._job_entry('start')

    def action_job_finish_entry(self):
        return self._job_entry('finish')

    def action_office_confirm(self):
        """The farmer agreed to the recorded work over the phone with the office."""
        for b in self:
            if b.state != 'in_progress' or not b.job_ended_at:
                raise UserError(_("Finish the job record first (%s).", b.name))
            b.with_context(dharti_office_entry=True).job_confirm()
        return True

    def action_unschedule(self):
        for b in self.filtered(lambda x: x.state == 'scheduled'):
            b.allocation_ids.unlink()
            b.write({'state': 'request', 'start_dt': False, 'end_dt': False, 'operator_id': False,
                     'equipment_ids': [(5, 0, 0)]})
            b.message_post(body=_("Moved back to the queue. Original place in line is kept."))

    def action_cancel(self):
        for b in self:
            if b.state in ('in_progress', 'done', 'billed'):
                raise UserError(_("A job that has started cannot be cancelled."))
            b.allocation_ids.unlink()
            b.state = 'cancelled'
            b._send_farmer('cancelled')

    def action_open_queue_override(self):
        return {'type': 'ir.actions.act_window', 'res_model': 'dharti.queue.override', 'view_mode': 'form',
                'target': 'new', 'context': {'default_booking_id': self.id}}

    # ------------------------------------------------------------------ field job
    def job_accept(self):
        """The operator says yes to a scheduled job; the office sees it on the job, Home and the board."""
        for b in self:
            if b.state != 'scheduled':
                raise UserError(_("Job %s is not scheduled.", b.name))
            if not b.operator_accepted_at:
                b.operator_accepted_at = fields.Datetime.now()
                b.message_post(body=_("Accepted by %s.", b.operator_id.name or self.env.user.name))
                b._send_farmer('op_accepted')  # call + SMS: who is coming, when, and their number
        return True

    def action_job_accept(self):
        self.check_access('write')
        return self.sudo().job_accept()

    def job_start(self, hour_meter, photo=None):
        self.ensure_one()
        if self.state != 'scheduled':
            raise UserError(_("Job %s is not scheduled.", self.name))
        meter = max(self.equipment_ids.mapped('dharti_engine_hours') or [0])
        if hour_meter is None or hour_meter < 0:
            raise ValidationError(_("Enter the hour meter reading."))
        vals = {'state': 'in_progress', 'job_started_at': fields.Datetime.now(), 'hour_meter_start': hour_meter}
        if photo:
            vals['meter_start_photo'] = photo
        self.write(vals)
        self.equipment_ids._dharti_job_started(self)
        if hour_meter + 0.05 < meter:
            self.message_post(body=_("Start reading %(r)s is below the last recorded engine hours %(m)s.",
                                     r=hour_meter, m=meter))
        return True

    def job_finish(self, vals):
        self.ensure_one()
        if self.state != 'in_progress':
            raise UserError(_("Job %s has not started.", self.name))
        end = vals.get('hour_meter_end')
        if not end or end < self.hour_meter_start:
            raise ValidationError(_("End reading must be at least the start reading (%s).", self.hour_meter_start))
        unit = self.service_id.dharti_unit
        area = vals.get('area_done_acres') or 0.0
        if unit == 'acre' and area <= 0:
            raise ValidationError(_("Enter the area covered."))
        if not vals.get('field_photo') and not self.env.context.get('dharti_office_entry'):
            raise ValidationError(_("A photo of the finished field is required."))
        write = {k: vals[k] for k in ('hour_meter_end', 'area_done_acres', 'idle_minutes', 'idle_reason',
                                      'meter_end_photo', 'field_photo', 'gps_acres') if k in vals}
        write['job_ended_at'] = fields.Datetime.now()
        self.write(write)
        if vals.get('boundary_geojson') and vals.get('gps_acres'):
            self.field_id.write({'boundary_geojson': vals['boundary_geojson'], 'measured_acres': vals['gps_acres']})
        self.equipment_ids._dharti_record_hours(end)
        self.equipment_ids._dharti_job_ended()
        return True

    def job_request_otp(self):
        self.ensure_one()
        if not self.job_ended_at:
            raise UserError(_("Finish the job record first."))
        code = f"{random.SystemRandom().randint(0, 9999):04d}"
        self.sudo().write({'confirm_otp': code,
                           'confirm_otp_expiry': fields.Datetime.now() + timedelta(minutes=15)})
        sent = self._send_farmer('otp', extra={'otp': code})
        return bool(sent)

    def job_confirm(self, otp=None, signature=None):
        self.ensure_one()
        me = self.sudo()
        if otp:
            if not me.confirm_otp or me.confirm_otp != str(otp).strip() or me.confirm_otp_expiry < fields.Datetime.now():
                raise ValidationError(_("Wrong or expired code."))
            method = 'otp'
        elif signature:
            method = 'signature'
        elif self.env.context.get('dharti_office_entry'):
            method = 'office'
        else:
            raise ValidationError(_("The farmer must confirm with the code sent to their phone or sign."))
        me.write({'farmer_confirmed_at': fields.Datetime.now(), 'farmer_confirm_method': method,
                  'farmer_signature': signature or False, 'confirm_otp': False, 'state': 'done'})
        now = fields.Datetime.now()
        # Free the rest of the reserved window when a job finishes early.
        self.allocation_ids.filtered(lambda a: a.start_dt < now < a.end_dt).write({'end_dt': now})
        self.message_post(body=_("Farmer confirmed: %(q)s %(u)s, ₹%(a)s.",
                                 q=self.billable_qty, u=dict(self.env['product.template']._fields['dharti_unit'].selection).get(self.service_unit),
                                 a=self.amount))
        self._suggest_follow_up()
        if self._dharti_auto_bill():
            # the farmer agreed to the numbers, so the bill is made now and the farmer gets the
            # amount and the UPI ID by call + SMS (the 'billed' message) instead of a plain 'work done'
            try:
                self.sudo().action_create_invoice()
                return True
            except UserError as e:
                self.message_post(body=_("Bill not made automatically: %s", e))
        self._send_farmer('done')
        return True

    def _dharti_auto_bill(self):
        param = self.env['ir.config_parameter'].sudo().get_param('dharti.bill_by_hand')
        return param != 'True' and not self.env.context.get('dharti_demo_load')

    def _suggest_follow_up(self):
        nxt = self.service_id.dharti_follow_up_id
        if not nxt:
            return
        exists = self.search_count([('field_id', '=', self.field_id.id), ('service_id', '=', nxt.id),
                                    ('state', 'not in', ('cancelled',)), ('follow_up_of_id', '=', self.id)])
        if not exists:
            nb = self.create({'farmer_id': self.farmer_id.id, 'field_id': self.field_id.id, 'service_id': nxt.id,
                              'channel': 'auto', 'follow_up_of_id': self.id,
                              'farmer_note': _("Suggested after %s. Not confirmed by farmer yet.", self.name)})
            nb._send_farmer('follow_up')

    # ------------------------------------------------------------------ billing
    def action_create_invoice(self):
        if len(self) > 1 and not self.env.context.get('dharti_bulk'):
            # many bills at once: in test mode only real farmers' messages reach the test phone, not 15 demo ones
            return self.with_context(dharti_bulk=True).action_create_invoice()
        moves = self.env['account.move']
        for b in self:
            if b.state != 'done':
                raise UserError(_("Bill only after the farmer confirms the job (%s).", b.name))
            if b.billable_qty <= 0:
                raise UserError(_("Nothing billable was recorded on %s.", b.name))
            start = to_ist(b.job_started_at).strftime('%d %b %Y') if b.job_started_at else ''
            detail = [b.service_id.display_name, f"{b.name} · {start} · {b.field_id.display_name}"]
            if b.service_unit == 'hour':
                detail.append(_("Hour meter %(a)s → %(b)s", a=b.hour_meter_start, b=b.hour_meter_end))
                if b.idle_minutes and not b.idle_billable:
                    detail.append(_("%(m)s min stuck not charged (%(r)s)", m=b.idle_minutes, r=b.idle_reason or '-'))
            elif b.service_unit == 'acre':
                detail.append(_("%s acres covered, confirmed by farmer", b.area_done_acres))
            if b.group_id.discount_pct:
                detail.append(_("Group rate: %(g)s, %(d)s%% off", g=b.group_id.name, d=b.group_id.discount_pct))
            move = moves.create({
                'move_type': 'out_invoice',
                'partner_id': b.farmer_id.id,
                'invoice_date': self.env.context.get('dharti_invoice_date') or fields.Date.context_today(b),
                'invoice_date_due': b.pay_by or self.env.context.get('dharti_invoice_date') or fields.Date.context_today(b),
                'dharti_booking_ids': [(4, b.id)],
                'invoice_line_ids': [(0, 0, {
                    'product_id': b.service_id.id,
                    'name': "\n".join(detail),
                    'quantity': b.billable_qty,
                    'price_unit': b.unit_price,
                    'tax_ids': [(6, 0, [])],  # hiring machines for farming carries no GST
                })],
            })
            move.action_post()
            b.write({'invoice_id': move.id, 'state': 'billed'})
            b._send_farmer('billed', extra={'amount': f"{move.amount_total:.0f}", 'invoice': move.name})
            moves |= move
        if len(moves) == 1:
            return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': moves.id, 'view_mode': 'form'}
        return True

    # ------------------------------------------------------------------ messaging
    def _send_farmer(self, key, extra=None):
        self.ensure_one()
        return self.env['dharti.message']._send_template(self.farmer_id, key, booking=self, extra=extra or {})


class DhartiQueueOverride(models.TransientModel):
    _name = 'dharti.queue.override'
    _description = 'Move a request up the queue, with a recorded reason'

    booking_id = fields.Many2one('dharti.booking', required=True)
    reason = fields.Char(required=True)

    def action_apply(self):
        if len(self.reason.strip()) < 10:
            raise ValidationError(_("Write a real reason (at least 10 characters). It is shown on the public queue."))
        b = self.booking_id
        b.write({'queue_priority': b.queue_priority + 1, 'queue_reason': self.reason.strip()})
        b.message_post(body=_("Moved up the queue by %(u)s: %(r)s", u=self.env.user.name, r=self.reason))
        return True
