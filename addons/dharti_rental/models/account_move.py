from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    dharti_booking_ids = fields.Many2many('dharti.booking', 'dharti_booking_invoice_rel', 'move_id', 'booking_id',
                                          string='Jobs')
    dharti_village_id = fields.Many2one(related='partner_id.dharti_village_id', store=True, string='Village')
    dharti_last_reminder = fields.Date(readonly=True)

    @api.model
    def _cron_dharti_reminders(self):
        """Weekly reminder for every unpaid farmer bill that is due."""
        today = fields.Date.context_today(self)
        due = self.search([('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
                           ('payment_state', 'in', ('not_paid', 'partial')), ('partner_id.is_farmer', '=', True),
                           ('invoice_date_due', '<=', today)])
        for m in due:
            if m.dharti_last_reminder and (today - m.dharti_last_reminder).days < 7:
                continue
            sent = self.env['dharti.message']._send_template(m.partner_id, 'reminder', extra={
                'amount': f"{m.amount_residual:.0f}", 'invoice': m.name})
            if sent:
                m.dharti_last_reminder = today
