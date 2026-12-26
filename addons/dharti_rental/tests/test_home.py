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
