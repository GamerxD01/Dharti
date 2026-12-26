import difflib
import json
import re
from datetime import timedelta

from odoo import api, fields, models, _

DEVANAGARI_DIGITS = str.maketrans('०१२३४५६७८९', '0123456789')
HINDI_NUMBERS = {
    'आधा': 0.5, 'डेढ़': 1.5, 'ढाई': 2.5, 'एक': 1, 'दो': 2, 'तीन': 3, 'चार': 4, 'पांच': 5, 'पाँच': 5,
    'छह': 6, 'छः': 6, 'सात': 7, 'आठ': 8, 'नौ': 9, 'दस': 10, 'ग्यारह': 11, 'बारह': 12, 'तेरह': 13,
    'चौदह': 14, 'पंद्रह': 15, 'सोलह': 16, 'सत्रह': 17, 'अठारह': 18, 'उन्नीस': 19, 'बीस': 20,
    'पच्चीस': 25, 'तीस': 30, 'चालीस': 40, 'पचास': 50,
    'ek': 1, 'do': 2, 'teen': 3, 'char': 4, 'paanch': 5, 'panch': 5, 'chhah': 6, 'saat': 7, 'aath': 8,
    'nau': 9, 'das': 10, 'gyarah': 11, 'barah': 12, 'bees': 20,
}
UNIT_WORDS = {
    'bigha': ['बीघा', 'बिघा', 'बीघे', 'bigha', 'beegha', 'bighe'],
    'acre': ['एकड़', 'एकर', 'एकड', 'acre', 'acres', 'ekad', 'ekar'],
    'hectare': ['हेक्टेयर', 'hectare', 'hectares'],
}
CROPS = {
    'soybean': ['सोयाबीन', 'soybean', 'soyabean'],
    'wheat': ['गेहूं', 'गेहूँ', 'गेंहू', 'wheat', 'gehu', 'gehun'],
    'gram': ['चना', 'chana', 'gram'],
    'maize': ['मक्का', 'makka', 'maize'],
}
WHEN = {
    0: ['आज', 'aaj', 'today'],
    1: ['कल', 'kal', 'tomorrow'],
    2: ['परसों', 'parso', 'parson'],
}


def _num(token):
    token = token.translate(DEVANAGARI_DIGITS).strip()
    try:
        return float(token)
    except ValueError:
        return HINDI_NUMBERS.get(token.lower())



_DEV_DROP = {chr(c) for c in range(0x0900, 0x0904)} | {chr(c) for c in range(0x0904, 0x0915)} \
    | {chr(c) for c in range(0x093A, 0x0950) if c not in (0x093D,)} | {'\u0962', '\u0963'}


def _skeleton(word):
    """Consonants of a name, so vowel slips in speech-to-text still match: गोलावाट -> गलवट, gulawat -> glwt."""
    w = (word or '').lower().replace(' ', '')
    if any('\u0900' <= c <= '\u097f' for c in w):
        return ''.join(c for c in w if c not in _DEV_DROP and '\u0900' <= c <= '\u097f')
    w = w.replace('w', 'v').replace('ph', 'f').replace('kh', 'k').replace('gh', 'g').replace('th', 't').replace('dh', 'd')
    return ''.join(c for c in w if c.isalpha() and c not in 'aeiouyh')

