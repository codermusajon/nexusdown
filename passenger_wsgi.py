"""Entry point for Passenger-based shared hosting (e.g. fhost.uz). Ignored by gunicorn/PythonAnywhere."""
from config.wsgi import application  # noqa: F401
