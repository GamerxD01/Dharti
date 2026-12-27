import json
from datetime import datetime, timedelta

import pytz

from odoo import fields, http, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request, Response
from odoo.tools.misc import file_open

from ..models.booking import IST, to_ist


def _b64(data_url):
    """Accept 'data:image/jpeg;base64,....' or bare base64 from the phone."""
    if not data_url:
        return None
    return data_url.split(',', 1)[1] if ',' in data_url else data_url


class DhartiOperatorApp(http.Controller):

    def _operator(self):
        Emp = request.env['hr.employee'].sudo()
        emp = Emp.search([('user_id', '=', request.env.uid)], limit=1)
        if emp and emp.is_dharti_operator:
            return emp
        # the owner or office can open the app as any operator, to show it or to fill it in for them
        as_id = request.session.get('dharti_as')
        if as_id and request.env.user.has_group('dharti_rental.group_dharti_staff'):
            emp = Emp.browse(int(as_id)).exists()
            if emp and emp.is_dharti_operator:
                return emp
        raise AccessError(_("This login is not linked to an operator."))

    def _job(self, job_id):
        op = self._operator()
        job = request.env['dharti.booking'].sudo().browse(int(job_id)).exists()
        if not job or job.operator_id != op:
            raise AccessError(_("This job is not assigned to you."))
        return job

    def _serialize(self, b):
        start = to_ist(b.start_dt) if b.start_dt else None
        f = b.field_id
        return {
            'id': b.id, 'ref': b.name, 'state': b.state,
            'farmer': b.farmer_id.name, 'phone': b.farmer_id.phone or '',
            'village': b.village_id.name or '', 'field': f.name, 'acres': round(f.area_acres, 2),
            'told': f"{f.entered_value:g} {({'bigha': 'बीघा', 'acre': 'एकड़', 'hectare': 'हेक्टेयर'}).get(f.entered_unit, '')}",
            'lat': f.latitude or b.village_id.latitude or None, 'lon': f.longitude or b.village_id.longitude or None,
            'service': b.service_id.name, 'service_hi': b.service_id.dharti_name_hi or b.service_id.name,
            'accepted': bool(b.operator_accepted_at),
            'told_en': f"{f.entered_value:g} {f.entered_unit or ''}",
            'unit': b.service_unit, 'rate': b.unit_price,
            'machines': [{'id': m.id, 'name': m.name, 'hours': m.dharti_engine_hours} for m in b.equipment_ids],
            'start': start.strftime('%H:%M') if start else '', 'date': start.strftime('%d %b') if start else '',
            'start_iso': start.isoformat() if start else '',
            'meter_start': b.hour_meter_start, 'meter_end': b.hour_meter_end,
            'area_done': b.area_done_acres, 'idle': b.idle_minutes, 'idle_reason': b.idle_reason or '',
            'qty': b.billable_qty, 'amount': b.amount, 'ended': bool(b.job_ended_at),
            'confirmed': bool(b.farmer_confirmed_at), 'note': b.farmer_note or '',
            'started_ms': int(b.job_started_at.replace(tzinfo=pytz.utc).timestamp() * 1000) if b.job_started_at else None,
        }

    # ------------------------------------------------------------------ shell, manifest, service worker
    @http.route(['/operator', '/dharti/operator'], type='http', auth='public')
    def operator_entry(self, **kw):
        """Short link for operators: sign in, then the job app."""
        if request.env.user._is_public():
            return request.redirect('/web/login?redirect=/dharti/app')
        return request.redirect('/dharti/app')

    @http.route('/dharti/app', type='http', auth='user')
    def app(self, **kw):
        staff = request.env.user.has_group('dharti_rental.group_dharti_staff')
        if 'as' in kw and staff:
            request.session['dharti_as'] = int(kw['as']) if str(kw['as']).isdigit() else False
        try:
            op = self._operator()
        except AccessError:
            ops = request.env['hr.employee'].sudo().search([('is_dharti_operator', '=', True)], order='name') if staff else []
            return request.render('dharti_rental.app_not_operator', {'operators': ops, 'staff': staff})
        lang = 'en' if (request.env.user.lang or '').startswith('en') else 'hi'
        preview = staff and op.user_id != request.env.user
        return request.render('dharti_rental.operator_app', {'operator': op, 'lang': lang, 'preview': preview})

    @http.route('/dharti/app/sw.js', type='http', auth='public')
    def service_worker(self):
        with file_open('dharti_rental/static/src/app/sw.js', 'rb') as f:
            body = f.read()
        return Response(body, headers=[('Content-Type', 'application/javascript'),
                                       ('Service-Worker-Allowed', '/dharti/'), ('Cache-Control', 'no-cache')])

    @http.route('/dharti/app/manifest.webmanifest', type='http', auth='public')
    def manifest(self):
        data = {
            'name': 'Dharti Operator', 'short_name': 'Dharti', 'start_url': '/dharti/app', 'scope': '/dharti/',
            'display': 'standalone', 'background_color': '#F3EEE3', 'theme_color': '#1E1A15',
            'icons': [{'src': '/dharti_rental/static/description/icon.png', 'sizes': '256x256', 'type': 'image/png'}],
        }
        return Response(json.dumps(data), headers=[('Content-Type', 'application/manifest+json')])

    # ------------------------------------------------------------------ API used by the phone
    @http.route('/dharti/api/jobs', type='jsonrpc', auth='user')
    def jobs(self):
        op = self._operator()
        today = datetime.now(IST).date()
        start = IST.localize(datetime.combine(today - timedelta(days=1), datetime.min.time())).astimezone(pytz.utc).replace(tzinfo=None)
        jobs = request.env['dharti.booking'].sudo().search([
            ('operator_id', '=', op.id),
            '|', ('state', '=', 'in_progress'),
            '&', ('state', 'in', ('scheduled', 'done', 'billed')), ('start_dt', '>=', fields.Datetime.to_string(start))],
            order='start_dt', limit=30)
        return {'operator': op.name, 'jobs': [self._serialize(j) for j in jobs],
                'server_time': fields.Datetime.now().isoformat()}

    @http.route('/dharti/api/job/<int:job_id>/accept', type='jsonrpc', auth='user')
    def job_accept(self, job_id, client_id=None):
        job = self._job(job_id)
        if job.state == 'scheduled' and not job.operator_accepted_at:
            job.job_accept()
        return self._serialize(job)

    @http.route('/dharti/api/job/<int:job_id>/start', type='jsonrpc', auth='user')
    def job_start(self, job_id, hour_meter, photo=None, client_id=None):
        job = self._job(job_id)
        if job.state == 'in_progress':  # replayed from the offline queue
            return self._serialize(job)
        job.job_start(float(hour_meter), _b64(photo))
        return self._serialize(job)

    @http.route('/dharti/api/job/<int:job_id>/finish', type='jsonrpc', auth='user')
    def job_finish(self, job_id, **vals):
        job = self._job(job_id)
        if job.job_ended_at:
            return self._serialize(job)
        clean = {
            'hour_meter_end': float(vals.get('hour_meter_end') or 0),
            'area_done_acres': float(vals.get('area_done_acres') or 0),
            'idle_minutes': int(vals.get('idle_minutes') or 0),
            'idle_reason': vals.get('idle_reason') or False,
            'meter_end_photo': _b64(vals.get('meter_end_photo')),
            'field_photo': _b64(vals.get('field_photo')),
        }
        if vals.get('gps_acres'):
            clean['gps_acres'] = float(vals['gps_acres'])
            clean['boundary_geojson'] = json.dumps(vals.get('boundary'))
        job.job_finish({k: v for k, v in clean.items() if v is not None})
        return self._serialize(job)

    @http.route('/dharti/api/job/<int:job_id>/otp', type='jsonrpc', auth='user')
    def job_otp(self, job_id):
        job = self._job(job_id)
        return {'sent': job.job_request_otp()}

    @http.route('/dharti/api/job/<int:job_id>/confirm', type='jsonrpc', auth='user')
    def job_confirm(self, job_id, otp=None, signature=None):
        job = self._job(job_id)
        if job.farmer_confirmed_at:
            return self._serialize(job)
        job.job_confirm(otp=otp, signature=_b64(signature))
        return self._serialize(job)

    @http.route('/dharti/api/job/<int:job_id>/diesel', type='jsonrpc', auth='user')
    def job_diesel(self, job_id, equipment_id, litres, price_per_litre=0, hour_meter=0, receipt=None, client_id=None):
        job = self._job(job_id)
        if int(equipment_id) not in job.equipment_ids.ids:
            raise ValidationError(_("That machine is not on this job."))
        if client_id and request.env['dharti.diesel'].sudo().search_count([('client_ref', '=', client_id)]):
            return {'ok': True, 'duplicate': True}
        request.env['dharti.diesel'].sudo().create({
            'equipment_id': int(equipment_id), 'booking_id': job.id, 'litres': float(litres),
            'price_per_litre': float(price_per_litre or 0), 'hour_meter': float(hour_meter or 0),
            'filled_by_id': self._operator().id, 'receipt': _b64(receipt), 'client_ref': client_id})
        return {'ok': True}

    @http.route('/dharti/api/breakdown', type='jsonrpc', auth='user')
    def breakdown(self, job_id, what, equipment_id=None):
        job = self._job(job_id)
        if not what or len(what.strip()) < 3:
            raise ValidationError(_("Say what broke."))
        broken = job.equipment_ids.filtered(lambda e: not equipment_id or e.id == int(equipment_id))
        for eq in broken:
            if eq.dharti_status != 'down':
                request.env['dharti.breakdown.wizard'].sudo().create(
                    {'equipment_id': eq.id, 'what_happened': what.strip(), 'reschedule': True}).action_report()
        return {'ok': True}
