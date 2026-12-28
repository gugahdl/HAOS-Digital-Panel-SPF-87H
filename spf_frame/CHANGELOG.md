# Mudanças

## 0.29.0 — 28/12/2026

- **Painel no iPad (ou outro tablet):** a mesma tela do porta-retrato numa página para o navegador,
  desenhada no tamanho da tela do tablet, em pé ou deitada, com o radar animado. Feita para o iPad 2
  (Safari do iOS 9). Vem **desligada**: ligue a porta 8098 e defina a chave (passo a passo no README).
- **Liga e desliga junto com o painel:** com o `input_boolean` do painel ligado, a página segura a
  tela acesa; desligado, ela solta e o bloqueio automático do iPad apaga a tela sozinho. Acender de
  novo é no botão do iPad, a página não consegue.
- **Página de teste** em `/teste`: mostra se o truque da tela acesa funciona no seu tablet e anota a
  que horas a tela apagou.
- Nada muda no porta-retrato.

## 0.28.0 — 24/12/2026

- **COR.Rio na faixa Avisos:** o estágio da cidade e o nível de calor (1 a 5), cada um com a cor do
  nível, revezam com as informações paradas (ex.: nascer e pôr do sol). Vem desligado: ligue no
  editor, card "Faixa de avisos" → "COR.Rio". Precisa dos sensores no HA
  (`sensor.cor_rio_estagio` e `sensor.cor_rio_nivel_de_calor`, ou outros que você escolher).
- Nessa roda, as informações paradas continuam todas aparecendo (sol, luminosidade, pressão...): se
  ocuparem mais de uma tela, cada tela ganha a sua vez. Antes, alguma podia nunca aparecer.

## 0.27.1 — 04/12/2026

- **Linhas da previsão de 24 h mais grossas:** a linha da virada do dia passou de 1 para 2 px e o
  pontilhado de cada hora virou pontos de 2x2 px a cada 4 px, para enxergar melhor no porta-retrato.

## 0.27.0 — 04/12/2026

- **Previsão das próximas 24 h mais fácil de ler:** linha pontilhada discreta em cada hora (um
  pouco mais clara nas horas que têm rótulo, ligando o rótulo ao ponto da curva) e linha cheia
  na virada do dia, agora exatamente na 0h (antes ficava entre 23h e 0h). A curva, as
  temperaturas e as barrinhas de chuva ficam por cima.

## 0.26.1 — 03/12/2026

- **Notificação do HA não fica mais para sempre na faixa:** ela entra assim que chega e volta
  2 vezes por minuto (8 s cada) durante os primeiros 5 minutos; depois para de aparecer no
  painel (continua no sininho do HA). Nessas janelas ela passa na frente das atualizações e das
  informações paradas. Conta a partir de quando a notificação foi criada no HA.
- No editor (card "Faixa de avisos"): vezes por minuto e por quantos minutos. Com 0 minutos volta o
  jeito da 0.26.0 (revezando até ser dispensada). As atualizações continuam como estavam.

## 0.26.0 — 03/12/2026

- **Notificações do HA na faixa Avisos:** as notificações persistentes (as do sininho da barra
  lateral, ex.: "Login attempt failed", integração com problema) aparecem em azul, com título,
  texto e a hora. Ficam enquanto existirem no HA: dispensou lá, some do painel. Chegam em tempo
  real pelo websocket (`persistent_notification/subscribe`).
- **Atualizações disponíveis:** qualquer entidade `update.*` ligada (Core, OS, Supervisor,
  add-ons, HACS, firmwares) vira um aviso verde. Uma só: "Atualização disponível" com o nome e
  "versão atual → nova"; várias: "3 atualizações disponíveis" com a lista. Some quando a
  atualização é instalada ou pulada; durante a instalação aparece "instalando…".
- Esses avisos **não piscam** e não têm barrinha de tempo. Mais de um revezam entre si e com as
  informações paradas da faixa (padrão: 8 s cada), com bolinhas à direita. Aviso de automação e
  queda de internet continuam passando na frente.
- Sem o bloco Avisos na disposição, a faixa aparece abaixo do relógio enquanto houver algum deles.
- No editor (card "Faixa de avisos"): liga/desliga cada um, os segundos de cada aviso na faixa e
  uma lista de palavras ou entidades para ignorar.

## 0.25.1 — 03/12/2026

- **Versículos próprios:** se existir `/data/versiculos.json` (mesmo formato do `versiculos.json`
  embutido), ele é usado no lugar da lista que vem com o add-on. Como fica em `/data`, a sua
  lista sobrevive às atualizações e a uma reinstalação com cópia dos dados.
- **Editor:** exemplos dos campos trocados por nomes genéricos.

## 0.25.0 — 03/12/2026

