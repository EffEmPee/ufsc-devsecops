"""Registra respostas analisadas pelo ZAP no container da EnduranceFuel."""

import json
from pathlib import Path


def zap_started(zap, target):
    if target != "http://127.0.0.1:8080":
        raise ValueError("O alvo do DAST deve ser o container local da API.")

    requests = []
    for path in ("/health", "/users", "/workouts", "/workouts?modality=run"):
        request = f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n"
        response, = zap.core.send_request(request, followredirects=False)
        status = int(response["responseHeader"].split()[1])
        if status != 200:
            raise RuntimeError(f"DAST: GET {path} retornou HTTP {status}.")
        requests.append({"method": "GET", "path": path, "status": status})

    Path("/zap/wrk/coverage.json").write_text(
        json.dumps({"target": target, "requests": requests}, indent=2) + "\n", encoding="utf-8"
    )


def zap_pre_shutdown(zap):
    if int(zap.pscan.records_to_scan) != 0:
        raise RuntimeError("DAST: a fila de análise passiva não foi concluída.")
