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
                    if out:
                        vals = {'state': WA_STATUS.get(st.get('status'), out.state)}
                        if st.get('errors'):
                            vals['error'] = json.dumps(st['errors'])[:1000]
                        out.write(vals)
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
