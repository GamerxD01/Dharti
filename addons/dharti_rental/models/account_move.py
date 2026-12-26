from urllib.parse import quote

from odoo import api, fields, models, _


class AccountMove(models.Model):
    _inherit = 'account.move'

    dharti_booking_ids = fields.Many2many('dharti.booking', 'dharti_booking_invoice_rel', 'move_id', 'booking_id',
                                          string='Jobs')
    dharti_village_id = fields.Many2one(related='partner_id.dharti_village_id', store=True, string='Village')
    dharti_upi_uri = fields.Char(compute='_compute_dharti_upi')
    dharti_upi_qr_src = fields.Char(compute='_compute_dharti_upi')
    dharti_last_reminder = fields.Date(readonly=True)

    def _compute_dharti_upi(self):
        vpa = self.env['ir.config_parameter'].sudo().get_param('dharti.upi_vpa')
        payee = self.env['ir.config_parameter'].sudo().get_param('dharti.upi_name') or self.env.company.name
        for m in self:
            if vpa and m.move_type == 'out_invoice' and m.amount_residual > 0:
                m.dharti_upi_uri = (f"upi://pay?pa={quote(vpa)}&pn={quote(payee)}&am={m.amount_residual:.2f}"
                                    f"&cu=INR&tn={quote(m.name or '')}")
            else:
                m.dharti_upi_uri = False
            m.dharti_upi_qr_src = (f"/report/barcode/?barcode_type=QR&value={quote(m.dharti_upi_uri, safe='')}"
                                   f"&width=220&height=220") if m.dharti_upi_uri else False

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
