from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DhartiJobEntry(models.TransientModel):
    """The office or the operator records a field job here when the phone app isn't used."""
    _name = 'dharti.job.entry'
    _description = 'Start or finish a field job'

    booking_id = fields.Many2one('dharti.booking', required=True, readonly=True)
    mode = fields.Selection([('start', 'Start'), ('finish', 'Finish')], required=True, readonly=True)
    service_unit = fields.Selection(related='booking_id.service_unit')
    machine_ids = fields.Many2many(related='booking_id.equipment_ids', string='Machines')
    operator_id = fields.Many2one(related='booking_id.operator_id')
    last_reading = fields.Float('Last engine hours on record', readonly=True, digits=(10, 1))
    hour_meter = fields.Float('Hour meter reading', digits=(10, 1))
    meter_photo = fields.Binary('Photo of the hour meter')
    area_done_acres = fields.Float('Area covered (acres)', digits=(8, 2))
    idle_minutes = fields.Integer('Stuck / idle minutes')
    idle_reason = fields.Char('Why stuck')
    field_photo = fields.Binary('Photo of the finished field')
    diesel_litres = fields.Float('Diesel filled (L)', digits=(8, 2))
    diesel_price = fields.Float('Price per litre (₹)', digits=(8, 2), default=92.0)
    farmer_agreed = fields.Boolean('Farmer agreed on the phone',
                                   help="Tick when the farmer has confirmed the hours or acres to the office. "
                                        "Leave empty to send them an OTP instead.")

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        b = self.env['dharti.booking'].browse(vals.get('booking_id') or self.env.context.get('default_booking_id'))
        if b:
            last = max(b.equipment_ids.mapped('dharti_engine_hours') or [0.0])
            vals['last_reading'] = last
            vals['hour_meter'] = b.hour_meter_start if vals.get('mode') == 'finish' else last
            if b.service_unit == 'acre':
                vals['area_done_acres'] = b.field_id.area_acres
        return vals

    def action_save(self):
        self.ensure_one()
        # an operator may only touch their own job (record rule); after that check the job runs with full rights,
        # because starting it also moves machines, writes diesel and messages the farmer
        self.booking_id.check_access('write')
        b = self.booking_id.sudo()
        if self.mode == 'start':
            b.job_start(self.hour_meter, self.meter_photo or None)
            b.message_post(body=_("Job started at hour meter %s (recorded in Odoo).", self.hour_meter))
            return {'type': 'ir.actions.act_window_close'}
        if self.hour_meter < b.hour_meter_start:
            raise UserError(_("The end reading must be at least the start reading (%s).", b.hour_meter_start))
        b.with_context(dharti_office_entry=True).job_finish({
            'hour_meter_end': self.hour_meter, 'area_done_acres': self.area_done_acres,
            'idle_minutes': self.idle_minutes, 'idle_reason': self.idle_reason,
            'meter_end_photo': self.meter_photo or False, 'field_photo': self.field_photo or False})
        if self.diesel_litres:
            for m in b.equipment_ids.filtered(lambda e: e.dharti_kind_id.code in ('tractor', 'harvester'))[:1] or b.equipment_ids[:1]:
                self.env['dharti.diesel'].sudo().create({
                    'equipment_id': m.id, 'booking_id': b.id, 'litres': self.diesel_litres,
                    'price_per_litre': self.diesel_price, 'hour_meter': self.hour_meter,
                    'filled_by_id': b.operator_id.id})
        if self.farmer_agreed:
            b.with_context(dharti_office_entry=True).job_confirm()
        else:
            b.job_request_otp()
        return {'type': 'ir.actions.act_window_close'}
