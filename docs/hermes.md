# Integração Hermes

## Atendimento guiado no grupo Kipper

O menu do grupo abre com “oi”, “olá” ou “menu”. A pessoa pode consultar seus protocolos, abrir um novo chamado mesmo com outro em análise ou encerrar seus chamados abertos. A opção de encerramento pede confirmação sobre os protocolos existentes naquele momento e registra a solicitação no histórico. Os testes arquivados ficam fora da consulta e do encerramento.

O fluxo usa o hook Hermes `post_gateway_admission` do perfil roteado para receber a mensagem original. No grupo **Kipper · Triagem de teste**, a opção **Novo chamado** abre um menu numerado com os assuntos ativos do catálogo. Após a escolha por número ou título, o bot pede a descrição. O telefone vem do participante identificado pelo WhatsApp. Quando o transporte entrega um LID, a integração precisa do telefone alternativo ou do mapeamento da sessão. O nome exibido pelo WhatsApp identifica o cartão e, quando ausente, o próprio telefone identifica o contato.

O Java guarda a opção separadamente da descrição, consulta a política e calcula a prioridade. Descrições insuficientes ou incompatíveis com a escolha seguem para revisão humana. O retorno traz o protocolo. A pessoa pode enviar `consultar <protocolo>` no grupo. A conversa é isolada por remetente e uma repetição da mesma mensagem preserva o chamado. Em qualquer etapa, `menu` volta às três opções.

Em 23/11/2026, o JAR com V5, a ponte com `GET /api/support-options`, o manifesto, o plugin e o SOUL foram ativados na VPS. O teste pelo WhatsApp Web confirmou o menu, a seleção de Cobrança e a captura do telefone pelo transporte. A descrição fictícia de mensalidade duplicada gerou um chamado encaminhado ao Financeiro com prioridade normal. O protocolo retornado pelo bot coincidiu com o do cartão. [Cartão da validação](whatsapp-guiado-kanban.jpg).

## Validação inicial de 06/11/2026


Perfil dedicado: `kipper-triagem`. Criado em 06/11/2026 no Mac e na VPS, sem clonar config, credenciais, canais, memórias ou skills de outros perfis. A criação do perfil não comprova modelo autenticado, gateway ativo, ponte instalada nem entrada WhatsApp testada.

## Estado de ativação em 06/11/2026

O perfil agora tem gateway ativo e modelo real `gpt-6.1-sol/openai-codex`. A ponte privada e o worker de inferência foram implantados na VPS; cinco análises reais passaram pelo harness Java e aparecem no Kanban. JV escolheu esse Kanban como destino, sem criar issues GitHub para o teste.

O grupo **Kipper · Triagem de teste**, somente com JV e JAYV, foi criado após confirmação específica. Plugin, SOUL e rota estão instalados e o fluxo completo passou em 06/11/2026, entre 20h15 e 20h19 (America/Sao_Paulo). Uma cobrança sem cadastro fez o perfil pedir somente nome e WhatsApp E.164; após receber dados fictícios, registrou a mensagem original, executou a triagem Java e confirmou o cartão no Kanban. A consulta posterior manteve o mesmo chamado. Outros dois atendimentos comprovaram Técnico/alta por indisponibilidade completa e revisão sem prioridade para “não funciona”. [Evidência saneada](whatsapp-verificacao.json).

A rota inicial por grupo tinha menor precedência que uma rota existente por remetente. Foi restringida ao grupo aprovado **e** ao remetente verificado em sessão real: especificidade 20, preservando as outras 21 rotas. `refine_whatsapp_route.py` registra backup e recibo privados; não deve ser repetido cegamente. Em instalações novas, `--sender-session` permite obter o remetente da sessão do transporte, sem pedir ao modelo para inventar uma identidade.

O pacote nativo em `integrations/hermes/kipper_plugin` oferece somente `register_support_ticket` e `check_support_ticket`. O hook registra mensagens recebidas com IDs do transporte e horário da primeira observação da integração; o modelo não fornece esses metadados. Nome, telefone e mensagem precisam constar literalmente nas mensagens recentes do mesmo remetente/conversa. A consulta se limita a chamados registrados nesse atendimento. O processamento Java é uma segunda etapa explícita da ferramenta, separada do recebimento.

`occurredAt` nessa integração representa o horário observado pela recepção, preservado em reentregas; não afirma ser o horário original de envio do WhatsApp. O registro de origem usa SHA-256 de conversa, remetente e ID original da mensagem. O hook capturou as mensagens reais do teste. O chamado financeiro preservou a mensagem e o horário observado antes da correção de rede, em vez de usar o horário do pedido posterior para tentar novamente.

