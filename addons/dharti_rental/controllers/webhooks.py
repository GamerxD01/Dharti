import base64
import hmac
import json
import logging

from odoo import http
from odoo.http import request, Response

from ..models.booking import to_ist

_logger = logging.getLogger(__name__)

WA_STATUS = {'sent': 'sent', 'delivered': 'sent', 'read': 'sent', 'failed': 'failed'}


class DhartiWebhooks(http.Controller):

    def _param(self, key):
        return request.env['ir.config_parameter'].sudo().get_param(f'dharti.{key}') or ''

    # ------------------------------------------------------------------ WhatsApp Cloud API
    @http.route('/dharti/hook/whatsapp', type='http', auth='public', methods=['GET'], csrf=False)
    def whatsapp_verify(self, **kw):
        token = self._param('wa_verify_token')
        if kw.get('hub.mode') == 'subscribe' and token and hmac.compare_digest(kw.get('hub.verify_token', ''), token):
            return Response(kw.get('hub.challenge', ''), status=200, content_type='text/plain')
        return Response('forbidden', status=403)

    @http.route('/dharti/hook/whatsapp', type='http', auth='public', methods=['POST'], csrf=False)
    def whatsapp_receive(self, **kw):
        raw = request.httprequest.get_data()
        Msg = request.env['dharti.message'].sudo()
        if not Msg._wa_verify_signature(raw, request.httprequest.headers.get('X-Hub-Signature-256')):
            return Response('bad signature', status=401)
        try:
            data = json.loads(raw or b'{}')
        except ValueError:
            return Response('bad json', status=400)
        for entry in data.get('entry', []):
            for change in entry.get('changes', []):
                value = change.get('value', {})
                names = {c.get('wa_id'): (c.get('profile') or {}).get('name') for c in value.get('contacts', [])}
                for m in value.get('messages', []):
                    try:
                        self._wa_message(Msg.with_context(dharti_profile_name=names.get(m.get('from'))), m)
                    except Exception:
                        _logger.exception("WhatsApp message %s failed", m.get('id'))
                for st in value.get('statuses', []):
                    out = Msg.search([('channel', '=', 'whatsapp'), ('external_id', '=', st.get('id'))], limit=1)
                    if out and st.get('status') == 'failed':
                        out._wa_delivery_failed(json.dumps(st.get('errors') or [])[:1000])
                    elif out and out.state != 'failed':
                        out.write({'state': WA_STATUS.get(st.get('status'), out.state)})
        return Response('ok', status=200)  # Meta retries on anything else

    def _wa_message(self, Msg, m):
        phone, mid, kind = m.get('from'), m.get('id'), m.get('type')
        if kind == 'text':
            Msg._ingest('whatsapp', phone, body=m['text'].get('body'), external_id=mid)
        elif kind == 'audio':
            content, mimetype = Msg._wa_download_media(m['audio']['id'])
            Msg._ingest('whatsapp', phone, kind='audio', external_id=mid, audio=(content, mimetype))
        elif kind in ('button', 'interactive'):
            body = (m.get('button') or {}).get('text') or json.dumps(m.get('interactive'))
            Msg._ingest('whatsapp', phone, body=body, external_id=mid)
        else:
            Msg._ingest('whatsapp', phone, body=f"[{kind}]", kind='other', external_id=mid)

    # ------------------------------------------------------------------ Android SMS gateway (sms-gate.app)
    @http.route('/dharti/hook/sms', type='http', auth='public', methods=['POST'], csrf=False)
    def sms_receive(self, **kw):
        raw = request.httprequest.get_data()
        h = request.httprequest.headers
        Msg = request.env['dharti.message'].sudo()
        if not Msg._sms_verify_signature(raw, h.get('X-Signature'), h.get('X-Timestamp')):
            return Response('bad signature', status=401)
        try:
            data = json.loads(raw or b'{}')
        except ValueError:
            return Response('bad json', status=400)
        event, payload = data.get('event'), data.get('payload') or {}
        if event == 'sms:received':
            Msg._ingest('sms', payload.get('sender') or payload.get('phoneNumber'), body=payload.get('message'),
                        external_id=payload.get('messageId') or data.get('id'))
        elif event in ('sms:sent', 'sms:delivered', 'sms:failed'):
            out = Msg.search([('channel', '=', 'sms'), ('external_id', '=', payload.get('messageId'))], limit=1)
            if out:
                out.write({'state': 'failed' if event == 'sms:failed' else 'sent',
                           'error': payload.get('reason') if event == 'sms:failed' else out.error})
        return Response('ok', status=200)

    # ------------------------------------------------------------------ missed calls (phone automation / telephony)
    @http.route('/dharti/hook/missed-call', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def missed_call(self, **kw):
        token = self._param('hook_token')
        if not token or not hmac.compare_digest(kw.get('token', ''), token):
            return Response('forbidden', status=403)
        number = kw.get('from') or kw.get('From') or kw.get('CallFrom')
        if not number:
            return Response('missing from', status=400)
        call_id = kw.get('id') or kw.get('CallSid') or None
        request.env['dharti.message'].sudo()._ingest('missed_call', number, body='Missed call', kind='call',
                                                     external_id=call_id)
        return Response('ok', status=200)

    # ------------------------------------------------------------------ call and speak (keypad phones)
    VOICE_PROMPT = ("धरती एग्री रेंटल्स में आपका स्वागत है। बीप के बाद बताइए: कौन सी मशीन, कितने बीघा, "
                    "कौन सा गाँव, और किस दिन चाहिए। बोलकर कोई भी बटन दबाएं।")
    VOICE_THANKS = "धन्यवाद। आपकी बात दर्ज हो गई। आपको एस एम एस से जवाब मिलेगा।"

    def _twiml(self, body):
        xml = f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'
        return Response(xml, status=200, content_type='text/xml; charset=utf-8')

    def _voice_ok(self, kw):
        token = self._param('hook_token')
        if not token or not hmac.compare_digest(kw.get('token', ''), token):
            return False
        sig = request.httprequest.headers.get('X-Twilio-Signature')
        params = {k: v for k, v in request.httprequest.form.items()}
        return request.env['dharti.message'].sudo()._twilio_valid(request.httprequest.url, params, sig)

    @http.route('/dharti/hook/voice/answer', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def voice_answer(self, **kw):
        if not self._voice_ok(kw):
            return Response('forbidden', status=403)
        action = f"/dharti/hook/voice/recorded?token={kw['token']}"
        return self._twiml(
            f'<Say language="hi-IN">{self.VOICE_PROMPT}</Say>'
            f'<Record maxLength="60" playBeep="true" finishOnKey="1234567890*#" action="{action}" method="POST"/>'
            f'<Say language="hi-IN">कोई आवाज़ नहीं मिली। कृपया दोबारा कॉल करें।</Say>')

    @http.route('/dharti/hook/voice/recorded', type='http', auth='public', methods=['POST'], csrf=False)
    def voice_recorded(self, **kw):
        if not self._voice_ok(kw):
            return Response('forbidden', status=403)
        number, url = kw.get('From') or kw.get('CallFrom'), kw.get('RecordingUrl')
        Msg = request.env['dharti.message'].sudo()
        if number and url:
            try:
                audio = Msg._download_recording(url)
                Msg._ingest('voice', number, kind='audio', external_id=kw.get('CallSid') or url, audio=audio)
            except Exception:
                _logger.exception("Voice recording from %s failed", number)
                Msg._ingest('voice', number, body=f"Recording could not be fetched: {url}", kind='other',
                            external_id=kw.get('CallSid') or url)
        return self._twiml(f'<Say language="hi-IN">{self.VOICE_THANKS}</Say><Hangup/>')

    @http.route('/dharti/hook/voice/missed', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def voice_missed(self, **kw):
        """Twilio number used as a missed-call line: reject (caller not charged), then call back."""
        if not self._voice_ok(kw):
            return Response('forbidden', status=403)
        number = kw.get('From')
        if number:
            request.env['dharti.message'].sudo().with_context(dharti_callback_delay=6)._ingest(
                'missed_call', number, body='Missed call (Twilio)', kind='call', external_id=kw.get('CallSid'))
        return self._twiml('<Reject reason="busy"/>')

    @http.route('/dharti/hook/twilio/sms', type='http', auth='public', methods=['POST'], csrf=False)
    def twilio_sms(self, **kw):
        if not self._voice_ok(kw):
            return Response('forbidden', status=403)
        if kw.get('From') and kw.get('Body') is not None:
            request.env['dharti.message'].sudo()._ingest('sms', kw['From'], body=kw['Body'],
                                                         external_id=kw.get('MessageSid'))
        return self._twiml('')

    # ------------------------------------------------------------------ WhatsApp through Twilio
    @http.route('/dharti/hook/twilio/whatsapp', type='http', auth='public', methods=['POST'], csrf=False)
    def twilio_whatsapp(self, **kw):
        """Twilio posts each WhatsApp message here: From=whatsapp:+91..., Body, NumMedia, MediaUrl0."""
        if not self._voice_ok(kw):
            return Response('forbidden', status=403)
        phone = (kw.get('From') or '').replace('whatsapp:', '')
        if not phone:
            return self._twiml('')
        Msg = request.env['dharti.message'].sudo().with_context(dharti_profile_name=kw.get('ProfileName'))
        sid = kw.get('MessageSid')
        mtype = kw.get('MediaContentType0') or ''
        if int(kw.get('NumMedia') or 0) and mtype.startswith('audio'):
            try:
                content, mimetype = Msg._download_recording(kw['MediaUrl0'])
                Msg._ingest('whatsapp', phone, kind='audio', external_id=sid, audio=(content, mimetype))
            except Exception:
                _logger.exception("Twilio WhatsApp voice note %s could not be fetched", sid)
                Msg._ingest('whatsapp', phone, body=f"Voice note could not be fetched: {kw.get('MediaUrl0')}",
                            kind='other', external_id=sid)
        elif int(kw.get('NumMedia') or 0) and not kw.get('Body'):
            Msg._ingest('whatsapp', phone, body=f"[{mtype or 'media'}]", kind='other', external_id=sid)
        else:
            Msg._ingest('whatsapp', phone, body=kw.get('Body') or '', external_id=sid)
        return self._twiml('')  # replies are sent through the API, not in this response

    @http.route('/dharti/hook/twilio/whatsapp/status', type='http', auth='public', methods=['POST'], csrf=False)
    def twilio_whatsapp_status(self, **kw):
        if not self._voice_ok(kw):
            return Response('forbidden', status=403)
        out = request.env['dharti.message'].sudo().search(
            [('channel', '=', 'whatsapp'), ('external_id', '=', kw.get('MessageSid'))], limit=1)
        status = kw.get('MessageStatus')
        if out and status in ('failed', 'undelivered'):
            out._wa_delivery_failed(json.dumps({'code': kw.get('ErrorCode'), 'status': status}))
        elif out and out.state != 'failed' and status in ('sent', 'delivered', 'read'):
            out.state = 'sent'
        return Response('ok', status=200)

    @http.route('/dharti/hook/twilio/confirm-call', type='http', auth='public', methods=['POST'], csrf=False)
    def twilio_confirm_call(self, **kw):
        """Final status of a confirmation call: completed, or busy / no-answer / failed / canceled."""
        if not self._voice_ok(kw):
            return Response('forbidden', status=403)
        call = request.env['dharti.message'].sudo().search(
            [('channel', '=', 'voice'), ('external_id', '=', kw.get('CallSid'))], limit=1)
        if call:
            call._confirm_call_ended(kw.get('CallStatus'))
        return Response('ok', status=200)

    @http.route('/dharti/hook/exotel/confirm-status', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def exotel_confirm_status(self, **kw):
        """Exotel's final status for a confirmation call: completed, busy, no-answer or failed."""
        token = self._param('hook_token')
        if not token or not hmac.compare_digest(kw.get('token', ''), token):
            return Response('forbidden', status=403)
        call = request.env['dharti.message'].sudo().search(
            [('channel', '=', 'voice'), ('external_id', '=', kw.get('CallSid'))], limit=1)
        if call:
            call._confirm_call_ended((kw.get('Status') or kw.get('CallStatus') or '').lower())
        return Response('ok', status=200)

    @http.route('/dharti/hook/voicebot/confirm-audio', type='http', auth='public', methods=['GET'], csrf=False)
    def voicebot_confirm_audio(self, **kw):
        """The voicebot service asks for the message to play on a confirmation call, by the call's SID."""
        token = self._param('hook_token')
        if not token or not hmac.compare_digest(kw.get('token', ''), token):
            return Response('forbidden', status=403)
        Msg = request.env['dharti.message'].sudo()
        call = Msg.search([('channel', '=', 'voice'), ('direction', '=', 'out'),
                           ('external_id', '=', kw.get('call_sid'))], limit=1)
        if not call and (kw.get('custom') or '').startswith('dharti:'):
            call = Msg.browse(int(kw['custom'].split(':')[1])).exists()
        if not call or not call.attachment_id:
            return Response('not found', status=404)
        return Response(base64.b64decode(call.attachment_id.datas), status=200, content_type='audio/wav')

    # ------------------------------------------------------------------ Exotel (Indian ExoPhone)
    @http.route('/dharti/hook/exotel/recorded', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def exotel_recorded(self, **kw):
        """Passthru after the Voicemail applet: CallFrom and RecordingUrl arrive as query parameters."""
        token = self._param('hook_token')
        if not token or not hmac.compare_digest(kw.get('token', ''), token):
            return Response('forbidden', status=403)
        number, url, sid = kw.get('CallFrom') or kw.get('From'), kw.get('RecordingUrl'), kw.get('CallSid')
        Msg = request.env['dharti.message'].sudo()
        if number and url:
            Msg._ingest_recording_later(number, url, sid)
        elif number:
            Msg._ingest('missed_call', number, body='Exotel call without a recording', kind='call', external_id=sid)
        return Response('ok', status=200)

    # Keypad menu: the farmer presses one digit in the Gather applet.
    MENU = {'1': 'svc_rotavator', '2': 'svc_seed_drill', '3': 'svc_harvester',
            '4': 'svc_straw_reaper', '5': 'svc_small_tools'}

    @http.route('/dharti/hook/exotel/menu', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def exotel_menu(self, **kw):
        """Passthru after the Gather applet: CallFrom and digits (sent quoted, e.g. "1") arrive as parameters."""
        token = self._param('hook_token')
        if not token or not hmac.compare_digest(kw.get('token', ''), token):
            return Response('forbidden', status=403)
        number, sid = kw.get('CallFrom') or kw.get('From'), kw.get('CallSid')
        digit = (kw.get('digits') or kw.get('Digits') or '').strip().strip('"').strip()[:1]
        if not number:
            return Response('ok', status=200)
        Msg = request.env['dharti.message'].sudo()
        if digit == '9':
            Msg.with_context(dharti_callback_delay=8)._ingest(
                'missed_call', number, body='Keypad 9: call me back', kind='call', external_id=sid)
            return Response('ok', status=200)
        service = request.env(su=True).ref('dharti_rental.' + self.MENU[digit], raise_if_not_found=False) if digit in self.MENU else False
        if service:
            body = f"Keypad {digit}: {service.dharti_name_hi or service.name}"
            Msg.with_context(dharti_service_id=service.id)._ingest('voice', number, body=body, external_id=sid)
        else:
            Msg._ingest('voice', number, body=f"Keypad: no valid key ({digit or 'none'})", external_id=sid)
        return Response('ok', status=200)

    @http.route('/dharti/hook/voicebot/audio', type='http', auth='public', methods=['POST'], csrf=False)
    def voicebot_audio(self, **kw):
        """The voicebot service posts what the farmer said on the call (8 kHz WAV) for transcription."""
        token = self._param('hook_token')
        if not token or not hmac.compare_digest(kw.get('token', ''), token):
            return Response('forbidden', status=403)
        number, sid = kw.get('from'), kw.get('sid')
        if not number:
            return Response('missing caller', status=400)
        audio = request.httprequest.get_data()
        Msg = request.env['dharti.message'].sudo()
        if len(audio) > 1000:
            Msg._ingest('voice', number, kind='audio', external_id=sid, audio=(audio, 'audio/wav'))
        else:
            Msg._ingest('voice', number, body='Caller did not say anything', external_id=sid)
        return Response('ok', status=200)

    @http.route('/dharti/hook/voicebot/turn', type='http', auth='public', methods=['POST'], csrf=False)
    def voicebot_turn(self, **kw):
        """Guided call: the voicebot posts one answer (8 kHz WAV) and gets back the next question to play."""
        token = self._param('hook_token')
        if not token or not hmac.compare_digest(kw.get('token', ''), token):
            return Response('forbidden', status=403)
        number, sid, step = kw.get('from'), kw.get('sid'), kw.get('step', 'start')
        if not number or not sid:
            return Response('missing caller', status=400)
        Session = request.env['dharti.voice.session'].sudo()
        sess = Session.search([('call_sid', '=', sid)], limit=1)
        if not sess:
            partner = request.env['res.partner'].sudo()._dharti_find_by_phone(number)
            sess = Session.create({'call_sid': sid, 'phone': number, 'partner_id': partner.id or False})
        try:
            wav, nxt = sess._turn(step, request.httprequest.get_data(), kw.get('digit') or '')
        except Exception:
            _logger.exception("guided call %s failed at %s", sid, step)
            return Response('error', status=500)
        return Response(wav, status=200, headers={'Content-Type': 'audio/wav', 'X-Dharti-Next': nxt})

    @http.route('/dharti/hook/exotel/missed', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def exotel_missed(self, **kw):
        """Optional missed-call flow (Passthru then Hangup): Dharti calls the farmer back."""
        token = self._param('hook_token')
        if not token or not hmac.compare_digest(kw.get('token', ''), token):
            return Response('forbidden', status=403)
        number = kw.get('CallFrom') or kw.get('From')
        if number:
            request.env['dharti.message'].sudo().with_context(dharti_callback_delay=8)._ingest(
                'missed_call', number, body='Missed call (Exotel)', kind='call', external_id=kw.get('CallSid'))
        return Response('ok', status=200)

    # ------------------------------------------------------------------ privacy page (Meta asks for one to publish)
    @http.route('/dharti/privacy', type='http', auth='public', website=False)
    def privacy(self, **kw):
        return request.render('dharti_rental.privacy_page', {'company': request.env.company.sudo()})

    # ------------------------------------------------------------------ public live page for visitors
    @http.route('/dharti/live', type='http', auth='public', website=False, sitemap=False)
    def live(self, lang=None, **kw):
        lang = 'hi' if lang == 'hi' else 'en'
        data = request.env['dharti.board'].sudo().showcase(lang)
        return request.render('dharti_rental.live_page', {'d': data, 'inr': lambda n: '₹' + f"{n:,.0f}"})

    # ------------------------------------------------------------------ public fair-queue board
    @http.route('/dharti/queue', type='http', auth='public', website=False)
    def public_queue(self, **kw):
        Booking = request.env['dharti.booking'].sudo()
        services = request.env['product.product'].sudo().search([('is_dharti_service', '=', True),
                                                                 ('dharti_needs_operator', '=', True)])
        groups = []
        for s in services:
            rows = Booking.search([('state', '=', 'request'), ('service_id', '=', s.id)])
            groups.append({'service': s, 'rows': rows})
        scheduled = Booking.search([('state', '=', 'scheduled')], order='start_dt', limit=40)
        return request.render('dharti_rental.public_queue', {
            'groups': groups, 'scheduled': scheduled,
            'ist': lambda dt, fmt='%d/%m %I:%M %p': to_ist(dt).strftime(fmt) if dt else ''})
