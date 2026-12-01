"""Testes locais do gate com relatórios simulados dos scanners."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import policy_gate


class PolicyGateTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.report_dir = Path(temporary.name)
        self.write("gitleaks", [])
        self.sca_messages = [
            {"config": {
                "protocol_version": "v1.0.0",
                "scanner_name": "govulncheck",
                "scan_mode": "source",
                "scan_level": "symbol",
            }},
            {"SBOM": {"roots": ["endurancefuel"], "modules": [{"path": "endurancefuel"}]}},
        ]
        self.write_sca()
        self.write_sast([])
        self.write_iac("MEDIUM")
        self.write_dast("1")
        self.write("dast-coverage", {
            "target": policy_gate.DAST_TARGET,
            "requests": [
                {"method": "GET", "path": path, "status": 200}
                for path in sorted(policy_gate.DAST_PATHS)
            ],
        })

    def write(self, name, report):
        (self.report_dir / f"{name}.json").write_text(json.dumps(report), encoding="utf-8")

    def write_sca(self):
        (self.report_dir / "sca.json").write_text(
            "\n".join(json.dumps(message, indent=2) for message in self.sca_messages),
            encoding="utf-8",
        )

    def write_sast(self, issues, errors=None):
        self.write("sast", {"Golang errors": errors, "Stats": {"files": 5}, "Issues": issues})

    def write_iac(self, level):
        self.write("iac", {"SchemaVersion": 2, "Results": [{
            "Target": "Dockerfile", "Type": "dockerfile",
            "Misconfigurations": [{"Status": "FAIL", "Severity": level, "ID": "DS002"}],
        }]})

    def write_dast(self, risk):
        self.write("dast", {"@version": "2.17.0", "site": [{
            "@name": policy_gate.DAST_TARGET, "alerts": [{"pluginid": "10020", "riskcode": risk}],
        }]})

    def decision(self, status, *fragments, env=None):
        output = io.StringIO()
        with patch.dict(os.environ, env or {}, clear=True), redirect_stdout(output):
            self.assertEqual(policy_gate.evaluate(self.report_dir), status, output.getvalue())
        for fragment in fragments:
            self.assertIn(fragment, output.getvalue())
        return output.getvalue()

    def test_approval_with_warnings(self):
        self.decision(0, "[AVISO] MEDIUM", "[AVISO] LOW", "Política aprovada")

    def test_sast_rules_block_even_at_medium(self):
        for rule in ("G201", "G202"):
            with self.subTest(rule=rule):
                self.write_sast([{"rule_id": rule, "severity": "MEDIUM", "file": "workouts.go", "line": "132"}])
                self.decision(1, f"[BLOQUEIO] MEDIUM — SAST {rule}")
        self.write_sast([])
        self.decision(0, "Política aprovada")

    def test_high_or_critical_blocks_by_category(self):
        self.write_sast([{"rule_id": "G999", "severity": "HIGH", "file": "api.go"}])
        self.write_iac("CRITICAL")
        self.write_dast("3")
        self.decision(1, "HIGH — SAST", "CRITICAL — IaC", "HIGH — DAST")

    def test_secret_value_not_logged(self):
        self.write("gitleaks", [{"RuleID": "test", "Secret": "redacted-example"}])
        log = self.decision(1, "Gitleaks detectou 1", env={"GITLEAKS_EXIT_CODE": "10"})
        self.assertNotIn("redacted-example", log)

    def test_gitleaks_exit_code_checks_null_report(self):
        self.write("gitleaks", None)
        self.decision(0, "Política aprovada", env={"GITLEAKS_EXIT_CODE": "0"})
        self.decision(1, "Falha Operacional de Análise", "incompatível com o relatório",
                      env={"GITLEAKS_EXIT_CODE": "10"})

    def test_sca_matches_osv_and_fix(self):
        self.sca_messages.extend([
            {"osv": {"id": "GO-2099-0001", "aliases": ["GHSA-aaaa-bbbb-cccc"]}},
            {"finding": {"osv": "GO-2099-0001", "fixed_version": "v1.2.4", "trace": [
                {"module": "example.test/dependency", "version": "v1.2.3", "function": "Read"}
            ]}},
        ])
        self.write_sca()
        with patch.object(policy_gate, "public_advisory", return_value={"severity": "critical"}) as advisory:
            self.decision(1, "CRITICAL — SCA", "símbolo chamado", "correção: v1.2.4")
        advisory.assert_called_once_with("/advisories/GHSA-aaaa-bbbb-cccc")

    def test_sca_excludes_module_only_finding_on_another_goos(self):
        self.write("sca-platform", {"GOOS": "linux", "GOARCH": "amd64"})
        self.sca_messages.extend([
            {"osv": {"id": "GO-2099-0001", "aliases": ["CVE-2099-0001"], "affected": [{
                "package": {"name": "example.test/dependency"},
                "ecosystem_specific": {"imports": [{"path": "example.test/dependency/windows", "goos": ["windows"]}]},
            }]}},
            {"finding": {"osv": "GO-2099-0001", "trace": [
                {"module": "example.test/dependency", "version": "v1.2.3"},
            ]}},
        ])
        self.write_sca()
        with patch.object(policy_gate, "public_advisory", return_value=[{"severity": "critical"}]) as advisory:
            self.decision(0, "fora do alvo GOOS=linux")
            advisory.assert_not_called()
            self.write("sca-platform", {"GOOS": "windows", "GOARCH": "amd64"})
            self.decision(1, "CRITICAL — SCA")

    def test_missing_report(self):
        (self.report_dir / "sast.json").unlink()
        self.decision(1, "Falha Operacional de Análise", "sast.json")

    def test_invalid_json(self):
        (self.report_dir / "iac.json").write_text("{", encoding="utf-8")
        self.decision(1, "Falha Operacional de Análise", "iac:")

    def test_json_with_invalid_format(self):
        self.write("sast", {})
        self.decision(1, "Falha Operacional de Análise", "sast:")

    def test_gosec_parser_errors_block_with_valid_json(self):
        self.write_sast([], errors={"api.go": [{"error": "package loading failed"}]})
        self.decision(1, "Falha Operacional de Análise", "gosec encontrou erros")

    def test_missing_dast_coverage(self):
        self.write("dast-coverage", {"target": policy_gate.DAST_TARGET, "requests": []})
        self.decision(1, "Falha Operacional de Análise", "ZAP não alcançou")

    def test_missing_sca_sbom(self):
        self.sca_messages.pop()
        self.write_sca()
        self.decision(1, "Falha Operacional de Análise", "SBOM do govulncheck ausente")

    def test_failed_collector_blocks_even_with_valid_report(self):
        self.decision(1, "Falha Operacional de Análise", "gitleaks terminou com status failure",
                      env={"GITLEAKS_OUTCOME": "failure"})

    def test_simulated_failure(self):
        self.decision(1, "Falha Operacional de Análise", "simulação ativada",
                      env={"SIMULATE_SCANNER_FAILURE": "true"})


if __name__ == "__main__":
    unittest.main()
