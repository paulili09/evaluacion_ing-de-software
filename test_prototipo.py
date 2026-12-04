import os
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))
os.environ['DJANGO_SETTINGS_MODULE'] = 'core.settings'
os.environ['DATABASE_URL'] = 'sqlite:///:memory:'

import django

django.setup()

from django.test.runner import DiscoverRunner


if __name__ == '__main__':
    failures = DiscoverRunner(verbosity=2, interactive=False).run_tests(['ecotech'])
    sys.exit(bool(failures))
