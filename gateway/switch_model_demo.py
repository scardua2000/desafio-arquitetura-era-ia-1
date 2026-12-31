import json
import subprocess
import time
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "gateway" / "config.yaml"
ORIGINAL = "model: openai/gpt-fake-large"
REPLACEMENT = "model: openai/gpt-fake-mini"
LARGE_PRICING = "input_cost_per_token: 0.0000025\n      output_cost_per_token: 0.00001"
MINI_PRICING = "input_cost_per_token: 0.00000015\n      output_cost_per_token: 0.0000006"


def http(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request("http://localhost:8090" + path, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def compose(*args):
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout.strip()


def app_identity():
    container = compose("ps", "-q", "app")
    if not container:
        return ""
    return subprocess.run(["docker", "inspect", "--format", "{{.Id}} {{.State.StartedAt}}", container],
                          cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def wait_ready():
    for _ in range(180):
        try:
            result = subprocess.run(["docker", "compose", "exec", "-T", "gateway", "python", "-c",
                "import hashlib,os,urllib.request; h=hashlib.sha256(os.environ['APP_VIRTUAL_KEY'].encode()).hexdigest(); r=urllib.request.Request('http://127.0.0.1:4000/key/info?key='+h,headers={'Authorization':'Bearer '+os.environ['LITELLM_MASTER_KEY']}); urllib.request.urlopen(r,timeout=3)"],
                cwd=ROOT, capture_output=True)
            if result.returncode == 0:
                return
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError("gateway não ficou pronto")


def main():
    original = CONFIG.read_bytes()
    text = original.decode("utf-8")
    if ORIGINAL not in text or LARGE_PRICING not in text:
        raise RuntimeError("mapeamento ou preço primário esperado não encontrado")
    identity = app_identity()
    if not identity:
        raise RuntimeError("app não está rodando")
    try:
        changed = text.replace(ORIGINAL, REPLACEMENT, 1).replace(LARGE_PRICING, MINI_PRICING, 1)
        CONFIG.write_bytes(changed.encode("utf-8"))
        compose("restart", "gateway")
        wait_ready()
        http("/admin/reset", {})
        payload = json.dumps({"ticket_id": "switch", "text": "Meu pedido não chegou"}).encode()
        req = urllib.request.Request("http://localhost:8000/tickets/classification", data=payload,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as response:
            assert response.status == 200
        calls = http("/admin/calls?last=20")
        assert len(calls) == 1 and calls[0]["model"] == "gpt-fake-mini", calls
        assert app_identity() == identity, "container da app mudou"
        print("classification -> gpt-fake-mini; app container inalterado:", identity)
    finally:
        CONFIG.write_bytes(original)
        compose("restart", "gateway")
        wait_ready()
        http("/admin/reset", {})


if __name__ == "__main__":
    main()
