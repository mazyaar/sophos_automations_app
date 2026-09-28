from . import app

if __name__ == "__main__":
    # Dev-only entrypoint. Production runs via gunicorn (see supervisord.conf).
    app.run(host="0.0.0.0", port=5000, debug=True)
