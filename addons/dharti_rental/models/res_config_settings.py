import secrets

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dharti_wa_token = fields.Char('WhatsApp access token', config_parameter='dharti.wa_token')
    dharti_wa_phone_id = fields.Char('WhatsApp phone number ID', config_parameter='dharti.wa_phone_id')
    dharti_wa_verify_token = fields.Char('Webhook verify token', config_parameter='dharti.wa_verify_token')
    dharti_wa_app_secret = fields.Char('Meta app secret', config_parameter='dharti.wa_app_secret')
    dharti_wa_template = fields.Char('Approved template name', config_parameter='dharti.wa_template')
    dharti_wa_template_lang = fields.Char('Template language', config_parameter='dharti.wa_template_lang', default='hi')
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
    dharti_public_url = fields.Char('Public URL (tunnel)', config_parameter='dharti.public_url',
                                    help="e.g. https://abc.trycloudflare.com - where Twilio and Meta reach this server.")


    def action_dharti_new_hook_token(self):
        self.env['ir.config_parameter'].sudo().set_param('dharti.hook_token', secrets.token_urlsafe(24))
        self.env['ir.config_parameter'].sudo().set_param('dharti.wa_verify_token',
                                                         self.env['ir.config_parameter'].sudo().get_param(
                                                             'dharti.wa_verify_token') or secrets.token_urlsafe(18))
        return {'type': 'ir.actions.client', 'tag': 'reload'}
