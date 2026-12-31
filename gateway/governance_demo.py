import hashlib
import json
import os
import time
import urllib.error
import urllib.request


BASE = "http://127.0.0.1:4000"
ADMIN = "http://provider-fake:8090"
MASTER = os.environ["LITELLM_MASTER_KEY"]


def call(url, key=None, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def info(key):
    digest = hashlib.sha256(key.encode()).hexdigest()
    status, data = call(BASE + "/key/info?key=" + digest, MASTER)
    if status != 200:
        raise RuntimeError(f"key info failed: {status}: {data}")
    return data["info"]


def create_demo(name, **limits):
    key = "sk-demo-" + os.urandom(20).hex()
    status, data = call(BASE + "/key/generate", MASTER,
                        {"key": key, "key_alias": name, "models": ["classification"], **limits})
    if status != 200:
        raise RuntimeError(f"key creation failed: {status}: {data}")
    return key


def calls():
    status, data = call(ADMIN + "/admin/calls?last=500")
    if status != 200:
        raise RuntimeError(f"provider calls failed: {status}")
    return len(data)


def infer(key):
    return call(BASE + "/v1/chat/completions", key,
                {"model": "classification", "messages": [{"role": "user", "content": "TASK: classify\nMeu pedido não chegou"}]})


def main():
    budget = create_demo("budget-proof-" + os.urandom(4).hex(), max_budget=0.000001)
    rpm = create_demo("rpm-proof-" + os.urandom(4).hex(), rpm_limit=1)
    try:
        before = calls()
        status, _ = infer(budget)
        assert status == 200, f"first budget call: {status}"
        for _ in range(60):
            spent = info(budget)["spend"]
            if spent >= 0.000001:
                break
            time.sleep(1)
        assert spent >= 0.000001, f"budget spend not recorded: {spent}"
        after = calls()
        status, data = infer(budget)
        refused = calls()
        assert status in (400, 429) and refused == after, f"budget rejection failed: {status} {data}"
        print(f"budget spend={spent:.8f}, provider calls {before}->{after}->{refused}, refusal={status}")
        before = calls()
        status, _ = infer(rpm)
        assert status == 200, f"first rpm call: {status}"
        after = calls()
        status, data = infer(rpm)
        refused = calls()
        assert status == 429 and refused == after, f"rpm rejection failed: {status} {data}"
        print(f"rpm provider calls {before}->{after}->{refused}, refusal={status}")
    finally:
        for key in (budget, rpm):
            call(BASE + "/key/delete", MASTER, {"keys": [key]})


if __name__ == "__main__":
    main()
