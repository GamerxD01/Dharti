import logging
from datetime import date, timedelta

import requests

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"


class DhartiDistrict(models.Model):
    _name = 'dharti.district'
    _description = 'District'
    _order = 'name'

    name = fields.Char(required=True)
    bigha_in_acres = fields.Float(
        'One bigha = ? acres', digits=(6, 4),
        help="Bigha size differs by district. Enter the locally accepted value; "
             "every field is stored in acres using it.")
    village_ids = fields.One2many('dharti.village', 'district_id')

    _bigha_positive = models.Constraint('CHECK (bigha_in_acres IS NULL OR bigha_in_acres > 0)',
                                        'A bigha must be larger than zero acres.')


class DhartiVillage(models.Model):
    _name = 'dharti.village'
    _description = 'Village'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(required=True, tracking=True)
    name_hi = fields.Char('Name (Hindi)')
    district_id = fields.Many2one('dharti.district', required=True, tracking=True)
    latitude = fields.Float(digits=(9, 6))
    longitude = fields.Float(digits=(9, 6))
    farmer_ids = fields.One2many('res.partner', 'dharti_village_id', domain=[('is_farmer', '=', True)])
    farmer_count = fields.Integer(compute='_compute_counts')

    # Monsoon sowing rule: sow soybean only after the season's cumulative rain reaches the threshold.
    season_start = fields.Date(default=lambda self: date(fields.Date.today().year, 6, 1))
    rain_threshold_mm = fields.Float(default=100.0)
    season_rain_mm = fields.Float('Rain this season (mm)', readonly=True, tracking=True)
    rain_checked_at = fields.Datetime(readonly=True)
    sowing_open = fields.Boolean(compute='_compute_sowing_open', store=True)
    sowing_opened_on = fields.Datetime(readonly=True)

    @api.depends('farmer_ids')
    def _compute_counts(self):
        for v in self:
            v.farmer_count = len(v.farmer_ids)

    @api.depends('season_rain_mm', 'rain_threshold_mm')
    def _compute_sowing_open(self):
        for v in self:
            v.sowing_open = bool(v.rain_threshold_mm) and v.season_rain_mm >= v.rain_threshold_mm

    def _fetch_season_rain(self):
        """Cumulative daily rain_sum from the season start to today.

        Open-Meteo's archive covers old days (it lags about 5 days); the forecast API's past_days
        covers the most recent ones. Each day is counted once.
        """
        self.ensure_one()
        if not (self.latitude and self.longitude):
            raise UserError(_("Village %s has no coordinates.", self.name))
        start = self.season_start or date(fields.Date.today().year, 6, 1)
        today = fields.Date.today()
        if start > today:
            return 0.0
        base = {'latitude': self.latitude, 'longitude': self.longitude, 'daily': 'rain_sum', 'timezone': 'Asia/Kolkata'}
        days = {}
        recent_from = max(start, today - timedelta(days=7))
        try:
            if recent_from > start:
                r = requests.get(OPEN_METEO_ARCHIVE, timeout=30, params=dict(base, start_date=start.isoformat(),
                                                                         end_date=(recent_from - timedelta(days=1)).isoformat()))
                r.raise_for_status()
                d = r.json().get('daily', {})
                days.update(zip(d.get('time', []), d.get('rain_sum', [])))
            r = requests.get(OPEN_METEO_URL, timeout=20, params=dict(base, past_days=(today - recent_from).days, forecast_days=1))
            r.raise_for_status()
            d = r.json().get('daily', {})
            for day, mm in zip(d.get('time', []), d.get('rain_sum', [])):
                if recent_from.isoformat() <= day <= today.isoformat():
                    days[day] = mm
        except requests.RequestException as e:
            raise UserError(_("Could not reach Open-Meteo for %(v)s: %(e)s", v=self.name, e=e)) from e
        return round(sum(mm for mm in days.values() if mm is not None), 1)

    def action_check_rain(self):
        for v in self:
            was_open = v.sowing_open
            v.write({'season_rain_mm': v._fetch_season_rain(), 'rain_checked_at': fields.Datetime.now()})
            if v.sowing_open and not was_open:
                v.sowing_opened_on = fields.Datetime.now()
                v.message_post(body=_("Season rain reached %(mm)s mm. Sowing queue is open.", mm=v.season_rain_mm))
                v._notify_sowing_open()
        return True

    def _notify_sowing_open(self):
        self.ensure_one()
        waiting = self.env['dharti.booking'].search([
            ('village_id', '=', self.id), ('state', '=', 'request'),
            ('service_id.dharti_wait_for_rain', '=', True)])
        for b in waiting:
            b._send_farmer('sowing_open')

    @api.model
    def _cron_check_rain(self):
        for v in self.search([('latitude', '!=', 0), ('longitude', '!=', 0)]):
            try:
                v.action_check_rain()
                self.env.cr.commit()
            except Exception as e:  # keep checking other villages if one call fails
                self.env.cr.rollback()
                _logger.warning("Rain check failed for %s: %s", v.name, e)
