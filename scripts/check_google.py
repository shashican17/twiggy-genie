"""Diagnose Google sign-in. Prints no secrets. Run from the project root with Docker up."""
# A diagnostic script: every failure is reported rather than raised.
# ruff: noqa: BLE001,PLW1510
import json
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path


def show(label, value):
    print(f"{label:34} {value}")


def http(url, body=None):
    data = json.dumps(body).encode() if body else None
    request = urllib.request.Request(url, data, {"content-type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as res:
            return res.status, res.read().decode()[:300], res.headers
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode()[:300], err.headers
    except Exception as err:
        return None, f"{type(err).__name__}: {err}", {}


def compose(*args):
    try:
        done = subprocess.run(
            ["docker", "compose", *args], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=60,
        )
        return (done.stdout + done.stderr).strip()
    except Exception as err:
        return f"{type(err).__name__}: {err}"


env = Path(".env")
lines = env.read_text(encoding="utf-8-sig").splitlines() if env.exists() else []
found = [line for line in lines if line.strip().startswith("GOOGLE_CLIENT_ID")]
value = found[-1].split("=", 1)[-1] if found else ""
show(".env exists", env.exists())
show("GOOGLE_CLIENT_ID lines in .env", len(found))
show("value", repr(value))
show("format looks right",
     bool(re.fullmatch(r"\d+-[a-z0-9]+\.apps\.googleusercontent\.com", value)))

for name, base in (("commerce :8000", "http://localhost:8000"), ("web :3000", "http://localhost:3000")):
    status, body, _ = http(f"{base}/api/v1/auth/google/config")
    show(f"config via {name}", f"{status} {body}")
    status, body, _ = http(f"{base}/api/v1/auth/google", {"credential": "x" * 40})
    show(f"fake sign-in via {name}", f"{status} {body}  (401 is correct)")

inside = (
    "import os,time,urllib.request,cryptography;from email.utils import parsedate_to_datetime as p;"
    "r=urllib.request.urlopen('https://www.googleapis.com/oauth2/v3/certs',timeout=8);"
    "print('client_id=',os.getenv('GOOGLE_CLIENT_ID'),'| certs=',r.status,"
    "'| clock_offset_s=',round(time.time()-p(r.headers['date']).timestamp()))"
)
show("inside container", compose("exec", "-T", "commerce-api", "python", "-c", inside))

status, _, headers = http("http://localhost:3000")
show("web page", status)
show("Referrer-Policy header", headers.get("referrer-policy"))

print("\n--- recent Google-related server logs ---")
logs = compose("logs", "--since", "30m", "--no-color", "commerce-api")
print("\n".join([x for x in logs.splitlines() if "google" in x.lower()][-25:]) or "(none)")
