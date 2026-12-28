> 🇧🇷 Este README está em **português (pt-BR)** primeiro e, logo depois, em **inglês (en-US)**. · 🇺🇸 This README is in **Portuguese (pt-BR)** first, followed by **English (en-US)** — [jump to English](#english-en-us).

<p align="center"><img src="docs/icon.png" width="140" alt="Ícone do add-on / add-on icon"></p>

# HAOS Digital Panel SPF-87H

<p align="center">
  <img src="docs/preview.png" width="520" alt="Prévia em paisagem / landscape preview">
  <img src="docs/preview-portrait.png" width="210" alt="Prévia em retrato com aviso / portrait preview with a notice">
</p>
<p align="center"><sub>Prévias com dados fictícios · previews with sample data</sub></p>

---

## Português (pt-BR)

Add-on do **Home Assistant OS** que transforma o porta-retrato **Samsung SPF-87H** (2009), ligado por
USB no modo *Mini Monitor*, num painel de parede.

> Projeto independente, **sem nenhuma relação com a Samsung**. "Samsung" e "SPF-87H" são marcas dos
> seus donos e aparecem aqui só para identificar o aparelho.

### O que ele mostra

- **Relógio:** grande, compacto ou em faixa fina.
- **Clima e previsão:** previsão de vários dias em gráfico, com chuva em mm e em %.
- **Radar de chuva animado:** dados do RainViewer. Aparece sozinho quando está chovendo ou vai chover.
- **Energia:** potência agora, consumo do dia e custo, com até 40 aparelhos (os que não cabem se revezam).
- **Internet:** online/offline (há quanto tempo) e ping com nota (Ótima, Boa, Regular, Ruim).
- **Pessoas:** pode mostrar só quem está em casa.
- **Cômodos e sensores:** qualquer entidade do HA.
- **Tarefas ou agenda:** pode aparecer só quando um sensor indicar que você está por perto.
- **Faixa de avisos fixa:**
  - sem aviso, mostra informações gerais (ex.: nascer e pôr do sol);
  - opcional: estágio da cidade e nível de calor do COR.Rio, revezando com essas informações;
  - quando chega um aviso, ele entra por cima, piscando a cada 1 s, com ícone, título, mensagem e
    uma barrinha do tempo que falta;
  - a queda de internet aparece em amarelo;
  - as notificações do próprio HA (o sininho) e as atualizações disponíveis (Core, OS, add-ons,
    HACS...) ficam na faixa sem piscar até serem dispensadas ou instaladas.
- **Disposição:** livre, com até 3 páginas que se revezam, em paisagem ou retrato.
- **Editor visual no menu do HA** (Ingress), com pré-visualização.
- **Brilho e liga/desliga pelo HA:** `input_number` e `input_boolean`, criados sozinhos.
- **Atualização em tempo real:** a tela muda assim que o HA muda, sem esperar um intervalo.

### Requisitos

- Home Assistant OS em `aarch64` (ex.: Raspberry Pi 4) ou `amd64`.
- Samsung SPF-87H ligado por USB ao computador do HA. No porta-retrato, escolha **Mini Monitor**.
  O add-on também tira ele do modo "armazenamento" sozinho.

### Instalação

1. No HA: **Configurações → Complementos → Loja de complementos → ⋮ → Repositórios**.
2. Adicione `https://github.com/gugahdl/HAOS-Digital-Panel-SPF-87H`.
3. Instale **Digital Panel SPF-87H** e inicie.
4. Abra o painel **"Painel"** no menu lateral para escolher entidades, blocos e disposição.

### Painel no iPad ou em outro tablet

A mesma tela, no navegador de um tablet da sua rede. Feita para o iPad 2 (iOS 9). Só leitura.

1. Na página do add-on, aba **Configuração**: em **Rede**, escreva `8098`; em **Chave da página para
   tablet**, invente uma palavra (letras e números). Salve e reinicie o add-on.
2. No iPad: **Ajustes → Geral → Bloqueio Automático → 2 Minutos** (não use "Nunca").
3. Teste a tela em `http://IP_DO_HA:8098/teste`.
4. Abra o painel em `http://IP_DO_HA:8098/?chave=SUA_CHAVE` e toque uma vez na tela.

Enquanto o `input_boolean` do painel estiver ligado, a página segura a tela acesa. Desligado, ela
solta e o iPad apaga sozinho. Para acender de novo, use o botão do iPad.

### Notificações no painel

**Como destino de notificação**, igual a um celular: copie
[`examples/notify_painel.yaml`](examples/notify_painel.yaml) para `/config/packages/`. Antes, ajuste o
*hostname* do add-on, que aparece na página dele. Depois rode `rest.reload`. Exemplo de uso:

```yaml
- action: notify.painel_quarto
  data:
    title: "☕ Café pronto"     # emoji no começo vira o ícone
    message: "A cafeteira terminou de passar o café."
    data:
      cor: azul                # padrão; amarelo/vermelho = emergência
      segundos: 60
```

**Por evento**, sem precisar do pacote:

```yaml
- event: painel_quarto_aviso
  event_data:
    texto: Café pronto
    icone: mdi:coffee
    cor: azul
    segundos: 60
```

Em [`examples/automations.yaml`](examples/automations.yaml) há automações prontas:

- ligar e desligar pela Alexa ou pelo dashboard;
- **"desligado vence tudo":** nenhuma automação religa o painel, só uma pessoa;
- modo noite: brilho 1% à meia-noite e desliga com o quarto escuro;
- uma lâmpada RGB que pisca junto com o aviso de queda de internet.

### Firmware (opcional): brilho 0 = tela desligada de verdade

Pelo USB, o firmware original nunca apaga a luz de fundo: mesmo com brilho 0, a tela continua
acesa. O **Patch B** muda isso. Brilho 0 desliga o LCD e a luz de fundo, e qualquer brilho acima
de 0 religa. O add-on funciona **com ou sem** o patch.

**Este repositório não contém nenhum firmware da Samsung**, nem original nem modificado, porque ele
é protegido por direito autoral. Aqui há só:

- [`firmware/patchB.py`](firmware/patchB.py): gera o firmware com patch **a partir do arquivo oficial
  que você mesmo baixar**. Ele contém só as instruções novas e os endereços, nenhum código da Samsung.
- [`firmware/verify_isp.py`](firmware/verify_isp.py): confere o checksum, do mesmo jeito que o
  aparelho confere antes de gravar.

#### ⚠️ Leia antes de gravar

- **Pode inutilizar o aparelho.** O SPF-87H não tem um bootloader separado. Se o código gravado não
  iniciar, não sobra caminho por software para voltar. Restaria só regravar a NAND com um programador.
- O patch só funciona sobre o firmware **1007.0**. O script recusa qualquer outro.
- Em nenhum momento o add-on usa o comando USB de atualização de firmware (frame tipo `06`).
  **Nunca o use.**
- Você grava por sua conta e risco.

#### Passo a passo

1. Baixe na Samsung o pacote oficial `SPF-87H_WW_User_Upgrade.zip`. Se ele já tiver saído do site,
   procure uma cópia no Wayback Machine (archive.org). Extraia o `M-IR8HSBWW-1007.0.isp` e confira:
   ```
   sha256  be6564707a74d6a43f75d535ff6dd5832429dd3aa21baf345eb3623733a17c5c
   ```
2. Gere o firmware com patch e confira:
   ```
   python patchB.py M-IR8HSBWW-1007.0.isp M-IR8HSBWW-1012.0.isp
   python verify_isp.py M-IR8HSBWW-1012.0.isp      # deve dizer ACEITO
   ```
   Resultado esperado: `sha256 c67170887c603cdf743c0694fc78ba1ea7aab29940dbd1b852b1acc62b00dd65`.
3. **O nome do arquivo importa.** O aparelho só aceita um nome que termine em `NNNN.N.isp` com
   versão **maior** que a instalada; o começo do nome não é conferido. Por isso `1012.0`.
4. Copie **só esse arquivo** para a raiz de um pen drive.
5. **Desligue o cabo USB entre o porta-retrato e o HA.** Senão o add-on puxa o aparelho de volta para
   o Mini Monitor.
6. No porta-retrato: **Configurações → Upgrade Software → atualizar**.
7. **Para voltar ao original:** renomeie o `1007.0` oficial para uma versão maior
   (ex.: `M-IR8HSBWW-1013.0.isp`) e grave do mesmo jeito.

### Créditos

- JPEG: o firmware usa a libjpeg do Independent JPEG Group.
- Radar: [RainViewer](https://www.rainviewer.com/).
- Ícones: [Material Design Icons](https://pictogrammers.com/library/mdi/).
- Referência de recuperação de um modelo irmão:
  [unbrick do SPF-85H](https://adrianpopagh.blogspot.com/2016/07/unbrick-samsung-spf-85h-photo-frame.html).

---

## English (en-US)

A **Home Assistant OS** add-on that turns the **Samsung SPF-87H** photo frame (2009), connected over
USB in *Mini Monitor* mode, into a wall panel.

> Independent project, **not affiliated with Samsung** in any way. "Samsung" and "SPF-87H" are
> trademarks of their owners and appear here only to identify the device.

### What it shows

- **Clock:** big, compact or as a thin strip.
- **Weather and forecast:** multi-day forecast chart with rain in mm and %.
- **Animated rain radar:** RainViewer data. It shows up on its own when it is raining or rain is
  expected.
- **Energy:** current power, today's usage and cost, with up to 40 devices (extra ones rotate).
- **Internet:** online/offline (for how long) and ping with a grade (great, good, fair, poor).
- **People:** optionally only who is at home.
- **Rooms and sensors:** any HA entity.
- **To-dos or calendar:** can be shown only when a sensor says you are nearby.
- **Fixed notice strip:**
  - with no notice, it shows general info (e.g. sunrise and sunset);
  - optional: Rio de Janeiro's COR.Rio city stage and heat level, alternating with that info;
  - when a notice arrives it takes over the strip, blinking every second, with an icon, title,
    message and a time-left bar;
  - internet outages show in yellow.
- **Layout:** free-form, with up to 3 rotating pages, in landscape or portrait.
- **Visual editor in the HA sidebar** (Ingress), with live preview.
- **Brightness and on/off from HA:** an `input_number` and an `input_boolean`, created automatically.
- **Real-time updates:** the screen changes as soon as HA does, without waiting for an interval.

### Requirements

- Home Assistant OS on `aarch64` (e.g. Raspberry Pi 4) or `amd64`.
- Samsung SPF-87H connected by USB to the HA machine. On the frame, choose **Mini Monitor**. The
  add-on also switches it out of mass-storage mode by itself.

### Installation

1. In HA: **Settings → Add-ons → Add-on store → ⋮ → Repositories**.
2. Add `https://github.com/gugahdl/HAOS-Digital-Panel-SPF-87H`.
3. Install **Digital Panel SPF-87H** and start it.
4. Open the **"Painel"** panel in the sidebar to pick entities, blocks and layout.

The UI is in Portuguese for now.

### Panel on an iPad or another tablet

The same screen in a tablet's browser, on your local network. Built for the iPad 2 (iOS 9). Read-only.

1. On the add-on page, **Configuration** tab: type `8098` under **Network** and make up a word (letters
   and digits) for `chave_tablet`. Save and restart the add-on.
2. On the iPad: **Settings → General → Auto-Lock → 2 Minutes** (not "Never").
3. Check the screen trick at `http://HA_IP:8098/teste`.
4. Open `http://HA_IP:8098/?chave=YOUR_KEY` and tap the screen once.

While the panel's `input_boolean` is on, the page keeps the screen awake. When it is off, the iPad
goes to sleep by itself. Waking it up again takes the iPad's button.

### Notifications on the panel

**As a notification target**, like a phone: copy
[`examples/notify_painel.yaml`](examples/notify_painel.yaml) to `/config/packages/`. First set the
add-on *hostname*, which is shown on its page. Then call `rest.reload`. Example:

```yaml
- action: notify.painel_quarto
  data:
    title: "☕ Coffee ready"    # a leading emoji becomes the icon
    message: "The coffee maker is done."
    data:
      cor: azul                # color: blue by default; yellow/red = emergencies
      segundos: 60             # seconds on screen
```

**By event**, no package needed:

```yaml
- event: painel_quarto_aviso
  event_data:
    texto: Coffee ready
    icone: mdi:coffee
    cor: azul
    segundos: 60
```

[`examples/automations.yaml`](examples/automations.yaml) has ready-made automations:

- turning it on and off from Alexa or a dashboard;
- **"off wins":** no automation can turn the panel back on, only a person;
- night mode: brightness 1% at midnight, and off when the room goes dark;
- an RGB lamp that blinks together with the internet-outage notice.

### Firmware (optional): brightness 0 = screen really off

Over USB, the stock firmware never turns the backlight off: even at brightness 0 the screen stays lit.
**Patch B** changes that. Brightness 0 turns the LCD and backlight off, and any brightness above 0
turns them back on. The add-on works **with or without** the patch.

**This repository contains no Samsung firmware**, original or modified, because it is copyrighted. It
only contains:

- [`firmware/patchB.py`](firmware/patchB.py): builds the patched firmware **from the official file
  you download yourself**. It only holds the new instructions and their addresses, no Samsung code.
- [`firmware/verify_isp.py`](firmware/verify_isp.py): checks the checksum the same way the device
  does before flashing.

#### ⚠️ Read before flashing

- **It can brick the device.** The SPF-87H has no separate bootloader. If the flashed code does not
  boot, there is no software path back. The only option left is reflashing the NAND with a programmer.
- The patch only applies to firmware **1007.0**. The script refuses anything else.
- The add-on never uses the USB firmware-update command (frame type `06`). **Never use it.**
- You flash at your own risk.

#### Step by step

1. Download Samsung's official `SPF-87H_WW_User_Upgrade.zip`. If it is gone from their site, look for
   a copy on the Wayback Machine (archive.org). Extract `M-IR8HSBWW-1007.0.isp` and check:
   ```
   sha256  be6564707a74d6a43f75d535ff6dd5832429dd3aa21baf345eb3623733a17c5c
   ```
2. Build the patched firmware and check it:
   ```
   python patchB.py M-IR8HSBWW-1007.0.isp M-IR8HSBWW-1012.0.isp
   python verify_isp.py M-IR8HSBWW-1012.0.isp      # must say ACEITO (accepted)
   ```
   Expected result: `sha256 c67170887c603cdf743c0694fc78ba1ea7aab29940dbd1b852b1acc62b00dd65`.
3. **The file name matters.** The device only accepts a name ending in `NNNN.N.isp` with a version
   **higher** than the installed one; the beginning of the name is not checked. Hence `1012.0`.
4. Copy **only that file** to the root of a USB stick.
5. **Unplug the USB cable between the frame and HA.** Otherwise the add-on pulls the device back into
   Mini Monitor.
6. On the frame: **Settings → Upgrade Software → update**.
7. **To go back to stock:** rename the official `1007.0` to a higher version
   (e.g. `M-IR8HSBWW-1013.0.isp`) and flash it the same way.

### Credits

- JPEG: the firmware uses the Independent JPEG Group's libjpeg.
- Radar: [RainViewer](https://www.rainviewer.com/).
- Icons: [Material Design Icons](https://pictogrammers.com/library/mdi/).
- Recovery reference for a sibling model:
  [SPF-85H unbrick](https://adrianpopagh.blogspot.com/2016/07/unbrick-samsung-spf-85h-photo-frame.html).
