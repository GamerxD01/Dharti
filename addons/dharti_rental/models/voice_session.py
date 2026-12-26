"""A guided phone call: the farmer is asked one question at a time, in Hindi.

The voicebot service plays each question, records one answer, and posts it here. Each answer is
transcribed and checked straight away, so a village or machine we did not catch is asked again
while the farmer is still on the line. At the end the answers become one ordinary request.
"""
import base64
import hashlib
import json
import logging
import re

from odoo import api, fields, models, _

from .intake import _num

_logger = logging.getLogger(__name__)

STEPS = ['name', 'village', 'machine', 'size', 'when']
MAX_TRIES = 2

PROMPTS = {
    'welcome': "नमस्ते, धरती एग्री रेंटल्स में आपका स्वागत है। हर सवाल के बाद बीप होगी, तब जवाब दीजिए।",
    'welcome_known': "नमस्ते {name} जी, धरती एग्री रेंटल्स में आपका स्वागत है। हर सवाल के बाद बीप होगी, तब जवाब दीजिए।",
    'name': "आपका नाम क्या है?",
    'village': "आपका गाँव कौन सा है?",
    'machine': "कौन सी मशीन चाहिए? जैसे रोटावेटर, सीड ड्रिल, हार्वेस्टर, स्ट्रॉ रीपर या स्प्रेयर।",
    'size': "खेत कितना बड़ा है? बीघा या एकड़ में बताइए।",
    'when': "मशीन कब चाहिए? जैसे आज, कल या परसों।",
    'retry_name': "माफ़ कीजिए, नाम समझ नहीं आया। अपना नाम फिर से बोलिए।",
    'retry_village': "माफ़ कीजिए, गाँव का नाम समझ नहीं आया। गाँव का नाम फिर से साफ़ बोलिए।",
    'retry_machine': "माफ़ कीजिए, मशीन समझ नहीं आई। रोटावेटर, सीड ड्रिल, हार्वेस्टर, स्ट्रॉ रीपर या स्प्रेयर, इनमें से बोलिए।",
    'retry_size': "माफ़ कीजिए, खेत का आकार समझ नहीं आया। जैसे, आठ बीघा, या पाँच एकड़।",
    'retry_when': "माफ़ कीजिए, दिन समझ नहीं आया। आज, कल या परसों बोलिए।",
    'done': "धन्यवाद। आपकी {machine} की माँग दर्ज हो गई है। थोड़ी देर में आपको पुष्टि का फ़ोन आएगा।",
    'done_sms': "धन्यवाद। आपकी {machine} की माँग दर्ज हो गई है। थोड़ी देर में आपको SMS आएगा।",
    'done_partial': "धन्यवाद। आपकी बात दर्ज हो गई है। हमारे साथी आपको जल्दी फ़ोन करेंगे।",
}
UNIT_HI = {'bigha': 'बीघा', 'acre': 'एकड़', 'hectare': 'हेक्टेयर'}