- **Ícone e logo próprios:** o add-on deixa de aparecer sem imagem na loja e na página do HA.
  O desenho é o próprio porta-retrato em retrato (borda prateada, corpo preto brilhante, sem a
  marca) com o painel na tela: relógio, clima e a previsão. O `icon.png` é uma versão
  simplificada, que continua legível pequena na lista de add-ons.

## 0.24.2 — 03/12/2026

- **Mais um compromisso na Agenda (retrato):** espaço entre os cartões de 12 para 8 px (de cima a
  baixo), faixa de Avisos 50 → 40 px, faixa da data 37 → 33 px e o bloco Internet mais junto
  (velocidade logo embaixo do "Online"). Os textos não mudaram de tamanho.
- **Internet:** saiu o "estável há X", que na prática era o tempo desde o último reinício do HA.
  Continua o "teste há X" da velocidade e, na queda, onde está a falha.

## 0.24.1 — 03/12/2026

- **Versículo grande vira página:** se não couber com letra legível (16 ou mais), o texto se divide
  em 2 partes, cada uma na metade do tempo do versículo (padrão: 10 s + 10 s). A 1ª termina com
  "…", a 2ª começa com "…" e aparece "1/2" ou "2/2" ao lado das bolinhas. Rolagem não: cada
  mudança na tela é uma imagem inteira pelo USB.

## 0.24.0 — 03/12/2026

- **Previsão de cara nova:** o "agora" grande de cima virou uma coluna estreita à esquerda com
  Agora, Quarto e Fora empilhados, em letra grande. Fora usa a casinha com termômetro (a mesma do
  dashboard) e o quarto, uma cama. A temperatura e a umidade se revezam a cada 5 s (Fora não tem
  umidade e fica na temperatura).
- **Próximos dias ↔ próximas 24 h:** à direita, o bloco alterna a cada 15 s entre os dias (ícone,
  máxima/mínima e chuva) e as próximas 24 h (curva da temperatura com ícone e valor a cada 2–6 h,
  barrinhas da chance de chuva e um risquinho na meia-noite). Duas bolinhas mostram qual está na
  tela. A previsão por hora vem da mesma entidade da previsão por dia (ex.: Google Weather); se
  ela não tiver, da entidade de máxima/mínima.
- No editor (cartão "Clima lá fora"): os dois tempos (0 desliga o revezamento).

## 0.23.0 — 03/12/2026

- **Versículo do dia revezando com um bloco** (padrão: Energia): 10 s do bloco, depois 20 s do
  versículo, com duas bolinhas mostrando em qual lado está. Os tempos e o bloco mudam no editor
  (card "Versículo do dia"); vem desligado.
- O texto vem da entidade do HA (atributos `text` e `reference`, padrão `sensor.verse_of_the_day`).
  Se ela estiver sem texto, o painel usa uma lista offline que vem com o add-on (um por dia).
- O texto encolhe até caber no bloco; se ainda assim não couber, termina com reticências.

## 0.22.0 — 02/12/2026

- **Internet: caminho da conexão.** Embaixo do status aparecem os trechos de casa (ex.: Switch →
  Deco → Internet), cada um com o seu ping. O trecho fica vermelho só quando o aparelho não
  responde (ms alto num switch é o processador de gerenciamento dele, não atraso). Quando a
  internet cai, o painel diz se a falha é em casa ("falha em casa: Deco") ou na operadora.
- **Internet: velocidade do último teste.** Linha com ↓ download e ↑ upload (ex.: do Speedtest) e
  há quanto tempo o teste rodou. O painel só lê o resultado; some enquanto a internet está fora.
- O ping de cima é o tempo total (o caminho até a internet já passa pelos trechos de casa).
- A faixa cresce sozinha: 1 linha (só status), 2 ou 3 linhas conforme o que estiver configurado.

## 0.21.0 — 02/12/2026

- **Pressão com setinha de tendência:** um sensor de pressão na faixa de informações (bloco Avisos)
  mostra o valor sem o ponto de milhar (1007 hPa) e uma seta: **↑ verde** se subiu, **↓ amarela** se
  caiu e **→** se ficou estável na última hora. A conta usa o histórico do HA (valor de agora contra
  o de 1 h atrás, relido a cada 5 min); "estável" é menos de 0,3 hPa de diferença.
- **Faixa de informações cabe numa linha só:** se os itens não couberem nem com a letra menor, a
  faixa esconde os nomes e deixa só ícone e valor, antes de partir para o revezamento.

## 0.20.0 — 02/12/2026

- **Tarefas e calendário revezando no mesmo bloco:** o bloco de baixo ganhou a opção "Tarefas e
  calendário, revezando". Ele mostra as tarefas e depois a agenda, trocando a cada 15 s (dá para
  mudar no editor), com duas bolinhas no canto. Se um dos dois estiver vazio, fica só o outro.
