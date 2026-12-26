import base64
import hashlib
import hmac
from unittest.mock import patch

import requests

from odoo.tests import HttpCase, tagged


def twilio_sign(token, url, params):
    data = url + ''.join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()


@tagged('post_install', '-at_install', 'dharti')
class TestTwilioWhatsApp(HttpCase):

    def setUp(self):
        super().setUp()
        P = self.env['ir.config_parameter'].sudo()
        for k, v in {'wa_provider': 'twilio', 'voice_account_sid': 'AC1', 'voice_auth_token': 'tw-secret',
                     'twilio_wa_from': '+17372212163', 'hook_token': 'hk', 'public_url': ''}.items():
            P.set_param(f'dharti.{k}', v)

    def _post(self, path, params, sign=True):
        url = f"{self.base_url()}{path}?token=hk"
        headers = {'X-Twilio-Signature': twilio_sign('tw-secret', url, params)} if sign else {}
        return self.url_open(url, data=params, headers=headers)

    def test_inbound_text_and_reply_over_twilio(self):
        sent = []

        class R:
            status_code = 201
            def __init__(self, sid): self.sid = sid
            def json(self): return {'sid': self.sid}

        templates = []

        def fake_post(url, timeout=None, auth=None, data=None, json=None, **kw):
            if 'content.twilio.com' in url:
                templates.append(json)
                return R('HXdharti')
            sent.append(data)
            return R('SMout1')

        params = {'From': 'whatsapp:+919888800000', 'Body': 'help', 'NumMedia': '0', 'MessageSid': 'SMin1'}
        self.assertEqual(self._post('/dharti/hook/twilio/whatsapp', params, sign=False).status_code, 403)
        with patch.object(requests, 'post', fake_post):
            r = self._post('/dharti/hook/twilio/whatsapp', params)
        self.assertEqual(r.status_code, 200)
        msg = self.env['dharti.message'].search([('external_id', '=', 'SMin1')])
        self.assertEqual(msg.channel, 'whatsapp')
        self.assertEqual(msg.body, 'help')
        # the Hindi help reply went out on WhatsApp through Twilio, from the trial number
        self.assertTrue(sent)
        self.assertEqual(sent[0]['To'], 'whatsapp:+919888800000')
        self.assertEqual(sent[0]['From'], 'whatsapp:+17372212163')
        self.assertEqual(sent[0]['ContentSid'], 'HXdharti')  # template made once, text goes in {{1}}
        self.assertIn('धरती', sent[0]['ContentVariables'])
        self.assertEqual(len(templates), 1)
        self.assertEqual(self.env['ir.config_parameter'].sudo().get_param('dharti.twilio_wa_content_sid'), 'HXdharti')
        out = self.env['dharti.message'].search([('external_id', '=', 'SMout1')])
        self.assertEqual(out.channel, 'whatsapp')

        # Twilio later reports it undelivered: it is resent by SMS
        with patch.object(type(self.env['dharti.message']), '_sms_ready', return_value=True), \
                patch.object(type(self.env['dharti.message']), '_sms_send', lambda self, t: self.write({'state': 'sent'})):
            r = self._post('/dharti/hook/twilio/whatsapp/status',
                           {'MessageSid': 'SMout1', 'MessageStatus': 'undelivered', 'ErrorCode': '63016'})
        self.assertEqual(r.status_code, 200)
        out.invalidate_recordset()
        self.assertEqual(out.state, 'failed')
        self.assertEqual(out.fallback_id.channel, 'sms')

    def test_confirmation_call_then_sms_if_unanswered(self):
        P = self.env['ir.config_parameter'].sudo()
        P.set_param('dharti.confirm_calls', 'True')
        P.set_param('dharti.confirm_call_via', 'twilio')
        P.set_param('dharti.confirm_call_from', '+14155550100')
        P.set_param('dharti.public_url', self.base_url())
        Msg = self.env['dharti.message']
        farmer = self.env['res.partner'].create({'name': 'Mohan', 'phone': '9888811111', 'is_farmer': True})
        calls = []

        class R:
            status_code = 201
            def json(self): return {'sid': 'CAconfirm1'}

        def fake_post(url, timeout=None, auth=None, data=None, **kw):
            calls.append(data)
            return R()
        with patch.object(requests, 'post', fake_post):
            call = Msg._send_template(farmer, 'received', extra={'service': 'सीड ड्रिल', 'pos': 3,
                                                                  'acres': '3.2', 'village': 'Gulawat'})
        self.assertEqual(call.channel, 'voice')
        self.assertEqual(calls[0]['To'], '+919888811111')
        self.assertEqual(calls[0]['From'], '+14155550100')
        self.assertIn('language="hi-IN"', calls[0]['Twiml'])
        self.assertIn('कतार में आपका नंबर 3', calls[0]['Twiml'])
        self.assertIn('confirm-call', calls[0]['StatusCallback'])

        # not picked up: Twilio reports no-answer, the same news goes by SMS
        sms_sent = []
        with patch.object(type(Msg), '_sms_ready', return_value=True), \
                patch.object(type(Msg), '_sms_send', lambda self, t: (sms_sent.append(t), self.write({'state': 'sent'}))):
            url = f"{self.base_url()}/dharti/hook/twilio/confirm-call?token=hk"
            params = {'CallSid': 'CAconfirm1', 'CallStatus': 'no-answer'}
            r = self.url_open(url, data=params, headers={'X-Twilio-Signature': twilio_sign('tw-secret', url, params)})
        self.assertEqual(r.status_code, 200)
        call.invalidate_recordset()
        self.assertEqual(call.state, 'failed')
        self.assertEqual(call.fallback_id.channel, 'sms')
        self.assertTrue(sms_sent and 'दर्ज' in sms_sent[0])

    def test_spoken_time(self):
        from datetime import datetime
        from ..models.messaging import _spoken_time
        self.assertEqual(_spoken_time(datetime(2026, 12, 27, 6, 0)), 'सुबह 6 बजे')
        self.assertEqual(_spoken_time(datetime(2026, 12, 27, 14, 30)), 'दोपहर 2 बजकर 30 मिनट पर')


