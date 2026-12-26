from . import models
from . import controllers
from . import wizard


def pre_init_hook(env):
    # btree_gist lets one EXCLUDE constraint mix "=" on a machine id with "&&" on a time range.
    env.cr.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
