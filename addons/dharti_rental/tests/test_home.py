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


@tagged('post_install', '-at_install', 'dharti')
class TestGuidedCall(TransactionCase):
    """The call asks one question at a time; each answer is checked before the next one."""

    def setUp(self):
        super().setUp()
        Msg = type(self.env['dharti.message'])
        self.heard = []
        patches = [patch.object(Msg, '_tts', lambda s, text: b'RIFFwav' + text.encode()[:20]),
                   patch.object(Msg, '_transcribe', lambda s, audio, mime: self.heard.pop(0)),
                   patch.object(Msg, '_send', lambda *a, **k: False),
                   patch.object(Msg, '_confirm_calls_ready', lambda s: False)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.village = self.env['dharti.village'].search([('name', '=', 'Gulawat')], limit=1) or \
            self.env['dharti.village'].create({'name': 'Gulawat', 'name_hi': 'गुलावट',
                                               'district_id': self.env['dharti.district'].search([], limit=1).id})

    def test_question_by_question(self):
        sess = self.env['dharti.voice.session'].create({'call_sid': 'CALL1', 'phone': '+919822200001'})
        wav, nxt = sess._turn('start', b'')
        self.assertEqual(nxt, 'name')
        audio = b'x' * 2000
        self.heard = ['मेरा नाम रमेश पटेल है', 'गोलावाट', 'कुछ नहीं', 'सीड ड्रिल', 'आठ', 'कल']
        self.assertEqual(sess._turn('name', audio)[1], 'village')
        self.assertEqual(sess._turn('village', audio)[1], 'machine')     # vowel slip still matched
        self.assertEqual(sess._turn('machine', audio)[1], 'machine')     # not understood: asked again
        self.assertEqual(sess._turn('machine', audio)[1], 'size')
        self.assertEqual(sess._turn('size', audio)[1], 'when')           # a bare number is taken as bigha
        self.assertEqual(sess._turn('when', audio)[1], 'finish')
        sess._turn('finish', b'')
        p = self.env['res.partner'].search([('phone', 'like', '9822200001')])
        self.assertEqual(p.name, 'Ramesh Patel')        # English screens
        self.assertEqual(p.dharti_name_hi, 'रमेश पटेल')  # Hindi screens and Hindi messages
        b = self.env['dharti.booking'].search([('farmer_id', '=', p.id)])
        self.assertEqual(b.service_id, self.env.ref('dharti_rental.svc_seed_drill'))
        self.assertEqual(b.village_id, self.village)
        self.assertAlmostEqual(b.field_id.area_acres, 8 * self.village.district_id.bigha_in_acres, 2)
        self.assertEqual(sess.state, 'done')

    def test_known_farmer_skips_name(self):
        p = self.env['res.partner'].create({'name': 'Kailash', 'phone': '9822200002', 'is_farmer': True})
        sess = self.env['dharti.voice.session'].create({'call_sid': 'CALL2', 'phone': '+919822200002', 'partner_id': p.id})
        self.assertEqual(sess._turn('start', b'')[1], 'village')


@tagged('post_install', '-at_install', 'dharti')
class TestToolRequest(TransactionCase):

    def test_tool_request_hand_over_and_settle(self):
        Msg = type(self.env['dharti.message'])
        with patch.object(Msg, '_send', lambda *a, **k: False):
            farmer = self.env['res.partner'].create({'name': 'Gopal', 'phone': '9833300001', 'is_farmer': True})
            village = self.env['dharti.village'].search([], limit=1)
            field = self.env['dharti.field'].create({'farmer_id': farmer.id, 'village_id': village.id,
                                                     'entered_value': 2, 'entered_unit': 'acre'})
            svc = self.env.ref('dharti_rental.svc_small_tools')
            b = self.env['dharti.booking'].create({'farmer_id': farmer.id, 'field_id': field.id, 'service_id': svc.id})
            act = b.action_hand_over_tool()
            tool = self.env['maintenance.equipment'].search([('dharti_is_tool', '=', True), ('dharti_status', '=', 'ready')]
                                                            ).filtered(lambda e: not e.dharti_current_loan_id)[:1]
            loan = self.env['dharti.tool.loan'].with_context(**act['context']).create({'equipment_id': tool.id})
            self.assertEqual(loan.booking_id, b)
            self.assertEqual(b.state, 'in_progress')
            loan.write({'condition_in': 'good'})
            loan.action_check_in()
            loan.action_settle()
            self.assertEqual(b.state, 'billed')


@tagged('post_install', '-at_install', 'dharti')
class TestPickOperator(TransactionCase):

    def test_chosen_operator_is_sent(self):
        Msg = type(self.env['dharti.message'])
        with patch.object(Msg, '_send', lambda *a, **k: False), \
                patch.object(type(self.env['dharti.booking']), '_drive_minutes', lambda *a: (10, 'straight')):
            farmer = self.env['res.partner'].create({'name': 'Hari', 'phone': '9844400001', 'is_farmer': True})
            village = self.env['dharti.village'].search([], limit=1)
            field = self.env['dharti.field'].create({'farmer_id': farmer.id, 'village_id': village.id,
                                                     'entered_value': 2, 'entered_unit': 'acre'})
            svc = self.env.ref('dharti_rental.svc_rotavator')
            b = self.env['dharti.booking'].create({'farmer_id': farmer.id, 'field_id': field.id, 'service_id': svc.id,
                                                   'planned_hours': 2})
            ops = self.env['dharti.booking'].operators_for(b.id)
            self.assertTrue(ops)
            pick = self.env['hr.employee'].browse(ops[-1]['id'])
            b.operator_pref_id = pick
            b.with_context(dharti_skip_queue_check=True).action_schedule()
            self.assertEqual(b.operator_id, pick)


@tagged('post_install', '-at_install', 'dharti')
class TestDemoSafety(TransactionCase):
    """Demo farmers have made-up numbers: nothing may ever leave for them."""

    def test_demo_farmer_never_contacted(self):
        Msg = self.env['dharti.message']
        p = self.env['res.partner'].create({'name': 'Demo Kisan', 'phone': '+91 90000 99999', 'is_farmer': True,
                                            'dharti_demo': True})
        with patch('requests.post') as post, patch('requests.get') as get:
            m1 = Msg._send_template(p, 'name_saved')
            m2 = Msg._send(p, 'नमस्ते')
            self.assertFalse(Msg._confirm_call(p, 'नमस्ते', 'नमस्ते') if hasattr(Msg, '_confirm_call') else False)
            post.assert_not_called()
            get.assert_not_called()
        self.assertEqual((m1 | m2).mapped('state'), ['demo', 'demo'])

    def test_home_has_charts(self):
        c = self.env['dharti.board'].owner_home()['charts']
        self.assertEqual(len(c['weeks']), 10)
        self.assertIn('machines', c)
        self.assertIn('operators', c)