@tagged('post_install', '-at_install', 'dharti')
class TestExotelConfirmCall(HttpCase):

    def test_exotel_confirmation_call(self):
        import io
        import wave
        P = self.env['ir.config_parameter'].sudo()
        for k, v in {'confirm_calls': 'True', 'confirm_call_via': 'exotel', 'exotel_sid': 'bbau61', 'exotel_key': 'k',
                     'exotel_token': 't', 'exotel_number': '07314625976', 'exotel_confirm_flow_id': '999',
                     'sarvam_key': 's', 'hook_token': 'hk', 'public_url': 'https://tunnel.example'}.items():
            P.set_param(f'dharti.{k}', v)
        buf = io.BytesIO()
        with wave.open(buf, 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(b'\x01\x00' * 8000)
        wav = buf.getvalue()
        posted = []

        class R:
            def __init__(self, d): self.d = d; self.status_code = 200; self.text = str(d)
            def json(self): return self.d

        def fake_post(url, timeout=None, auth=None, data=None, json=None, headers=None, **kw):
            posted.append((url, data or json))
            if 'sarvam' in url:
                return R({'audios': [base64.b64encode(wav).decode()]})
            return R({'Call': {'Sid': 'exocall1'}})

        Msg = self.env['dharti.message']
        farmer = self.env['res.partner'].create({'name': 'Ramu', 'phone': '9888822222', 'is_farmer': True})
        with patch.object(requests, 'post', fake_post):
            call = Msg._send_template(farmer, 'received', extra={'service': 'रोटावेटर', 'pos': 2,
                                                                  'acres': '4.8', 'village': 'Sanwer'})
        self.assertEqual(call.external_id, 'exocall1')
        tts, connect = posted
        self.assertIn('sarvam.ai', tts[0])
        self.assertEqual(tts[1]['speech_sample_rate'], 8000)
        self.assertIn('/start_voice/999', connect[1]['Url'])
        self.assertEqual(connect[1]['From'], '09888822222')
        self.assertEqual(connect[1]['CallerId'], '07314625976')
        self.assertIn('confirm-status', connect[1]['StatusCallback'])

        # the voicebot service fetches the audio for this call
        r = self.url_open(f"{self.base_url()}/dharti/hook/voicebot/confirm-audio?token=hk&call_sid=exocall1")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, wav)
        self.assertEqual(self.url_open(f"{self.base_url()}/dharti/hook/voicebot/confirm-audio?token=bad&call_sid=exocall1").status_code, 403)

        # not answered: Exotel's status callback triggers the SMS
        with patch.object(type(Msg), '_sms_ready', return_value=True), \
                patch.object(type(Msg), '_sms_send', lambda self, t: self.write({'state': 'sent'})):
            r = self.url_open(f"{self.base_url()}/dharti/hook/exotel/confirm-status?token=hk",
                              data={'CallSid': 'exocall1', 'Status': 'no-answer'})
        self.assertEqual(r.status_code, 200)
        call.invalidate_recordset()
        self.assertEqual(call.fallback_id.channel, 'sms')
