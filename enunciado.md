Trabalho Prático Individual — Implementação e Análise Crítica de Pipeline DevSecOps
Condições de conclusão
Vencimento: terça-feira, 1 dez. 2026, 23:59
Disciplina: INE5429 — Segurança em Computação
Modalidade: individual
Entrega: Conforme prazo informado na tarefa do Moodle.

1. Objetivo
Projetar, implementar e analisar criticamente um pipeline automatizado de DevSecOps aplicado a uma aplicação funcional.

O trabalho deverá demonstrar que o estudante consegue integrar verificações de segurança ao processo de desenvolvimento, interpretar seus resultados, estabelecer regras de bloqueio, justificar exceções e corrigir problemas com posterior revalidação.

Instalar ferramentas e apresentar seus relatórios, sem analisar os resultados e demonstrar o funcionamento dos controles, não é suficiente.

2. Escolha da aplicação
Pode ser utilizado um projeto pessoal, um trabalho de outra disciplina ou uma aplicação desenvolvida ou adaptada com apoio de inteligência artificial. Não é necessário criar uma aplicação nova exclusivamente para este trabalho.

A aplicação deverá atender aos seguintes requisitos verificáveis:

Possuir interface web ou API HTTP e pelo menos um fluxo funcional com entrada de dados, processamento e resultado observável.
Utilizar persistência em banco de dados, podendo ser um banco local.
Possuir dependências de software identificáveis e declaradas.
Incluir pelo menos um arquivo de configuração de infraestrutura que possa ser analisado, como um Dockerfile.
Permitir execução e testes em ambiente sob controle do estudante ou explicitamente autorizado.
Uma aplicação pequena é aceitável, desde que cumpra esses requisitos e permita realizar as análises propostas. A avaliação não será baseada no número de linhas de código, telas, funcionalidades ou vulnerabilidades encontradas.

O estudante deverá identificar o que desenvolveu, reutilizou ou gerou com IA, indicando fontes e ferramentas utilizadas. Deve compreender e conseguir explicar o código e as configurações apresentados. Uma esteira pronta de terceiros não pode ser apresentada como implementação própria.

3. Categorias obrigatórias do pipeline
O pipeline deverá ser automatizado, versionado e executável em uma plataforma de CI/CD, como GitHub Actions, GitLab CI ou solução equivalente.

As cinco categorias abaixo são obrigatórias. Não é necessário utilizar cinco ferramentas diferentes: uma ferramenta pode atender a mais de uma categoria, desde que cada análise esteja efetivamente configurada e demonstrada.

Categoria	O que deve ser analisado
Secret Detection	Credenciais, tokens e outros segredos no repositório e em seu histórico de commits.
SCA — Software Composition Analysis	Vulnerabilidades nas dependências efetivamente utilizadas pela aplicação, identificando as versões analisadas.
SAST — Static Application Security Testing	Código-fonte da aplicação, utilizando regras compatíveis com as linguagens e tecnologias do projeto.
IaC Scanning	Configurações de infraestrutura, como privilégios, permissões e outras condições inseguras em um Dockerfile ou artefato equivalente.
DAST — Dynamic Application Security Testing	Aplicação em execução, em ambiente de teste controlado, com identificação dos endpoints ou fluxos alcançados e das limitações da análise.
No DAST, não basta demonstrar que a ferramenta iniciou: é necessário evidenciar que ela alcançou a aplicação e analisou uma superfície relevante. Se houver autenticação, explique como a cobertura autenticada foi realizada ou quais limitações impediram essa cobertura.

Não são obrigatórios IAST, Kubernetes, Terraform, contratação de serviços ou implantação em nuvem. A infraestrutura deve ser compatível com os recursos disponíveis ao estudante.

4. Regras de bloqueio e tratamento de exceções
O pipeline deverá possuir uma política explícita que determine quais resultados bloqueiam sua aprovação e quais podem permitir continuidade. Os critérios devem considerar severidade, aplicabilidade e contexto, e não apenas reproduzir indiscriminadamente a classificação de uma ferramenta.

Deverão ser demonstrados:

Bloqueio por violação da política: pelo menos um achado enquadrado na política deve efetivamente reprovar a validação final do pipeline. Um scanner indicando falha enquanto o resultado global aprova tudo não comprova esse requisito.
Distinção entre análise válida e falha operacional: uma ferramenta que não executou, perdeu acesso ao alvo ou não produziu um resultado válido não pode ser apresentada como uma análise “sem vulnerabilidades”. Demonstre o tratamento dessa situação em uma etapa representativa, podendo utilizar uma simulação controlada.
Preservação dos controles após a correção: a nova execução deve manter a regra de segurança ativa. Desabilitar a verificação ou simplesmente ignorar o achado não constitui correção.
É permitido continuar executando outras etapas para coletar seus resultados, inclusive utilizando mecanismos como

continue-on-error
, desde que a decisão final preserve os bloqueios previstos na política.
Exceções e fail-open
Uma exceção que permita continuar apesar de um achado ou de uma falha de análise deverá ser específica e tecnicamente justificada. Registre:

Qual achado, etapa ou condição está abrangida pela exceção.
Por que a continuidade foi considerada aceitável naquele contexto.
Qual risco permanece e quais controles compensatórios existem, quando aplicáveis.
Qual é o alcance da exceção e a condição ou prazo para sua revisão.
Uma justificativa genérica, como “deixei aberto para o pipeline funcionar”, não atende ao requisito.

Exceções não dispensam a execução das cinco categorias nem a demonstração de um bloqueio efetivo. O objetivo é mostrar uma decisão de segurança consciente, não transformar toda a esteira em uma sequência de verificações sem consequência.

