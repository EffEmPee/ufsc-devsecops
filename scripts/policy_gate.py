#!/usr/bin/env python3
"""Valida os relatórios e aplica a política de segurança da EnduranceFuel."""

import argparse
import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


SEVERITY = {name: rank for rank, name in enumerate(
    ("UNKNOWN", "INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL")
)}
SQL_INJECTION_RULES = {"G201", "G202"}
DAST_TARGET = "http://127.0.0.1:8080"
DAST_PATHS = {"/health", "/users", "/workouts", "/workouts?modality=run"}
JSON_WHITESPACE = re.compile(r"[ \t\r\n]*")


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def objects(value, name):
    require(isinstance(value, list) and all(isinstance(item, dict) for item in value),
            f"{name} deve ser uma lista de objetos")
    return value


def identifier(value, label):
    require(isinstance(value, str) and bool(value.strip()), f"{label} ausente ou inválido")
    return value


def severity(value):
    normalized = identifier(value, "severidade").upper()
    normalized = {"INFORMATIONAL": "INFO", "WARN": "LOW", "MODERATE": "MEDIUM"}.get(
        normalized, normalized
    )
    require(normalized in SEVERITY, f"severidade não reconhecida: {normalized}")
    return normalized


class Gate:
    def __init__(self):
        self.blocks = 0
        self.operational_errors = 0

    def operational_error(self, detail):
        self.operational_errors += 1
        print(f"[ERRO] Falha Operacional de Análise — {detail}")

    def finding(self, level, detail, force_block=False):
        blocking = force_block or level in {"HIGH", "CRITICAL", "UNKNOWN"}
        self.blocks += int(blocking)
        label = "BLOQUEIO" if blocking else "AVISO"
        print(f"[{label}] {level} — {detail}")


def gitleaks(gate, report):
    # O serializador de uma lista vazia do Gitleaks pode emitir null.
    findings = objects([] if report is None else report, "Gitleaks")
    for finding in findings:
        identifier(finding.get("RuleID"), "RuleID do Gitleaks")
    status = os.environ.get("GITLEAKS_EXIT_CODE")
    if status is not None or os.environ.get("GITHUB_ACTIONS") == "true":
        require(status in {"0", "10"}, "código de saída do Gitleaks ausente ou inválido")
        require((status == "10") == bool(findings),
                "código de saída do Gitleaks incompatível com o relatório")
    if findings:
        gate.finding("HIGH", f"Gitleaks detectou {len(findings)} possível(is) segredo(s)")


def json_stream(text):
    """Decodifica os objetos JSON consecutivos emitidos pelo govulncheck."""
    decoder = json.JSONDecoder()
    index = 0
    while True:
        index = JSON_WHITESPACE.match(text, index).end()
        if index == len(text):
            return
        entry, index = decoder.raw_decode(text, index)
        require(isinstance(entry, dict) and len(entry) == 1, "mensagem govulncheck inválida")
        yield entry


def public_advisory(path):
    request = Request("https://api.github.com" + path, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "endurancefuel-devsecops",
    })
    try:
        with urlopen(request, timeout=10) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code == 404 and path.startswith("/advisories/"):
            return None
        raise


def advisory_severity(aliases):
    levels = []
    for alias in sorted(set(aliases)):
        if re.fullmatch(r"GHSA(?:-[a-z0-9]{4}){3}", alias):
            advisory = public_advisory(f"/advisories/{alias}")
            if advisory is not None:
                require(isinstance(advisory, dict), "resposta GHSA inválida")
                levels.append(severity(advisory.get("severity")))
        elif re.fullmatch(r"CVE-\d{4}-\d{4,}", alias):
            params = urlencode({"cve_id": alias, "ecosystem": "go"})
            for advisory in objects(public_advisory(f"/advisories?{params}"), "GitHub Advisory Database"):
                levels.append(severity(advisory.get("severity")))
    return max(levels, key=SEVERITY.get, default="UNKNOWN")


def excluded_by_goos(advisories, module, target_os):
    covered = False
    for advisory in advisories:
        for item in objects(advisory.get("affected", []), "módulos OSV"):
            package = item.get("package")
            require(isinstance(package, dict), "módulo afetado no OSV inválido")
            if package.get("name") != module:
                continue
            details = item.get("ecosystem_specific", {})
            require(isinstance(details, dict), "detalhes do módulo no OSV inválidos")
            imports = objects(details.get("imports", []), "pacotes OSV")
            if not imports:
                return False
            for imported in imports:
                platforms = imported.get("goos", [])
                require(isinstance(platforms, list) and all(isinstance(os_name, str) for os_name in platforms),
                        "lista de plataformas OSV inválida")
                if not platforms or target_os in platforms:
                    return False
            covered = True
    return covered


