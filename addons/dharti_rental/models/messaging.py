import base64
import threading
import time
import hashlib
import hmac
import json
import re
import logging
from datetime import timedelta

import requests

from odoo import SUPERUSER_ID, api, fields, models, _
from odoo.modules.registry import Registry
from odoo.exceptions import UserError

from .partner import phone_key

_logger = logging.getLogger(__name__)

GRAPH = "https://graph.facebook.com/{ver}"
SARVAM_STT = "https://api.sarvam.ai/speech-to-text"

# Short, plain Hindi. {placeholders} are filled from the booking.
TEMPLATES = {
    'received': {
        'hi': "धरती एग्री रेंटल्स: {farmer} जी, आपकी बुकिंग दर्ज हो गई — {service}, {acres} एकड़, {village}, {needed} से। "
              "नंबर {ref}, कतार में आपका स्थान {pos}। कुछ गलत हो तो फिर से भेजें। मशीन का समय तय होते ही बताएँगे।",
        'en': "Dharti Agri Rentals: {farmer}, booked — {service}, {acres} acres, {village}, from {needed}. "
              "Ref {ref}, queue position {pos}. If anything is wrong, send it again. We will tell you the time.",
    },
    'name_saved': {
        'hi': "धरती एग्री रेंटल्स: धन्यवाद {farmer} जी, आपका नाम दर्ज हो गया।",
        'en': "Dharti Agri Rentals: thank you {farmer}, your name is saved.",
    },
    'retry_village': {
        'hi': 'धरती: आपकी बात मिली — "{heard}"। पर गाँव का नाम समझ नहीं आया। कृपया फिर से भेजें और गाँव का नाम साफ़ बोलें। '
              'जैसे: सीड ड्रिल, 8 बीघा, गुलावट, कल।',
        'en': 'Dharti: we got "{heard}", but not the village. Please send again and say the village clearly, '
              'e.g. seed drill, 8 bigha, Gulawat, tomorrow.',
    },
    'retry_machine': {
        'hi': 'धरती: आपकी बात मिली — "{heard}"। पर कौन सी मशीन चाहिए, यह समझ नहीं आया। मशीनें: रोटावेटर, सीड ड्रिल, '
              'कंबाइन हार्वेस्टर, स्ट्रॉ रीपर, स्प्रेयर या पंप। कृपया फिर से भेजें।',
        'en': 'Dharti: we got "{heard}", but not which machine. Machines: rotavator, seed drill, combine harvester, '
              'straw reaper, sprayer or pump. Please send again.',
    },
    'retry_size': {
        'hi': 'धरती: आपकी बात मिली — "{heard}"। पर खेत कितने बीघा या एकड़ है, यह समझ नहीं आया। कृपया फिर से भेजें, जैसे: 8 बीघा।',
        'en': 'Dharti: we got "{heard}", but not the field size. Please send again, e.g. 8 bigha.',
    },
    'retry_audio': {
        'hi': 'धरती: आपका वॉइस नोट साफ़ सुनाई नहीं दिया। कृपया शांत जगह से फिर भेजें, या लिखकर भेजें: मशीन, बीघा, गाँव, दिन।',
        'en': 'Dharti: we could not hear your voice note. Please send it again from a quiet place, '
              'or write: machine, bigha, village, day.',
    },
    'scheduled': {
        'hi': "धरती एग्री रेंटल्स: {farmer} जी, {service} {date} को {time} बजे {field} पर पहुंचेगा। ऑपरेटर: {operator}। नंबर {ref}।",
        'en': "Dharti Agri Rentals: {service} reaches {field} on {date} at {time}. Operator: {operator}. Ref {ref}.",
    },
    'cancelled': {
        'hi': "धरती एग्री रेंटल्स: {farmer} जी, बुकिंग {ref} रद्द कर दी गई है।",
        'en': "Dharti Agri Rentals: booking {ref} has been cancelled.",
    },
    'sowing_open': {
        'hi': "धरती एग्री रेंटल्स: {village} में इस मौसम {rain} मिमी बारिश हो चुकी है। बोवनी की कतार खुल गई, आपका स्थान {pos} है।",
        'en': "Dharti Agri Rentals: {village} has had {rain} mm rain. Sowing queue is open, your position is {pos}.",
    },
    'otp': {
        'hi': "धरती एग्री रेंटल्स: {service} का काम पूरा। {qty} {unit}, कुल ₹{amount}। सहमत हों तो ऑपरेटर को यह कोड बताएं: {otp}",
        'en': "Dharti Agri Rentals: {service} done. {qty} {unit}, total ₹{amount}. If you agree, tell the operator this code: {otp}",
    },
    'done': {
        'hi': "धरती एग्री रेंटल्स: {farmer} जी, {field} पर काम पूरा हुआ। {qty} {unit}। बिल जल्द भेजेंगे।",
        'en': "Dharti Agri Rentals: work on {field} is complete. {qty} {unit}. Bill to follow.",
    },
    'dues_call': {
        'hi': "धरती एग्री रेंटल्स: {farmer} जी, आपके ₹{amount} बाकी हैं (बिल {invoice})। नकद, UPI {upi} या *99# से भुगतान करें।",
        'en': "Dharti Agri Rentals: {farmer}, ₹{amount} is due (bill {invoice}). Pay by cash, UPI {upi} or *99#.",
    },
    'op_accepted': {
        'hi': "धरती एग्री रेंटल्स: {farmer} जी, ऑपरेटर {operator} ने आपका काम ले लिया है। वे {date} को {time} बजे {service} लेकर {field} पर आएँगे। उनका नंबर {op_phone}। नंबर {ref}।",
        'en': "Dharti Agri Rentals: operator {operator} has taken your job. He comes with the {service} to {field} on {date} at {time}. His number {op_phone}. Ref {ref}.",
    },
    'op_assigned': {
        'hi': "धरती: नया काम {ref}। {farmer}, {village}, {service}, {date} {time}। ऐप खोलकर स्वीकार करें: {app}",
        'en': "Dharti: new job {ref}. {farmer}, {village}, {service}, {date} {time}. Open the app to accept: {app}",
    },
    'billed': {
        'hi': "धरती एग्री रेंटल्स: बिल {invoice}, राशि ₹{amount}। नकद, UPI या फसल बिकने के बाद भुगतान करें। धन्यवाद।",
        'en': "Dharti Agri Rentals: bill {invoice}, amount ₹{amount}. Pay by cash, UPI or after the crop is sold.",
    },
    'follow_up': {
        'hi': "धरती एग्री रेंटल्स: {farmer} जी, पराली न जलाएं, वरना किसान सम्मान निधि रुक सकती है। {field} के लिए {service} बुक करने हेतु 1 लिखकर भेजें।",
        'en': "Dharti Agri Rentals: do not burn stubble. Reply 1 to book {service} for {field}.",
    },
    'breakdown': {
        'hi': "धरती एग्री रेंटल्स: माफ़ कीजिए, मशीन खराब हो गई है। बुकिंग {ref} में देरी होगी, नया समय जल्द बताएंगे।",
        'en': "Dharti Agri Rentals: sorry, the machine broke down. Booking {ref} is delayed; we will send a new time.",
    },
    'reminder': {
        'hi': "धरती एग्री रेंटल्स: {farmer} जी, आपका ₹{amount} बकाया है (बिल {invoice})। फसल बिकने पर भुगतान करें।",
        'en': "Dharti Agri Rentals: ₹{amount} is due on bill {invoice}.",
    },
    'tool_out': {
        'hi': "धरती एग्री रेंटल्स: {tool} आपको दिया गया। जमा ₹{deposit}। {due} तक लौटाएं, देर होने पर ₹{rate} प्रति दिन।",
        'en': "Dharti Agri Rentals: {tool} issued. Deposit ₹{deposit}. Return by {due}; late days ₹{rate} each.",
    },
    'tool_late': {
        'hi': "धरती एग्री रेंटल्स: {farmer} जी, {tool} {days} दिन देर से है। कृपया आज लौटाएं।",
        'en': "Dharti Agri Rentals: {tool} is {days} day(s) late. Please return it today.",
    },
    'tool_in': {
        'hi': "धरती एग्री रेंटल्स: {tool} वापस मिला। देरी ₹{late}, नुकसान ₹{damage}। जमा में से ₹{refund} वापस।",
        'en': "Dharti Agri Rentals: {tool} returned. Late ₹{late}, damage ₹{damage}. ₹{refund} of deposit refunded.",
    },
}

