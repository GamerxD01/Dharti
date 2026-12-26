import re

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

UNITS = [('acre', 'Acre'), ('bigha', 'Bigha'), ('hectare', 'Hectare')]
HECTARE_IN_ACRES = 2.47105


def phone_key(number):
    """Last 10 digits of an Indian mobile number, used to match callers and senders."""
    digits = re.sub(r'\D', '', number or '')
    return digits[-10:] if len(digits) >= 10 else digits


class DhartiFarmerGroup(models.Model):
    _name = 'dharti.farmer.group'
    _description = 'Farmer group (e.g. a sarpanch booking for families)'
    _inherit = ['mail.thread']

    name = fields.Char(required=True, tracking=True)
    leader_id = fields.Many2one('res.partner', 'Group leader', domain=[('is_farmer', '=', True)], tracking=True)
    village_id = fields.Many2one('dharti.village')
    discount_pct = fields.Float('Agreed discount %', tracking=True)
    member_ids = fields.One2many('res.partner', 'dharti_group_id')

    def action_book_for_group(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dharti_rental.action_group_booking')
        action['context'] = {'default_group_id': self.id}
        return action

    _discount_range = models.Constraint('CHECK (discount_pct >= 0 AND discount_pct < 100)',
                                        'Discount must be between 0 and 100.')


class ResPartner(models.Model):
    _inherit = 'res.partner'

    is_farmer = fields.Boolean(index=True)
    dharti_village_id = fields.Many2one('dharti.village', 'Village', index=True)
    dharti_group_id = fields.Many2one('dharti.farmer.group', 'Farmer group')
    dharti_field_ids = fields.One2many('dharti.field', 'farmer_id', 'Fields')
    dharti_phone_key = fields.Char(compute='_compute_phone_key', store=True, index=True)
    dharti_booking_ids = fields.One2many('dharti.booking', 'farmer_id')
    dharti_booking_count = fields.Integer(compute='_compute_dharti_stats')
    dharti_due = fields.Monetary('Amount owed', compute='_compute_dharti_stats', currency_field='currency_id')
    dharti_phone_kind = fields.Selection([('keypad', 'Keypad phone (calls and SMS only)'), ('smartphone', 'Smartphone (WhatsApp)')],
                                         'Phone type', help="Keypad phones only ever get SMS. Set to smartphone automatically "
                                                       "when the farmer writes on WhatsApp.")
    dharti_lang = fields.Selection([('hi', 'Hindi'), ('en', 'English')], 'Message language', default='hi')
    dharti_name_missing = fields.Boolean('Name not given yet', index=True,
                                         help="Made from a message that had no name in it. Cleared when the farmer "
                                              "sends their name or someone types it in.")

    dharti_phone_owner_id = fields.Many2one(
        'res.partner', 'Uses the phone of', index=True, ondelete='set null',
        help="Family members and neighbours often share one phone. Each keeps their own fields, bookings and bills; "
             "calls and messages go to the shared number.")
    dharti_name_hi = fields.Char('Name in Hindi', help="As the farmer said it. English screens show the name in Latin letters.")

    @staticmethod
    def _dharti_split_name(vals):
        """A name spoken or typed in Devanagari is kept in Hindi and shown in Latin letters on English screens."""
        from .translit import to_latin, DEV
        name = vals.get('name')
        if name and DEV.search(name):
            vals = dict(vals, name=to_latin(name))
            vals.setdefault('dharti_name_hi', name)
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._dharti_split_name(v) for v in vals_list])

    def write(self, vals):
        if 'name' in vals and 'dharti_name_missing' not in vals and not self.env.context.get('dharti_keep_flag'):
            vals = dict(vals, dharti_name_missing=False)  # a person typed or the farmer sent a real name
        if 'name' in vals:
            from .translit import DEV
            if vals['name'] and not DEV.search(vals['name']) and 'dharti_name_hi' not in vals:
                vals = dict(vals, dharti_name_hi=False)  # a new Latin name replaces the old Hindi spelling
            vals = self._dharti_split_name(vals)
        return super().write(vals)

    def _dharti_display(self, hi):
        self.ensure_one()
        return (self.dharti_name_hi or self.name) if hi else self.name

    @api.depends('phone')
    def _compute_phone_key(self):
        for p in self:
            p.dharti_phone_key = phone_key(p.phone)

    def _compute_dharti_stats(self):
        moves = self.env['account.move'].sudo()
        for p in self:
            p.dharti_booking_count = len(p.dharti_booking_ids)
            unpaid = moves.search([('partner_id', '=', p.id), ('move_type', '=', 'out_invoice'),
                                   ('state', '=', 'posted'), ('payment_state', 'in', ('not_paid', 'partial'))])
            p.dharti_due = sum(unpaid.mapped('amount_residual'))

    @api.constrains('is_farmer', 'phone')
    def _check_farmer_phone(self):
        for p in self.filtered('is_farmer'):
            key = phone_key(p.phone)
            if len(key) != 10:
                raise ValidationError(_("Farmer %s needs a 10-digit mobile number.", p.name))
            dup = self.search([('id', '!=', p.id), ('is_farmer', '=', True), ('dharti_phone_key', '=', key)]).filtered(
                lambda d: not (d.dharti_phone_owner_id or p.dharti_phone_owner_id)  # a shared phone is not a duplicate
                or (d.dharti_phone_owner_id not in (p, p.dharti_phone_owner_id) and p.dharti_phone_owner_id != d))[:1]
            if dup:
                raise ValidationError(_("This mobile number already belongs to farmer %s.", dup.name))

    @api.model
    def _dharti_find_by_phone(self, number):
        key = phone_key(number)
        if not key:
            return self.browse()
        # only farmers: a staff or company number must never be mistaken for the caller's farmer record
        found = self.search([('dharti_phone_key', '=', key), ('is_farmer', '=', True)], order='id')
        return found.filtered(lambda f: not f.dharti_phone_owner_id)[:1] or found[:1]

    def _dharti_person_on_phone(self, said_name):
        """The farmer on this phone who has this name: the phone's owner, someone already sharing it, or a new
        person sharing it. Names heard slightly differently ('Patidar' / 'Patidaar') count as the same person."""
        import difflib
        from .translit import to_latin, DEV
        self.ensure_one()
        owner = self.dharti_phone_owner_id or self
        latin = (to_latin(said_name) if DEV.search(said_name) else said_name).strip().lower()
        people = owner | self.search([('dharti_phone_owner_id', '=', owner.id)])
        if owner.dharti_name_missing:
            return owner
        best = max(people, key=lambda q: difflib.SequenceMatcher(None, latin, (q.name or '').lower()).ratio())
        if difflib.SequenceMatcher(None, latin, (best.name or '').lower()).ratio() >= 0.8:
            return best
        return self.create({'name': said_name, 'phone': owner.phone, 'is_farmer': True,
                            'dharti_phone_owner_id': owner.id, 'dharti_lang': owner.dharti_lang,
                            'dharti_phone_kind': owner.dharti_phone_kind,
                            'dharti_village_id': owner.dharti_village_id.id,
                            'dharti_demo': owner.dharti_demo})

    def action_dharti_call_now(self):
        """Phone the farmer through Twilio: Hindi prompt, they speak the request, it becomes a draft booking."""
        self.ensure_one()
        Msg = self.env['dharti.message']
        if not self.phone:
            raise UserError(_("This farmer has no phone number."))
        if not Msg._voice_ready():
            raise UserError(_("Set the Twilio account, number, public URL and token in Settings first."))
        msg = Msg._twilio_callback(self.phone, self)
        if not msg:
            last = Msg.sudo().search([('direction', '=', 'out'), ('channel', '=', 'voice'),
                                      ('phone', 'like', phone_key(self.phone))], limit=1)
            raise UserError(last.error or _("A call to this number was placed in the last 10 minutes."))
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'title': _("Calling %s", self.name),
            'message': _("When they finish speaking, the request appears in the Inbox and Queue.")}}

    def action_dharti_bookings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _('Bookings'), 'res_model': 'dharti.booking',
            'view_mode': 'list,form', 'domain': [('farmer_id', '=', self.id)],
            'context': {'default_farmer_id': self.id},
        }

    def action_dharti_call_dues(self):
        """Dharti phones the farmer in Hindi about what they owe, and sends the same by SMS."""
        Msg = self.env['dharti.message']
        Move = self.env['account.move']
        done = 0
        for p in self:
            bills = Move.search([('partner_id', '=', p.id), ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
                                 ('payment_state', 'in', ('not_paid', 'partial'))], order='invoice_date')
            due = sum(bills.mapped('amount_residual'))
            if due <= 0:
                continue
            msg = Msg._send_template(p, 'dues_call', extra={'amount': f"{due:.0f}",
                                                           'invoice': ', '.join(bills.mapped('name')[:3])})
            if msg and msg.state != 'demo':
                done += 1
                p.message_post(body=_("Dues call placed: ₹%s.", f"{due:.0f}"))
        msg = (_("Calling %s farmer(s) about their dues.", done) if done else
               _("Nobody was called: demo farmers are only called in test mode (Settings → Check messages)."))
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'type': 'success' if done else 'warning', 'message': msg}}


