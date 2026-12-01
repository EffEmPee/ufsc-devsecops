# EnduranceFuel API

API HTTP em Go com `net/http` e SQLite embarcado por `modernc.org/sqlite`. A inicialização cria as tabelas `users` e `workouts`, vinculadas por `workouts.user_id`. O banco local usa `data/endurance.db` por padrão. Em container, `DB_PATH=/data/endurance.db` usa um volume persistente no Compose e armazenamento temporário no CI.

## Execução local

```sh
docker compose up --build -d
curl -fsS http://127.0.0.1:8080/health
```

O Compose publica a API apenas no loopback. O Dockerfile desta etapa executa como root no container e usa `alpine:latest` na imagem final para registrar os achados de IaC da configuração inicial. Use dados fictícios no experimento. `docker compose down` encerra a API e preserva os dados do volume.

```sh
curl -fsS -X POST http://127.0.0.1:8080/users \
  -H 'Content-Type: application/json' \
  -d '{"name":"Ana","email":"ana@example.test","weight_kg":70,"daily_calorie_target":2400}'

curl -fsS http://127.0.0.1:8080/users

# Use o ID retornado pelo cadastro.
curl -fsS -X POST http://127.0.0.1:8080/workouts \
  -H 'Content-Type: application/json' \
  -d '{"user_id":1,"modality":"run","distance_km":10,"duration_min":60,"notes":"Treino de exemplo"}'

curl -fsS 'http://127.0.0.1:8080/workouts?modality=run&user_id=1'
```

O pace divide a duração em minutos pela distância em quilômetros. A estimativa de carboidratos é de 30 g/h até 60 minutos e de 60 g/h acima disso. O gasto estimado multiplica distância e peso por 1,036 na corrida ou por 0,45 no ciclismo. A listagem calcula `estimated_daily_deficit` como a meta calórica diária menos o gasto daquele treino.

## Pipeline DevSecOps

[O workflow](.github/workflows/devsecops.yml) roda em `push`, `pull_request` e disparo manual. Cada scanner grava seu relatório em `reports/`. A etapa `security-gate` consolida o resultado. O artefato `relatorios-devsecops` é publicado inclusive em execuções reprovadas.

| Categoria | Ferramenta e cobertura | Artefato |
| --- | --- | --- |
| Segredos | Gitleaks examina os commits das referências baixadas pelo checkout completo. Os valores detectados são mascarados. | `gitleaks.json` |
| SCA | govulncheck analisa o código Go, identifica módulos e versões no SBOM e registra se o módulo é requerido, o pacote é importado ou a função afetada é chamada. O gate consulta a severidade pelos aliases GHSA/CVE na GitHub Advisory Database. | `sca.json`, `sca-platform.json` |
| SAST | gosec analisa os pacotes Go com as regras padrão, incluindo G201 e G202. A coleta também registra erros de análise Go. | `sast.json` |
| IaC | `trivy config` inspeciona os arquivos de configuração reconhecidos. O gate exige evidência de regras aplicadas ao Dockerfile. A sintaxe do Compose pode ser validada separadamente. | `iac.json` |
| DAST | OWASP ZAP Baseline faz análise passiva após a aplicação subir com SQLite temporário. A cobertura registra respostas 200 recebidas pelo próprio ZAP para `GET /health`, `GET /users`, `GET /workouts` e `GET /workouts?modality=run`. | `dast.json`, `dast-coverage.json` |

O DAST usa um namespace de rede sem saída externa, compartilhado pela aplicação, pelo cliente HTTP e pelo ZAP. O cliente cadastra um atleta e um treino fictícios e confirma a listagem. A análise do ZAP cobre as leituras descritas na tabela. As duas operações de escrita são verificadas funcionalmente na preparação, fora do scanner. A API atual não exige autenticação. O Baseline passivo não confirma a presença nem a ausência de SQL injection.

### Política de bloqueio