SMS_TEMPLATES = {'received': 'धरती: {ref} दर्ज। {service}, {acres} एकड़, {village}, {needed} से। कतार में {pos}वां।',
    'name_saved': 'धरती: धन्यवाद {farmer} जी, नाम दर्ज हो गया।',
    'retry_village': 'धरती: गाँव समझ नहीं आया। फिर भेजें, जैसे: सीड ड्रिल 8 बीघा गुलावट कल',
    'retry_machine': 'धरती: मशीन समझ नहीं आई। लिखें: रोटावेटर/सीड ड्रिल/हार्वेस्टर/रीपर/स्प्रेयर, बीघा, गाँव, दिन',
    'retry_size': 'धरती: खेत का आकार समझ नहीं आया। फिर भेजें, जैसे: सीड ड्रिल 8 बीघा गुलावट कल',
    'retry_audio': 'धरती: आवाज़ साफ़ नहीं आई। फिर से बोलें या लिखें: मशीन बीघा गाँव दिन',
    'scheduled': 'धरती: {service} {date} {time} को {field} पर। ऑपरेटर {operator}। {ref}',
    'cancelled': 'धरती: बुकिंग {ref} रद्द।',
    'sowing_open': 'धरती: {village} में {rain}मिमी बारिश। बोवनी शुरू, आपका नंबर {pos}।',
    'otp': 'धरती: {qty} {unit}, ₹{amount}। सहमत हों तो ऑपरेटर को कोड बताएं: {otp}',
    'done': 'धरती: {field} पर काम पूरा, {qty} {unit}।',
    'billed': 'धरती बिल {invoice}: ₹{amount}। UPI {upi} या कीपैड फोन से *99# डायल करें।',
    'follow_up': 'धरती: पराली न जलाएं। {field} के लिए {service} चाहिए तो 1 भेजें।',
    'breakdown': 'धरती: मशीन खराब, {ref} में देरी। नया समय जल्द।',
    'reminder': 'धरती: ₹{amount} बाकी (बिल {invoice})। UPI {upi} या *99#',
    'dues_call': 'धरती: ₹{amount} बाकी (बिल {invoice})। UPI {upi} या *99#',
    'op_accepted': 'धरती: ऑपरेटर {operator} ({op_phone}) {date} {time} को {service} लेकर आएँगे। {ref}',
    'op_assigned': 'धरती: नया काम {ref}, {farmer}, {village}, {service}, {date} {time}। स्वीकार करें: {app}',
    'tool_out': 'धरती: {tool} दिया, जमा ₹{deposit}। {due} तक लौटाएं।',
    'tool_late': 'धरती: {tool} {days} दिन देर। आज लौटाएं।',
    'tool_in': 'धरती: {tool} वापस। ₹{refund} जमा लौटाया।',
    'help': 'धरती: ऐसे लिखें: मशीन बीघा गाँव दिन। जैसे: ROTA 12 BIGHA SANWER KAL। बाकी, कब, रद्द भी भेज सकते हैं।',
    'dues': 'धरती: आपका कुल बाकी ₹{amount}। UPI {upi} या *99#',
    'no_dues': 'धरती: आपका कोई बाकी नहीं। धन्यवाद।',
    'next_job': 'धरती: {service} {date} {time} को {field} पर। {ref}',
    'no_job': 'धरती: अभी कोई तय काम नहीं। कतार में: {pending}',
    'tools_held': 'धरती: आपके पास: {tools}',
    'missed_call': 'धरती: मिस्ड कॉल मिला, जल्द कॉल करेंगे। या लिखें: मशीन बीघा गाँव दिन'}

