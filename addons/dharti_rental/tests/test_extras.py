from datetime import date, datetime, timedelta
from unittest.mock import patch

from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, TransactionCase, tagged

from ..models.messaging import _wa_param


@tagged('post_install', '-at_install', 'dharti')
class TestExtras(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        d = env['dharti.district'].create({'name': 'X district', 'bigha_in_acres': 0.4})
        cls.village = env['dharti.village'].create({'name': 'Gulawat X', 'district_id': d.id})
        cls.group = env['dharti.farmer.group'].create({'name': 'Sarpanch group X', 'discount_pct': 10})
        cls.members = env['res.partner']
        for i in range(3):
            p = env['res.partner'].create({'name': f'Family {i}', 'phone': f'90000000{i}0', 'is_farmer': True,
                                           'dharti_village_id': cls.village.id, 'dharti_group_id': cls.group.id})
            if i < 2:
                env['dharti.field'].create({'farmer_id': p.id, 'village_id': cls.village.id,
                                            'entered_value': 5, 'entered_unit': 'bigha'})
            cls.members |= p
        cls.sent = patch.object(type(env['dharti.message']), '_send', return_value=False)
        cls.sent.start(); cls.addClassCleanup(cls.sent.stop)

    def test_group_booking(self):
        svc = self.env.ref('dharti_rental.svc_seed_drill')
        with self.assertRaises(UserError):  # family 2 has no field yet
            f = Form(self.env['dharti.group.booking'].with_context(default_group_id=self.group.id))
            f.service_id = svc
            f.save().action_book()
        f = Form(self.env['dharti.group.booking'].with_context(default_group_id=self.group.id))
        f.service_id = svc
        with f.line_ids.edit(2) as line:
            line.include = False
        action = f.save().action_book()
        bookings = self.env['dharti.booking'].browse(action['domain'][0][2])
        self.assertEqual(len(bookings), 2)
        self.assertEqual(set(bookings.mapped('channel')), {'group'})
        self.assertEqual(len(set(bookings.mapped('request_at'))), 1)  # same place in the queue
        self.assertEqual(bookings.group_id, self.group)

    def test_spare_parts(self):
        part = self.env['dharti.spare.part'].create({'name': 'Harvester belt', 'min_qty': 2})
        self.assertTrue(part.is_low)
        self.env['dharti.spare.move'].create({'part_id': part.id, 'qty': 3})
        self.assertEqual(part.qty_on_hand, 3)
        self.assertFalse(part.is_low)
        eq = self.env['maintenance.equipment'].create({'name': 'H9', 'is_dharti_machine': True,
                                                      'dharti_kind_id': self.env.ref('dharti_rental.kind_harvester').id})
        self.env['dharti.breakdown.wizard'].create({'equipment_id': eq.id, 'what_happened': 'Belt snapped',
                                                    'part_id': part.id, 'part_qty': 2, 'reschedule': False}).action_report()
        self.assertEqual(part.qty_on_hand, 1)
        self.assertTrue(part.is_low)
        with self.assertRaises(ValidationError):
            self.env['dharti.spare.move'].create({'part_id': part.id, 'qty': -5})

    def test_operator_pay_frozen(self):
        op = self.env['hr.employee'].create({'name': 'Op X', 'is_dharti_operator': True, 'dharti_hourly_rate': 75})
        field = self.members[0].dharti_field_ids
        b = self.env['dharti.booking'].create({'farmer_id': self.members[0].id, 'field_id': field.id,
                                               'service_id': self.env.ref('dharti_rental.svc_rotavator').id,
                                               'operator_id': op.id})
        start = datetime(2026, 6, 20, 1, 0)
        b.write({'job_started_at': start, 'job_ended_at': start + timedelta(hours=2, minutes=30)})
        self.assertEqual(b.operator_hours, 2.5)
        self.assertEqual(b.operator_pay, 187.5)
        op.dharti_hourly_rate = 100  # a raise later does not rewrite what was owed for this job
        self.assertEqual(b.operator_pay, 187.5)
        b.action_mark_operator_paid()
        self.assertTrue(b.operator_paid_on)

    def test_emi_due_date(self):
        eq = self.env['maintenance.equipment'].create({'name': 'T9', 'is_dharti_machine': True, 'dharti_emi': 18000,
                                                      'dharti_emi_day': 10, 'dharti_loan_end': date(2027, 3, 10),
                                                      'dharti_kind_id': self.env.ref('dharti_rental.kind_tractor').id})
        self.assertEqual(eq._dharti_next_emi(date(2026, 12, 26)), date(2027, 1, 10))
        self.assertEqual(eq._dharti_next_emi(date(2027, 1, 10)), date(2027, 1, 10))
        self.assertFalse(eq._dharti_next_emi(date(2027, 3, 11)))  # loan paid off
        data = self.env['dharti.board'].owner_data('week')
        row = next(r for r in data['machines'] if r['id'] == eq.id)
        self.assertGreater(row['emi'], 0)
        self.assertEqual(row['cost'], row['diesel'] + row['operator'] + row['emi'])

    def test_whatsapp_template_param_is_one_line(self):
        out = _wa_param("नमस्ते राम\n\nबुकिंग DH/1    पक्की\tकल 6 बजे")
        self.assertNotIn('\n', out)
        self.assertNotIn('\t', out)
        self.assertNotIn('    ', out)
        self.assertIn('DH/1', out)

    def test_delete_request_goes_to_staff(self):
        m = self.env['dharti.message']._ingest('whatsapp', '+91' + self.members[0].phone, body='DELETE', external_id='del1')
        self.assertEqual(m.state, 'needs_staff')
        self.assertIn('delete', m.error.lower())

    def test_new_whatsapp_sender_gets_help(self):
        sent = []
        with patch.object(type(self.env['dharti.message']), '_send', lambda self, p, text, *a, **k: sent.append(k.get('channel'))):
            m = self.env['dharti.message']._ingest('whatsapp', '+919555500000', body='help', external_id='wa-new1')
        self.assertEqual(m.state, 'needs_staff')
        self.assertEqual(sent, ['whatsapp'])

    def test_whatsapp_failure_resent_by_sms(self):
        Msg = self.env['dharti.message']
        out = Msg.create({'direction': 'out', 'channel': 'whatsapp', 'phone': '+919777700000', 'body': 'long WhatsApp text',
                          'sms_fallback_text': 'short SMS', 'state': 'sent', 'external_id': 'wamid.X1'})
        sent = []
        with patch.object(type(Msg), '_sms_ready', return_value=True), \
                patch.object(type(Msg), '_sms_send', lambda self, text: (sent.append(text), self.write({'state': 'sent'}))):
            out._wa_delivery_failed('[{"code": 131031}]')
            out._wa_delivery_failed('[{"code": 131031}]')  # a repeated report does not send twice
        self.assertEqual(out.state, 'failed')
        self.assertEqual(sent, ['short SMS'])
        self.assertEqual(out.fallback_id.channel, 'sms')
        self.assertEqual(out.fallback_id.state, 'sent')

    def test_village_heard_with_wrong_vowels(self):
        v = self.env['dharti.village'].search([('name', '=', 'Gulawat')], limit=1) or self.env['dharti.village'].create(
            {'name': 'Gulawat', 'name_hi': 'गुलावट', 'district_id': self.village.district_id.id})
        parsed = self.env['dharti.intake']._parse('सीड ड्रिल चाहिए, आठ बीघा गोलावाट कल।')
        self.assertEqual(parsed.get('village_id'), v.id)
        self.assertEqual(parsed.get('service_id'), self.env.ref('dharti_rental.svc_seed_drill').id)
        self.assertEqual(parsed['area'], {'value': 8.0, 'unit': 'bigha'})

    def _replies(self, **ingest):
        sent = []
        with patch.object(type(self.env['dharti.message']), '_send',
                          lambda self, p, text, *a, **k: sent.append((text, k.get('sms_text')))), \
                patch.object(type(self.env['dharti.message']), '_transcribe',
                             lambda self, c, m: ingest.pop('transcript')):
            m = self.env['dharti.message']._ingest('whatsapp', '+919555511111', kind='audio',
                                                    external_id=ingest.pop('ext'), audio=(b'x' * 2000, 'audio/ogg'))
        return m, sent

    def test_voice_note_unknown_village_says_so(self):
        m, sent = self._replies(transcript='सीड ड्रिल चाहिए आठ बीघा झुमरीतलैया कल', ext='vn1')
        self.assertEqual(m.state, 'needs_staff')
        text, sms = sent[0]
        self.assertIn('गाँव का नाम समझ नहीं आया', text)
        self.assertIn('झुमरीतलैया', text)  # quotes back what it heard
        self.assertIn('गाँव समझ नहीं आया', sms)

    def test_voice_note_unknown_machine_says_so(self):
        m, sent = self._replies(transcript='गुलावट में आठ बीघा कल कुछ चाहिए', ext='vn2')
        self.assertIn('कौन सी मशीन', sent[0][0])

    def test_silent_voice_note_says_so(self):
        m, sent = self._replies(transcript='', ext='vn3')
        self.assertEqual(m.state, 'needs_staff')
        self.assertIn('साफ़ सुनाई नहीं दिया', sent[0][0])

    def test_voice_note_booked_confirmation_has_details(self):
        gulawat = self.env['dharti.village'].search([('name', '=', 'Gulawat')], limit=1) or self.env['dharti.village'].create(
            {'name': 'Gulawat', 'name_hi': 'गुलावट', 'district_id': self.village.district_id.id})
        captured = []
        real_render = type(self.env['dharti.message'])._render

        def spy(self, partner, key, booking=None, extra=None, channel='whatsapp'):
            out = real_render(self, partner, key, booking=booking, extra=extra, channel=channel)
            captured.append((key, out))
            return out
        with patch.object(type(self.env['dharti.message']), '_render', spy):
            m, sent = self._replies(transcript='सीड ड्रिल चाहिए, आठ बीघा, गोलावाट, कल', ext='vn4')
        self.assertEqual(m.state, 'parsed')
        self.assertEqual(m.booking_id.field_id.village_id, gulawat)
        received = [out for key, out in captured if key == 'received']
        self.assertTrue(received)
        self.assertIn('3.2 एकड़', received[0])  # 8 bigha x 0.4 acre
        self.assertIn(m.booking_id.name, received[0])
