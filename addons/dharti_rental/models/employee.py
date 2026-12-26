from datetime import timedelta

from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    is_dharti_operator = fields.Boolean('Machine operator')
    is_dharti_mechanic = fields.Boolean('Mechanic')
    dharti_hourly_rate = fields.Monetary('Pay per job hour', currency_field='currency_id')
    dharti_kind_ids = fields.Many2many('dharti.machine.kind', string='Can run')

    def _dharti_on_leave(self, start, end):
        """True if validated time-off touches the job's local (IST) day.

        Leave hours follow the office calendar (e.g. 8-17), but an operator away for their own
        sowing is away all day, so a leave blocks whole local days, 6 AM jobs included.
        """
        self.ensure_one()
        from .booking import to_ist
        leaves = self.env['hr.leave'].sudo().search([
            ('employee_id', '=', self.id), ('state', '=', 'validate'),
            ('date_from', '<', end + timedelta(days=1)), ('date_to', '>', start - timedelta(days=1))])
        job_days = (to_ist(start).date(), to_ist(end).date())
        for lv in leaves:
            first, last = to_ist(lv.date_from).date(), to_ist(lv.date_to).date()
            if first <= job_days[1] and last >= job_days[0]:
                return True
        return False
