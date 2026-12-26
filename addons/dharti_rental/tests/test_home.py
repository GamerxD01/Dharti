from unittest.mock import patch
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'dharti')
class TestOwnerHome(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Board = cls.env['dharti.board']
        cls.tractor = cls.env['maintenance.equipment'].search(
            [('dharti_kind_id', '=', cls.env.ref('dharti_rental.kind_tractor').id)], limit=1)

    def test_home_lists_broken_machine_and_fixed_clears_it(self):
        self.tractor.dharti_status = 'down'
        home = self.Board.owner_home()
        self.assertIn(self.tractor.id, [m['id'] for m in home['down']])
        self.tractor.action_dharti_back_in_service()
        self.assertNotIn(self.tractor.id, [m['id'] for m in self.Board.owner_home()['down']])

    def test_serviced_resets_the_count(self):
        t = self.tractor
        t.write({'dharti_service_interval': 250})
        t.dharti_last_service_hours = t.dharti_engine_hours - 300
        self.assertTrue(t.dharti_service_due)
        self.assertIn(t.id, [m['id'] for m in self.Board.owner_home()['service_due']])
        t.action_dharti_serviced()
        self.assertFalse(t.dharti_service_due)
        self.assertEqual(t.dharti_hours_to_service, 250)

    def test_messages_needing_a_person_show_what_was_said(self):
        m = self.env['dharti.message'].create({'direction': 'in', 'channel': 'sms', 'phone': '+919812345678',
                                               'body': 'kal tractor chahiye', 'state': 'needs_staff',
                                               'error': 'Village not understood.'})
        home = self.Board.owner_home()
        self.assertEqual(home['messages'][0]['id'], m.id)
        self.assertEqual(home['messages'][0]['phone'], '9812345678')
        self.assertEqual(home['messages'][0]['said'], 'kal tractor chahiye')

    def test_machines_simple_and_hindi_names(self):
        rows = self.Board.machines_simple()['machines']
        self.assertTrue(any(r['id'] == self.tractor.id for r in rows))
        self.Board.set_language('hi')
        self.assertEqual(self.env.user.lang, 'hi_IN')
        hi = self.Board.with_context(lang='hi_IN')._eq_label(self.tractor)[0]
        self.assertTrue(hi.startswith('ट्रैक्टर '), hi)
        self.Board.set_language('en')
        self.assertEqual(self.env.user.lang, 'en_US')


@tagged('post_install', '-at_install', 'dharti')
class TestFarmerName(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.village = cls.env['dharti.village'].search([], limit=1)
        cls.sent = []
        p = patch.object(type(cls.env['dharti.message']), '_send',
                         lambda self, partner, text, *a, **k: cls.sent.append(text))
        p.start(); cls.addClassCleanup(p.stop)

    def _in(self, body, phone, ch='sms'):
        return self.env['dharti.message']._ingest(ch, phone, body=body, external_id=f'{phone}-{len(self.sent)}-{body[:8]}')

    def test_name_in_the_booking_message(self):
        self._in(f'mera naam ramesh patel hai, seed drill 8 bigha {self.village.name} kal', '+919811100001')
        p = self.env['res.partner'].search([('phone', 'like', '9811100001')])
        self.assertEqual(p.name, 'Ramesh Patel')
        self.assertFalse(p.dharti_name_missing)

    def test_hindi_name_in_voice_text(self):
        Msg = self.env['dharti.intake']
        self.assertEqual(Msg._extract_name('मेरा नाम रमेश पटेल है, सीड ड्रिल चाहिए'), 'रमेश पटेल')
        self.assertEqual(Msg._extract_name('naam: Suresh'), 'Suresh')
        self.assertFalse(Msg._extract_name('seed drill 8 bigha kal'))

    def test_no_name_then_name_reply(self):
        self._in(f'seed drill 8 bigha {self.village.name} kal', '+919811100002')
        p = self.env['res.partner'].search([('phone', 'like', '9811100002')])
        self.assertTrue(p.dharti_name_missing)
        self.assertNotIn('Farmer', self.sent[-1])  # the reply says किसान जी, not "Farmer 0002"
        self.assertIn(p.id, [f['id'] for f in self.env['dharti.board'].owner_home()['no_name']])
        bookings = self.env['dharti.booking'].search([('farmer_id', '=', p.id)])
        bookings.write({'state': 'cancelled'})
        self.assertNotIn(p.id, [f['id'] for f in self.env['dharti.board'].owner_home()['no_name']])
        bookings.write({'state': 'request'})
        m = self._in('Mohan Lal', '+919811100002')
        self.assertEqual(p.name, 'Mohan Lal')
        self.assertFalse(p.dharti_name_missing)
        self.assertEqual(m.state, 'done')

    def test_typed_name_clears_flag(self):
        p = self.env['res.partner'].create({'name': 'Farmer 1234', 'phone': '9811100003', 'is_farmer': True,
                                            'dharti_name_missing': True})
        p.name = 'Kailash'
        self.assertFalse(p.dharti_name_missing)
