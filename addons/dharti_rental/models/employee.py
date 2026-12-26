from datetime import timedelta

from odoo import api, fields, models, _


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    is_dharti_operator = fields.Boolean('Machine operator')
    is_dharti_mechanic = fields.Boolean('Mechanic')
    dharti_hourly_rate = fields.Monetary('Pay per job hour', currency_field='currency_id')
    dharti_kind_ids = fields.Many2many('dharti.machine.kind', string='Can run')
    dharti_machine_now_ids = fields.One2many('maintenance.equipment', 'dharti_current_operator_id', 'Machines with them now')
    dharti_job_count = fields.Integer('Jobs done', compute='_compute_dharti_stats')
    dharti_job_hours = fields.Float('Job hours', compute='_compute_dharti_stats', digits=(10, 1))
    dharti_revenue = fields.Float('Brought in (₹)', compute='_compute_dharti_stats', digits=(12, 2))
    dharti_pay_due = fields.Float('Pay not given yet (₹)', compute='_compute_dharti_stats', digits=(12, 2))
    dharti_diesel_litres = fields.Float('Diesel filled (L)', compute='_compute_dharti_stats', digits=(10, 1))

    def write(self, vals):
        res = super().write(vals)
        if 'user_id' in vals or 'is_dharti_operator' in vals:
            self._dharti_operator_home()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        emps = super().create(vals_list)
        emps._dharti_operator_home()
        return emps

    def _dharti_make_logins(self, password, demo=False):
        """A login for each operator that has none: first name (plus a number if taken), one shared password."""
        Users = self.env['res.users'].sudo().with_context(no_reset_password=True)
        group = self.env.ref('dharti_rental.group_dharti_operator')
        made = []
        for e in self.filtered(lambda x: x.is_dharti_operator and not x.user_id):
            words = [w for w in (e.name or '').split() if not w.isupper()] or (e.name or 'operator').split()
            base = ''.join(ch for ch in words[0].lower() if ch.isalnum()) or 'operator'
            login, n = base, 2
            while Users.with_context(active_test=False).search_count([('login', '=', login)]):
                login, n = f'{base}{n}', n + 1
            u = Users.create({'name': e.name, 'login': login, 'password': password,
                              'group_ids': [(6, 0, [group.id])], 'dharti_demo': demo})
            e.user_id = u
            made.append((e.name, login))
        return made

    def _dharti_operator_home(self):
        """An operator who logs in lands on their own jobs and gets the operator role, not the Discuss page."""
        action = self.env.ref('dharti_rental.action_my_jobs', raise_if_not_found=False)
        group = self.env.ref('dharti_rental.group_dharti_operator', raise_if_not_found=False)
        for e in self.filtered(lambda x: x.is_dharti_operator and x.user_id).sudo():
            u = e.user_id
            if group and group not in u.all_group_ids:
                u.group_ids = [(4, group.id)]
            if action and not u.action_id and not u.has_group('dharti_rental.group_dharti_staff'):
                u.action_id = action.id

    def _compute_dharti_stats(self):
        Booking, Diesel = self.env['dharti.booking'], self.env['dharti.diesel']
        for o in self:
            jobs = Booking.search([('operator_id', '=', o.id), ('state', 'in', ('done', 'billed'))]) if o.id else Booking
            o.dharti_job_count = len(jobs)
            o.dharti_job_hours = sum(jobs.mapped('operator_hours'))
            o.dharti_revenue = sum(jobs.mapped('amount'))
            o.dharti_pay_due = sum(jobs.filtered(lambda b: not b.operator_paid_on).mapped('operator_pay'))
            o.dharti_diesel_litres = sum(Diesel.search([('filled_by_id', '=', o.id)]).mapped('litres')) if o.id else 0

    def action_dharti_open_jobs(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _("Jobs of %s", self.name), 'res_model': 'dharti.booking',
                'view_mode': 'list,form', 'domain': [('operator_id', '=', self.id)],
                'context': {'search_default_g_state': 1}}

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
