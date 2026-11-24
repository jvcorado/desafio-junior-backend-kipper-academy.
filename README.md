# Triagem de chamados de suporte | Kipper Academy

Desenvolvi esta aplicação para o desafio de backend da Kipper Academy. A partir de uma mensagem do cliente, o sistema consulta as políticas de atendimento, identifica a equipe responsável e define a prioridade. O cliente recebe um protocolo para acompanhar o chamado. Quem atende consegue ver no Kanban a mensagem original, o motivo da classificação e o resultado do encaminhamento.

Nesta entrega de 24/11/2026, é possível abrir um novo chamado pelo WhatsApp mesmo com outro em análise, acompanhar os protocolos e gerenciar as categorias pelo painel. O histórico apresenta em português cada etapa, da análise ao encerramento.

O painel de avaliação usa login. Envio as credenciais e o convite do grupo de demonstração em particular. [Abrir o painel online](https://kipper.jayv.cloud/)

## Resumo técnico

Implementei a API em **Java 21 com Spring Boot** e usei **Spring JDBC, PostgreSQL e Flyway** para persistir os chamados e versionar o esquema do banco. O painel usa HTML, CSS e JavaScript servidos pela própria aplicação. Para a execução local, incluí um banco H2 em arquivo e um simulador de IA que permite testar o fluxo sem credenciais externas.

Separei o recebimento da triagem. Primeiro, a API valida o identificador, os dados do cliente e a mensagem, salva o chamado e devolve o protocolo. Uma mensagem vazia recebe HTTP `400` com a orientação “Escreva uma mensagem descrevendo o problema.” No painel, a análise começa ao clicar em **Iniciar triagem**. No WhatsApp, o bot inicia essa etapa depois de receber a descrição.

| Exemplo de mensagem | Decisão esperada |
| --- | --- |
| “Fui cobrado duas vezes pela mesma compra.” | Cobrança, prioridade normal, equipe financeira. |
| “O produto está indisponível e não consigo usar o produto.” | Problema técnico, prioridade alta, equipe técnica. |
| “A página está lenta, mas consigo usar o produto.” | Problema técnico, prioridade normal, equipe técnica. |
| “Não funciona.” | Revisão humana. Falta saber o que falhou e se isso impede o uso. A prioridade fica em aberto. |

A prioridade alta exige um relato de indisponibilidade que impeça o uso do produto. Assuntos fora de cobrança e suporte técnico também ficam para revisão humana. O escopo termina na triagem e no encaminhamento. Pedidos de cobrança ou estorno são registrados para avaliação pela equipe financeira.

## Como executar e avaliar

Na raiz do repositório, com **JDK 21** instalado, execute os dois comandos abaixo. Na primeira execução, o Maven Wrapper precisa de internet para baixar as dependências. No Windows, use `.\mvnw.cmd verify` no primeiro comando.

```sh
./mvnw verify
java -jar target/triagem-suporte-1.0.0.jar --triagem.delivery-mode=panel
```

Abra a [central local](http://localhost:8080). Esse comando usa a IA simulada e grava os encaminhamentos no Kanban local. O Flyway cria as tabelas e as políticas iniciais na primeira execução. Os dados ficam em `data/triagem.mv.db`.

1. Clique em **Novo chamado**, informe um nome fictício e um WhatsApp com código do país e DDD. Cole uma das mensagens da tabela acima. O simulador local reconhece essas frases.
2. Clique em **Iniciar triagem** e abra **Ver detalhes**. Para a cobrança duplicada, o cartão deve aparecer em **Encaminhados**, com prioridade normal e equipe **Financeiro**. O histórico mostra a regra usada e a confirmação do Kanban.
3. Repita com “Não funciona.”. O cartão deve aparecer em **Revisão e pendências**. Essa comparação mostra quando a aplicação decide encaminhar e quando deixa a decisão com uma pessoa.

Para testar a mesma entrada pela API local, incluí um evento fictício no repositório.

```sh
curl -i http://localhost:8080/api/events \
  -H 'Content-Type: application/json' \
  --data-binary @examples/billing.json
```

Em um banco novo, a resposta é `201` e traz o protocolo no campo `ticketId`. Use esse valor em `GET /api/tickets/{protocolo}` para consultar o estado e o histórico. Também é possível consultar pelo identificador enviado no evento, por exemplo `GET /api/tickets/lookup?source=whatsapp-test&ticketId=support-demo-001`. [Rotas da API](docs/api.md)

## Decisões de implementação

- **Papel da IA.** Dei ao modelo uma ferramenta de leitura, `consult_policy`, para consultar o catálogo. Antes de encaminhar, o Java confere a versão da política, a equipe, a prioridade e o trecho da mensagem usado como evidência. Uma proposta inválida segue para revisão. As interfaces `AiModel` e `IssueGateway` permitem trocar o provedor de IA e o destino de encaminhamento separadamente. [Implementação da análise](src/main/java/br/com/kipper/triagem/agent/AgentHarness.java)
- **Mensagens repetidas.** Usei a origem e o identificador do evento para reconhecer retransmissões. Repetir o comando acima com o mesmo conteúdo devolve `200` e o mesmo protocolo. Se o conteúdo mudar com os mesmos identificadores, a API devolve `409` e guarda a divergência para revisão. [Evento de conflito para reprodução](examples/conflict.json)
- **Confirmação do destino.** No Kanban interno, gravo uma confirmação única por chamado. Na integração opcional com GitHub Issues, se o envio expirar sem resposta, o resultado fica pendente. A aplicação permite consultar o destino antes de outra tentativa. No painel, **Encaminhado** indica que o destino confirmou o registro. **Concluído** indica que uma pessoa encerrou o atendimento. [Serviço de triagem e encaminhamento](src/main/java/br/com/kipper/triagem/service/TriageService.java)
- **Histórico das regras.** Em **Políticas de atendimento**, a equipe pode criar, editar, excluir e reativar categorias. Cada opção tem nome, regra e um dos três tipos do exercício. A exclusão retira a opção do menu de novos chamados. Cada análise guarda a versão da política que usou, para que o histórico continue explicando a decisão depois de uma edição. [Catálogo inicial](src/main/resources/db/migration/V2__seed_policies.sql)

## Atendimento pelo WhatsApp

Integrei o grupo de teste ao backend pelo Hermes. Ao receber “Olá”, o bot oferece **Ver status**, **Novo chamado** e **Encerrar todos os chamados**. Em um novo chamado, ele identifica o telefone do remetente pelo WhatsApp, lista as categorias ativas, pede a descrição e devolve o protocolo. O cliente pode abrir outro chamado enquanto o anterior está em análise. O encerramento em grupo exige confirmação e se aplica aos chamados do próprio remetente. [Integração com o Hermes](docs/hermes.md)

## Testes e evidências

Validei **31 testes Java** e **16 testes Python**. A suíte Java cobre validação de entrada, concorrência, mensagens repetidas, conflitos, regras de prioridade e confirmação do destino. Os testes Python exercitam o menu do WhatsApp, a identificação do remetente e a comunicação com o backend. O GitHub Actions está configurado para executar a suíte Java em H2 e PostgreSQL e depois a suíte Python. [Configuração da verificação automática](.github/workflows/verify.yml)

```sh
./mvnw verify
python3 -m unittest discover -s integrations/hermes -p 'test_*.py' -v
```

Na avaliação com IA real, cinco cenários pela API produziram quatro encaminhamentos confirmados e uma revisão. Pelo WhatsApp, validei três casos de ponta a ponta com PostgreSQL e Kanban interno. Uma cobrança chegou ao Financeiro, uma indisponibilidade chegou à equipe técnica com prioridade alta e uma descrição insuficiente ficou em revisão. [Resultados da IA](docs/ia-real-verificacao.json) · [Resultados do WhatsApp](docs/whatsapp-verificacao.json)

Usei o Codex como apoio ao desenvolvimento e à revisão. As decisões de triagem podem ser conferidas nas políticas, nos testes e no histórico de cada chamado.