class DhartiIntake(models.AbstractModel):
    _name = 'dharti.intake'
    _description = 'Turn farmer messages into draft bookings'

    @api.model
    def _parse(self, text):
        raw = (text or '').strip()
        low = raw.lower().translate(DEVANAGARI_DIGITS)
        tokens = re.findall(r'[\w\.ऀ-ॿ]+', low)
        out = {'text': raw}

        # service, by keywords configured on each rental service
        best, hits = None, 0
        for svc in self.env['product.product'].sudo().search([('is_dharti_service', '=', True)]):
            words = [w.strip().lower() for w in (svc.dharti_keywords or '').split(',') if w.strip()]
            n = sum(1 for w in words if w in low)
            if n > hits:
                best, hits = svc, n
        if best:
            out['service_id'] = best.id

        # area: "<number> <unit>"
        for i, tok in enumerate(tokens):
            unit = next((u for u, ws in UNIT_WORDS.items() if any(tok.startswith(w) for w in ws)), None)
            if unit and i > 0:
                value = _num(tokens[i - 1])
                if value is None:
                    m = re.match(r'^(\d+(?:\.\d+)?)', tokens[i - 1])
                    value = float(m.group(1)) if m else None
                if value:
                    out['area'] = {'value': value, 'unit': unit}
                    break
        else:
            m = re.search(r'(\d+(?:\.\d+)?)\s*(bigha|बीघा|acre|एकड़)', low)
            if m:
                out['area'] = {'value': float(m.group(1)),
                               'unit': 'acre' if m.group(2) in ('acre', 'एकड़') else 'bigha'}

        for crop, words in CROPS.items():
            if any(w in low for w in words):
                out['crop'] = crop
                break

        today = fields.Date.context_today(self)
        for offset, words in WHEN.items():
            if any(w in tokens for w in words):
                out['needed_from'] = fields.Date.to_string(today + timedelta(days=offset))
                break
        m = re.search(r'(\d{1,2})\s*(तारीख|tarikh|tareekh)', low)
        if m:
            day = int(m.group(1))
            try:
                d = today.replace(day=day)
                if d < today:
                    d = (d.replace(day=1) + timedelta(days=32)).replace(day=day)
                out['needed_from'] = fields.Date.to_string(d)
            except ValueError:
                pass

        # village: closest name among known villages. Speech-to-text often gets the vowels of a village
        # name wrong (गुलावट heard as गोलावाट), so names are also compared by their consonants alone.
        villages = self.env['dharti.village'].sudo().search([])
        names, skeletons = {}, {}
        for v in villages:
            for n in (v.name, v.name_hi):
                if n:
                    names[n.lower()] = v.id
                    sk = _skeleton(n)
                    if len(sk) >= 3:
                        skeletons.setdefault(sk, set()).add(v.id)
        candidates = [t for t in tokens if len(t) >= 3]
        candidates += [a + ' ' + b for a, b in zip(tokens, tokens[1:])]  # two-word names: तिल्लौर खुर्द
        for tok in candidates:
            match = difflib.get_close_matches(tok, names.keys(), n=1, cutoff=0.82)
            if match:
                out['village_id'] = names[match[0]]
                break
            ids = skeletons.get(_skeleton(tok))
            if ids and len(ids) == 1:  # only when the consonants point to exactly one village
                out['village_id'] = next(iter(ids))
                break
        return out

    # "mera naam Ramesh Patel hai", "मेरा नाम रमेश है", "naam: Ramesh", "my name is Ramesh"
    NAME_RES = [
        re.compile(r'(?:मेरा|मेरो|हमारा)\s+नाम\s+([^\s,।.!?0-9]+(?:\s+[^\s,।.!?0-9]+){0,2}?)\s*(?:है|हैं|,|।|\.|!|$)'),
        re.compile(r'\b(?:mera|meraa|hamara|my)\s+(?:naam|nam|name)\s+(?:is\s+)?([a-z]+(?:\s+[a-z]+){0,2}?)\s*(?:hai|he|h|hain|,|\.|!|$)', re.I),
        re.compile(r'(?:^|\s)(?:naam|nam|name|नाम)\s*[:\-]\s*([^\s,।.!?0-9]+(?:\s+[^\s,।.!?0-9]+){0,2})', re.I),
    ]
    NOT_NAMES = {'है', 'hai', 'kya', 'क्या', 'nahi', 'नहीं'}

    @api.model
    def _extract_name(self, text):
        for rx in self.NAME_RES:
            m = rx.search(text or '')
            if m:
                name = ' '.join(w for w in m.group(1).split() if w.lower() not in self.NOT_NAMES).strip()
                if 2 <= len(name) <= 40:
                    return name.title() if name.isascii() else name
        return False

    @api.model
    def _looks_like_bare_name(self, text):
        """A reply of one to three words of letters only, sent after we asked for the name."""
        words = (text or '').strip(' .!।').split()
        return 1 <= len(words) <= 3 and all(re.fullmatch(r'[A-Za-z\u0900-\u0963\u0966-\u097F]+', w) for w in words)

    @api.model
    def _process(self, msg):
        msg = msg.sudo()
        Booking = self.env['dharti.booking'].sudo()
        if msg.channel == 'missed_call':
            Msg = self.env['dharti.message']
            if Msg._twilio_callback(msg.phone, msg.partner_id, delay=self.env.context.get('dharti_callback_delay', 0)):
                msg.write({'state': 'done', 'error': _("Called back automatically to take the request by voice.")})
                return
            self._needs_staff(msg, _("Missed call: call the farmer back."))
            if msg.partner_id:
                Msg._send_template(msg.partner_id, 'missed_call')
            return

        text = (msg.transcript or msg.body or '').strip()
        said_name = self._extract_name(text)
        if said_name and msg.partner_id.dharti_name_missing:
            msg.partner_id.sudo().write({'name': said_name})
        elif said_name and msg.partner_id:
            # "मेरा नाम … है" from a known number with another name: someone sharing the phone
            msg.partner_id = msg.partner_id.sudo()._dharti_person_on_phone(said_name)
        if msg.kind == 'audio' and len(text) < 3:
            self._needs_staff(msg, _("Voice note had no words we could hear."), reply='retry_audio')
            return
        if not msg.partner_id and text.lower().strip(' .!?') in self.COMMANDS['help'] + ('hi', 'hello', 'namaste', 'नमस्ते'):
            # a new sender saying hello or asking for help gets the how-to-book reply
            self._needs_staff(msg, _("New sender asked for help."))
            return
        if msg.partner_id and self._command(msg, text):
            return

        if text in ('1', '१') and msg.partner_id:
            suggestion = Booking.search([('farmer_id', '=', msg.partner_id.id), ('channel', '=', 'auto'),
                                         ('state', '=', 'request')], order='create_date desc', limit=1)
            if suggestion:
                suggestion.write({'channel': msg.channel, 'inbound_id': msg.id,
                                  'farmer_note': (suggestion.farmer_note or '') + "\n" + _("Farmer replied 1 to confirm.")})
                suggestion.message_post(body=_("Farmer confirmed the suggested booking by replying 1."))
                suggestion._send_farmer('received')
                msg.write({'state': 'parsed', 'booking_id': suggestion.id})
                return

        parsed = self._parse(text)
        if self.env.context.get('dharti_service_id'):  # keypad menu chose the machine
            parsed['service_id'] = self.env.context['dharti_service_id']
        msg.parsed_json = json.dumps(parsed, ensure_ascii=False, default=str)
        partner = msg.partner_id
        if not (parsed.get('service_id') or parsed.get('area') or parsed.get('village_id')):
            if partner and (said_name or (partner.dharti_name_missing and self._looks_like_bare_name(text)
                                          and text.lower() not in sum(self.COMMANDS.values(), ()))):
                # the farmer answered our "please send your name"
                partner.sudo().write({'name': said_name or text.strip(' .!।').title()})
                msg.write({'state': 'done', 'error': _("Farmer sent their name.")})
                self.env['dharti.message']._send_template(partner, 'name_saved')
                return
            # nothing that looks like a booking (e.g. "namaste bhaiya"): explain how to book
            self._needs_staff(msg, _("Message did not look like a booking."), reply='help')
            return
        if not partner:
            if not parsed.get('village_id'):
                self._needs_staff(msg, _("New caller; village not understood."), reply='retry_village')
                return
            given = self.env.context.get('dharti_profile_name') or said_name
            partner = self.env['res.partner'].sudo().create({
                'name': given or _("Farmer %s", msg.phone[-4:]), 'dharti_name_missing': not given,
                'phone': msg.phone, 'is_farmer': True, 'dharti_village_id': parsed['village_id']})
            msg.partner_id = partner

        if not parsed.get('service_id'):
            self._needs_staff(msg, _("Could not tell which machine is wanted."), reply='retry_machine')
            return

        fields_ = partner.dharti_field_ids
        field = False
        if parsed.get('area'):
            village = parsed.get('village_id') or partner.dharti_village_id.id or (fields_[:1].village_id.id)
            same = fields_.filtered(lambda f: f.entered_unit == parsed['area']['unit']
                                    and abs(f.entered_value - parsed['area']['value']) < 0.01)
            if same:
                field = same[0]
            elif village:
                district = self.env['dharti.village'].browse(village).district_id
                if parsed['area']['unit'] != 'bigha' or district.bigha_in_acres:
                    field = self.env['dharti.field'].sudo().create({
                        'farmer_id': partner.id, 'village_id': village, 'name': _("Field %s", len(fields_) + 1),
                        'entered_value': parsed['area']['value'], 'entered_unit': parsed['area']['unit'],
                        'crop': parsed.get('crop')})
        elif len(fields_) == 1:
            field = fields_
        if not field:
            self._needs_staff(msg, _("Which field? Size or village missing."), partner=partner,
                              reply='retry_size' if parsed.get('village_id') or partner.dharti_village_id else 'retry_village')
            return

        booking = Booking.create({
            'farmer_id': partner.id, 'field_id': field.id, 'service_id': parsed['service_id'],
            'channel': 'voice_call' if msg.channel == 'voice' else ('voice_note' if msg.kind == 'audio' else msg.channel),
            'needed_from': parsed.get('needed_from') or fields.Date.context_today(self),
            'farmer_note': text, 'inbound_id': msg.id,
        })
        if parsed.get('crop') and not field.crop:
            field.crop = parsed['crop']
        msg.write({'state': 'parsed', 'booking_id': booking.id})
        booking.message_post(body=_("Draft made from %(c)s. Check details before scheduling.",
                                    c=dict(msg._fields['channel'].selection)[msg.channel]))
        booking._send_farmer('received')

    COMMANDS = {
        'dues': ('बाकी', 'baki', 'baaki', 'dues', 'hisab', 'हिसाब'),
        'when': ('कब', 'kab', 'when', 'status'),
        'cancel': ('रद्द', 'radd', 'cancel', 'nahi chahiye', 'नहीं चाहिए'),
        'tools': ('औज़ार', 'औजार', 'tool', 'tools', 'auzar'),
        'help': ('help', 'madad', 'मदद', '?'),
        'delete': ('delete', 'delete my data', 'हटाओ', 'मेरी जानकारी हटाओ', 'hatao', 'data hatao'),
        'call': ('call me', 'call', 'कॉल करो', 'कॉल', 'phone karo', 'फोन करो', 'baat karni hai', 'बात करनी है'),
    }

    @api.model
    def _command(self, msg, text):
        """One-word SMS commands, so a keypad phone can do what the app does."""
        word = text.lower().strip(' .!?')
        cmd = next((c for c, words in self.COMMANDS.items() if word in words), None)
        if not cmd:
            return False
        p, Msg, Booking = msg.partner_id, self.env['dharti.message'], self.env['dharti.booking'].sudo()
        if cmd == 'dues':
            due = p.dharti_due
            Msg._send_template(p, 'dues' if due > 0 else 'no_dues', extra={'amount': f"{due:.0f}"})
        elif cmd == 'when':
            nxt = Booking.search([('farmer_id', '=', p.id), ('state', 'in', ('scheduled', 'in_progress'))],
                                 order='start_dt', limit=1)
            if nxt:
                nxt._send_farmer('next_job')
            else:
                waiting = Booking.search([('farmer_id', '=', p.id), ('state', '=', 'request')])
                Msg._send_template(p, 'no_job', extra={'pending': ", ".join(
                    f"{b.name} #{b.queue_position}" for b in waiting) or '-'})
        elif cmd == 'cancel':
            b = Booking.search([('farmer_id', '=', p.id), ('state', 'in', ('request', 'scheduled'))],
                               order='create_date desc', limit=1)
            if b:
                b.message_post(body=_("Farmer cancelled by %s.", dict(msg._fields['channel'].selection)[msg.channel]))
                b.action_cancel()
                msg.booking_id = b
            else:
                Msg._send_template(p, 'no_job', extra={'pending': '-'})
        elif cmd == 'tools':
            loans = self.env['dharti.tool.loan'].sudo().search([('farmer_id', '=', p.id), ('state', '=', 'out')])
            Msg._send_template(p, 'tools_held', extra={'tools': ", ".join(
                f"{l.equipment_id.name} ({l.due_date.strftime('%d-%m')})" for l in loans) or '-'})
        elif cmd == 'delete':
            Msg._send(p, _("धरती: आपकी जानकारी हटाने का अनुरोध मिल गया है। हमारा स्टाफ़ इसे जल्द पूरा करेगा।"))
            self._needs_staff(msg, _("Farmer asked to delete their data (privacy policy). Remove messages and "
                                     "recordings, and the farmer record once nothing is owed."), partner=p)
            return True
        elif cmd == 'call':
            if not Msg._twilio_callback(msg.phone, p):
                Msg._send_template(p, 'missed_call')
                self._needs_staff(msg, _("Farmer asked for a call; automatic call could not be placed."), partner=p)
                return True
        else:
            Msg._send_template(p, 'help')
        msg.write({'state': 'done', 'parsed_json': json.dumps({'command': cmd})})
        return True

    @api.model
    def _needs_staff(self, msg, note, partner=None, reply='help'):
        # The "Needs staff" inbox lists these; nothing is booked on a guess.
        vals = {'state': 'needs_staff', 'error': note}
        if partner:
            vals['partner_id'] = partner.id
        msg.write(vals)
        who = partner or msg.partner_id
        if msg.channel in ('sms', 'voice', 'whatsapp') and msg.kind != 'call':
            # tell them the format; staff still sees the message
            target = who or self.env['res.partner'].new({'name': '', 'phone': msg.phone, 'dharti_lang': 'hi'})
            Msg = self.env['dharti.message']
            heard = (msg.transcript or msg.body or '').strip()
            heard = heard if len(heard) <= 80 else heard[:77] + '...'
            extra = {'heard': heard}  # quote back what we understood, so they know what to fix
            if msg.channel == 'whatsapp':  # they just wrote to us, so a WhatsApp reply is allowed
                Msg._send(target, Msg._render(target, reply, extra=extra),
                          sms_text=Msg._render(target, reply, extra=extra, channel='sms'), channel='whatsapp')
            else:
                Msg._send(target, Msg._render(target, reply, extra=extra, channel='sms'))