- **As tarefas não trocam mais de lista sozinhas:** quando uma lista sai do ar por um tempo
  (o iCloud às vezes fica minutos sem responder), o painel continua mostrando os últimos itens
  dela em vez de mostrar só as outras listas. Os itens ficam guardados, então valem também
  depois de reiniciar o add-on.

## 0.19.0 — 02/12/2026

- **Bloco novo: Internet.** Mostra se a internet está online (e há quanto tempo está estável) ou
  "Sem internet" em vermelho (e há quanto tempo caiu), mais o ping com uma nota: até 30 ms
  **Ótima**, até 70 **Boa**, até 150 **Regular**, acima disso **Ruim**. Numa linha sozinho vira
  uma faixa fina; dividindo a linha com outro bloco, vira cartão. Não roda teste de velocidade.
- No editor, cartão "Internet": a entidade online/offline (vazio = a mesma da queda de rede) e o
  ping (sensor em ms ou o binary_sensor da integração Ping, que tem o tempo médio de resposta).

## 0.18.0 — 01/12/2026

- **Pessoas do tamanho do cartão Chuva:** na linha Energia + Pessoas, Pessoas fica sempre da
  largura do mapa (com ou sem o mapa na tela) e a Energia ganha o resto. Cabem 4 nomes com a letra
  grande ou 5 com a letra menor; de 6 em diante eles se revezam.
- **Bolinhas da Energia não cobrem mais o título:** se não couberem entre "ENERGIA" e a potência
  total, vão para o canto inferior direito, ao lado do rodapé.
- **Energia sem o limite de 12 aparelhos** (agora até 40): o editor mostra mais campos e tem o
  botão "+ Aparelho". Os que não cabem se revezam em páginas.

## 0.17.0 — 30/11/2026

- **Data mais baixa:** a faixa da data/hora (estilo "faixa") ficou cerca de 20% menor (46 → 37 px).
- **Previsão mais baixa no retrato** (250 → 200 px): devolve o espaço que a faixa Avisos ocupou. Com
  essa altura, máxima e mínima de cada dia aparecem em texto (27°/22°) no lugar do gráfico.
- **Energia com até 12 aparelhos:** os que não cabem no cartão se revezam em páginas a cada
  intervalo, com bolinhas no cabeçalho.
- **Consumo do quarto no rodapé da Energia:** campo novo "Consumo de hoje (quarto)". Com ele, o
  rodapé mostra "Quarto 3,1 · Casa 9,8 kWh" (o R$ sai se não couber).

## 0.16.0 — 29/11/2026

- **Agora se chama Painel do quarto:** muda o nome do add-on, o painel do menu e os textos. Também mudam:
  - os ajudantes: `input_number.painel_quarto_brilho` e `input_boolean.painel_quarto_tela`;
  - o notify: `notify.painel_quarto`;
  - o evento: `painel_quarto_aviso`.

- **Faixa de avisos fixa (bloco "Avisos"):** fica no mesmo lugar (ex.: logo abaixo da data), então a
  tela não pula quando chega um aviso.
  - Sem aviso, mostra as informações que você escolher (até 6), ex.: nascer e pôr do sol e a luz do quarto.
    Se não couberem, elas se revezam.
  - Com aviso, ele entra por cima com ícone, título, horário e uma barrinha do tempo que falta,
    piscando a cada 1 s.
- **`notify.painel_quarto`:** o Painel do quarto virou destino de notificação, igual ao iPhone. Use
  `title` e `message` como sempre: título em cima e mensagem embaixo; só mensagem vira o título.
  - Emoji no começo do título vira o ícone (☕ → xícara).
  - Opcional em `data`: `icone`, `cor`, `segundos`.
  - Vem do pacote `/config/packages/painel_quarto.yaml`.
- **Avisos de qualquer automação:** também dá para disparar o evento `painel_quarto_aviso` (texto,
  ícone, cor, segundos). O café pronto já usa isso: azul por 1 min.
- Texto comprido diminui a letra antes de ser cortado.
- **A tela obedece direto o interruptor "Painel do quarto"**: desligado, fica apagada mesmo que alguma
  automação mude o brilho.
- Correção: ao começar a acompanhar uma entidade nova (ex.: depois de salvar a configuração), o
  add-on demorava a perceber, e às vezes nunca percebia. Agora confere a cada 10 s.
- **Cores:** azul (com letra branca) é o padrão. Amarelo e vermelho ficam para emergências; a queda
  de rede continua amarela e agora também aparece na faixa.
- Novo cartão "Faixa de avisos" no editor, com o modelo da automação e o botão **Testar**.
- Horários como "pôr do sol de amanhã" aparecem só como HH:MM.

## 0.15.0 — 29/11/2026

