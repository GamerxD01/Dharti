from datetime import datetime, timedelta
from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install', 'dharti')
class TestDharti(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        # isolate from records already in the database (rolled back after the tests)
        env['dharti.booking'].search([('state', '=', 'request')]).write({'state': 'cancelled'})
        env['dharti.allocation'].search([]).write({'active': False})
        env['hr.employee'].search([('is_dharti_operator', '=', True)]).write({'is_dharti_operator': False})
        env['maintenance.equipment'].search([('is_dharti_machine', '=', True)]).write({'dharti_status': 'service'})
        cls.district = env['dharti.district'].create({'name': 'Test district', 'bigha_in_acres': 0.25})
        cls.village = env['dharti.village'].create({'name': 'Rampur', 'name_hi': 'रामपुर',
                                                    'district_id': cls.district.id,
                                                    'latitude': 22.70, 'longitude': 75.85})
        cls.farmer = env['res.partner'].create({'name': 'Ramesh Patel', 'phone': '+91 98765 43210', 'is_farmer': True,
                                                'dharti_village_id': cls.village.id})
        cls.field = env['dharti.field'].create({'farmer_id': cls.farmer.id, 'village_id': cls.village.id,
                                                'entered_value': 12, 'entered_unit': 'bigha'})
        k = lambda x: env.ref(f'dharti_rental.kind_{x}')
        cls.tractor = env['maintenance.equipment'].create({'name': 'T1', 'is_dharti_machine': True,
                                                           'dharti_kind_id': k('tractor').id,
                                                           'dharti_service_interval': 250})
        cls.rota = env['maintenance.equipment'].create({'name': 'R1', 'is_dharti_machine': True,
                                                        'dharti_kind_id': k('rotavator').id})
        cls.op = env['hr.employee'].create({'name': 'Suresh', 'is_dharti_operator': True})
        cls.svc = env.ref('dharti_rental.svc_rotavator')
        cls.svc.dharti_hours_per_acre = 1.0
        # no network in tests
        cls.drive = patch.object(type(env['dharti.booking']), '_drive_minutes', return_value=(15, 'straight'))
        cls.send = patch.object(type(env['dharti.message']), '_send', return_value=False)
        cls.drive.start(); cls.send.start()
        cls.addClassCleanup(cls.drive.stop); cls.addClassCleanup(cls.send.stop)

    def _booking(self, **kw):
        vals = {'farmer_id': self.farmer.id, 'field_id': self.field.id, 'service_id': self.svc.id,
                'needed_from': datetime.now().date() + timedelta(days=1)}
        vals.update(kw)
        return self.env['dharti.booking'].create(vals)

    def test_bigha_saved_as_acres(self):
        self.assertAlmostEqual(self.field.area_acres, 3.0)

    def test_schedule_and_no_double_booking(self):
        b1 = self._booking()
        b1.action_schedule()
        self.assertEqual(b1.state, 'scheduled')
        self.assertEqual(b1.operator_id, self.op)
        self.assertEqual(len(b1.allocation_ids), 3)  # tractor, rotavator, operator
        # second booking must land after the first, never on top of it
        b2 = self._booking()
        b2.action_schedule()
        self.assertGreaterEqual(b2.start_dt - timedelta(minutes=b2.travel_minutes), b1.end_dt)
        # the database itself refuses an overlapping reservation
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'), self.env.cr.savepoint():
            self.env['dharti.allocation'].create({'booking_id': b2.id, 'equipment_id': self.tractor.id,
                                                  'start_dt': b1.start_dt, 'end_dt': b1.end_dt})

    def test_fair_queue(self):
        first = self._booking()
        second = self._booking()
        self.assertEqual((first.queue_position, second.queue_position), (1, 2))
        with self.assertRaises(UserError):
            second.action_schedule()
        with self.assertRaises(ValidationError):
            self.env['dharti.queue.override'].create({'booking_id': second.id, 'reason': 'cousin'}).action_apply()
        self.env['dharti.queue.override'].create({'booking_id': second.id,
                                                  'reason': 'Seed going bad, sowing window closes today'}).action_apply()
        second.invalidate_recordset()
        first.invalidate_recordset()
        self.assertEqual(second.queue_position, 1)

    def test_bill_follows_record(self):
        b = self._booking()
        b.action_schedule()
        b.job_start(100.0)
        with self.assertRaises(ValidationError):
            b.job_finish({'hour_meter_end': 103.5})  # no field photo
        b.job_finish({'hour_meter_end': 103.5, 'idle_minutes': 60, 'idle_reason': 'stuck in black soil',
                      'field_photo': 'aGVsbG8='})
        self.assertAlmostEqual(b.billable_qty, 2.5)  # stuck hour not charged by default
        self.assertAlmostEqual(b.amount, 2500.0)
        with self.assertRaises(ValidationError):
            b.job_confirm()
        self.env['ir.config_parameter'].sudo().set_param('dharti.bill_by_hand', 'True')
        b.job_confirm(signature='aGVsbG8=')
        self.assertEqual(b.state, 'done')  # office bills by hand: the job waits
        self.assertEqual(self.tractor.dharti_engine_hours, 103.5)
        b.action_create_invoice()
        inv = b.invoice_id
        self.assertEqual(inv.state, 'posted')
        self.assertAlmostEqual(inv.amount_total, 2500.0)
        self.assertFalse(inv.invoice_line_ids.tax_ids)

    def test_bill_made_when_farmer_agrees(self):
        b = self._booking()
        b.action_schedule()
        b.job_start(100.0)
        b.job_finish({'hour_meter_end': 102.0, 'field_photo': 'aGVsbG8='})
        from unittest.mock import patch
        Msg = type(self.env['dharti.message'])
        keys = []
        with patch.object(Msg, '_send_template', lambda self, partner, key, **kw: keys.append(key)):
            b.job_confirm(signature='aGVsbG8=')
        self.assertEqual(b.state, 'billed')
        self.assertEqual(b.invoice_id.state, 'posted')
        self.assertAlmostEqual(b.invoice_id.amount_total, 2000.0)
        self.assertIn('billed', keys)  # the farmer gets the amount and UPI ID by call + SMS
        self.assertNotIn('done', keys)

    def test_group_rate(self):
        g = self.env['dharti.farmer.group'].create({'name': 'Sarpanch group', 'discount_pct': 10})
        self.farmer.dharti_group_id = g
        b = self._booking()
        self.assertEqual(b.group_id, g)
        self.assertAlmostEqual(b.unit_price, 900.0)

    def test_operator_leave_blocks(self):
        lt = self.env['hr.leave.type'].create({'name': 'Own sowing', 'requires_allocation': False})
        day = datetime.now().date() + timedelta(days=1)
        while day.weekday() >= 5:  # leave can only be taken on a working day
            day += timedelta(days=1)
        leave = self.env['hr.leave'].create({'employee_id': self.op.id, 'holiday_status_id': lt.id,
                                             'request_date_from': day, 'request_date_to': day})
        leave.sudo().action_approve()
        if leave.state != 'validate':
            leave.sudo().action_validate()
        b = self._booking(needed_from=day)
        b.action_schedule()
        self.assertGreater(b.start_dt.date(), day)

    def test_rain_gate(self):
        seed = self.env.ref('dharti_rental.svc_seed_drill')
        self.village.write({'season_rain_mm': 40})
        b = self._booking(service_id=seed.id)
        self.assertTrue(b.waiting_for_rain)
        with self.assertRaises(UserError):
            b.action_schedule()
        self.village.write({'season_rain_mm': 104})
        self.assertFalse(b.waiting_for_rain)

    def test_service_due_by_engine_hours(self):
        self.tractor._dharti_record_hours(245)
        req = self.env['maintenance.request'].search([('equipment_id', '=', self.tractor.id),
                                                      ('maintenance_type', '=', 'preventive')])
        self.assertEqual(len(req), 1)
        self.tractor._dharti_record_hours(260)
        self.assertTrue(self.tractor.dharti_service_due)
        self.assertEqual(self.env['maintenance.request'].search_count(
            [('equipment_id', '=', self.tractor.id), ('maintenance_type', '=', 'preventive')]), 1)

    def test_tool_deposit(self):
        sprayer = self.env['maintenance.equipment'].create({
            'name': 'Sprayer 1', 'is_dharti_machine': True, 'dharti_kind_id': self.env.ref('dharti_rental.kind_sprayer').id})
        tools = self.env.ref('dharti_rental.svc_small_tools')
        loan = self.env['dharti.tool.loan'].create({'equipment_id': sprayer.id, 'farmer_id': self.farmer.id,
                                                    'service_id': tools.id, 'days_agreed': 2, 'deposit': 1000})
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'), self.env.cr.savepoint():
            self.env['dharti.tool.loan'].create({'equipment_id': sprayer.id, 'farmer_id': self.farmer.id,
                                                 'service_id': tools.id, 'days_agreed': 1, 'deposit': 1000})
        loan.out_at = datetime.now() - timedelta(days=5)  # back 3 days late
        loan.write({'condition_in': 'damaged', 'condition_in_note': 'cracked tank', 'damage_amount': 400,
                    'photo_in': 'aGVsbG8='})
        loan.action_check_in()
        self.assertEqual(loan.late_days, 3)
        self.assertEqual(loan.refund_amount, 600)
        loan.action_settle()
        self.assertAlmostEqual(loan.invoice_id.amount_total, 300 * 2 + 300 * 3)

    def test_intake_hindi(self):
        p = self.env['dharti.intake']._parse("मुझे कल रामपुर में 12 बीघा के लिए रोटावेटर चाहिए, सोयाबीन")
        self.assertEqual(p['service_id'], self.svc.id)
        self.assertEqual(p['area'], {'value': 12.0, 'unit': 'bigha'})
        self.assertEqual(p['village_id'], self.village.id)
        self.assertEqual(p['crop'], 'soybean')
        p2 = self.env['dharti.intake']._parse("बारह बीघा बोवनी करनी है")
        self.assertEqual(p2['area']['value'], 12)
        self.assertEqual(p2['service_id'], self.env.ref('dharti_rental.svc_seed_drill').id)

    def test_intake_creates_draft_booking(self):
        msg = self.env['dharti.message']._ingest('whatsapp', '919876543210',
                                                 body='कल 12 बीघा रोटावेटर चाहिए', external_id='wamid.test1')
        self.assertEqual(msg.state, 'parsed')
        self.assertEqual(msg.booking_id.field_id, self.field)  # returning farmer, same field reused
        again = self.env['dharti.message']._ingest('whatsapp', '919876543210', body='dup', external_id='wamid.test1')
        self.assertFalse(again)

    def test_rain_sum_archive_plus_recent(self):
        from datetime import date as D
        today = D.today()
        self.village.season_start = today - timedelta(days=20)

        class R:
            def __init__(self, data): self.data = data
            def raise_for_status(self): pass
            def json(self): return {'daily': self.data}

        def fake_get(url, params=None, timeout=None):
            if 'archive' in url:
                s, e = D.fromisoformat(params['start_date']), D.fromisoformat(params['end_date'])
                n = (e - s).days + 1
                return R({'time': [(s + timedelta(days=i)).isoformat() for i in range(n)], 'rain_sum': [5.0] * n})
            past = params['past_days']
            return R({'time': [(today - timedelta(days=past - i)).isoformat() for i in range(past + 2)],
                      'rain_sum': [1.0] * (past + 2)})  # includes tomorrow, which must be ignored
        with patch('odoo.addons.dharti_rental.models.village.requests.get', side_effect=fake_get):
            total = self.village._fetch_season_rain()
        self.assertEqual(total, 13 * 5.0 + 8 * 1.0)  # 13 archive days, 7 recent days + today
