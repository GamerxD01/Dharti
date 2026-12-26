import base64
import hashlib
import hmac
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import TransactionCase, tagged

from ..models.messaging import sms_segments


@tagged('post_install', '-at_install', 'dharti')
class TestKeypad(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env['dharti.booking'].search([('state', '=', 'request')]).write({'state': 'cancelled'})
        P = env['ir.config_parameter'].sudo()
        for k, v in {'wa_token': 't', 'wa_phone_id': '1', 'wa_template': 'dharti_update', 'sms_url': 'http://gw',
                     'sms_user': 'u', 'voice_auth_token': 'tw-secret'}.items():
            P.set_param(f'dharti.{k}', v)
        env.company.l10n_in_upi_id = 'dharti@upi'
        d = env['dharti.district'].create({'name': 'K district', 'bigha_in_acres': 0.25})
        cls.village = env['dharti.village'].create({'name': 'Sanwer', 'district_id': d.id, 'latitude': 22.97, 'longitude': 75.82})
        cls.keypad = env['res.partner'].create({'name': 'Kallu', 'phone': '9111111111', 'is_farmer': True,
                                                'dharti_village_id': cls.village.id, 'dharti_phone_kind': 'keypad'})
        cls.smart = env['res.partner'].create({'name': 'Sonu', 'phone': '9222222222', 'is_farmer': True,
                                               'dharti_village_id': cls.village.id, 'dharti_phone_kind': 'smartphone'})
        cls.sent = []
        M = type(env['dharti.message'])
        cls._p1 = patch.object(M, '_sms_send', lambda self, text: (cls.sent.append(('sms', text)), self.write({'state': 'sent'})))
        cls._p2 = patch.object(M, '_wa_send', lambda self, text: (cls.sent.append(('wa', text)), self.write({'state': 'sent'})))
        cls._p1.start(); cls._p2.start()
        cls.addClassCleanup(cls._p1.stop); cls.addClassCleanup(cls._p2.stop)

    def setUp(self):
        super().setUp()
        self.sent.clear()

    def _sms_in(self, partner, text, ext):
        return self.env['dharti.message']._ingest('sms', '+91' + partner.phone, body=text, external_id=ext)

    def test_keypad_never_gets_whatsapp(self):
        self.env['dharti.message']._send_template(self.keypad, 'help')
        self.env['dharti.message']._send_template(self.smart, 'help')
        self.assertEqual([c for c, _t in self.sent], ['sms', 'wa'])

    def test_sms_is_short(self):
        self.assertEqual(sms_segments('a' * 160), 1)
        self.assertEqual(sms_segments('क' * 70), 1)
        self.assertEqual(sms_segments('क' * 71), 2)
        msg = self.env['dharti.message']._send_template(self.keypad, 'missed_call')
        self.assertLessEqual(msg.sms_parts, 2)

    def test_sms_booking_and_commands(self):
        m = self._sms_in(self.keypad, 'ROTA 12 BIGHA SANWER KAL', 'k1')
        self.assertEqual(m.state, 'parsed')
        b = m.booking_id
        self.assertEqual(b.service_id, self.env.ref('dharti_rental.svc_rotavator'))
        self.assertAlmostEqual(b.field_id.area_acres, 3.0)
        self.assertEqual(b.needed_from, fields.Date.context_today(b) + timedelta(days=1))
        self.assertTrue(self.sent and self.sent[-1][0] == 'sms')

        self.sent.clear()
        self._sms_in(self.keypad, 'कब', 'k2')
        self.assertIn(b.name, self.sent[-1][1])

        self.sent.clear()
        self._sms_in(self.keypad, 'BAKI', 'k3')
        self.assertIn('कोई बाकी नहीं', self.sent[-1][1])

        self._sms_in(self.keypad, 'radd', 'k4')
        self.assertEqual(b.state, 'cancelled')

    def test_unclear_sms_gets_help(self):
        m = self._sms_in(self.keypad, 'namaste bhaiya', 'k5')
        self.assertEqual(m.state, 'needs_staff')
        self.assertIn('ROTA 12 BIGHA', self.sent[-1][1])

    def test_whatsapp_marks_smartphone(self):
        p = self.env['res.partner'].create({'name': 'New', 'phone': '9333333333', 'is_farmer': True,
                                            'dharti_village_id': self.village.id})
        self.env['dharti.message']._ingest('whatsapp', '919333333333', body='hello', external_id='w9')
        self.assertEqual(p.dharti_phone_kind, 'smartphone')

    def test_bill_sms_shows_offline_upi(self):
        text = self.env['dharti.message']._render(self.keypad, 'billed', extra={'amount': 900, 'invoice': 'INV/1'},
                                                  channel='sms')
        self.assertIn('*99#', text)
        self.assertIn('dharti@upi', text)

    def test_voice_call_becomes_booking(self):
        Msg = self.env['dharti.message']
        url = 'https://x.trycloudflare.com/dharti/hook/voice/recorded?token=t'
        params = {'From': '+919111111111', 'CallSid': 'CA1'}
        good = base64.b64encode(hmac.new(b'tw-secret', (url + 'CallSidCA1From+919111111111').encode(),
                                         hashlib.sha1).digest()).decode()
        self.assertTrue(Msg._twilio_valid(url, params, good))
        self.assertFalse(Msg._twilio_valid(url, params, 'nope'))
        with patch.object(type(Msg), '_transcribe', return_value='मुझे सांवेर में 12 बीघा के लिए रोटावेटर चाहिए'):
            m = Msg._ingest('voice', '+919111111111', kind='audio', external_id='CA1', audio=(b'RIFF', 'audio/wav'))
        self.assertEqual(m.state, 'parsed')
        self.assertEqual(m.booking_id.channel, 'voice_call')

    def test_missed_call_is_called_back(self):
        P = self.env['ir.config_parameter'].sudo()
        for k, v in {'voice_account_sid': 'AC1', 'voice_number': '+15550001111',
                     'public_url': 'https://x.trycloudflare.com', 'hook_token': 'tok'}.items():
            P.set_param(f'dharti.{k}', v)
        calls = []

        class R:
            status_code = 201
            def json(self): return {'sid': 'CA77'}

        def fake_post(url, data=None, auth=None, timeout=None, **kw):
            calls.append((url, data, auth))
            return R()
        with patch('odoo.addons.dharti_rental.models.messaging.requests.post', side_effect=fake_post):
            m = self.env['dharti.message']._ingest('missed_call', '+919111111111', body='Missed call', kind='call',
                                                   external_id='mc1')
            self.env['dharti.message']._ingest('missed_call', '+919111111111', body='Missed call', kind='call',
                                               external_id='mc2')
        self.assertEqual(m.state, 'done')
        self.assertEqual(len(calls), 1)  # second missed call within 10 min is not called again
        url, data, auth = calls[0]
        self.assertIn('/Accounts/AC1/Calls.json', url)
        self.assertEqual(data['To'], '+919111111111')
        self.assertEqual(data['Url'], 'https://x.trycloudflare.com/dharti/hook/voice/answer?token=tok')
        self.assertEqual(auth, ('AC1', 'tw-secret'))

    def test_twilio_sms_fallback(self):
        P = self.env['ir.config_parameter'].sudo()
        P.set_param('dharti.sms_url', ''); P.set_param('dharti.sms_user', '')
        for k, v in {'voice_account_sid': 'AC1', 'voice_number': '+15550001111', 'twilio_sms': 'True'}.items():
            P.set_param(f'dharti.{k}', v)
        posts = []

        class R:
            status_code = 201
            def json(self): return {'sid': 'SM1'}
        self._p1.stop()
        try:
            with patch('odoo.addons.dharti_rental.models.messaging.requests.post',
                       side_effect=lambda url, **kw: (posts.append((url, kw['data'])), R())[1]):
                m = self.env['dharti.message']._send_template(self.keypad, 'help')
        finally:
            self._p1.start()
        self.assertEqual(m.state, 'sent')
        self.assertIn('/Messages.json', posts[0][0])
        self.assertEqual(posts[0][1]['To'], '+919111111111')

    def test_call_me_command(self):
        with patch.object(type(self.env['dharti.message']), '_twilio_callback', return_value=True) as cb:
            m = self._sms_in(self.keypad, 'call me', 'k-call')
        self.assertEqual(m.state, 'done')
        cb.assert_called_once()

    def test_exotel_call_and_fast2sms(self):
        P = self.env['ir.config_parameter'].sudo()
        for k, v in {'voice_provider': 'exotel', 'exotel_sid': 'dharti1', 'exotel_key': 'k', 'exotel_token': 't',
                     'exotel_number': '08012345678', 'exotel_flow_id': '555', 'exotel_host': 'api.in.exotel.com',
                     'sms_url': '', 'sms_user': '', 'fast2sms_key': 'F2S'}.items():
            P.set_param(f'dharti.{k}', v)
        posts, gets = [], []

        class R:
            status_code = 200
            content = b'1'
            def __init__(self, d): self.d = d
            def json(self): return self.d
        with patch('odoo.addons.dharti_rental.models.messaging.requests.post',
                   side_effect=lambda url, **kw: (posts.append((url, kw)), R({'Call': {'Sid': 'EX1'}}))[1]):
            m = self.env['dharti.message']._twilio_callback('+919111111111', self.keypad)
        self.assertEqual(m.state, 'sent')
        url, kw = posts[0]
        self.assertEqual(url, 'https://api.in.exotel.com/v1/Accounts/dharti1/Calls/connect.json')
        self.assertEqual(kw['data']['From'], '09111111111')
        self.assertEqual(kw['data']['Url'], 'http://my.in.exotel.com/dharti1/exoml/start_voice/555')
        self.assertEqual(kw['auth'], ('k', 't'))

        self._p1.stop()
        try:
            with patch('odoo.addons.dharti_rental.models.messaging.requests.get',
                       side_effect=lambda url, **kw: (gets.append((url, kw)), R({'return': True, 'request_id': 'F1'}))[1]):
                s = self.env['dharti.message']._send_template(self.keypad, 'help')
        finally:
            self._p1.start()
        self.assertEqual(s.state, 'sent')
        self.assertEqual(gets[0][1]['params']['route'], 'q')
        self.assertEqual(gets[0][1]['params']['numbers'], '9111111111')
        self.assertEqual(gets[0][1]['headers']['authorization'], 'F2S')

    def test_keypad_menu_digit(self):
        drill = self.env.ref('dharti_rental.svc_seed_drill')
        self.env['dharti.field'].create({'farmer_id': self.keypad.id, 'village_id': self.village.id, 'name': 'Khet',
                                         'entered_value': 8, 'entered_unit': 'bigha'})
        m = self.env['dharti.message'].with_context(dharti_service_id=drill.id)._ingest(
            'voice', '+91' + self.keypad.phone, body='Keypad 2: seed drill', external_id='ivr1')
        self.assertEqual(m.state, 'parsed')
        self.assertEqual(m.booking_id.service_id, drill)
        self.assertEqual(m.booking_id.channel, 'voice_call')
        self.assertIn('sms', [c for c, _t in self.sent])
        # an unknown caller with no village is handed to staff and gets the SMS help text
        u = self.env['dharti.message'].with_context(dharti_service_id=drill.id)._ingest(
            'voice', '+919333333333', body='Keypad 2', external_id='ivr2')
        self.assertEqual(u.state, 'needs_staff')

    def test_company_number_is_not_a_farmer(self):
        self.env.company.partner_id.phone = '9444444444'
        m = self.env['dharti.message']._ingest('voice', '+919444444444', body='Keypad 2', external_id='co1')
        self.assertFalse(m.partner_id)
