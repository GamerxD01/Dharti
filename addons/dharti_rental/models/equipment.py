from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'

    is_dharti_machine = fields.Boolean('Rental machine', index=True)
    dharti_kind_id = fields.Many2one('dharti.machine.kind', 'Kind', index=True)
    dharti_is_tool = fields.Boolean(related='dharti_kind_id.is_tool', store=True)
    dharti_registration = fields.Char('Registration no.')
    dharti_base_village_id = fields.Many2one('dharti.village', 'Parked at')
    dharti_status = fields.Selection([('ready', 'Ready'), ('down', 'Broken down'), ('service', 'In service')],
                                     default='ready', required=True, tracking=True)
    # Engine hours come only from operator hour-meter readings and service entries.
    dharti_engine_hours = fields.Float('Engine hours', digits=(10, 1), tracking=True)
    dharti_service_interval = fields.Float('Service every (engine h)', digits=(8, 1))
    dharti_last_service_hours = fields.Float('Engine hours at last service', digits=(10, 1))
    dharti_hours_to_service = fields.Float(compute='_compute_service_due', store=True, digits=(10, 1))
    dharti_service_due = fields.Boolean(compute='_compute_service_due', store=True)
    dharti_cost_price = fields.Monetary('Purchase cost', currency_field='dharti_currency_id')
    dharti_currency_id = fields.Many2one(related='company_id.currency_id')
    dharti_emi = fields.Monetary('Loan EMI per month', currency_field='dharti_currency_id', tracking=True)
    dharti_emi_day = fields.Integer('EMI due on day', default=10, help="Day of the month the bank takes the EMI.")
    dharti_loan_end = fields.Date('Loan ends')

    def _dharti_next_emi(self, today):
        """Next EMI date on or after today, or False when there is no running loan."""
        self.ensure_one()
        if not self.dharti_emi or (self.dharti_loan_end and self.dharti_loan_end < today):
            return False
        day = min(max(self.dharti_emi_day or 1, 1), 28)
        due = today.replace(day=day)
        if due < today:
            due = (due.replace(day=1) + timedelta(days=32)).replace(day=day)
        return due if not self.dharti_loan_end or due <= self.dharti_loan_end else False
    dharti_diesel_ids = fields.One2many('dharti.diesel', 'equipment_id')
    dharti_loan_ids = fields.One2many('dharti.tool.loan', 'equipment_id')
    dharti_current_loan_id = fields.Many2one('dharti.tool.loan', compute='_compute_current_loan')

    @api.depends('dharti_engine_hours', 'dharti_service_interval', 'dharti_last_service_hours')
    def _compute_service_due(self):
        for e in self:
            if e.dharti_service_interval:
                left = e.dharti_last_service_hours + e.dharti_service_interval - e.dharti_engine_hours
                e.dharti_hours_to_service = left
                e.dharti_service_due = left <= 0
            else:
                e.dharti_hours_to_service = 0
                e.dharti_service_due = False

    def _compute_current_loan(self):
        for e in self:
            e.dharti_current_loan_id = e.dharti_loan_ids.filtered(lambda l: l.state == 'out')[:1]

    def _dharti_record_hours(self, reading):
        """Accept an hour-meter reading; never move the meter backwards."""
        for e in self:
            if reading and reading > e.dharti_engine_hours:
                e.dharti_engine_hours = reading
            e._dharti_open_service_request_if_due()

    def _dharti_open_service_request_if_due(self):
        Request = self.env['maintenance.request']
        for e in self.filtered(lambda x: x.dharti_service_interval):
            # Raise the request 10 engine hours early so it can be planned between jobs.
            if e.dharti_hours_to_service <= 10:
                open_req = Request.search_count([('equipment_id', '=', e.id), ('maintenance_type', '=', 'preventive'),
                                                 ('stage_id.done', '=', False)])
                if not open_req:
                    Request.create({
                        'name': _("%(m)s: service at %(h)s engine hours",
                                  m=e.name, h=e.dharti_last_service_hours + e.dharti_service_interval),
                        'equipment_id': e.id,
                        'maintenance_type': 'preventive',
                        'priority': '2' if e.dharti_service_due else '1',
                        'schedule_date': fields.Datetime.now(),
                    })

    def action_dharti_breakdown(self):
        """Machine stopped: open an urgent repair, alert the mechanic and the farmers waiting on it."""
        self.ensure_one()
        if self.dharti_status == 'down':
            raise UserError(_("%s is already marked as broken down.", self.name))
        return {
            'type': 'ir.actions.act_window', 'name': _("Report breakdown"),
            'res_model': 'dharti.breakdown.wizard', 'view_mode': 'form',
            'target': 'new', 'context': {'default_equipment_id': self.id},
        }

    def action_dharti_back_in_service(self):
        for e in self:
            e.dharti_status = 'ready'
            # close the open repair for it, so the repairs list matches what the owner sees
            open_reqs = self.env['maintenance.request'].search([('equipment_id', '=', e.id), ('stage_id.done', '=', False),
                                                                ('maintenance_type', '=', 'corrective')])
            done = self.env['maintenance.stage'].search([('done', '=', True)], limit=1)
            if done:
                open_reqs.write({'stage_id': done.id})
            e.message_post(body=_("Back in service."))

    def action_dharti_serviced(self):
        """Service done: the next one is counted from the hour meter now."""
        for e in self:
            e.write({'dharti_last_service_hours': e.dharti_engine_hours, 'dharti_status': 'ready'})
            e.message_post(body=_("Serviced at %s engine hours.", e.dharti_engine_hours))

    @api.model
    def _cron_service_due(self):
        self.search([('is_dharti_machine', '=', True), ('dharti_service_interval', '>', 0)])._dharti_open_service_request_if_due()


