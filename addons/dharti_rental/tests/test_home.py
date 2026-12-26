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
        self.assertEqual(sess._turn('when', audio)[1], 'confirm')        # everything is read back
        self.assertEqual(sess._turn('confirm', b'', '8')[1], 'finish')   # 8 = correct
        sess._turn('finish', b'')
        p = self.env['res.partner'].search([('phone', 'like', '9822200001')])
        self.assertEqual(p.name, 'Ramesh Patel')        # English screens
        self.assertEqual(p.dharti_name_hi, 'रमेश पटेल')  # Hindi screens and Hindi messages
        b = self.env['dharti.booking'].search([('farmer_id', '=', p.id)])
        self.assertEqual(b.service_id, self.env.ref('dharti_rental.svc_seed_drill'))
        self.assertEqual(b.village_id, self.village)
        self.assertAlmostEqual(b.field_id.area_acres, 8 * self.village.district_id.bigha_in_acres, 2)
        self.assertEqual(sess.state, 'done')

    def test_read_back_and_change(self):
        sess = self.env['dharti.voice.session'].create({'call_sid': 'CALL3', 'phone': '+919822200003'})
        sess._turn('start', b'')
        audio = b'x' * 2000
        self.heard = ['सुरेश यादव', 'गुलावट', 'रोटावेटर', '5 बीघा', 'परसों', 'सुरेश यादव', 'गुलावट', 'रोटावेटर', '6 बीघा', 'कल', 'हाँ सही है']
        self.assertEqual(sess._turn('name', audio)[1], 'village')        # a plain name is taken as it was heard
        for step in ('village', 'machine', 'size'):
            sess._turn(step, audio)
        self.assertEqual(sess._turn('when', audio)[1], 'confirm')
        self.assertEqual(sess._turn('confirm', b'', '9')[1], 'name')     # 9 = change: asked again from the start
        for step in ('name', 'village', 'machine', 'size'):
            sess._turn(step, audio)
        self.assertEqual(sess._turn('when', audio)[1], 'confirm')
        self.assertEqual(sess._turn('confirm', audio)[1], 'finish')      # spoken 'हाँ' works like 8
        a = sess._get('answers')
        self.assertEqual(a['size']['value'], 6)
        self.assertTrue(a['_confirmed'])

    def test_noise_is_not_a_name(self):
        sess = self.env['dharti.voice.session'].create({'call_sid': 'CALL6', 'phone': '+919822200008'})
        sess._turn('start', b'')
        self.heard = ['कमी पड़ गई जी', 'हेलो हेलो', 'बबलू']
        self.assertEqual(sess._turn('name', b'x' * 2000)[1], 'name')      # not a name: asked again
        self.assertEqual(sess._turn('name', b'x' * 2000)[1], 'village')   # asked twice: move on without a name
        self.assertFalse(sess._get('answers').get('name'))

    def test_unclear_answer_is_read_back(self):
        sess = self.env['dharti.voice.session'].create({'call_sid': 'CALL4', 'phone': '+919822200004'})
        sess._turn('start', b'')
        self.heard = ['राम', 'बाजार वाला गाँव']
        sess._turn('name', b'x' * 2000)
        said = []
        with patch.object(type(sess), '_say', lambda s, *parts: said.append(' '.join(p for p in parts if p)) or b''):
            sess._turn('village', b'x' * 2000)
        self.assertIn('मैंने सुना: बाजार वाला गाँव', said[0])

    def test_always_ask_name(self):
        self.env['ir.config_parameter'].sudo().set_param('dharti.call_ask_name', 'True')
        p = self.env['res.partner'].create({'name': 'Kailash', 'phone': '9822200005', 'is_farmer': True})
        sess = self.env['dharti.voice.session'].create({'call_sid': 'CALL5', 'phone': '+919822200005', 'partner_id': p.id})
        self.assertEqual(sess._turn('start', b'')[1], 'name')

    def test_shared_phone_new_name(self):
        """Two people on one phone: each new name is its own farmer, the same name again is not a duplicate."""
        self.env['ir.config_parameter'].sudo().set_param('dharti.call_ask_name', 'True')
        owner = self.env['res.partner'].create({'name': 'Kailash Patel', 'phone': '9822200006', 'is_farmer': True,
                                                'dharti_village_id': self.village.id})
        def call(sid, name):
            sess = self.env['dharti.voice.session'].create({'call_sid': sid, 'phone': '+919822200006', 'partner_id': owner.id})
            sess._turn('start', b'')
            self.heard = [name, 'गुलावट', 'रोटावेटर', '4 बीघा', 'कल']
            for step in ('name', 'village', 'machine', 'size', 'when'):
                sess._turn(step, b'x' * 2000)
            sess._turn('confirm', b'', '8')
            sess._turn('finish', b'')
            return self.env['dharti.booking'].search([('farmer_id.dharti_phone_key', '=', '9822200006')], order='id desc', limit=1)
        b1 = call('S1', 'मेरा नाम सुरेश यादव है')
        b2 = call('S2', 'सुरेश यादव')
        b3 = call('S3', 'कैलाश पटेल')
        self.assertEqual(b1.farmer_id.name, 'Suresh Yadav')
        self.assertEqual(b1.farmer_id.dharti_phone_owner_id, owner)
        self.assertEqual(b2.farmer_id, b1.farmer_id)          # same name again: same farmer, no duplicate
        self.assertEqual(b3.farmer_id, owner)                 # the phone's owner
        self.assertEqual(self.env['res.partner'].search_count([('dharti_phone_key', '=', '9822200006')]), 2)

    def test_shared_phone_by_text(self):
        owner = self.env['res.partner'].create({'name': 'Kailash Patel', 'phone': '9822200007', 'is_farmer': True,
                                                'dharti_village_id': self.village.id})
        Msg = self.env['dharti.message']
        Msg._ingest('whatsapp', '+919822200007', body='मेरा नाम गोपाल वर्मा है, rotavator 5 bigha Gulawat kal', external_id='W1')
        Msg._ingest('whatsapp', '+919822200007', body='rotavator 3 bigha Gulawat parso', external_id='W2')
        farmers = self.env['dharti.booking'].search([('farmer_id.dharti_phone_key', '=', '9822200007')]).mapped('farmer_id')
        dbg = (farmers.mapped('name'), Msg.search([('external_id','in',('W1','W2'))]).mapped(lambda m: (m.state, m.error, m.partner_id.name)))
        self.assertEqual(set(farmers.mapped('name')), {'Gopal Varma', 'Kailash Patel'}, dbg)  # no name given: the phone's owner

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