# Spoken by phone (Twilio text-to-speech, Hindi) for the two moments a farmer most wants to hear:
# the request is in the queue, and the machine is booked.
CALL_TEMPLATES = {
    'received': "नमस्ते {farmer} जी। धरती एग्री रेंटल्स से बोल रहे हैं। आपकी {service} की मांग दर्ज हो गई है, "
                "{acres} एकड़, {village}। कतार में आपका नंबर {pos} है। मशीन का समय तय होते ही हम फिर से कॉल करेंगे। धन्यवाद।",
    'scheduled': "नमस्ते {farmer} जी। धरती एग्री रेंटल्स से बोल रहे हैं। आपकी {service} बुक हो गई है। "
                 "मशीन {spoken_date} को {spoken_time} आपके खेत पर पहुँचेगी। ऑपरेटर {operator} होंगे। धन्यवाद।",
    'op_accepted': "नमस्ते {farmer} जी। धरती एग्री रेंटल्स से बोल रहे हैं। ऑपरेटर {operator} ने आपका काम ले लिया है। "
                   "वे {spoken_date} को {spoken_time} {service} लेकर आपके खेत पर आएँगे। उनका नंबर आपको SMS में भेज दिया है। धन्यवाद।",
    'billed': "नमस्ते {farmer} जी। धरती एग्री रेंटल्स से बोल रहे हैं। {field} पर हुए काम का बिल {amount} रुपये बना है। "
              "आप UPI से, नकद या फसल बिकने के बाद भुगतान कर सकते हैं। बिल और UPI नंबर SMS में भेज दिया है। धन्यवाद।",
    'dues_call': "नमस्ते {farmer} जी। धरती एग्री रेंटल्स से बोल रहे हैं। आपके {amount} रुपये बाकी हैं। "
                 "फसल बिकने पर, नकद या UPI से भुगतान कर दीजिए। पूरी जानकारी SMS में भेज दी है। धन्यवाद।",
}
NAME_ASK = {'hi': "\nअपना नाम भेज दीजिए, जैसे: मेरा नाम रमेश पटेल है।",
            'en': "\nPlease send your name, e.g. My name is Ramesh Patel."}
MONTHS_HI = ['जनवरी', 'फ़रवरी', 'मार्च', 'अप्रैल', 'मई', 'जून', 'जुलाई', 'अगस्त', 'सितंबर', 'अक्टूबर', 'नवंबर', 'दिसंबर']


def _spoken_time(dt):
    h, m = dt.hour, dt.minute
    part = 'सुबह' if h < 12 else ('दोपहर' if h < 16 else ('शाम' if h < 20 else 'रात'))
    h12 = h % 12 or 12
    return f"{part} {h12} बजे" if not m else f"{part} {h12} बजकर {m} मिनट पर"


# Commands any phone can send by SMS
for _k in ('help', 'dues', 'no_dues', 'next_job', 'no_job', 'tools_held', 'missed_call'):
    TEMPLATES.setdefault(_k, {'hi': SMS_TEMPLATES[_k]})


