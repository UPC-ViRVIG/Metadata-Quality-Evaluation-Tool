"""
gunicorn.conf.py
----------------
Production server settings for the Dash frontend.

Gunicorn reads this file automatically when started from the frontend
directory:

    gunicorn app:server

app.run() in app.py is the development server and is not used here, so
Dash's debug mode is never on in production.
"""

import os

# Listen on every interface, so the container's port is reachable.
bind = f"0.0.0.0:{os.environ.get('PORT', '8050')}"

# The dashboard keeps its state in the browser, so any worker can answer
# any request. Threads let one worker wait on a long evaluation while
# others are served.
workers = int(os.environ.get("GUNICORN_WORKERS", "2"))
threads = int(os.environ.get("GUNICORN_THREADS", "4"))

# A run callback waits for the whole evaluation, which can take many
# minutes. Gunicorn's default (30 s) would kill the worker mid-run.
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "3600"))

accesslog = "-"
errorlog = "-"
