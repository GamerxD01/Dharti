from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DhartiBreakdownWizard(models.TransientModel):
    _name = 'dharti.breakdown.wizard'
    _description = 'Report a machine breakdown'

    equipment_id = fields.Many2one('maintenance.equipment', required=True)
    what_happened = fields.Char(required=True)
    mechanic_id = fields.Many2one('hr.employee', domain=[('is_dharti_mechanic', '=', True)])
    reschedule = fields.Boolean('Move waiting jobs to another machine', default=True)
    part_id = fields.Many2one('dharti.spare.part', 'Part needed')
    part_qty = fields.Float('How many', default=1)

    def action_report(self):
        self.ensure_one()
        eq = self.equipment_id
        req = self.env['maintenance.request'].create({
            'name': _("BREAKDOWN %(m)s: %(w)s", m=eq.name, w=self.what_happened),
            'equipment_id': eq.id, 'maintenance_type': 'corrective', 'priority': '3',
            'schedule_date': fields.Datetime.now(), 'description': self.what_happened,
        })
        if self.part_id:
            if self.part_id.qty_on_hand >= self.part_qty:
                self.env['dharti.spare.move'].create({'part_id': self.part_id.id, 'qty': -self.part_qty,
                                                      'request_id': req.id, 'note': eq.name})
                req.message_post(body=_("%(q)s × %(p)s taken from the store.", q=self.part_qty, p=self.part_id.name))
            else:
                req.message_post(body=_("%(p)s is NOT in the store (have %(h)s). Buy it before the repair can start.",
                                        p=self.part_id.name, h=self.part_id.qty_on_hand))
                req.priority = '3'
        eq.dharti_status = 'down'
        eq.message_post(body=_("Broken down: %s", self.what_happened))
        Msg = self.env['dharti.message']
        if self.mechanic_id and self.mechanic_id.work_contact_id.phone:
            Msg._send(self.mechanic_id.work_contact_id,
                      _("ब्रेकडाउन: %(m)s — %(w)s। कृपया तुरंत देखें। (%(r)s)", m=eq.name, w=self.what_happened, r=req.name))

        affected = self.env['dharti.booking'].search([
            ('equipment_ids', 'in', eq.id), ('state', 'in', ('scheduled', 'in_progress'))], order='start_dt')
        moved, waiting = [], []
        for b in affected:
            b._send_farmer('breakdown')
            if b.state == 'in_progress':
                b.message_post(body=_("Machine broke down during the job."))
                waiting.append(b.name)
                continue
            b.action_unschedule()
            if self.reschedule:
                try:
                    b.with_context(dharti_skip_queue_check=True).action_schedule()
                    moved.append(b.name)
                except UserError:
                    waiting.append(b.name)
            else:
                waiting.append(b.name)
        note = _("Repair %(r)s opened. Rescheduled: %(m)s. Waiting: %(w)s.",
                 r=req.name, m=", ".join(moved) or "-", w=", ".join(waiting) or "-")
        eq.message_post(body=note)
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _("Breakdown reported"), 'message': note, 'sticky': True,
                           'next': {'type': 'ir.actions.act_window_close'}}}