def sms_segments(text):
    """Parts an SMS will be split into: 160/153 for plain text, 70/67 once any Hindi letter is in it."""
    unicode_ = any(ord(c) > 127 for c in text or '')
    single, multi = (70, 67) if unicode_ else (160, 153)
    n = len(text or '')
    return 1 if n <= single else -(-n // multi)


def _wa_param(text):
    """Meta refuses template parameters with new lines, tabs or 4+ spaces in a row."""
    flat = ' · '.join(line.strip() for line in (text or '').splitlines() if line.strip())
    return re.sub(r'\s{2,}', ' ', flat.replace('\t', ' '))[:1000]


def _wa_number(number):
    key = phone_key(number)
    return '91' + key if len(key) == 10 else key


class DhartiMessage(models.Model):
    _name = 'dharti.message'
    _description = 'WhatsApp / SMS / call log'
    _order = 'create_date desc, id desc'
    _rec_name = 'summary'

    direction = fields.Selection([('in', 'Incoming'), ('out', 'Outgoing')], required=True, index=True)
    channel = fields.Selection([('whatsapp', 'WhatsApp'), ('sms', 'SMS'), ('missed_call', 'Missed call'),
                                ('voice', 'Phone call (spoken)')],
                               required=True)
    kind = fields.Selection([('text', 'Text'), ('audio', 'Voice note'), ('call', 'Call'), ('other', 'Other')],
                            default='text')
    phone = fields.Char(required=True, index=True)
    partner_id = fields.Many2one('res.partner', index=True)
    body = fields.Text()
    transcript = fields.Text('Voice note text')
    attachment_id = fields.Many2one('ir.attachment')
    external_id = fields.Char(index=True)
    state = fields.Selection([
        ('new', 'New'), ('parsed', 'Draft booking made'), ('needs_staff', 'Needs staff'), ('done', 'Handled'),
        ('sent', 'Sent'), ('failed', 'Failed'), ('no_channel', 'Not sent: no channel set up'),
        ('demo', 'Demo farmer: not sent')],
        default='new', index=True)
    error = fields.Text()
    booking_id = fields.Many2one('dharti.booking', index=True)
    parsed_json = fields.Text(readonly=True)
    sms_parts = fields.Integer('SMS parts', readonly=True)
    sms_fallback_text = fields.Text('SMS version', readonly=True,
                                    help="Sent by SMS if WhatsApp later reports that it could not deliver.")
    fallback_id = fields.Many2one('dharti.message', 'Resent as SMS', readonly=True)
    summary = fields.Char(compute='_compute_summary')

    _external_uniq = models.Constraint('UNIQUE (channel, external_id)', 'Duplicate message delivery ignored.')

    def _compute_summary(self):
        for m in self:
            text = (m.transcript or m.body or '').replace('\n', ' ')
            m.summary = f"{m.phone} · {text[:60]}"

    # ------------------------------------------------------------------ config
    @api.model
    def _param(self, key, default=''):
        return self.env['ir.config_parameter'].sudo().get_param(f'dharti.{key}', default)

    @api.model
    def _wa_provider(self):
        return self._param('wa_provider', 'meta')

    @api.model
    def _wa_ready(self):
        if self._wa_provider() == 'twilio':
            return bool(self._param('voice_account_sid') and self._param('voice_auth_token') and self._param('twilio_wa_from'))
        return bool(self._param('wa_token') and self._param('wa_phone_id'))

    @api.model
    def _sms_ready(self):
        return self._android_sms_ready() or self._fast2sms_ready() or self._twilio_sms_ready()

    @api.model
    def _android_sms_ready(self):
        return bool(self._param('sms_url') and self._param('sms_user'))

    @api.model
    def _fast2sms_ready(self):
        return bool(self._param('fast2sms_key'))

    @api.model
    def _twilio_sms_ready(self):
        return bool(self._param('twilio_sms') == 'True' and self._param('voice_account_sid')
                    and self._param('voice_auth_token') and self._param('voice_number'))

    # ------------------------------------------------------------------ sending
    @api.model
    def _render(self, partner, key, booking=None, extra=None, channel='whatsapp'):
        lang = partner.dharti_lang or 'hi'
        if channel == 'call' and key in CALL_TEMPLATES:
            tpl = CALL_TEMPLATES[key]
        elif channel == 'sms' and lang == 'hi' and key in SMS_TEMPLATES:
            tpl = SMS_TEMPLATES[key]
        else:
            tpl = TEMPLATES[key].get(lang) or TEMPLATES[key]['hi']
        vals = {'farmer': ((partner.dharti_name_hi or partner.name) if lang == 'hi' else partner.name) or '', 'ref': '', 'service': '', 'field': '', 'date': '', 'time': '',
                'operator': '', 'pos': '', 'village': '', 'rain': '', 'qty': '', 'unit': '', 'amount': '',
                'upi': self.env.company.l10n_in_upi_id or '-', 'pending': '-', 'tools': '-', 'invoice': '',
                'acres': '', 'needed': '', 'heard': '', 'spoken_date': '', 'spoken_time': '', 'op_phone': '-',
                'app': (self._param('public_url') or '').rstrip('/') + '/operator'}
        if booking:
            from .booking import to_ist
            svc = booking.service_id
            unit_hi = {'hour': 'घंटे', 'acre': 'एकड़', 'day': 'दिन'}
            vals.update({
                'ref': booking.name, 'service': (svc.dharti_name_hi if lang == 'hi' and svc.dharti_name_hi else svc.name),
                'field': booking.field_id.name or '', 'operator': booking.operator_id.name or '-',
                'op_phone': booking.operator_id.mobile_phone or booking.operator_id.work_phone or '-',
                'pos': booking.queue_position or '', 'village': booking.village_id.name or '',
                'rain': booking.village_id.season_rain_mm, 'qty': booking.billable_qty,
                'unit': unit_hi.get(svc.dharti_unit, '') if lang == 'hi' else (svc.dharti_unit or ''),
                'amount': booking.amount,
                'acres': f"{booking.field_id.area_acres:g}" if booking.field_id else '',
                'needed': booking.needed_from.strftime('%d-%m') if booking.needed_from else '',
            })
            if booking.start_dt:
                local = to_ist(booking.start_dt)
                vals['date'] = local.strftime('%d-%m-%Y')
                vals['time'] = local.strftime('%I:%M %p')
                vals['spoken_date'] = f"{local.day} {MONTHS_HI[local.month - 1]}"
                vals['spoken_time'] = _spoken_time(local)
        vals.update(extra or {})
        if partner.dharti_name_missing:
            vals['farmer'] = 'किसान' if lang == 'hi' else 'farmer'  # never greet anyone as "Farmer 4088"
        text = tpl.format(**vals)
        if key == 'received' and partner.dharti_name_missing and channel == 'whatsapp':
            text += NAME_ASK.get(lang, NAME_ASK['hi'])
        return text

    @api.model
    def _channel_for(self, partner):
        """Keypad phones never get WhatsApp. Smartphones get it when it can actually be delivered."""
        if not self._wa_ready() or partner.dharti_phone_kind == 'keypad':
            return 'sms'
        key = phone_key(partner.phone)
        in_session = bool(self.sudo().search_count([
            ('direction', '=', 'in'), ('channel', '=', 'whatsapp'), ('phone', 'like', key),
            ('create_date', '>=', fields.Datetime.now() - timedelta(hours=23, minutes=50))]))
        if in_session or (partner.dharti_phone_kind == 'smartphone' and self._param('wa_template')):
            return 'whatsapp'
        return 'sms'

    @api.model
    def _test_phone(self):
        """Test mode: every call and message goes to this one phone instead of the farmer's or operator's."""
        return self._param('test_redirect') == 'True' and self._param('test_phone') or False

    @api.model
    def _dest_phone(self, phone, demo=False):
        """Where a message for `phone` really goes, or False to only log it. Demo people have made-up numbers:
        they are reached only in test mode, and never from a scheduled job or while the demo is being loaded."""
        ctx = self.env.context
        if ctx.get('dharti_demo_load'):
            return False
        test = self._test_phone()
        if test:
            return False if (demo and ctx.get('dharti_bulk')) else test
        return False if demo else phone

    def _test_prefix(self, partner):
        return f"[टेस्ट: {partner.name}] " if self._test_phone() and partner else ''

    @api.model
    def _send_template(self, partner, key, booking=None, extra=None):
        if not partner or not partner.phone:
            return False
        if not self._dest_phone(partner.phone, partner.dharti_demo):
            # demo farmers have made-up numbers: log what would be said, send nothing
            return self.sudo().create({'direction': 'out', 'channel': 'sms', 'phone': partner.phone,
                                       'partner_id': partner.id, 'booking_id': booking.id if booking else False,
                                       'body': self._render(partner, key, booking=booking, extra=extra, channel='sms'),
                                       'state': 'demo', 'dharti_demo': True})
        call = False
        if key in CALL_TEMPLATES and self._confirm_calls_ready():
            spoken = self._render(partner, key, booking=booking, extra=extra, channel='call')
            sms_text = self._render(partner, key, booking=booking, extra=extra, channel='sms')
            call = self._confirm_call(partner, spoken, sms_text, booking)
        # the farmer always gets it in writing too, so they can read the details again later
        channel = self._channel_for(partner)
        wa_text = self._render(partner, key, booking=booking, extra=extra, channel='whatsapp')
        sms_text = self._render(partner, key, booking=booking, extra=extra, channel='sms')
        text = self._send(partner, wa_text if channel == 'whatsapp' else sms_text, booking=booking,
                          sms_text=sms_text, channel=channel)
        if call:
            if text:
                call.fallback_id = text.id  # already sent in writing: an unanswered call sends nothing more
            return call
        return text

    @api.model
    def _send_operator(self, employee, key, booking):
        """A short SMS to the operator (a new job to accept). Demo operators are reached only in test mode."""
        phone = employee.mobile_phone or employee.work_phone
        if not phone:
            return False
        contact = employee.work_contact_id
        text = self._render(booking.farmer_id, key, booking=booking, channel='sms')
        dest = self._dest_phone(phone, employee.dharti_demo)
        vals = {'direction': 'out', 'channel': 'sms', 'phone': dest or phone, 'partner_id': contact.id or False,
                'booking_id': booking.id, 'body': text}
        if not dest:
            return self.sudo().create(dict(vals, state='demo', dharti_demo=True))
        if self._test_phone():
            vals['body'] = text = f"[टेस्ट: ऑपरेटर {employee.name}] " + text
        msg = self.sudo().create(dict(vals, state='new', sms_parts=sms_segments(text)))
        try:
            msg._sms_send(text)
        except Exception as e:
            msg.write({'state': 'failed', 'error': f"SMS: {e}"[:500]})
        return msg

    @api.model
    def _send(self, partner, text, booking=None, sms_text=None, channel=None):
        """Send on the chosen channel, fall back to SMS, and log every attempt, sent or not."""
        dest = self._dest_phone(partner.phone, getattr(partner, 'dharti_demo', False))
        if not dest:
            return self.sudo().create({'direction': 'out', 'channel': 'sms', 'phone': partner.phone, 'partner_id': partner.id,
                                       'body': text, 'booking_id': booking.id if booking else False,
                                       'state': 'demo', 'dharti_demo': True})
        prefix = self._test_prefix(partner)
        text, sms_text = prefix + text, (prefix + sms_text) if sms_text else sms_text
        channel = channel or self._channel_for(partner)
        msg = self.sudo().create({'direction': 'out', 'channel': channel, 'phone': dest,
                                  'partner_id': partner.id, 'body': text, 'sms_fallback_text': sms_text or False,
                                  'booking_id': booking.id if booking else False, 'state': 'new'})
        errors = []
        if channel == 'whatsapp':
            try:
                msg._wa_send(text)
                return msg
            except Exception as e:
                errors.append(f"WhatsApp: {e}")
        if self._sms_ready():
            body = sms_text or text
            try:
                msg.write({'channel': 'sms', 'body': body, 'sms_parts': sms_segments(body),
                           'error': ("\n".join(errors) + " → sent by SMS instead")[:1000] if errors else False})
                msg._sms_send(body)
                return msg
            except Exception as e:
                errors.append(f"SMS: {e}")
        msg.write({'state': 'failed' if errors else 'no_channel', 'error': "\n".join(errors) or False})
        if booking:
            booking.message_post(body=_("Message to farmer not delivered: %s", msg.error or _("no channel set up")))
        return False

    def _wa_delivery_failed(self, errors):
        """Meta accepted a WhatsApp message but later reported it undelivered: send it by SMS instead,
        so the farmer still hears from us (e.g. account restricted, number not on WhatsApp)."""
        self.ensure_one()
        vals = {'state': 'failed', 'error': errors}
        if self.direction == 'out' and not self.fallback_id and self._sms_ready():
            body = self.sms_fallback_text or self.body
            sms = self.sudo().create({'direction': 'out', 'channel': 'sms', 'phone': self.phone,
                                      'partner_id': self.partner_id.id, 'booking_id': self.booking_id.id,
                                      'body': body, 'sms_parts': sms_segments(body), 'state': 'new'})
            try:
                sms._sms_send(body)
            except Exception as e:
                sms.write({'state': 'failed', 'error': f"SMS: {e}"[:500]})
            vals['fallback_id'] = sms.id
        self.write(vals)

    def _wa_in_session(self):
        since = fields.Datetime.now() - timedelta(hours=23, minutes=50)
        return bool(self.sudo().search_count([('direction', '=', 'in'), ('channel', '=', 'whatsapp'),
                                              ('phone', 'like', phone_key(self.phone)), ('create_date', '>=', since)]))

    def _wa_send(self, text):
        self.ensure_one()
        if self._wa_provider() == 'twilio':
            return self._twilio_wa_send(text)
        ver = self._param('wa_version', 'v21.0')
        url = f"{GRAPH.format(ver=ver)}/{self._param('wa_phone_id')}/messages"
        to = _wa_number(self.phone)
        if self._wa_in_session() or self.env.context.get('dharti_wa_plain'):
            payload = {'messaging_product': 'whatsapp', 'to': to, 'type': 'text', 'text': {'body': text}}
        else:
            tpl = self._param('wa_template')
            if not tpl:
                raise UserError(_("farmer has not messaged in 24 h and no approved template is set"))
            payload = {'messaging_product': 'whatsapp', 'to': to, 'type': 'template', 'template': {
                'name': tpl, 'language': {'code': self._param('wa_template_lang', 'hi')},
                'components': [{'type': 'body', 'parameters': [{'type': 'text', 'text': _wa_param(text)}]}]}}
        r = requests.post(url, json=payload, timeout=20,
                          headers={'Authorization': f"Bearer {self._param('wa_token')}"})
        if r.status_code >= 300:
            raise UserError(r.text[:500])
        wamid = (r.json().get('messages') or [{}])[0].get('id')
        self.write({'state': 'sent', 'external_id': wamid, 'channel': 'whatsapp'})

    def _sms_send(self, text):
        self.ensure_one()
        if not self._android_sms_ready():
            if self._fast2sms_ready():
                return self._fast2sms_send(text)
            return self._twilio_sms_send(text)
        base = self._param('sms_url').rstrip('/')
        r = requests.post(f"{base}/messages", timeout=20,
                          auth=(self._param('sms_user'), self._param('sms_password')),
                          json={'textMessage': {'text': text}, 'phoneNumbers': ['+' + _wa_number(self.phone)]})
        if r.status_code >= 300:
            raise UserError(r.text[:500])
        data = r.json() if r.content else {}
        self.write({'state': 'sent', 'external_id': data.get('id'), 'channel': 'sms'})

    def _fast2sms_send(self, text):
        """Fast2SMS Quick SMS route: works without DLT registration (international route)."""
        params = {'route': 'q', 'message': text, 'numbers': phone_key(self.phone)}
        if any(ord(c) > 127 for c in text):
            params['language'] = 'unicode'
        r = requests.get('https://www.fast2sms.com/dev/bulkV2', params=params, timeout=20,
                         headers={'authorization': self._param('fast2sms_key')})
        data = r.json() if r.content else {}
        if r.status_code >= 300 or not data.get('return'):
            raise UserError(str(data.get('message') or r.text)[:500])
        self.write({'state': 'sent', 'external_id': data.get('request_id'), 'channel': 'sms'})

    def _twilio_wa_send(self, text):
        """WhatsApp through Twilio. Free text works inside the 24-hour window after the farmer writes;
        outside it this raises, and _send falls back to SMS."""
        if not (self._wa_in_session() or self.env.context.get('dharti_wa_plain')):
            raise UserError(_("farmer has not messaged in 24 h (Twilio WhatsApp needs an approved template)"))
        sid = self._param('voice_account_sid')
        sender = self._param('twilio_wa_from').strip()
        # Twilio's WhatsApp numbers send through a Content template; ours is one variable holding the whole text
        data = {'To': 'whatsapp:+' + _wa_number(self.phone),
                'From': sender if sender.startswith('whatsapp:') else 'whatsapp:' + sender,
                'ContentSid': self._twilio_content_sid(),
                'ContentVariables': json.dumps({'1': _wa_param(text)}, ensure_ascii=False)}
        public, token = self._param('public_url').rstrip('/'), self._param('hook_token')
        if public and token:
            data['StatusCallback'] = f"{public}/dharti/hook/twilio/whatsapp/status?token={token}"
        r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json", timeout=20,
                          auth=(sid, self._param('voice_auth_token')), data=data)
        if r.status_code >= 300:
            raise UserError(r.text[:500])
        self.write({'state': 'sent', 'external_id': r.json().get('sid'), 'channel': 'whatsapp'})

    @api.model
    def _twilio_content_sid(self):
        """Create (once) a plain-text Content template '{{1}}' on the Twilio account and remember its SID."""
        sid = self._param('twilio_wa_content_sid')
        if sid:
            return sid
        acc, token = self._param('voice_account_sid'), self._param('voice_auth_token')
        r = requests.post('https://content.twilio.com/v1/Content', auth=(acc, token), timeout=20, json={
            'friendly_name': 'dharti_text', 'language': 'hi', 'variables': {'1': 'message'},
            'types': {'twilio/text': {'body': '{{1}}'}}})
        if r.status_code >= 300:
            raise UserError(_("Twilio would not create the message template: %s", r.text[:400]))
        sid = r.json()['sid']
        self.env['ir.config_parameter'].sudo().set_param('dharti.twilio_wa_content_sid', sid)
        return sid

    def _twilio_sms_send(self, text):
        sid = self._param('voice_account_sid')
        r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json", timeout=20,
                          auth=(sid, self._param('voice_auth_token')),
                          data={'To': '+' + _wa_number(self.phone), 'From': self._param('voice_number'), 'Body': text})
        if r.status_code >= 300:
            raise UserError(r.text[:500])
        self.write({'state': 'sent', 'external_id': r.json().get('sid'), 'channel': 'sms'})

    # ------------------------------------------------------------------ receiving
    @api.model
    def _wa_verify_signature(self, raw, header):
        secret = self._param('wa_app_secret')
        if not secret:
            return True  # app secret not set yet: accept, but settings page warns
        if not header or not header.startswith('sha256='):
            return False
        digest = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        return hmac.compare_digest(digest, header[7:])

    @api.model
    def _sms_verify_signature(self, raw, signature, timestamp):
        key = self._param('sms_signing_key')
        if not key:
            return True
        if not signature or not timestamp:
            return False
        digest = hmac.new(key.encode(), raw + timestamp.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(digest, signature)

    @api.model
    def _twilio_valid(self, url, params, signature):
        """Twilio signs base64(HMAC-SHA1(auth_token, url + sorted key/value pairs))."""
        token = self._param('voice_auth_token')
        if not token:
            return True
        if not signature:
            return False
        candidates = {url}
        public = self._param('public_url').rstrip('/')
        if public and '/dharti/' in url:
            candidates.add(public + url[url.index('/dharti/'):])
        for u in candidates:
            data = u + ''.join(k + str(params[k]) for k in sorted(params))
            digest = base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()
            if hmac.compare_digest(digest, signature):
                return True
        return False

    @api.model
    def _voice_provider(self):
        return self._param('voice_provider', 'twilio')

    @api.model
    def _voice_ready(self):
        if self._voice_provider() == 'exotel':
            return bool(self._param('exotel_sid') and self._param('exotel_key') and self._param('exotel_token')
                        and self._param('exotel_number') and self._param('exotel_flow_id'))
        return bool(self._param('voice_account_sid') and self._param('voice_auth_token')
                    and self._param('voice_number') and self._param('public_url') and self._param('hook_token'))

    @api.model
    def _twilio_callback(self, phone, partner=None, delay=0):
        """Call the farmer back so they can speak their request; the caller pays nothing.

        With a delay (after Twilio has just rejected the farmer's own call), the call is placed a few
        seconds after this transaction commits, so the farmer's line is free again.
        """
        if not self._voice_ready():
            return False
        key = phone_key(phone)
        recent = self.sudo().search_count([('direction', '=', 'out'), ('channel', '=', 'voice'),
                                            ('phone', 'like', key), ('state', 'in', ('new', 'sent')),
                                            ('create_date', '>=', fields.Datetime.now() - timedelta(minutes=10))])
        if recent:
            return False  # one call-back per number every 10 minutes
        msg = self.sudo().create({'direction': 'out', 'channel': 'voice', 'kind': 'call', 'phone': phone,
                                  'partner_id': partner.id if partner else False, 'body': 'Call-back to take request'})
        if not delay:
            return msg if msg._place_call() else False
        dbname, msg_id = self.env.cr.dbname, msg.id

        def later():
            time.sleep(delay)
            try:
                with Registry(dbname).cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, {})
                    env['dharti.message'].browse(msg_id)._place_call()
            except Exception:
                _logger.exception("Delayed call-back %s failed", msg_id)

        self.env.cr.postcommit.add(lambda: threading.Thread(target=later, daemon=True).start())
        return msg

    def _place_call(self):
        self.ensure_one()
        if self._voice_provider() == 'exotel':
            return self._exotel_place_call()
        return self._twilio_place_call()

    def _exotel_place_call(self):
        """Exotel calls the farmer first, then runs the Dharti flow (Hindi greeting, record, Passthru)."""
        self.ensure_one()
        sid, host = self._param('exotel_sid'), self._param('exotel_host', 'api.exotel.com')
        dash = 'my.in.exotel.com' if host.startswith('api.in.') else 'my.exotel.com'
        try:
            r = requests.post(f"https://{host}/v1/Accounts/{sid}/Calls/connect.json", timeout=20,
                              auth=(self._param('exotel_key'), self._param('exotel_token')),
                              data={'From': '0' + phone_key(self.phone), 'CallerId': self._param('exotel_number'),
                                    'Url': f"http://{dash}/{sid}/exoml/start_voice/{self._param('exotel_flow_id')}",
                                    'CallType': 'trans', 'CustomField': f"dharti:{self.id}"})
            if r.status_code >= 300:
                raise UserError(r.text[:500])
            call = (r.json() or {}).get('Call', {})
            self.write({'state': 'sent', 'external_id': call.get('Sid')})
            return True
        except Exception as e:
            self.write({'state': 'failed', 'error': str(e)[:1000]})
            return False

    @api.model
    def _confirm_calls_ready(self):
        if self._param('confirm_calls') != 'True':
            return False
        if self._param('confirm_call_via', 'exotel') == 'exotel':
            return bool(self._param('exotel_sid') and self._param('exotel_key') and self._param('exotel_token')
                        and self._param('exotel_number') and self._param('exotel_confirm_flow_id')
                        and self._param('sarvam_key'))
        return bool(self._param('voice_account_sid') and self._param('voice_auth_token') and self._param('confirm_call_from'))

    @api.model
    def _tts(self, text):
        """Hindi speech for a phone line: Sarvam text-to-speech, 8 kHz WAV."""
        r = requests.post('https://api.sarvam.ai/text-to-speech', timeout=60,
                          headers={'api-subscription-key': self._param('sarvam_key')},
                          json={'text': text, 'target_language_code': 'hi-IN', 'speech_sample_rate': 8000})
        if r.status_code >= 300:
            raise UserError(r.text[:500])
        return base64.b64decode(r.json()['audios'][0])

    @api.model
    def _confirm_call(self, partner, spoken, sms_text, booking=None):
        """Phone the farmer and read the message in Hindi (said twice). Returns the logged call, or False
        if the call could not be placed, so the caller sends SMS instead."""
        dest = self._dest_phone(partner.phone, getattr(partner, 'dharti_demo', False))
        if not dest:
            return False
        if dest != partner.phone:  # test mode: ring the test phone, keep the farmer on the record
            self = self.with_context(dharti_dest_phone=dest)
        if self._param('confirm_call_via', 'exotel') == 'exotel':
            return self._exotel_confirm_call(partner, spoken, sms_text, booking)
        from xml.sax.saxutils import escape
        voice = self._param('confirm_call_voice')
        attrs = f' language="hi-IN"' + (f' voice="{escape(voice)}"' if voice else '')
        twiml = (f'<Response><Pause length="1"/><Say{attrs}>{escape(spoken)}</Say><Pause length="1"/>'
                 f'<Say{attrs}>फिर से सुनिए। {escape(spoken)}</Say></Response>')
        phone = self.env.context.get('dharti_dest_phone') or partner.phone
        msg = self.sudo().create({'direction': 'out', 'channel': 'voice', 'kind': 'call', 'phone': phone,
                                  'partner_id': partner.id, 'body': spoken, 'sms_fallback_text': sms_text,
                                  'booking_id': booking.id if booking else False, 'state': 'new'})
        sid = self._param('voice_account_sid')
        data = {'To': '+' + _wa_number(phone), 'From': self._param('confirm_call_from'), 'Twiml': twiml}
        public, token = self._param('public_url').rstrip('/'), self._param('hook_token')
        if public and token:
            data.update({'StatusCallback': f"{public}/dharti/hook/twilio/confirm-call?token={token}",
                         'StatusCallbackEvent': 'completed'})
        try:
            r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json", timeout=20,
                              auth=(sid, self._param('voice_auth_token')), data=data)
            if r.status_code >= 300:
                raise UserError(r.text[:500])
            msg.write({'state': 'sent', 'external_id': r.json().get('sid')})
            return msg
        except Exception as e:
            msg.write({'state': 'failed', 'error': f"Call: {e}"[:1000]})
            return False

    @api.model
    def _exotel_confirm_call(self, partner, spoken, sms_text, booking=None):
        """Exotel rings the farmer from the ExoPhone and runs the confirm flow (Voicebot applet); the voicebot
        service fetches this message's Sarvam audio by the call's SID and plays it."""
        phone = self.env.context.get('dharti_dest_phone') or partner.phone
        msg = self.sudo().create({'direction': 'out', 'channel': 'voice', 'kind': 'call', 'phone': phone,
                                  'partner_id': partner.id or False, 'body': spoken, 'sms_fallback_text': sms_text,
                                  'booking_id': booking.id if booking else False, 'state': 'new'})
        try:
            audio = self._tts(spoken)  # made before dialling, so a TTS problem never rings a silent call
            msg.attachment_id = self.env['ir.attachment'].sudo().create({
                'name': f'confirm-{msg.id}.wav', 'datas': base64.b64encode(audio), 'mimetype': 'audio/wav',
                'res_model': 'dharti.message', 'res_id': msg.id})
            sid, host = self._param('exotel_sid'), self._param('exotel_host', 'api.exotel.com')
            dash = 'my.in.exotel.com' if host.startswith('api.in.') else 'my.exotel.com'
            data = {'From': '0' + phone_key(phone), 'CallerId': self._param('exotel_number'),
                    'Url': f"http://{dash}/{sid}/exoml/start_voice/{self._param('exotel_confirm_flow_id')}",
                    'CallType': 'trans', 'CustomField': f"dharti:{msg.id}"}
            public, token = self._param('public_url').rstrip('/'), self._param('hook_token')
            if public and token:
                data['StatusCallback'] = f"{public}/dharti/hook/exotel/confirm-status?token={token}"
            r = requests.post(f"https://{host}/v1/Accounts/{sid}/Calls/connect.json", timeout=20,
                              auth=(self._param('exotel_key'), self._param('exotel_token')), data=data)
            if r.status_code >= 300:
                raise UserError(r.text[:500])
            msg.write({'state': 'sent', 'external_id': (r.json() or {}).get('Call', {}).get('Sid')})
            return msg
        except Exception as e:
            msg.write({'state': 'failed', 'error': f"Call: {e}"[:1000]})
            return False

    def _confirm_call_ended(self, status):
        """Twilio's final status for a confirmation call. Not picked up: send the same message by SMS."""
        self.ensure_one()
        if status == 'completed':
            self.state = 'sent'
            return
        vals = {'state': 'failed', 'error': f"Call {status}; sent by SMS instead"}
        if not self.fallback_id and self._sms_ready():
            body = self.sms_fallback_text or self.body
            sms = self.sudo().create({'direction': 'out', 'channel': 'sms', 'phone': self.phone,
                                      'partner_id': self.partner_id.id, 'booking_id': self.booking_id.id,
                                      'body': body, 'sms_parts': sms_segments(body), 'state': 'new'})
            try:
                sms._sms_send(body)
            except Exception as e:
                sms.write({'state': 'failed', 'error': f"SMS: {e}"[:500]})
            vals['fallback_id'] = sms.id
        self.write(vals)

    def _twilio_place_call(self):
        self.ensure_one()
        base = self._param('public_url').rstrip('/')
        sid = self._param('voice_account_sid')
        try:
            r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json", timeout=20,
                              auth=(sid, self._param('voice_auth_token')),
                              data={'To': '+' + _wa_number(self.phone), 'From': self._param('voice_number'),
                                    'Url': f"{base}/dharti/hook/voice/answer?token={self._param('hook_token')}",
                                    'Method': 'POST'})
            if r.status_code >= 300:
                raise UserError(r.text[:500])
            self.write({'state': 'sent', 'external_id': r.json().get('sid')})
            return True
        except Exception as e:
            self.write({'state': 'failed', 'error': str(e)[:1000]})
            return False

    def action_call_back(self):
        for m in self:
            if not self._voice_ready():
                raise UserError(_("Set the Twilio account, number and public URL in Settings first."))
            if not self._twilio_callback(m.phone, m.partner_id):
                raise UserError(_("Call not placed. See the latest outgoing call in the inbox for the reason."))
        return True

    @api.model
    def _ingest_recording_later(self, phone, url, call_id, tries=4, wait=5):
        """Fetch a call recording after the webhook has answered; providers can take a few seconds to publish it."""
        dbname = self.env.cr.dbname

        def run():
            for attempt in range(tries):
                time.sleep(wait)
                try:
                    with Registry(dbname).cursor() as cr:
                        env = api.Environment(cr, SUPERUSER_ID, {})
                        Msg = env['dharti.message']
                        audio = Msg._download_recording(url)
                        if len(audio[0]) < 1000 and attempt < tries - 1:
                            continue  # not published yet
                        Msg._ingest('voice', phone, kind='audio', external_id=call_id, audio=audio)
                        return
                except Exception:
                    _logger.info("Recording %s not ready (try %s)", url, attempt + 1)
            with Registry(dbname).cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                env['dharti.message']._ingest('voice', phone, body=f"Recording could not be fetched: {url}",
                                              kind='other', external_id=call_id)

        threading.Thread(target=run, daemon=True).start()

    @api.model
    def _download_recording(self, url):
        if 'exotel' in (url or ''):
            auth = (self._param('exotel_key'), self._param('exotel_token')) if self._param('exotel_key') else None
        else:
            auth = (self._param('voice_account_sid'), self._param('voice_auth_token')) if self._param('voice_account_sid') else None
        r = requests.get(url, auth=auth, timeout=30)
        r.raise_for_status()
        return r.content, r.headers.get('Content-Type', 'audio/wav').split(';')[0]

    @api.model
    def _wa_download_media(self, media_id):
        ver = self._param('wa_version', 'v21.0')
        headers = {'Authorization': f"Bearer {self._param('wa_token')}"}
        meta = requests.get(f"{GRAPH.format(ver=ver)}/{media_id}", headers=headers, timeout=20)
        meta.raise_for_status()
        info = meta.json()
        blob = requests.get(info['url'], headers=headers, timeout=60)
        blob.raise_for_status()
        return blob.content, info.get('mime_type', 'audio/ogg')

    @api.model
    def _transcribe(self, content, mimetype):
        key = self._param('sarvam_key')
        if not key:
            raise UserError(_("Sarvam API key not set"))
        ext = 'ogg' if 'ogg' in mimetype else mimetype.split('/')[-1].split(';')[0]
        r = requests.post(SARVAM_STT, headers={'api-subscription-key': key}, timeout=90,
                          files={'file': (f'note.{ext}', content, mimetype.split(';')[0])},
                          data={'model': self._param('sarvam_model', 'saaras:v3'), 'language_code': 'hi-IN'})
        if r.status_code >= 300:
            raise UserError(r.text[:500])
        return r.json().get('transcript', '')

    @api.model
    def _ingest(self, channel, phone, body=None, kind='text', external_id=None, audio=None):
        """Log an incoming message once, transcribe voice notes, and turn it into a draft booking."""
        if external_id and self.sudo().search_count([('channel', '=', channel), ('external_id', '=', external_id)]):
            return self.browse()
        partner = self.env['res.partner'].sudo()._dharti_find_by_phone(phone)
        if self.env.context.get('dharti_farmer_id'):  # the caller said who they are (shared phone)
            partner = self.env['res.partner'].sudo().browse(self.env.context['dharti_farmer_id'])
        if partner and channel == 'whatsapp' and partner.dharti_phone_kind != 'smartphone':
            partner.dharti_phone_kind = 'smartphone'
        msg = self.sudo().create({'direction': 'in', 'channel': channel, 'phone': phone, 'body': body, 'kind': kind,
                                  'external_id': external_id, 'partner_id': partner.id or False})
        if audio:
            content, mimetype = audio
            att = self.env['ir.attachment'].sudo().create({
                'name': f"voice-{external_id or msg.id}.{'wav' if 'wav' in mimetype else 'ogg'}", 'datas': base64.b64encode(content),
                'mimetype': mimetype, 'res_model': 'dharti.message', 'res_id': msg.id})
            msg.attachment_id = att
            try:
                msg.transcript = self._transcribe(content, mimetype)
            except Exception as e:
                self.env['dharti.intake']._needs_staff(msg, f"Transcription failed: {e}", reply='retry_audio')
                return msg
        self.env['dharti.intake']._process(msg)
        return msg

    def action_retry_transcription(self):
        for m in self.filtered(lambda x: x.attachment_id):
            m.transcript = self._transcribe(base64.b64decode(m.attachment_id.datas), m.attachment_id.mimetype)
            m.error = False
            self.env['dharti.intake']._process(m)

    def action_reprocess(self):
        for m in self.filtered(lambda x: x.direction == 'in'):
            self.env['dharti.intake']._process(m)

    def action_mark_done(self):
        self.write({'state': 'done'})
