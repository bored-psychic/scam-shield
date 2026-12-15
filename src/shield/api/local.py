"""The Mac app's entry point (scripts/scamshield_start.sh): the API and the built site on one port, with no password, so it must only ever be
bound to 127.0.0.1. Anything that should be reachable from another machine uses shield.api.site (the password-gated version) instead."""
from shield.api.webapp import make_app

app = make_app()