class MaintenanceRequest(models.Model):
    _inherit = 'maintenance.request'

    dharti_service_hours = fields.Float('Engine hours at service', digits=(10, 1))

    def write(self, vals):
        res = super().write(vals)
        if 'stage_id' in vals:
            for r in self.filtered(lambda x: x.stage_id.done and x.equipment_id.is_dharti_machine):
                eq = r.equipment_id
                if r.maintenance_type == 'preventive':
                    hours = r.dharti_service_hours or eq.dharti_engine_hours
                    eq.write({'dharti_last_service_hours': hours})
                if eq.dharti_status in ('down', 'service'):
                    eq.dharti_status = 'ready'
        return res


class DhartiDiesel(models.Model):
    _name = 'dharti.diesel'
    _description = 'Diesel fill'
    _order = 'filled_at desc'

    equipment_id = fields.Many2one('maintenance.equipment', required=True, domain=[('is_dharti_machine', '=', True)])
    booking_id = fields.Many2one('dharti.booking', 'Job', index=True)
    filled_at = fields.Datetime(required=True, default=fields.Datetime.now)
    litres = fields.Float(required=True, digits=(8, 2))
    price_per_litre = fields.Float(digits=(8, 2))
    amount = fields.Float(compute='_compute_amount', store=True, digits=(10, 2))
    hour_meter = fields.Float('Hour meter at fill', digits=(10, 1))
    filled_by_id = fields.Many2one('hr.employee', 'Filled by')
    receipt = fields.Binary(attachment=True)
    client_ref = fields.Char(index=True, copy=False, help="Id from the phone, so an offline fill is saved only once.")

    _client_ref_uniq = models.Constraint('UNIQUE (client_ref)', 'This diesel fill was already saved.')
    _litres_positive = models.Constraint('CHECK (litres > 0)', 'Litres must be more than zero.')

    @api.depends('litres', 'price_per_litre')
    def _compute_amount(self):
        for d in self:
            d.amount = d.litres * d.price_per_litre
