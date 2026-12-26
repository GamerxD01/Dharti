from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class DhartiSparePart(models.Model):
    """Parts kept in the store (belts, filters, rotavator blades). Stock is the sum of its moves,
    so every part taken out is tied to the repair that used it."""
    _name = 'dharti.spare.part'
    _description = 'Spare part'
    _inherit = ['mail.thread']
    _order = 'is_low desc, name'

    name = fields.Char(required=True, tracking=True)
    kind_ids = fields.Many2many('dharti.machine.kind', string='Fits')
    min_qty = fields.Float('Keep at least', default=1, tracking=True,
                           help="Below this the part shows on the 'buy before the season' list.")
    unit_cost = fields.Float('Cost each (₹)', digits=(10, 2))
    move_ids = fields.One2many('dharti.spare.move', 'part_id')
    qty_on_hand = fields.Float('In store', compute='_compute_qty', store=True)
    is_low = fields.Boolean('Running low', compute='_compute_qty', store=True)

    @api.depends('move_ids.qty', 'min_qty')
    def _compute_qty(self):
        for p in self:
            p.qty_on_hand = sum(p.move_ids.mapped('qty'))
            p.is_low = p.qty_on_hand < p.min_qty


class DhartiSpareMove(models.Model):
    _name = 'dharti.spare.move'
    _description = 'Spare part in or out'
    _order = 'date desc, id desc'

    part_id = fields.Many2one('dharti.spare.part', required=True, ondelete='cascade')
    date = fields.Date(default=fields.Date.context_today, required=True)
    qty = fields.Float(required=True, help="Positive when bought, negative when fitted to a machine.")
    request_id = fields.Many2one('maintenance.request', 'Used in repair')
    note = fields.Char()

    @api.constrains('qty', 'part_id')
    def _check_stock(self):
        for m in self:
            if m.qty < 0 and m.part_id.qty_on_hand < 0:
                raise ValidationError(_("Only %(q)s of %(p)s in the store.",
                                        q=m.part_id.qty_on_hand - m.qty, p=m.part_id.name))
