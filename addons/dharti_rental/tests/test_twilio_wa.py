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