def govulncheck(gate, report, platform=None):
    target_os = None
    if platform is not None:
        require(isinstance(platform, dict), "plataforma analisada pelo govulncheck inválida")
        target_os = identifier(platform.get("GOOS"), "GOOS da análise")
        identifier(platform.get("GOARCH"), "GOARCH da análise")

    entries = iter(json_stream(report))
    config = next(entries, {}).get("config")
    require(isinstance(config, dict) and config.get("protocol_version") == "v1.0.0"
            and config.get("scanner_name") == "govulncheck"
            and config.get("scan_mode") == "source" and config.get("scan_level") == "symbol",
            "configuração do govulncheck incompatível com a análise da fonte")

    sbom = None
    advisories = {}
    findings = {}
    for message in entries:
        kind, entry = next(iter(message.items()))
        require(isinstance(entry, dict), f"mensagem {kind} do govulncheck inválida")
        if kind == "SBOM":
            require(sbom is None and isinstance(entry.get("roots"), list) and bool(entry["roots"]),
                    "SBOM do govulncheck sem pacotes raiz")
            require(bool(objects(entry.get("modules"), "módulos do govulncheck")),
                    "SBOM do govulncheck sem módulos")
            sbom = entry
        elif kind == "osv":
            advisory_id = identifier(entry.get("id"), "ID OSV")
            aliases = entry.get("aliases", [])
            require(isinstance(aliases, list) and all(isinstance(alias, str) for alias in aliases),
                    "aliases OSV inválidos")
            advisories.setdefault(advisory_id, []).append(entry)
        elif kind == "finding":
            advisory_id = identifier(entry.get("osv"), "ID OSV do achado")
            trace = objects(entry.get("trace"), "trace do govulncheck")
            require(bool(trace), f"trace vazio para {advisory_id}")
            frame = trace[0]
            module = identifier(frame.get("module"), "módulo afetado")
            version = identifier(frame.get("version") or "versão não informada", "versão afetada")
            fixed = identifier(entry.get("fixed_version") or "sem correção informada", "versão corrigida")
            reach = 2 if frame.get("function") else 1 if frame.get("package") else 0
            key = (advisory_id, module, version)
            if key not in findings or reach > findings[key][0]:
                findings[key] = reach, fixed
        else:
            require(kind == "progress", f"mensagem {kind} do govulncheck inesperada")

    require(sbom is not None, "SBOM do govulncheck ausente")
    levels = {}
    for (advisory_id, module, version), (reach, fixed) in sorted(findings.items()):
        require(advisory_id in advisories, f"registro OSV ausente para {advisory_id}")
        records = advisories[advisory_id]
        if reach == 0 and target_os and excluded_by_goos(records, module, target_os):
            print(f"[AVISO] SCA {advisory_id} em {module}@{version} fora do alvo GOOS={target_os} pelo registro OSV.")
            continue
        if advisory_id not in levels:
            levels[advisory_id] = advisory_severity(
                alias for record in records for alias in record.get("aliases", [])
            )
        applicability = ("módulo requerido", "pacote importado", "símbolo chamado")[reach]
        detail = f"SCA {advisory_id} em {module}@{version} ({applicability}, correção: {fixed})"
        gate.finding(levels[advisory_id], detail)


def gosec(gate, report):
    require(isinstance(report, dict), "relatório gosec inválido")
    require("Golang errors" in report and report["Golang errors"] in (None, {}),
            "gosec encontrou erros na análise de pacotes Go ou omitiu esse campo")
    stats = report.get("Stats")
    require(isinstance(stats, dict) and type(stats.get("files")) is int and stats["files"] > 0,
            "gosec não analisou arquivos Go")
    require("Issues" in report, "lista Issues ausente no relatório gosec")
    issues = [] if report["Issues"] is None else report["Issues"]
    for issue in objects(issues, "Issues do gosec"):
        rule = identifier(issue.get("rule_id"), "regra gosec")
        file = Path(identifier(issue.get("file"), "arquivo gosec")).name
        gate.finding(severity(issue.get("severity")), f"SAST {rule} em {file}:{issue.get('line', '?')}",
                     force_block=rule in SQL_INJECTION_RULES)