class DhartiField(models.Model):
    _name = 'dharti.field'
    _description = 'Farmer field, saved once in acres'
    _order = 'farmer_id, name'

    name = fields.Char('Field name', required=True, default=lambda self: _('Main field'))
    farmer_id = fields.Many2one('res.partner', required=True, ondelete='cascade', domain=[('is_farmer', '=', True)])
    village_id = fields.Many2one('dharti.village', required=True)
    entered_value = fields.Float('Size as told', required=True)
    entered_unit = fields.Selection(UNITS, 'Unit as told', required=True, default='bigha')
    area_acres = fields.Float('Area (acres)', compute='_compute_area', store=True, digits=(8, 2))
    measured_acres = fields.Float('GPS-measured acres', digits=(8, 2), readonly=True,
                                  help="Set from the operator's boundary walk.")
    boundary_geojson = fields.Text(readonly=True)
    latitude = fields.Float(digits=(9, 6))
    longitude = fields.Float(digits=(9, 6))
    crop = fields.Selection([('soybean', 'Soybean'), ('wheat', 'Wheat'), ('gram', 'Gram'),
                             ('maize', 'Maize'), ('other', 'Other')])
    notes = fields.Char()

    @api.depends('entered_value', 'entered_unit', 'village_id.district_id.bigha_in_acres')
    def _compute_area(self):
        for f in self:
            if f.entered_unit == 'acre':
                f.area_acres = f.entered_value
            elif f.entered_unit == 'hectare':
                f.area_acres = f.entered_value * HECTARE_IN_ACRES
            else:
                ratio = f.village_id.district_id.bigha_in_acres
                f.area_acres = f.entered_value * ratio if ratio else 0.0

    @api.constrains('entered_unit', 'village_id', 'entered_value')
    def _check_conversion(self):
        for f in self:
            if f.entered_value <= 0:
                raise ValidationError(_("Field size must be more than zero."))
            if f.entered_unit == 'bigha' and not f.village_id.district_id.bigha_in_acres:
                raise ValidationError(_("Set how many acres one bigha is in district %s before saving bigha.",
                                        f.village_id.district_id.name))

    @api.depends('name', 'area_acres', 'village_id')
    def _compute_display_name(self):
        for f in self:
            f.display_name = f"{f.name} · {f.area_acres:.2f} ac · {f.village_id.name or ''}"
