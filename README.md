# Sophos XGS IPHost Automation

A small Flask web app that lets you bulk-add or update IP addresses on a Sophos XGS firewall's `IPHost` objects by uploading a CSV — instead of clicking through the Sophos WebAdmin one IP at a time. Runs behind nginx (TLS termination) and gunicorn, orchestrated by supervisord, all in a single Docker container.

![Status](https://img.shields.io/badge/status-production-brightgreen)

## What it does

1. You upload a CSV of IP addresses and specify a target `IPHost` object name.
2. The app queries the Sophos XGS API to check if that object already exists and what it currently contains.
3. You get a confirmation screen showing existing vs. new IPs before anything is written.
4. On confirm, the app calls the Sophos API to **create** the object (if it's new) or **update** it (if it exists), merging the IP list and appending to the description.

All calls to the firewall go through Sophos's XML-based `APIController` endpoint (`/webconsole/APIController`).

## Architecture

```
Browser
   │  HTTPS :443
   ▼
 nginx  ──── TLS termination, reverse proxy, serves /static/
   │  HTTP :5000 (loopback only)
   ▼
gunicorn ──── 2 workers, 120s timeout
   │
   ▼
 Flask app (app/app.py) ──── calls Sophos XGS API over HTTPS
```

Both `nginx` and the Flask app run as `supervisord` child processes inside one container (see `supervisord.conf`).

## Project structure

```
sophos_automations_app/
├── app/
│   └── app.py            # Flask application (routes, Sophos API calls)
├── templates/
│   └── index.html         # Single-page UI (upload → confirm → result)
├── static/
│   └── sophos-firewall-v22_cfb437.avif   # background image
├── certs/                 # TLS cert/key — NOT committed, mounted at runtime
├── logs/                  # App + nginx logs — NOT committed
├── Dockerfile
├── nginx.conf              # TLS + reverse proxy config
├── supervisord.conf         # Process manager: runs gunicorn + nginx together
├── entrypoint.sh            # Container entrypoint: cert fallback, log setup, starts supervisord
├── requirements.txt
├── runfile.sh               # Convenience build+run script
├── .env.example              # Template for required environment variables
├── .gitignore
└── .dockerignore
```

## Requirements

- Docker
- Network access from wherever the container runs to your Sophos XGS management IP/port
- A Sophos XGS API user with:
  - **API access enabled** on its profile (`Authentication → Users → [user] → Profile`)
  - Write permission on Firewall/IPHost objects
  - The zone the container talks from allowed for **API** service (`System → Administration → Device Access`)

## Setup

### 1. Clone and configure

```bash
git clone https://github.com/<your-username>/sophos_automations_app.git
cd sophos_automations_app
cp .env.example .env
```

Edit `.env` with your real values:

```env
SOPHOS_IP=192.168.10.3
SOPHOS_PORT=4444
SOPHOS_USER=your_api_user
SOPHOS_PASS=your_api_password
```

`.env` is git-ignored — it will never be committed.

### 2. Provide a TLS certificate (optional)

Drop a real certificate into `certs/`:

```
certs/certificate.crt
certs/privatekey.key
```

If you skip this, `entrypoint.sh` auto-generates a self-signed cert on first run — fine for internal/testing use, but browsers will show a warning.

### 3. Build and run

```bash
bash runfile.sh
```

This builds the image, then starts the container with:
- `.env` injected via `--env-file` (never baked into the image)
- `certs/` mounted read-only
- Ports `80` (redirects to HTTPS) and `443` exposed

### 4. Verify

```bash
docker exec -it sophos_automation_container supervisorctl status
docker exec -it sophos_automation_container tail -f /app/logs/app.log
curl -vk https://localhost/
```

Both `flask_app` and `nginx` should show `RUNNING`.

## Usage

1. Open `https://<host>/` in a browser.
2. Enter the target `IPHost` object name and an optional description.
3. Upload a CSV containing one IP per line (or comma-separated).
4. Review the confirmation screen — it shows how many existing IPs were found on the firewall.
5. Confirm to write the merged list back to Sophos.

## Security notes

- **Credentials never live in the image.** `SOPHOS_USER`/`SOPHOS_PASS` are supplied only via `--env-file` at container runtime.
- **TLS key material never lives in the image.** `certs/` is a runtime mount, not a `COPY` in the Dockerfile.
- All values interpolated into the Sophos XML API payloads (object name, description, IP list) are XML-escaped to prevent request injection.
- `verify=False` is used for the Sophos API call because XGS typically presents a self-signed management certificate — if you've replaced it with a CA-signed cert, you can tighten this in `app.py`.
- If you ever commit a `.env` or real cert/key by mistake, **rotate the credentials immediately** — a git history rewrite does not fully undo exposure once pushed.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `504 Gateway Timeout` | Flask/gunicorn not responding in time — check `proxy_read_timeout` in `nginx.conf` and whether the Sophos API call itself is hanging |
| `500 Internal Server Error` | Usually `TemplateNotFound` — confirm `template_folder`/`static_folder` in `app.py` match the actual container paths |
| `supervisorctl` can't connect | Missing `[unix_http_server]`/`[supervisorctl]` sections in `supervisord.conf` |
| `Authentication Failure` in `app.log` | Wrong/missing `SOPHOS_USER`/`SOPHOS_PASS`, or the API user's profile doesn't have API access enabled on the firewall |
| "The firewall rejected the changes" | Check the full Sophos response in `/app/logs/app.log` — common causes are `HostType` mismatch with an existing object, or the API zone not permitting the request |

## License

This project is licensed under the Apache License 2.0 - see the LICENSE file for details.