def trivy(gate, report):
    require(isinstance(report, dict) and report.get("SchemaVersion") == 2,
            "esquema do Trivy inválido")
    results = objects(report.get("Results"), "Results do Trivy")
    dockerfile_scanned = False
    for result in results:
        target = identifier(result.get("Target"), "alvo Trivy")
        checks = objects(result.get("Misconfigurations", []), "Misconfigurations do Trivy")
        if result.get("Type") == "dockerfile" and Path(target).name == "Dockerfile" and checks:
            dockerfile_scanned = True
        for check in checks:
            status = check.get("Status")
            require(status in {"PASS", "FAIL", "EXCEPTION"}, "status de verificação Trivy inválido")
            if status == "FAIL":
                check_id = identifier(check.get("ID"), "ID Trivy")
                gate.finding(severity(check.get("Severity")), f"IaC {check_id} em {target}")
    require(dockerfile_scanned, "o relatório Trivy não registra verificações do Dockerfile")


def zap(gate, report, coverage):
    require(isinstance(coverage, dict) and coverage.get("target") == DAST_TARGET,
            "alvo da evidência de cobertura ZAP inválido")
    successful_paths = {
        item.get("path") for item in objects(coverage.get("requests"), "cobertura ZAP")
        if item.get("method") == "GET" and item.get("status") == 200
    }
    require(DAST_PATHS <= successful_paths, "ZAP não alcançou todos os endpoints de leitura previstos")
    require(isinstance(report, dict) and isinstance(report.get("@version"), str),
            "relatório ZAP inválido")
    sites = objects(report.get("site"), "sites do ZAP")
    site_names = [identifier(site.get("@name"), "nome do site no relatório ZAP") for site in sites]
    require(any(name.rstrip("/") == DAST_TARGET for name in site_names),
            "relatório ZAP sem o site analisado")
    risks = {"0": "INFO", "1": "LOW", "2": "MEDIUM", "3": "HIGH", "4": "CRITICAL"}
    for site in sites:
        for alert in objects(site.get("alerts"), "alertas ZAP"):
            plugin = identifier(str(alert.get("pluginid", "")), "ID do alerta ZAP")
            risk = str(alert.get("riskcode"))
            require(risk in risks, f"riskcode inválido no alerta ZAP {plugin}")
            gate.finding(risks[risk], f"DAST ZAP {plugin}")


def evaluate(report_dir):
    gate = Gate()
    if os.environ.get("SIMULATE_SCANNER_FAILURE", "").lower() == "true":
        gate.operational_error("simulação ativada para a coleta SAST")

    scanners = (
        ("gitleaks", gitleaks), ("sca", govulncheck), ("sast", gosec), ("iac", trivy), ("dast", zap)
    )
    for name, check in scanners:
        outcome = os.environ.get(f"{name.upper()}_OUTCOME")
        if (outcome is not None or os.environ.get("GITHUB_ACTIONS") == "true") and outcome != "success":
            gate.operational_error(f"{name} terminou com status {outcome or 'ausente'}")
            continue

        try:
            report = (report_dir / f"{name}.json").read_text(encoding="utf-8")
            if name == "sca":
                platform_path = report_dir / "sca-platform.json"
                platform = None
                if platform_path.exists() or os.environ.get("GITHUB_ACTIONS") == "true":
                    platform = json.loads(platform_path.read_text(encoding="utf-8"))
                    require(isinstance(platform, dict), "relatório da plataforma SCA inválido")
                check(gate, report, platform)
            elif name == "dast":
                coverage = json.loads((report_dir / "dast-coverage.json").read_text(encoding="utf-8"))
                check(gate, json.loads(report), coverage)
            else:
                check(gate, json.loads(report))
        except (OSError, ValueError, TypeError) as error:
            gate.operational_error(f"{name}: {error}")
        else:
            print(f"[OK] Relatório {name} validado.")

    if gate.operational_errors or gate.blocks:
        print(f"Política reprovada. Falhas operacionais: {gate.operational_errors}. "
              f"Achados bloqueantes: {gate.blocks}.")
        return 1
    print("Política aprovada.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports-dir", type=Path, default=Path("reports"))
    raise SystemExit(evaluate(parser.parse_args().reports_dir))