@tagged('post_install', '-at_install', 'dharti')
class TestOperatorAccess(TransactionCase):

    def test_login_and_accept(self):
        Emp = self.env['hr.employee']
        e = Emp.create({'name': 'Test Chalak', 'is_dharti_operator': True})
        made = e._dharti_make_logins('x-test-pass-1', demo=True)
        self.assertEqual(made[0][1][:4], 'test')
        self.assertTrue(e.user_id.has_group('dharti_rental.group_dharti_operator'))
        self.assertEqual(e.user_id.action_id.id, self.env.ref('dharti_rental.action_my_jobs').id)
        svc = self.env.ref('dharti_rental.svc_rotavator')
        v = self.env['dharti.village'].search([], limit=1)
        f = self.env['res.partner'].create({'name': 'Kisan T', 'phone': '+91 90000 77777', 'is_farmer': True,
                                            'dharti_demo': True, 'dharti_village_id': v.id})
        fld = self.env['dharti.field'].create({'farmer_id': f.id, 'village_id': v.id, 'entered_value': 2, 'entered_unit': 'acre'})
        b = self.env['dharti.booking'].create({'farmer_id': f.id, 'field_id': fld.id, 'service_id': svc.id})
        b.write({'state': 'scheduled', 'operator_id': e.id})
        b.with_user(e.user_id).action_job_accept()
        self.assertTrue(b.operator_accepted_at)


@tagged('post_install', '-at_install', 'dharti')
class TestTestPhone(TransactionCase):
    """With one phone to test on, test mode sends everything there and says who it was for."""

    def test_redirect(self):
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_param('dharti.test_phone', '9811100000')
        ICP.set_param('dharti.test_redirect', 'True')
        Msg = self.env['dharti.message']
        demo = self.env['res.partner'].create({'name': 'Demo Kisan', 'phone': '+91 90000 99998', 'is_farmer': True,
                                               'dharti_demo': True})
        self.assertEqual(Msg._dest_phone(demo.phone, True), '9811100000')
        self.assertFalse(Msg.with_context(dharti_bulk=True)._dest_phone(demo.phone, True))  # no blasts from crons
        self.assertFalse(Msg.with_context(dharti_demo_load=True)._dest_phone(demo.phone, True))
        with patch.object(type(Msg), '_sms_ready', lambda s: True), \
                patch.object(type(Msg), '_confirm_calls_ready', lambda s: False), \
                patch.object(type(Msg), '_sms_send', lambda s, t: s.write({'state': 'sent'})):
            m = Msg._send_template(demo, 'name_saved')
        self.assertEqual(m.phone, '9811100000')
        self.assertTrue(m.body.startswith('[टेस्ट: Demo Kisan]'))
        ICP.set_param('dharti.test_redirect', 'False')
        self.assertFalse(Msg._dest_phone(demo.phone, True))

    def test_late_tool_search(self):
        from odoo import fields as F
        L = self.env['dharti.tool.loan']
        real = L.search_count([('state', '=', 'out'), ('due_date', '<', F.Date.context_today(L))])
        self.assertEqual(L.search_count([('is_late', '=', True)]), real)
        self.assertEqual(L.search_count([('is_late', '=', False)]), L.search_count([]) - real)