class DhartiVoiceSession(models.Model):
    _name = 'dharti.voice.session'
    _description = 'Guided phone call'
    _order = 'id desc'

    call_sid = fields.Char(required=True, index=True)
    phone = fields.Char(required=True)
    partner_id = fields.Many2one('res.partner')
    step = fields.Char(default='start')
    tries = fields.Integer()
    answers = fields.Text(default='{}', help="What was understood for each question (JSON).")
    heard = fields.Text(default='{}', help="What speech-to-text heard for each question (JSON).")
    state = fields.Selection([('open', 'On the call'), ('done', 'Request made'), ('failed', 'Left for staff')],
                             default='open')
    message_id = fields.Many2one('dharti.message', 'Request message')
    attachment_ids = fields.Many2many('ir.attachment', string='Answers (audio)')

    # ------------------------------------------------------------------ speech
    @api.model
    def _prompt_wav(self, text):
        """Hindi speech for a prompt. Fixed prompts are made once and kept, so most turns cost nothing."""
        key = hashlib.sha1(text.encode()).hexdigest()[:16]
        Att = self.env['ir.attachment'].sudo()
        att = Att.search([('res_model', '=', 'dharti.voice.prompt'), ('name', '=', f'prompt-{key}.wav')], limit=1)
        if att:
            return base64.b64decode(att.datas)
        wav = self.env['dharti.message']._tts(text)
        Att.create({'name': f'prompt-{key}.wav', 'datas': base64.b64encode(wav), 'mimetype': 'audio/wav',
                    'res_model': 'dharti.voice.prompt', 'description': text})
        return wav

    def _say(self, *parts):
        return self._prompt_wav(' '.join(p for p in parts if p))

    # ------------------------------------------------------------------ helpers
    def _get(self, field):
        return json.loads(self[field] or '{}')

    def _put(self, field, key, value):
        data = self._get(field)
        data[key] = value
        self[field] = json.dumps(data, ensure_ascii=False)

    def _steps(self):
        known = self.partner_id and not self.partner_id.dharti_name_missing
        return [s for s in STEPS if not (s == 'name' and known)]

    def _next_step(self, after):
        steps = self._steps()
        return steps[steps.index(after) + 1] if after in steps and steps.index(after) + 1 < len(steps) else 'finish'

    def _check(self, step, text):
        """Returns (ok, value, spoken_echo) for one answer."""
        Intake = self.env['dharti.intake']
        text = (text or '').strip()
        if step == 'name':
            name = Intake._extract_name(text) or (text.strip(' .।!').title() if Intake._looks_like_bare_name(text)
                                                    else False)
            return bool(name), name, ''
        parsed = Intake._parse(text)
        if step == 'village':
            v = parsed.get('village_id') and self.env['dharti.village'].browse(parsed['village_id'])
            return bool(v), v.id if v else False, (v.name_hi or v.name) if v else ''
        if step == 'machine':
            s = parsed.get('service_id') and self.env['product.product'].browse(parsed['service_id'])
            return bool(s), s.id if s else False, (s.dharti_name_hi or s.name) if s else ''
        if step == 'size':
            area = parsed.get('area')
            if not area:  # just a number: bigha is what farmers here measure in
                n = next((_num(t) for t in re.findall(r'[\w\.ऀ-ॿ]+', text) if _num(t)), None)
                area = {'value': n, 'unit': 'bigha'} if n else None
            echo = f"{area['value']:g} {UNIT_HI[area['unit']]}" if area else ''
            return bool(area), area, echo
        if step == 'when':
            return bool(parsed.get('needed_from')), parsed.get('needed_from') or False, ''
        return False, False, ''

    # ------------------------------------------------------------------ one turn
    def _turn(self, step, audio):
        """Handle what the farmer just said for `step` and return (wav to play, next step)."""
        self.ensure_one()
        if step == 'start':
            self.step = self._steps()[0]
            p = self.partner_id
            hello = PROMPTS['welcome_known'].format(name=p.name) if p and not p.dharti_name_missing else PROMPTS['welcome']
            return self._say(hello, PROMPTS[self.step]), self.step
        if step == 'finish':
            self._finish()
            return b'', 'done'

        text = ''
        if audio and len(audio) > 1000:
            att = self.env['ir.attachment'].sudo().create({
                'name': f'{self.call_sid}-{step}-{self.tries + 1}.wav', 'datas': base64.b64encode(audio),
                'mimetype': 'audio/wav', 'res_model': self._name, 'res_id': self.id})
            self.attachment_ids = [(4, att.id)]
            try:
                text = self.env['dharti.message']._transcribe(audio, 'audio/wav')
            except Exception as e:
                _logger.warning("guided call %s: transcription failed: %s", self.call_sid, e)
        self._put('heard', step, (self._get('heard').get(step, '') + ' / ' + text).strip(' /'))
        ok, value, echo = self._check(step, text)
        if ok:
            self._put('answers', step, value)
        elif self.tries + 1 < MAX_TRIES:
            self.tries += 1
            return self._say(PROMPTS['retry_' + step]), step
        # understood, or asked twice already: move on (a person follows up anything still missing)
        nxt = self._next_step(step)
        self.write({'step': nxt, 'tries': 0})
        if nxt == 'finish':
            answers = self._get('answers')
            machine = answers.get('machine') and self.env['product.product'].browse(answers['machine'])
            if machine and answers.get('village'):
                key = 'done' if self.env['dharti.message']._confirm_calls_ready() else 'done_sms'
                return self._say(PROMPTS[key].format(machine=machine.dharti_name_hi or machine.name)), 'finish'
            return self._say(PROMPTS['done_partial']), 'finish'
        return self._say(f"{echo}।" if echo else '', PROMPTS[nxt]), nxt

    def _finish(self):
        """After the call has ended: turn the answers into one request, like any other message."""
        self.ensure_one()
        if self.state != 'open':
            return
        a, heard = self._get('answers'), self._get('heard')
        parts = []
        if a.get('name'):
            parts.append(f"मेरा नाम {a['name']} है")
        if a.get('village'):
            parts.append(self.env['dharti.village'].browse(a['village']).name)
        if a.get('machine'):
            parts.append(self.env['product.product'].browse(a['machine']).name)
        if a.get('size'):
            parts.append(f"{a['size']['value']:g} {a['size']['unit']}")
        if a.get('when'):
            parts.append(heard.get('when', ''))
        text = ', '.join(p for p in parts if p) or ' / '.join(heard.values())
        Msg = self.env['dharti.message'].sudo()
        msg = Msg._ingest('voice', self.phone, body=text, external_id=self.call_sid)
        if msg:
            msg.transcript = '\n'.join(f"{k}: {v}" for k, v in heard.items())
            for att in self.attachment_ids:
                att.write({'res_model': 'dharti.message', 'res_id': msg.id})
        self.write({'message_id': msg.id if msg else False,
                    'state': 'done' if msg and msg.state == 'parsed' else 'failed'})
