"""One-time setup from the problem statement: Indore district, the villages served and Dharti's fleet.

Runs on install/upgrade and skips anything already there, so records staff created by hand
(or renamed) are never duplicated or overwritten.
"""
import csv
import os

from odoo import api, models

BIGHA_IN_ACRES = 0.4      # 1 bigha = 17,424 sq ft as commonly quoted for Indore; editable in Setup
YARD = 'Hatod'            # machines start here; travel time to each field is worked out from it
FLEET = [                 # kind xmlid, how many (problem statement + owner's answers)
    ('kind_tractor', 8), ('kind_rotavator', 8), ('kind_seed_drill', 5),
    ('kind_harvester', 2), ('kind_straw_reaper', 2), ('kind_sprayer', 10), ('kind_pump', 5),
]
# Pay per job hour, rounded up from MP minimum wages (1 Oct 2026 - 31 Mar 2027) over an 8-hour day:
# skilled Rs 588/day -> Rs 75/h (tractor work), highly skilled Rs 651/day -> Rs 85/h (combine harvester).
RATE_TRACTOR, RATE_HARVESTER = 75.0, 85.0
# Engine-oil service every 250 engine hours (tractor manual schedule). Implements, sprayers and
# pumps have no engine hour meter, so they get no interval.
SERVICE_HOURS = {'kind_tractor': 250.0, 'kind_harvester': 250.0}
OPERATORS = [             # 10 operators; names are placeholders to rename
    ('Ramesh Patidar', True), ('Suresh Chouhan', True), ('Mukesh Yadav', True), ('Rajesh Mandloi', False),
    ('Dinesh Patel', False), ('Santosh Jat', False), ('Kailash Choudhary', False), ('Mahesh Rathore', False),
    ('Bharat Solanki', False), ('Gopal Malviya', False),
]


class DhartiPreload(models.AbstractModel):
    _name = 'dharti.preload'
    _description = 'Load Dharti starting data'

    @api.model
    def _load(self):
        env = self.env
        District, Village = env['dharti.district'], env['dharti.village']
        district = District.search([('name', '=ilike', 'Indore')], limit=1) or \
            District.create({'name': 'Indore', 'bigha_in_acres': BIGHA_IN_ACRES})

        path = os.path.join(os.path.dirname(__file__), '..', 'data', 'indore_villages.csv')
        with open(path, encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if not Village.search_count([('name', '=ilike', row['name'])]):
                    Village.create({'name': row['name'], 'name_hi': row['name_hi'], 'district_id': district.id,
                                    'latitude': float(row['latitude']), 'longitude': float(row['longitude'])})
        yard = Village.search([('name', '=', YARD)], limit=1)

        Eq = env['maintenance.equipment']
        for xmlid, count in FLEET:
            kind = env.ref(f'dharti_rental.{xmlid}')
            have = Eq.with_context(active_test=False).search_count([('dharti_kind_id', '=', kind.id)])
            for i in range(have + 1, count + 1):
                Eq.create({'name': f'{kind.name} {i}', 'is_dharti_machine': True, 'dharti_kind_id': kind.id,
                           'dharti_base_village_id': yard.id})

        for xmlid, hours in SERVICE_HOURS.items():
            kind = env.ref(f'dharti_rental.{xmlid}')
            Eq.search([('dharti_kind_id', '=', kind.id), ('dharti_service_interval', '=', 0)]).write(
                {'dharti_service_interval': hours})

        Emp = env['hr.employee']
        if not Emp.search_count([('is_dharti_operator', '=', True)]):
            field_kinds = [env.ref(f'dharti_rental.{x}').id for x in
                           ('kind_tractor', 'kind_rotavator', 'kind_seed_drill', 'kind_straw_reaper')]
            harvester = env.ref('dharti_rental.kind_harvester').id
            for name, runs_harvester in OPERATORS:
                Emp.create({'name': name, 'is_dharti_operator': True,
                            'dharti_hourly_rate': RATE_HARVESTER if runs_harvester else RATE_TRACTOR,
                            'dharti_kind_ids': [(6, 0, field_kinds + ([harvester] if runs_harvester else []))]})
        harvester_kind = env.ref('dharti_rental.kind_harvester')
        for emp in Emp.search([('is_dharti_operator', '=', True), ('dharti_hourly_rate', '=', 0)]):
            emp.dharti_hourly_rate = RATE_HARVESTER if harvester_kind in emp.dharti_kind_ids else RATE_TRACTOR

        # farmers made before names were asked for: "Farmer 4088" means nobody knows the name yet
        env.cr.execute("""UPDATE res_partner SET dharti_name_missing = TRUE
                          WHERE is_farmer AND NOT COALESCE(dharti_name_missing, FALSE) AND name ~ '^Farmer [0-9]{4}$'""")

        # farmers saved with a Devanagari name before names were kept in both scripts
        for p in env['res.partner'].search([('is_farmer', '=', True), ('dharti_name_hi', '=', False)]):
            if p.name and any('\u0900' <= c <= '\u097f' for c in p.name):
                p.with_context(dharti_keep_flag=True).write({'name': p.name})

        # Hindi for the language switch: turned on here so the first switch is instant.
        Lang = env['res.lang'].with_context(active_test=False)
        hindi = Lang.search([('code', '=', 'hi_IN')], limit=1)
        if hindi and not hindi.active:
            env['base.language.install'].create({'lang_ids': [(6, 0, hindi.ids)]}).lang_install()
