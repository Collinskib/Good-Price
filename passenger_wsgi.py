"""
cPanel / Phusion Passenger entry point.

In cPanel → "Setup Python App", point the application root at this project
directory; Passenger loads `passenger_wsgi.py` automatically and uses its
`application` object.
"""
import os
import sys

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'good_price.settings')

from good_price.wsgi import application
