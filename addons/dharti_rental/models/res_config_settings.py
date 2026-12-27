import secrets

import requests

from odoo import _, fields, models
from odoo.exceptions import UserError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dharti_wa_token = fields.Char('WhatsApp access token', config_parameter='dharti.wa_token')
    dharti_wa_phone_id = fields.Char('WhatsApp phone number ID', config_parameter='dharti.wa_phone_id')
    dharti_wa_verify_token = fields.Char('Webhook verify token', config_parameter='dharti.wa_verify_token')
    dharti_wa_app_secret = fields.Char('Meta app secret', config_parameter='dharti.wa_app_secret')
    dharti_wa_template = fields.Char('Approved template name', config_parameter='dharti.wa_template')
    dharti_wa_template_lang = fields.Char('Template language', config_parameter='dharti.wa_template_lang', default='hi')
    dharti_wa_provider = fields.Selection([('meta', 'Meta WhatsApp Cloud API'), ('twilio', 'Twilio WhatsApp')],
                                          'WhatsApp through', config_parameter='dharti.wa_provider', default='meta')
    dharti_twilio_wa_from = fields.Char('Twilio WhatsApp number', config_parameter='dharti.twilio_wa_from',
                                        help="The sender on Twilio's 'Try out WhatsApp' page, e.g. +17372212163.")
    dharti_confirm_calls = fields.Boolean('Confirm bookings by phone call', config_parameter='dharti.confirm_calls',
                                          help="Calls the farmer in Hindi when a request is queued and when the machine "
                                               "is booked. If the call is not picked up, the same message goes by SMS.")
    dharti_confirm_call_via = fields.Selection([('exotel', 'Exotel (Indian number, Sarvam voice)'), ('twilio', 'Twilio')],
                                               'Call through', config_parameter='dharti.confirm_call_via', default='exotel')
    dharti_exotel_confirm_flow_id = fields.Char('Exotel confirm flow ID', config_parameter='dharti.exotel_confirm_flow_id',
                                                help="A second Exotel flow: Voicebot (wss://VOICE-TUNNEL/media?token=TOKEN&mode=confirm) → Hangup.")
    dharti_confirm_call_from = fields.Char('Call from (Twilio number)', config_parameter='dharti.confirm_call_from',
                                           help="A number you bought in Twilio, e.g. +1 415 555 0100.")
    dharti_confirm_call_voice = fields.Char('Hindi voice', config_parameter='dharti.confirm_call_voice',
                                            help="Optional, e.g. Google.hi-IN-Standard-A. Empty uses your Twilio account's Hindi voice.")
    dharti_wa_waba_id = fields.Char('WhatsApp business account ID', config_parameter='dharti.wa_waba_id',
                                    help="'Messaging account ID' on Meta's API Setup page.")
    dharti_wa_version = fields.Char('Graph API version', config_parameter='dharti.wa_version', default='v21.0')

    dharti_sms_url = fields.Char('SMS gateway URL', config_parameter='dharti.sms_url')
    dharti_sms_user = fields.Char('SMS gateway username', config_parameter='dharti.sms_user')
    dharti_sms_password = fields.Char('SMS gateway password', config_parameter='dharti.sms_password')
    dharti_sms_signing_key = fields.Char('SMS webhook signing key', config_parameter='dharti.sms_signing_key')

    dharti_sarvam_key = fields.Char('Sarvam API key', config_parameter='dharti.sarvam_key')
    dharti_sarvam_model = fields.Char('Sarvam STT model', config_parameter='dharti.sarvam_model', default='saaras:v3')
    dharti_hook_token = fields.Char('Missed-call webhook token', config_parameter='dharti.hook_token')

    dharti_voice_account_sid = fields.Char('Twilio account SID', config_parameter='dharti.voice_account_sid')
    dharti_voice_auth_token = fields.Char('Twilio auth token', config_parameter='dharti.voice_auth_token')
    dharti_voice_number = fields.Char('Twilio phone number', config_parameter='dharti.voice_number',
                                      help="In +1... form, as shown in the Twilio console.")
    dharti_twilio_sms = fields.Boolean('Send SMS through Twilio', config_parameter='dharti.twilio_sms',
                                       help="Used when no Android gateway is set up. Indian carriers may filter SMS "
                                            "from numbers without DLT registration.")
    dharti_voice_provider = fields.Selection([('exotel', 'Exotel (Indian number)'), ('twilio', 'Twilio')],
                                             'Voice provider', config_parameter='dharti.voice_provider', default='twilio')
    dharti_exotel_sid = fields.Char('Exotel account SID', config_parameter='dharti.exotel_sid')
    dharti_exotel_key = fields.Char('Exotel API key', config_parameter='dharti.exotel_key')
    dharti_exotel_token = fields.Char('Exotel API token', config_parameter='dharti.exotel_token')
    dharti_exotel_host = fields.Selection([('api.exotel.com', 'Singapore (my.exotel.com)'),
                                           ('api.in.exotel.com', 'Mumbai (my.in.exotel.com)')],
                                          'Exotel region', config_parameter='dharti.exotel_host', default='api.exotel.com')
    dharti_exotel_number = fields.Char('ExoPhone', config_parameter='dharti.exotel_number')
    dharti_wa_display_number = fields.Char('WhatsApp number farmers write to', config_parameter='dharti.wa_display_number',
                                           help="Shown on the public live page (/dharti/live).")
    dharti_exotel_flow_id = fields.Char('Exotel flow (app) ID', config_parameter='dharti.exotel_flow_id')
    dharti_fast2sms_key = fields.Char('Fast2SMS API key', config_parameter='dharti.fast2sms_key')
    dharti_public_url = fields.Char('Public URL (tunnel)', config_parameter='dharti.public_url',
                                    help="e.g. https://abc.trycloudflare.com - where Twilio and Meta reach this server.")


    dharti_bill_by_hand = fields.Boolean(
        'Office makes bills by hand', config_parameter='dharti.bill_by_hand',
        help="Off (default): when the farmer confirms the job with the code or a signature, the bill is made at once and the farmer gets the amount and the UPI ID by call and SMS. On: jobs wait in 'Done, awaiting bill' for the office.")
    dharti_call_ask_name = fields.Boolean(
        'Always ask the caller\'s name', config_parameter='dharti.call_ask_name',
        help="Normally a caller Dharti already knows is greeted by name and not asked again. Tick this when several "
             "people test from one phone, so every call asks the name.")
    dharti_test_redirect = fields.Boolean(
        'Test mode: send everything to the test phone', config_parameter='dharti.test_redirect',
        help="Every call, SMS and WhatsApp, to farmers, demo farmers and operators, goes to the test phone instead, "
             "with the real person's name at the start. Scheduled reminders never go to demo farmers.")
    dharti_test_phone = fields.Char('Test phone number', config_parameter='dharti.test_phone',
                                    help="Your own number, to check SMS and WhatsApp from here.")

    def _dharti_test_send(self, channel):
        self.execute()  # save what was typed before sending
        phone = self.env['ir.config_parameter'].sudo().get_param('dharti.test_phone')
        if not phone:
            raise UserError(_("Enter a test phone number first."))
        Msg = self.env['dharti.message'].sudo()
        text = "धरती एग्री रेंटल्स: यह जाँच संदेश है। Dharti test message."
        msg = Msg.create({'direction': 'out', 'channel': channel, 'kind': 'text', 'phone': phone,
                          'body': text, 'state': 'new'})
        try:
            # the test sends a plain message and lets Meta decide: it works once you have messaged the number
            (msg._sms_send if channel == 'sms' else msg.with_context(dharti_wa_plain=True)._wa_send)(text)
            kind, note = 'success', _("Sent to %(p)s. Check the phone; the Inbox has the log.", p=phone)
        except Exception as e:  # show the provider's own error text
            msg.write({'state': 'failed', 'error': str(e)[:500]})
            kind, note = 'danger', _("Not sent: %s", str(e)[:300])
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _("Test %s", channel.upper()), 'message': note, 'type': kind, 'sticky': kind != 'success'}}

    def action_dharti_wa_subscribe(self):
        """Meta only delivers a WhatsApp account's messages to apps the account is subscribed to."""
        self.execute()
        P = self.env['ir.config_parameter'].sudo()
        waba, token = P.get_param('dharti.wa_waba_id'), P.get_param('dharti.wa_token')
        if not waba or not token:
            raise UserError(_("Enter the WhatsApp business account ID and the access token first."))
        base = f"https://graph.facebook.com/{P.get_param('dharti.wa_version') or 'v21.0'}/{waba}/subscribed_apps"
        headers = {'Authorization': f'Bearer {token}'}
        r = requests.post(base, headers=headers, timeout=20)
        if r.status_code >= 300:
            raise UserError(_("Meta said: %s", r.text[:400]))
        apps = requests.get(base, headers=headers, timeout=20).json().get('data', [])
        names = ", ".join((a.get('whatsapp_business_api_data') or {}).get('name', '?') for a in apps) or '-'
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _("WhatsApp connected"), 'type': 'success', 'sticky': True,
                           'message': _("Messages to this WhatsApp number now go to: %s. Send a WhatsApp message to test.", names)}}

    def action_dharti_load_demo(self):
        self.env['dharti.demo']._load()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_dharti_remove_demo(self):
        self.env['dharti.demo']._remove()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_dharti_prepare_questions(self):
        """Make the Hindi voice for the guided call's fixed questions now, so the first caller does not wait."""
        from .voice_session import PROMPTS
        Sess = self.env['dharti.voice.session']
        made = 0
        for key, text in PROMPTS.items():
            if '{' not in text:
                Sess._prompt_wav(text)
                made += 1
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'type': 'success', 'message': _("%s call questions are ready.", made)}}

    def action_dharti_test_call(self):
        self.execute()
        phone = self.env['ir.config_parameter'].sudo().get_param('dharti.test_phone')
        if not phone:
            raise UserError(_("Enter a test phone number first."))
        Msg = self.env['dharti.message'].sudo()
        target = self.env['res.partner'].new({'name': 'Test', 'phone': phone, 'dharti_lang': 'hi'})
        call = Msg._confirm_call(target, "नमस्ते। धरती एग्री रेंटल्स से यह जाँच कॉल है। आपकी बुकिंग की खबर इसी तरह मिलेगी। धन्यवाद।",
                                 "धरती: जाँच कॉल नहीं उठी।")
        last = Msg.search([('channel', '=', 'voice'), ('direction', '=', 'out')], order='id desc', limit=1)
        ok = bool(call)
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _("Test call"), 'type': 'success' if ok else 'danger', 'sticky': not ok,
                           'message': _("Calling %s now.", phone) if ok else _("Not placed: %s", last.error or '?')}}

    def action_dharti_test_sms(self):
        return self._dharti_test_send('sms')

    def action_dharti_test_whatsapp(self):
        return self._dharti_test_send('whatsapp')

    def action_dharti_new_hook_token(self):
        self.env['ir.config_parameter'].sudo().set_param('dharti.hook_token', secrets.token_urlsafe(24))
        self.env['ir.config_parameter'].sudo().set_param('dharti.wa_verify_token',
                                                         self.env['ir.config_parameter'].sudo().get_param(
                                                             'dharti.wa_verify_token') or secrets.token_urlsafe(18))
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_dharti_twilio_connect(self):
        """Point the Twilio number's incoming call and SMS webhooks at this server, through Twilio's API."""
        self.execute()  # save what is on screen first
        P = self.env['ir.config_parameter'].sudo()
        sid, token = P.get_param('dharti.voice_account_sid'), P.get_param('dharti.voice_auth_token')
        number = (P.get_param('dharti.voice_number') or '').replace(' ', '')
        base = (P.get_param('dharti.public_url') or '').rstrip('/')
        if not (sid and token and number and base):
            raise UserError(_("Fill in the public URL, Twilio number, account SID and auth token, then press this again."))
        hook = P.get_param('dharti.hook_token')
        if not hook:
            hook = secrets.token_urlsafe(24)
            P.set_param('dharti.hook_token', hook)
        api = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/IncomingPhoneNumbers"
        try:
            r = requests.get(f"{api}.json", params={'PhoneNumber': number}, auth=(sid, token), timeout=20)
            if r.status_code == 401:
                raise UserError(_("Twilio refused the account SID or auth token. Copy both again from the console home page."))
            r.raise_for_status()
            found = r.json().get('incoming_phone_numbers', [])
            if not found:
                every = requests.get(f"{api}.json", auth=(sid, token), timeout=20).json().get('incoming_phone_numbers', [])
                owned = ", ".join(n['phone_number'] for n in every) or _("none")
                if not every:
                    raise UserError(_("%s is Twilio's shared trial test number, so incoming calls and SMS cannot be "
                                      "routed to Dharti. Outgoing call-backs still work: use 'Call farmer now' on a "
                                      "farmer, the inbox 'Call back' button, or a farmer's WhatsApp 'call me'. "
                                      "To receive calls, upgrade Twilio and buy a number, then press this again.", number))
                raise UserError(_("%(n)s is not on this Twilio account. Numbers on it: %(o)s.", n=number, o=owned))
            pn = found[0]['sid']
            u = requests.post(f"{api}/{pn}.json", auth=(sid, token), timeout=20, data={
                'VoiceUrl': f"{base}/dharti/hook/voice/missed?token={hook}", 'VoiceMethod': 'POST',
                'SmsUrl': f"{base}/dharti/hook/twilio/sms?token={hook}", 'SmsMethod': 'POST'})
            u.raise_for_status()
        except requests.RequestException as e:
            raise UserError(_("Could not reach Twilio: %s", e)) from e
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'title': _("Twilio connected"), 'sticky': True,
            'message': _("%(n)s now sends calls and SMS to %(b)s. Call it from a verified phone to test.", n=number, b=base)}}
