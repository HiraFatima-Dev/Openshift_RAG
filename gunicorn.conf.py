# Used by the S2I Python image via APP_CONFIG=gunicorn.conf.py
bind = "0.0.0.0:8080"          # non-privileged port (OpenShift runs with a random UID)
workers = 2
worker_class = "uvicorn.workers.UvicornWorker"
timeout = 120                  # LLM calls can be slow
graceful_timeout = 30
accesslog = "-"
errorlog = "-"