5. Análise dos achados, correção e revalidação
Selecione os achados relevantes e analise sua evidência, validade, aplicabilidade, impacto e tratamento.

É importante distinguir:

Falso positivo: a condição apontada pela ferramenta não se confirma.
Achado confirmado, mas não aplicável ao contexto analisado: a condição existe, mas sua inaplicabilidade deve ser sustentada por evidências.
Risco aplicável: exige uma decisão fundamentada de corrigir, mitigar ou aceitar temporariamente.
Aceitar um risco não transforma o achado em falso positivo. Da mesma forma, a ausência de alertas não demonstra, por si só, que a aplicação está segura.

Não há quantidade mínima de vulnerabilidades ou falsos positivos a encontrar. O estudante não será penalizado por não encontrar determinada classe de achado, desde que apresente uma análise válida e reconheça suas limitações.

Ciclo obrigatório de demonstração
Apresente pelo menos um caso completo de:

detectar → bloquear → corrigir → executar novamente → verificar o resultado.

Esse caso deve conter:

Evidência do problema e da execução que produziu o bloqueio.
Explicação do impacto no contexto da aplicação.
Alteração realizada, com trecho de código, configuração ou comparação das versões.
Evidência de uma nova execução mostrando que a correção resolveu o caso, mantendo a verificação ativa.
A correção pode envolver código, dependências ou configuração de infraestrutura. Não é necessário corrigir uma falha de cada categoria.

Se não surgir um achado apropriado para demonstrar esse ciclo, poderá ser utilizado um caso de teste intencional, seguro, isolado e claramente identificado. Ele não deverá ser apresentado como uma descoberta espontânea na aplicação. Não exponha credenciais reais para produzir evidências de detecção.

Os demais riscos relevantes identificados deverão receber um tratamento ou uma justificativa, mesmo quando não forem o caso escolhido para a demonstração completa.

6. Entrega e evidências
A entrega deverá conter um relatório em PDF e acesso à configuração efetivamente utilizada no pipeline.

Relatório em PDF
Organize o relatório de forma objetiva, incluindo:

Aplicação e ambiente: contexto, arquitetura resumida, tecnologias utilizadas, requisitos atendidos e identificação da versão analisada.
Cobertura das cinco categorias: ferramentas, alvos, configurações relevantes, evidências de execução e limitações. Uma tabela pode ser utilizada para organizar essas informações.
Política de bloqueio: regras, demonstração do bloqueio, tratamento de falhas operacionais e eventuais exceções.
Análise crítica: achados selecionados, classificação, impacto, priorização e decisões adotadas.
Correção e revalidação: evidências comparáveis do caso obrigatório, antes e depois da alteração.
Fontes e uso de IA: materiais, código reutilizado e ferramentas de IA utilizadas, indicando suas finalidades.
O relatório deve permitir compreender e avaliar o trabalho sem depender da navegação pelo repositório. Prefira evidências selecionadas, legíveis e explicadas à reprodução de grandes volumes de logs.

Arquivos do pipeline
A forma preferencial de entrega é PDF + um ZIP pequeno, contendo:

Arquivos de configuração do pipeline.
Scripts, regras e configurações auxiliares necessários para compreender as verificações e a decisão de bloqueio.
Trechos ou diferenças de código/configuração necessários para conferir a correção apresentada.
Também serão aceitas estas alternativas:

Configuração integral em apêndice textual do PDF, com nomes dos arquivos e indentação preservados.
Repositório acessível ao professor, com indicação da versão ou commit correspondente às evidências.
Não basta entregar um arquivo YAML que invoque scripts ou regras não disponibilizados. Todos os componentes relevantes à avaliação devem estar acessíveis.

Não é necessário tornar o repositório público nem enviar dependências instaladas, caches ou imagens de containers. Remova segredos e dados pessoais das evidências e dos arquivos entregues, preservando as informações necessárias à avaliação.

7. Critérios de avaliação
A nota será atribuída de acordo com os seguintes critérios:

Critério	Peso	O que será avaliado
Adequação da aplicação e preparação do experimento	10%	Atendimento aos requisitos verificáveis, identificação do ambiente e organização suficiente para compreender o experimento.
Integração das cinco categorias	20%	Configuração pertinente e evidência de execução de cada categoria, com 4% destinados a cada uma.
Regras de bloqueio e tratamento de exceções	25%	Política coerente, bloqueio efetivamente demonstrado, tratamento de falhas operacionais e justificativas das exceções, quando houver.
Análise crítica e priorização	20%	Interpretação dos achados, distinção entre falsos positivos, inaplicabilidade e riscos aceitos, consideração do contexto e das limitações.
Correção e revalidação	25%	Alteração demonstrada e nova execução que comprove o resultado, sem desativar o controle responsável pela detecção.
Descrições de funcionalidades que não foram implementadas ou testadas não substituem evidências de funcionamento.

A ausência de determinada classe de achado não implica perda automática de nota. O que será avaliado é a qualidade do processo, da análise e das evidências apresentadas.

8. Prazo, atendimento e cuidados
A entrega deverá ser realizada pelo Moodle, até o prazo informado na tarefa.

Trabalhos entregues com atraso terão redução de 50% sobre a nota obtida, conforme a regra da disciplina.

O atendimento com o estagiário de docência poderá ser utilizado para discutir o escopo e resolver dificuldades de implementação. Esse atendimento é uma oportunidade de apoio; não constitui uma entrega adicional nem exige uma apresentação formal.

Todos os testes deverão ocorrer em ambientes próprios ou explicitamente autorizados. Não realize varreduras ou testes contra sistemas de terceiros ou serviços institucionais sem autorização específica.

Não haverá apresentação adicional obrigatória para este trabalho.