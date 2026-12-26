{
    'name': 'Dharti Agri Rentals',
    'version': '19.0.1.0.0',
    'category': 'Services/Rental',
    'summary': 'Farm machinery rental: bookings, operator jobs, tools, dues',
    'description': """
Booking-to-payment backbone for a farm machinery rental business:
farmers and fields (saved in acres), machine and operator scheduling with a
database-level no-overlap guarantee, operator job records that drive the bill,
tool loans with deposits, engine-hour servicing, rain-triggered sowing queues
and WhatsApp / SMS intake in Hindi.
""",
    'author': 'GamerxD01',
    'license': 'LGPL-3',
    'depends': ['mail', 'contacts', 'account', 'l10n_in', 'maintenance', 'hr', 'hr_holidays', 'product'],
    'pre_init_hook': 'pre_init_hook',
    'data': [
        'security/dharti_security.xml',
        'security/ir.model.access.csv',
        'data/sequences.xml',
        'data/machine_kinds.xml',
        'data/services.xml',
        'data/preload.xml',
        'data/crons.xml',
        'views/village_views.xml',
        'views/farmer_views.xml',
        'views/equipment_views.xml',
        'views/booking_views.xml',
        'views/tool_loan_views.xml',
        'views/message_views.xml',
        'views/subsidy_views.xml',
        'views/settings_views.xml',
        'views/report_invoice.xml',
        'views/app_templates.xml',
        'views/live_templates.xml',
        'wizard/fleet_setup_views.xml',
        'wizard/group_booking_views.xml',
        'views/operator_views.xml',
        'wizard/job_entry_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            ('prepend', 'dharti_rental/static/src/theme/primary.scss'),
        ],
        'web._assets_secondary_variables': [
            ('prepend', 'dharti_rental/static/src/theme/secondary.scss'),
        ],
        'web.assets_backend': [
            'dharti_rental/static/src/fonts/fonts.css',
            'dharti_rental/static/src/backend/**/*',
        ],
    },
    'application': True,
    'installable': True,
}
