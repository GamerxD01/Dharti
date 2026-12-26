from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DhartiGroupBooking(models.TransientModel):
    """A sarpanch asks for machines for twenty families at once: one request per family's field,
    all at the group's agreed rate and all stamped with the same queue time."""
    _name = 'dharti.group.booking'
    _description = 'Book a machine for a whole farmer group'

    group_id = fields.Many2one('dharti.farmer.group', required=True)
    service_id = fields.Many2one('product.product', required=True, domain=[('is_dharti_service', '=', True)])
    needed_from = fields.Date(required=True, default=fields.Date.context_today)
    note = fields.Char('Note from the group leader')
    line_ids = fields.One2many('dharti.group.booking.line', 'wizard_id')

    @api.onchange('group_id')
    def _onchange_group(self):
        self.line_ids = [(5, 0, 0)] + [
            (0, 0, {'farmer_id': m.id, 'field_id': m.dharti_field_ids[:1].id, 'include': True})
            for m in self.group_id.member_ids]

    def action_book(self):
        self.ensure_one()
        lines = self.line_ids.filtered('include')
        if not lines:
            raise UserError(_("Tick at least one family."))
        missing = lines.filtered(lambda l: not l.field_id)
        if missing:
            raise UserError(_("Add a field (village and size) for: %s", ", ".join(missing.farmer_id.mapped('name'))))
        now = fields.Datetime.now()
        Booking = self.env['dharti.booking']
        bookings = Booking.browse()
        for line in lines:
            bookings |= Booking.create({
                'farmer_id': line.farmer_id.id, 'field_id': line.field_id.id, 'service_id': self.service_id.id,
                'group_id': self.group_id.id, 'channel': 'group', 'needed_from': self.needed_from,
                'request_at': now, 'farmer_note': self.note or False})
        for b in bookings:
            b._send_farmer('received')
        self.group_id.message_post(body=_("%(n)s bookings made for %(s)s from %(d)s.",
                                          n=len(bookings), s=self.service_id.name, d=self.needed_from))
        return {'type': 'ir.actions.act_window', 'name': _('Group bookings'), 'res_model': 'dharti.booking',
                'view_mode': 'list,form', 'domain': [('id', 'in', bookings.ids)]}


class DhartiGroupBookingLine(models.TransientModel):
    _name = 'dharti.group.booking.line'
    _description = 'One family in a group booking'

    wizard_id = fields.Many2one('dharti.group.booking', ondelete='cascade')
    include = fields.Boolean(default=True)
    farmer_id = fields.Many2one('res.partner', required=True, domain=[('is_farmer', '=', True)])
    field_id = fields.Many2one('dharti.field', domain="[('farmer_id', '=', farmer_id)]")
    area_acres = fields.Float(related='field_id.area_acres')
