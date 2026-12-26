from odoo import fields, models, _
from odoo.exceptions import ValidationError


class DhartiFleetSetup(models.TransientModel):
    _name = 'dharti.fleet.setup'
    _description = 'Add machines and tools in bulk'

    line_ids = fields.One2many('dharti.fleet.setup.line', 'wizard_id')

    def action_create(self):
        Eq = self.env['maintenance.equipment']
        created = 0
        for line in self.line_ids:
            if line.count <= 0:
                continue
            existing = Eq.search_count([('dharti_kind_id', '=', line.kind_id.id)])
            for i in range(1, line.count + 1):
                Eq.create({
                    'name': f"{line.prefix or line.kind_id.name} {existing + i}",
                    'is_dharti_machine': True, 'dharti_kind_id': line.kind_id.id,
                    'dharti_service_interval': line.service_interval,
                    'dharti_base_village_id': line.base_village_id.id,
                })
                created += 1
        if not created:
            raise ValidationError(_("Enter how many of each machine you own."))
        return {'type': 'ir.actions.act_window', 'name': _('Machines'), 'res_model': 'maintenance.equipment',
                'view_mode': 'list,form', 'domain': [('is_dharti_machine', '=', True)]}


class DhartiFleetSetupLine(models.TransientModel):
    _name = 'dharti.fleet.setup.line'
    _description = 'Machines of one kind'

    wizard_id = fields.Many2one('dharti.fleet.setup')
    kind_id = fields.Many2one('dharti.machine.kind', required=True)
    count = fields.Integer(required=True)
    prefix = fields.Char('Name prefix')
    service_interval = fields.Float('Service every (engine h)')
    base_village_id = fields.Many2one('dharti.village', 'Parked at')
