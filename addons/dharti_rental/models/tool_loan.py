from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

CONDITION = [('good', 'Good'), ('worn', 'Worn but working'), ('damaged', 'Damaged'), ('missing_parts', 'Parts missing')]


class DhartiToolLoan(models.Model):
    _name = 'dharti.tool.loan'
    _description = 'Small tool lent against a deposit'
    _inherit = ['mail.thread']
    _order = 'state, due_date, id desc'

    name = fields.Char(default=lambda self: _('New'), readonly=True, copy=False)
    state = fields.Selection([('out', 'With farmer'), ('returned', 'Returned'), ('settled', 'Settled')],
                             default='out', required=True, tracking=True, index=True)
    equipment_id = fields.Many2one('maintenance.equipment', 'Tool', required=True, index=True,
                                   domain=[('is_dharti_machine', '=', True), ('dharti_is_tool', '=', True)])
    farmer_id = fields.Many2one('res.partner', required=True, domain=[('is_farmer', '=', True)], tracking=True)
    booking_id = fields.Many2one('dharti.booking', 'From request', readonly=True, copy=False,
                                 help="The farmer's request this loan answers. It leaves the waiting list when the tool goes out.")
    farmer_phone = fields.Char(related='farmer_id.phone')
    village_id = fields.Many2one(related='farmer_id.dharti_village_id', store=True)
    service_id = fields.Many2one('product.product', required=True, domain=[('is_dharti_service', '=', True),
                                                                           ('dharti_unit', '=', 'day')],
                                 default=lambda self: self.env.ref('dharti_rental.svc_small_tools', raise_if_not_found=False))
    out_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    days_agreed = fields.Integer(required=True, default=1)
    due_date = fields.Date(compute='_compute_due', store=True)
    condition_out = fields.Selection(CONDITION, required=True, default='good')
    condition_out_note = fields.Char()
    photo_out = fields.Binary(attachment=True)

    returned_at = fields.Datetime(readonly=True, tracking=True)
    condition_in = fields.Selection(CONDITION)
    condition_in_note = fields.Char()
    photo_in = fields.Binary(attachment=True)
    damage_amount = fields.Float(digits=(10, 2), tracking=True)

    daily_rate = fields.Float(compute='_compute_money', digits=(10, 2))
    deposit = fields.Float('Deposit taken', digits=(10, 2), required=True, tracking=True)
    deposit_method = fields.Selection([('cash', 'Cash'), ('upi', 'UPI')], default='cash', required=True)
    late_days = fields.Integer(compute='_compute_money')
    rent_amount = fields.Float(compute='_compute_money', digits=(10, 2))
    late_amount = fields.Float(compute='_compute_money', digits=(10, 2))
    refund_amount = fields.Float(compute='_compute_money', digits=(10, 2))
    extra_damage = fields.Float('Damage above deposit', compute='_compute_money', digits=(10, 2))
    refunded_at = fields.Datetime(readonly=True)
    refund_method = fields.Selection([('cash', 'Cash'), ('upi', 'UPI')])
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    is_late = fields.Boolean(compute='_compute_money', search='_search_is_late')

    _one_holder = models.Constraint(
        "EXCLUDE (equipment_id WITH =) WHERE (state = 'out')",
        'This tool is already with another farmer. Check it in first.')
    _days_positive = models.Constraint('CHECK (days_agreed > 0)', 'Lend for at least one day.')
    _money_positive = models.Constraint('CHECK (deposit >= 0 AND damage_amount >= 0)', 'Amounts cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('dharti.tool.loan') or _('New')
        loans = super().create(vals_list)
        for l in loans:
            if l.equipment_id.dharti_status != 'ready':
                raise ValidationError(_("%s is not ready to lend.", l.equipment_id.name))
            l.env['dharti.message']._send_template(l.farmer_id, 'tool_out', extra={
                'tool': l.equipment_id.name, 'deposit': l.deposit, 'due': l.due_date.strftime('%d-%m-%Y'),
                'rate': l.daily_rate})
            l.equipment_id.sudo().dharti_status = 'lent'
            if l.booking_id.state == 'request':
                l.booking_id.write({'state': 'in_progress'})
                l.booking_id.message_post(body=_("Tool handed over: %s.", l.name))
        return loans

    @api.onchange('service_id')
    def _onchange_service(self):
        if self.service_id and not self.deposit:
            self.deposit = self.service_id.dharti_deposit

    @api.depends('out_at', 'days_agreed')
    def _compute_due(self):
        for l in self:
            l.due_date = (fields.Datetime.context_timestamp(l, l.out_at).date() + timedelta(days=l.days_agreed)
                          if l.out_at else False)

    @api.depends('service_id', 'days_agreed', 'returned_at', 'due_date', 'deposit', 'damage_amount')
    def _compute_money(self):
        today = fields.Date.context_today(self)
        for l in self:
            rate = l.service_id.lst_price
            end = fields.Datetime.context_timestamp(l, l.returned_at).date() if l.returned_at else today
            late = max((end - l.due_date).days, 0) if l.due_date else 0
            l.daily_rate = rate
            l.late_days = late
            l.is_late = l.state == 'out' and late > 0
            l.rent_amount = rate * l.days_agreed
            l.late_amount = rate * late
            l.refund_amount = max(l.deposit - l.damage_amount, 0.0)
            l.extra_damage = max(l.damage_amount - l.deposit, 0.0)

    def _search_is_late(self, operator, value):
        today = fields.Date.context_today(self)
        late = [('state', '=', 'out'), ('due_date', '<', today)]
        # Odoo 19 hands over ('in', [True]) / ('not in', [True]) for boolean searches
        if operator in ('in', 'not in'):
            want = True in (value or [])
            positive = want if operator == 'in' else not want
        else:
            positive = bool(value) if operator == '=' else not value
        return late if positive else ['!', '&'] + late

    def action_check_in(self):
        for l in self:
            if l.state != 'out':
                raise UserError(_("%s is already back.", l.name))
            if not l.condition_in:
                raise ValidationError(_("Note the condition of the tool on return."))
            if l.condition_in != 'good' and not l.photo_in:
                raise ValidationError(_("Take a photo when the tool comes back %s.",
                                        dict(CONDITION)[l.condition_in].lower()))
            if l.condition_in in ('damaged', 'missing_parts') and not l.damage_amount:
                raise ValidationError(_("Enter the repair cost for the damage."))
            l.write({'state': 'returned', 'returned_at': fields.Datetime.now()})
            if l.equipment_id.dharti_status == 'lent':
                l.equipment_id.dharti_status = 'ready'
            if l.condition_in in ('damaged', 'missing_parts'):
                self.env['maintenance.request'].create({
                    'name': _("%(t)s returned %(c)s by %(f)s", t=l.equipment_id.name,
                              c=dict(CONDITION)[l.condition_in].lower(), f=l.farmer_id.name),
                    'equipment_id': l.equipment_id.id, 'maintenance_type': 'corrective',
                    'description': l.condition_in_note})
                l.equipment_id.dharti_status = 'service'

    def action_settle(self):
        """Bill rent and late days on their own lines; damage comes out of the deposit and the rest goes back."""
        for l in self:
            if l.state != 'returned':
                raise UserError(_("Check the tool in before settling."))
            lines = [(0, 0, {'product_id': l.service_id.id, 'quantity': l.days_agreed, 'price_unit': l.daily_rate,
                             'name': _("%(t)s, %(d)s day(s) agreed", t=l.equipment_id.name, d=l.days_agreed),
                             'tax_ids': [(6, 0, [])]})]
            if l.late_days:
                lines.append((0, 0, {'product_id': l.service_id.id, 'quantity': l.late_days, 'price_unit': l.daily_rate,
                                     'name': _("Late return: %s day(s) after due date", l.late_days),
                                     'tax_ids': [(6, 0, [])]}))
            if l.extra_damage:
                lines.append((0, 0, {'name': _("Damage beyond the ₹%(d)s deposit: %(n)s", d=l.deposit,
                                               n=l.condition_in_note or ''),
                                     'quantity': 1, 'price_unit': l.extra_damage, 'tax_ids': [(6, 0, [])]}))
            move = self.env['account.move'].create({
                'move_type': 'out_invoice', 'partner_id': l.farmer_id.id,
                'invoice_date': self.env.context.get('dharti_invoice_date') or fields.Date.context_today(l),
                'invoice_line_ids': lines,
                'narration': _("Deposit ₹%(d)s · damage ₹%(m)s taken from it · ₹%(r)s returned to farmer",
                               d=l.deposit, m=min(l.damage_amount, l.deposit), r=l.refund_amount)})
            move.action_post()
            l.write({'invoice_id': move.id, 'state': 'settled', 'refunded_at': fields.Datetime.now(),
                     'refund_method': l.refund_method or l.deposit_method})
            if l.booking_id and l.booking_id.state in ('request', 'in_progress', 'done'):
                l.booking_id.write({'state': 'billed'})  # billed through the loan, never twice
            self.env['dharti.message']._send_template(l.farmer_id, 'tool_in', extra={
                'tool': l.equipment_id.name, 'late': l.late_amount, 'damage': l.damage_amount, 'refund': l.refund_amount})

    @api.model
    def _cron_late_tools(self):
        for l in self.search([('is_late', '=', True)]):
            self.env['dharti.message']._send_template(l.farmer_id, 'tool_late', extra={
                'tool': l.equipment_id.name, 'days': l.late_days})
            l.message_post(body=_("Late reminder sent (%s day(s) late).", l.late_days))
