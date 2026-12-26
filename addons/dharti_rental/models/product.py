from odoo import fields, models


class DhartiMachineKind(models.Model):
    _name = 'dharti.machine.kind'
    _description = 'Machine kind'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    is_tool = fields.Boolean(help="Small tools are lent out against a deposit instead of being booked with an operator.")

    _code_uniq = models.Constraint('UNIQUE (code)', 'Machine kind code must be unique.')


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_dharti_service = fields.Boolean('Rental service')
    dharti_unit = fields.Selection([('hour', 'Per engine hour'), ('acre', 'Per acre'), ('day', 'Per day')],
                                   'Billed')
    dharti_kind_ids = fields.Many2many('dharti.machine.kind', string='Needs machines',
                                       help="One machine of each kind is reserved for the job.")
    dharti_needs_operator = fields.Boolean('Comes with operator', default=True)
    dharti_hours_per_acre = fields.Float('Planning: hours per acre', digits=(6, 2),
                                         help="Used only to plan how long a job blocks the machine.")
    dharti_wait_for_rain = fields.Boolean('Wait for sowing rain',
                                          help="Requests queue up until the village crosses its rain threshold.")
    dharti_deposit = fields.Monetary('Deposit', currency_field='currency_id')
    dharti_name_hi = fields.Char('Name (Hindi)')
    dharti_keywords = fields.Char('Words farmers use', help="Comma separated, Hindi and Hinglish. "
                                  "Used to understand WhatsApp messages and voice notes.")
    dharti_follow_up_id = fields.Many2one('product.product', 'Suggest next service',
                                          domain=[('is_dharti_service', '=', True)],
                                          help="After a job of this service is done, draft a request for this one "
                                               "(e.g. straw reaper after harvest).")