- **Aviso de queda de rede:** faixa amarela "SEM INTERNET" logo abaixo do relógio, que **pisca a
  cada 1 s** e mostra desde quando a rede caiu. Só aparece enquanto o sensor escolhido indicar
  queda (conectividade desligada, ou "problema" ligado). Sem leitura do sensor (ex.: HA
  reiniciando) não conta. Novo cartão "Aviso de queda de rede" no editor (sensor e texto). Vem
  desligado até escolher o sensor.
- **Tarefas/Agenda só quando você está:** nova opção "Quando aparece" no cartão Agenda/Tarefas:
  sempre, ou só enquanto um sensor indicar presença (ligado / em casa), com um tempo para
  continuar aparecendo depois. Se o sensor ficar sem
  leitura, o bloco aparece.
- Sem as Tarefas, a Previsão e o mapa crescem para ocupar o espaço, com o gráfico de no máximo
  150 px (centralizado), para não esticar.

## 0.14.0 — 29/11/2026

- **Pessoas: opção "Mostrar só quem está em casa"** (cartão Pessoas do editor). Quem sai some da
  lista e volta quando chega. O número no canto do cartão diz quantos estão em casa.
- **A letra encolhe conforme entram nomes.** Até 4 nomes, letra grande; com 5, menor. Se não
  couber, os nomes se revezam a cada atualização da tela (5 s), com bolinhas indicando a página.
  Os nomes nunca aparecem cortados.
- **Cartão Pessoas alinhado com o de cima.** Quando a linha de cima tem o mesmo número de blocos
  (ex.: Previsão + Chuva sobre Energia + Pessoas), as colunas ficam alinhadas e o Pessoas fica
  da largura do mapa. Com isso, a Energia ganha espaço e mostra o kWh de cada aparelho.
- Até 12 pessoas na lista (antes eram 8).

## 0.13.1 — 29/11/2026

- **A tela desligada continua desligada depois de religar o porta-retrato.** Em cada conexão, a
  primeira imagem leva o brilho (é o que o firmware com o Patch B precisa para apagar a tela).
  Antes, se o brilho salvo no aparelho fosse igual ao do HA, ele não era reenviado, e a tela
  voltava acesa.
- **Se o HA reiniciar ou ficar sem resposta, a tela fica como estava.** Antes, sem leitura do HA,
  ela voltava para "ligada, brilho 70", o que acendia uma tela desligada.
- Ao iniciar, o add-on não manda mais brilho 70 antes de ler o HA. Até ler, o porta-retrato fica
  com o brilho dele.

## 0.13.0 — 28/11/2026

- **Pessoas escolhidas diretamente:** o cartão Pessoas do editor virou uma lista que você monta.
  - "+ Adicionar pessoa…" oferece as pessoas do HA e também os celulares que não têm pessoa (ex.: "iPhone da avó").
  - Cada pessoa tem um apelido opcional (ex.: "Mãe"); vazio = primeiro nome.
  - ▲ ▼ mudam a ordem e ✕ tira. Na tela, quem está em casa continua vindo primeiro.
  - Lista vazia = todas as pessoas com rastreador, como antes.
- A tela não corta mais o apelido no primeiro espaço ("Vó Ana" aparece inteiro).
- A lista antiga de pessoas é convertida sozinha, sem perder nada.

## 0.12.0 — 28/11/2026

- Novo bloco **Previsão (dias)**, no estilo do weather-chart-card: máxima e mínima em gráfico e barras de chuva (mm e %) por dia, com até 7 dias.
- A fonte é uma entidade `weather` com previsão diária.
- Os cômodos (quarto, umidade, externa) podem aparecer dentro da Previsão.

## 0.11.0 — 28/11/2026

- O bloco **Chuva** aparece só quando está chovendo ou vai chover (automático), quando você manda mostrar sempre, ou quando uma entidade estiver ligada.
- Se o radar ficar ao lado de outro bloco, ele usa um modo pequeno.

## 0.10.0 — 28/11/2026

- **Energia** com até 6 aparelhos (2 colunas quando cabe).
- Novo bloco **Chuva**: radar RainViewer animado sobre o mapa.

## 0.9.0 — 28/11/2026

- **Disposição livre:** cada página monta suas linhas com 1 a 3 blocos.
- Relógio grande, compacto ou em faixa fina.
- Novo bloco **Sensores** (até 8).

## 0.8.0 — 28/11/2026

- Até 3 **páginas** que se revezam na tela.
- **Retrato** (em pé) e tela invertida.
- Agenda pode mostrar **tarefas** em vez do calendário.
- Painel de edição "Porta-retrato" no menu do HA, com prévia.
- A tela atualiza em tempo real.
- Brilho e tela ligada/desligada pelos ajudantes do HA.