- **Segredos** bloqueiam quando o Gitleaks registra qualquer achado. O gate imprime apenas a quantidade.
- **SAST, SCA, IaC e DAST** bloqueiam achados `HIGH` ou `CRITICAL`. G201 e G202 também bloqueiam em severidades menores por incidirem sobre a construção de consultas no código que recebe entradas HTTP.
- **SCA** usa a versão corrigida emitida pelo govulncheck para orientar o tratamento. Uma vulnerabilidade grave continua bloqueante sem versão corrigida. O gate registra como fora do alvo um achado restrito ao nível de módulo quando todos os pacotes afetados no registro OSV excluem explicitamente o `GOOS` da análise. A decisão vale somente para esse alvo. Quando nenhum alias fornece severidade pública para um achado que continua em avaliação, o gate reprova com `UNKNOWN`.
- **Níveis inferiores** ficam registrados no log. Em desenvolvimento isolado, alertas como ausência de CSP ou X-Frame-Options nas respostas JSON têm impacto reduzido porque a API não serve páginas HTML. Reveja esse tratamento antes de servir conteúdo navegável ou publicar a API. Achados de IaC de nível `LOW` ou `MEDIUM` ficam para revisão. O risco residual da configuração inicial inclui a execução como root e a variação da imagem entre builds. O DAST usa dados descartáveis, filesystem somente leitura fora do banco e remoção das capabilities do container. Reveja as pendências antes de usar a imagem fora do experimento.
- **Falha Operacional de Análise** é registrada se um coletor falhar ou for pulado, um relatório estiver ausente ou inválido, o código de saída do Gitleaks divergir dos seus achados, o gosec registrar erros de análise, a consulta de severidade falhar ou faltar evidência de cobertura. A etapa termina com código 1 nesses casos. Alertas válidos dos scanners e suas falhas operacionais são avaliados separadamente.

### Demonstração e evidências

1. Execute o workflow no commit que contém o caso existente em `GET /workouts`. Verifique se o gosec registra G201 ou G202 em `workouts.go`, confira a mensagem `[BLOQUEIO]` no gate e salve o SHA do commit e os relatórios da execução. Se houver outros bloqueios, registre-os separadamente.
2. Dispare o workflow com `simulate_failure=true`. A coleta SAST será pulada, e o gate deve registrar **Falha Operacional de Análise**. Registre a conclusão do job e o artefato publicado pelas outras coletas.
3. Em outro commit, corrija a construção da consulta em `GET /workouts` com placeholders e parâmetros separados. Reexecute o workflow com `simulate_failure=false` e as mesmas regras e compare o relatório SAST e a decisão do gate. Resolva outros achados bloqueantes antes de registrar um pipeline verde. Por exemplo, se a execução como root vier classificada como `HIGH`, configure um usuário não root e garanta que ele possa gravar no volume SQLite que será usado na revalidação.

A validação local do gate usa relatórios simulados para verificar a interpretação dos formatos e os códigos de saída. A evidência do experimento vem dos relatórios produzidos pelos scanners no GitHub Actions.

Na execução local com os scanners, o gosec encontrou G202 (`MEDIUM`) e G701 (`HIGH`) em `workouts.go` e G703 (`HIGH`) no tratamento de `DB_PATH`. O Trivy encontrou DS-0002 (`HIGH`) pela execução como root. Na análise passiva, o ZAP recebeu HTTP 200 nas quatro leituras previstas e apontou a ausência de `X-Content-Type-Options` (`LOW`). O govulncheck identificou GO-2026-5024 no nível do módulo `golang.org/x/sys`. O registro OSV indica que o pacote afetado é exclusivo de Windows, fora do alvo Linux usado no experimento.

```sh
python3 -m unittest discover -s scripts -p 'test_*.py' -v
docker compose config --quiet
docker build --check .
```

O código e as configurações desta etapa foram preparados com assistência do Codex. A integração usa a documentação oficial do [Gitleaks](https://github.com/gitleaks/gitleaks), do [govulncheck](https://pkg.go.dev/golang.org/x/vuln/cmd/govulncheck), da [GitHub Advisory Database](https://docs.github.com/en/rest/security-advisories/global-advisories), do [gosec](https://securego.io/docs/rules/g201-g202.html), do [Trivy](https://trivy.dev/docs/latest/scanner/misconfiguration/) e do [OWASP ZAP](https://www.zaproxy.org/docs/docker/baseline-scan/).
