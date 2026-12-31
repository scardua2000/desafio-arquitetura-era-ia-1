import hashlib
import json
import os
import time
import urllib.error
import urllib.request


BASE = "http://127.0.0.1:4000"
MASTER = os.environ["LITELLM_MASTER_KEY"]
APP_KEY = os.environ["APP_VIRTUAL_KEY"]


def request(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Authorization": f"Bearer {MASTER}", "Content-Type": "application/json"}
    with urllib.request.urlopen(urllib.request.Request(BASE + path, data=data, headers=headers), timeout=10) as response:
        return json.load(response)


def ensure_key(key, alias, models, **limits):
    try:
        info = request("/key/info?key=" + hashlib.sha256(key.encode()).hexdigest())["info"]
    except urllib.error.HTTPError as error:
        if error.code not in (400, 404):
            raise
        request("/key/generate", {"key": key, "key_alias": alias, "models": models, **limits})
    else:
        if sorted(info.get("models") or []) != sorted(models) or any(info.get(name) != value for name, value in limits.items()):
            request("/key/update", {"key": key, "models": models, **limits})


def provision():
    names = ["classification", "extraction", "suggestion", "topics"]
    routes = names + [name + "-alternate" for name in names] + [name + "-weak" for name in names if name != "extraction"]
    ensure_key(APP_KEY, "helpdesk-app", routes, max_budget=100.0, budget_duration="30d")
    ensure_key(os.environ["DEMO_BUDGET_KEY"], "demo-budget", ["classification"], max_budget=0.000001)
    ensure_key(os.environ["DEMO_RPM_KEY"], "demo-rpm", ["classification"], rpm_limit=1)


def main():
    for attempt in range(120):
        try:
            request("/health/liveliness")
            provision()
            return
        except (OSError, urllib.error.HTTPError, ValueError) as error:
            if attempt == 119:
                raise RuntimeError("LiteLLM key provisioning failed") from error
            time.sleep(1)


if __name__ == "__main__":
    main()
