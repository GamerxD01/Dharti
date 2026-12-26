from odoo import api, fields, models


class DhartiSubsidyClaim(models.Model):
    _name = 'dharti.subsidy.claim'
    _description = 'Government subsidy claim on a machine purchase'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char('Scheme', required=True, tracking=True)
    equipment_id = fields.Many2one('maintenance.equipment', 'Machine', required=True,
                                   domain=[('is_dharti_machine', '=', True)])
    purchase_cost = fields.Monetary(related='equipment_id.dharti_cost_price', readonly=False, currency_field='currency_id')
    currency_id = fields.Many2one(related='equipment_id.dharti_currency_id')
    subsidy_pct = fields.Float('Subsidy %', default=40.0, tracking=True)
    claim_amount = fields.Float(compute='_compute_amount', store=True, digits=(12, 2))
    received_amount = fields.Float(digits=(12, 2), tracking=True)
    stage = fields.Selection([('docs', 'Collecting documents'), ('applied', 'Applied'),
                              ('inspection', 'Inspection'), ('sanctioned', 'Sanctioned'),
                              ('received', 'Money received'), ('rejected', 'Rejected')],
                             default='docs', required=True, tracking=True)
    applied_on = fields.Date(tracking=True)
    application_ref = fields.Char('Application number', tracking=True)
    next_follow_up = fields.Date(tracking=True)
    notes = fields.Html()

    @api.depends('purchase_cost', 'subsidy_pct')
    def _compute_amount(self):
        for c in self:
            c.claim_amount = (c.purchase_cost or 0) * (c.subsidy_pct or 0) / 100.0