`ops/connect_whatsapp.py` instala um bundle com checksum, valida nome e dois participantes, preserva backup privado de configuração/SOUL, acrescenta uma rota exata sem remover as demais e restringe os toolsets do perfil. A configuração preserva o contrato de segundo cérebro já presente no SOUL. Solicita reinício gracioso que drena turnos ativos para carregar a rota no transporte compartilhado. Foi executado com sucesso; não é um atualizador para execução cega repetida. O perfil dedicado usa o transporte WhatsApp compartilhado, sem habilitar um segundo adaptador ou parear outro número.

O código atual do plugin usa conexão HTTP direta ao endereço privado fixo, com limite de cinco segundos para conectar e 350 segundos para a resposta do processamento. Não segue proxies de ambiente ou redirecionamentos. Essa revisão foi instalada com checksum conferido, backup privado e recarga confirmada. `ops/update_whatsapp_plugin.py` reproduz a atualização restrita ao arquivo do plugin. Após autorização de JV, `ops/configure_private_ingress.py` liberou somente a conexão TCP do container existente para a entrada privada. O teste direto confirmou conexão e resposta autenticada; os três atendimentos reais comprovaram persistência e resposta ao cliente. O backend permanece em loopback; o painel ganhou acesso HTTPS por proxy com login, descrito em `acesso-https.md`.

## Alternativa de entrada por ferramenta MCP

A implantação WhatsApp acima usa o plugin nativo; o perfil não tem servidor MCP de administração. Um diagnóstico temporário autorizado recuperou o terminal e foi removido após o uso, com ausência de servidores MCP conferida no painel.

O arquivo `integrations/hermes/mcp_server.py` usa somente Python padrão. Fornece duas ferramentas: `receive_support_event` e `get_support_ticket`. URLs vêm da configuração do operador, nunca dos argumentos do modelo. Não fornece SQL, terminal, edição de políticas ou criação direta de issues.

No host que consegue alcançar o backend, cadastre no perfil um servidor MCP stdio com formato equivalente a:

```json
{
  "mcp_servers": {
    "kipper_triagem": {
      "command": "python3",
      "args": ["/caminho/do/repositorio/integrations/hermes/mcp_server.py"],
      "env": {"TRIAGEM_URL": "http://127.0.0.1:8080"}
    }
  }
}
```

Configure `WEBHOOK_TOKEN` no ambiente privado do bridge se o backend exigir Bearer. Não coloque o token em exemplos versionados. Instale o conteúdo de `SOUL.md` do projeto somente no perfil dedicado e permita apenas essas ferramentas. Habilitar terminal/administração nesse perfil desfaz o limite de capacidade pretendido. Perfis do Hermes compartilham UID e não constituem fronteira de isolamento do sistema operacional.

Se Java roda no Mac e Hermes na VPS, `127.0.0.1` aponta para máquinas diferentes. O bridge precisa de túnel privado ou backend implantado no mesmo host/rede privada; não use o localhost errado nem exponha o painel para resolver conectividade.

Antes de receber pelo WhatsApp, escolher conversa privada ou grupo **de teste**, autenticar o modelo do perfil por mecanismo suportado, vincular o canal e validar como o transporte entrega ID estável do evento, atendimento, cliente, nome, número e horário. O perfil deve pedir nome/número ausentes e não criar cadastro incompleto. O estado temporário dessa conversa pertence ao Hermes; a coleta e o registro foram validados no grupo aprovado. Não inventar IDs no LLM a cada retransmissão.

Teste de protocolo sem iniciar agente nem enviar mensagem:

```sh
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python3 integrations/hermes/mcp_server.py
```

## Classificação

O código do Hermes inspecionado (`gateway/platforms/api_server_openai_routes.py`, `_handle_chat_completions`) incorpora mensagens de sistema ao prompt interno, filtra histórico para user/assistant e executa seu próprio agente. Os campos `tools`/`tool_choice` participam do fingerprint, mas não são encaminhados como ferramentas retornáveis ao harness Java; mensagens `tool` tampouco são mantidas nesse histórico.

Portanto, o `HttpAiModel` deste projeto **não deve ser apontado diretamente para essa rota esperando function calling externo**. O agente controlado está em Java: AiModel propõe ferramenta → AgentHarness valida → banco devolve política → modelo propõe triagem → Java valida → IssueGateway encaminha.

O modo real exige provedor/modelo compatível configurado no backend. A integração implantada usa `ai_worker.py` para obter o `CodexAuxiliaryClient` autenticado do Hermes e preservar chamadas de função e resultados de ferramenta no protocolo compatível. Esse worker apenas faz inferência; não executa ferramentas nem recebe comandos arbitrários. O Java continua responsável por consultar políticas, impor limites, validar e encaminhar. As cinco análises reais e seus rastros estão em `docs/ia-real-verificacao.json`.

`private_bridge.py` executa somente esse worker fixo como usuário Hermes. A porta de inferência é loopback; a entrada WhatsApp usa a interface Docker privada, IP de origem único e Bearer específico. Nem a chave do provedor nem a credencial PostgreSQL são entregues ao plugin. Os arquivos privados são gerados e mantidos na VPS.
