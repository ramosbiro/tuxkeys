# TuxKeys: como é feito

[English](TECHNOLOGY.md) · [Voltar ao README](README.pt-BR.md)

O TuxKeys é um teclado completo na tela para Linux, que também é touchpad e joystick. A parte difícil é o Wayland: por projeto, um programa comum não pode enviar teclas a outro, ficar acima de tudo nem saber qual campo tem o foco. O TuxKeys digita por um dispositivo virtual do kernel e, para o resto, usa a interface que cada ambiente oferece.

Este documento descreve a versão 0.7.0.

## Stack

| Camada | Tecnologia | Por que foi escolhida |
|---|---|---|
| Programa | Python 3.10 ou mais novo e PyGObject | Sem etapa de compilação; as dependências vêm da distribuição |
| Janela e desenho | GTK 3, Cairo e Pango | Desenho preciso das teclas e texto em muitas escritas |
| Posição na tela | layer-shell do Wayland, ou dock do X11 | Fica por cima sem tirar o foco do programa em uso |
| Teclas, mouse, touchpad e joystick | uinput, por ioctl | O sistema vê dispositivos comuns, no Wayland, no X11 e nos jogos |
| Layouts | libxkbcommon (por ctypes) e a base XKB | A mesma fonte que o ambiente usa para interpretar as teclas |
| Campo com foco | AT-SPI, o barramento de acessibilidade | Informa o tipo e o endereço do campo tocado |
| Toque num campo | KWin, por D-Bus | Informa quando um campo de texto está em uso e se o último comando veio da tela de toque. Os toques em si nunca são lidos |
| Logins | Secret Service por D-Bus | As senhas ficam no cofre do sistema |
| Ditado por voz | Vosk, carregado por ctypes | Reconhecimento no próprio computador |
| Sugestão de palavras | Listas de frequência compactadas com gzip | Funciona sem internet, com busca binária na memória |
| Modo game do Steam | gamescope, InputPlumber e a porta de depuração do Steam | Permite que o botão de teclado do Steam abra o TuxKeys sobre o jogo |
| Pacotes | deb, rpm e PKGBUILD | As principais famílias de distribuições |

## Arquitetura

```mermaid
flowchart LR
  TOUCH["Toque ou controle"] --> WINDOW["Janela: GTK 3 e Cairo"]
  XKB["libxkbcommon e base XKB"] -->|"símbolos"| WINDOW
  DESKTOP["Ambiente: layout em uso"] --> WINDOW
  WINDOW --> BOARD["Lógica das teclas e dos gestos"]
  BOARD --> UINPUT["Dispositivos virtuais (uinput)"]
  UINPUT --> SYSTEM["Kernel, ambiente e programas"]
  FOCUS["AT-SPI: campo com foco"] --> LOGINS["Regras dos logins"]
  KEYRING["Secret Service"] <--> LOGINS
  LOGINS --> WINDOW
  VOICE["Ditado por voz (Vosk)"] --> BOARD
  WORDS["Listas de palavras"] --> WINDOW
```

As regras ficam separadas da janela. [`board.py`](tuxkeys/board.py) decide o que acontece quando uma tecla é tocada, [`pad.py`](tuxkeys/pad.py) interpreta os dedos no touchpad e [`logins.py`](tuxkeys/logins.py) decide quando oferecer ou guardar um login. Nenhum deles depende do GTK, e por isso são testados isoladamente.

[`uinput.py`](tuxkeys/uinput.py) cria quatro dispositivos: teclado, mouse, touchpad e joystick. Do kernel em diante, o caminho é o mesmo de um hardware físico. [`layouts.py`](tuxkeys/layouts.py) tem uma classe para cada ambiente (Plasma, GNOME, Sway, Hyprland e X11), com a mesma interface para ler e trocar layouts.

[`tray.py`](tuxkeys/tray.py) é o ícone na área de notificação. Fala StatusNotifierItem e o protocolo de menu dele direto pelo D-Bus, sem biblioteca a mais, numa conexão própria: é ao fechá-la que o painel retira o ícone.

## Decisões de engenharia

**1. O que a tecla mostra é o que ela digita.**
Problema: o uinput envia códigos de tecla, não caracteres, e o resultado depende do layout do ambiente. Desenhos feitos à mão estariam errados em parte dos layouts. Solução: [`xkb.py`](tuxkeys/xkb.py) pede à libxkbcommon os símbolos de cada tecla, com a base instalada no sistema. Consequência: layouts novos chegam com o sistema, e teclas mortas e níveis do AltGr aparecem sem tabelas por país.

**2. Gestos entregues como um touchpad de verdade.**
Problema: imitar uma pinça com atalhos não funciona em todos os programas. Solução: o programa cria um touchpad virtual com até cinco contatos e dimensões declaradas, e repassa os dedos como estão. A libinput e o ambiente reconhecem o gesto. Consequência: zoom, rotação e gestos de área de trabalho seguem as configurações da pessoa. No GNOME, que interrompe a pinça a cada toque na tela, são usados Ctrl e a roda.

**3. Um joystick que os jogos já conhecem.**
Problema: muitos jogos identificam os botões pela posição na lista do dispositivo. Solução: o joystick virtual tem a mesma declaração do driver do kernel para o controle de Xbox 360, e responde aos pedidos de vibração. A janela transparente só recebe toques sobre os controles: a região de entrada é recortada no formato de cada um ([`joystick.py`](tuxkeys/joystick.py)). Consequência: os demais toques chegam ao jogo.

**4. Sugestões que devolvem o acento, sem servidor.**
Problema: as pessoas digitam "voce" e querem "você". Solução: [`words/`](tuxkeys/words/__init__.py) guarda cada palavra também sem acento e sem maiúscula, em ordem. Uma busca binária encontra o prefixo, e a frequência ordena os resultados. Com poucos resultados, são tentadas também palavras a um erro de digitação de distância. Consequência: 42 listas de palavras funcionam sem internet, a partir do que é digitado no próprio teclado.

**5. Login só no endereço exato, conferido duas vezes.**
Problema: preencher uma senha no lugar errado é pior do que não preencher. Solução: o login é ligado a esquema, host e porta. Logo antes de digitar, o programa pergunta de novo pelo campo, pelo endereço e pelo foco. Para guardar, compara apenas o tamanho do campo de senha com o que foi digitado; se não coincidirem, não pergunta. Consequência: na dúvida, nada é preenchido nem guardado. As regras estão em [`logins.py`](tuxkeys/logins.py) e têm testes.

**6. Ditado por voz como parte opcional.**
Problema: o reconhecimento de fala é grande, e muitas pessoas não vão usá-lo. Solução: [`voice.py`](tuxkeys/voice.py) baixa a biblioteca e o modelo de um idioma somente quando solicitado, com tamanho e soma de verificação fixos para cada arquivo. O microfone é gravado por um programa do sistema e só fica aberto enquanto a tecla está acesa. Consequência: o pacote continua pequeno e o áudio não sai do computador.

**7. No modo game, sempre há um caminho de volta.**
Problema: sobre um jogo, uma falha poderia deixar a pessoa sem teclado ou sem controle. Solução: [`gamemode.py`](tuxkeys/gamemode.py) roda como serviço do usuário. O Steam volta a usar o próprio teclado após 6 segundos sem sinal do TuxKeys. O modo anterior do controle é gravado em disco e restaurado mesmo depois de uma falha. Consequência: quando o TuxKeys para, o comportamento original retorna. A porta de depuração do Steam nunca é ligada pelo programa.

## Números

Medidos no repositório, na versão 0.5.4, exceto onde indicado.

| O que foi contado | Valor |
|---|---|
| Módulos Python em `tuxkeys/` | 37 |
| Linhas de Python em `tuxkeys/` | 9.587 |
| Testes automatizados executados por `make check` | 101 |
| Idiomas da interface | 81 |
| Listas de palavras | 42, com 1.223.184 entradas |
| Opções de ditado por voz | 31 |
| Emojis (Unicode 18) | 1.923, mais 2.040 variantes de tom de pele |
| Do toque ao botão no joystick, mediana, registrada em [TESTED.md](docs/TESTED.md) para a versão 0.3.0 | 0,24 ms, em 300 toques simulados no Sway |

## Qualidade e publicação

- Os testes cobrem teclas, layouts, gestos, joystick, palavras, logins, temas, backup, texto do ditado, navegação no modo game e atualização.
- A CI os executa em contêineres de Debian 12 e 13, Ubuntu 22.04 e 24.04 e do Fedora atual.
- Uma tag de versão gera os pacotes deb e rpm e os publica com `SHA256SUMS`. Há também um PKGBUILD.
- Versões de teste são publicadas como pré-lançamento e só chegam a quem as pediu.
- O atualizador compara o SHA-256 de cada arquivo antes de instalar. Uma cópia na pasta pessoal só é trocada com o teclado e o joystick fechados. Um pacote exige a senha de administrador.
- `tuxkeys doctor` mostra o estado do sistema para um relato.

## Privacidade e segurança

- Não há telemetria nem conta. A rede é usada para procurar versões novas no GitHub, o que pode ser desligado, e para baixar uma voz quando a pessoa pede.
- O que é digitado só é acompanhado nas teclas do TuxKeys, na memória, para sugerir palavras e oferecer guardar um login.
- As senhas ficam no cofre do sistema. Não passam pela área de transferência, por arquivos, por registros nem pelo backup. O texto de um campo de senha nunca é lido. Como em qualquer cofre, programas do mesmo usuário podem consultá-lo enquanto está desbloqueado.
- O histórico da área de transferência fica em uma pasta legível apenas pelo dono. Cópias marcadas como secretas por gerenciadores de senhas ficam de fora.
- A [regra do udev](data/60-tuxkeys.rules) dá acesso a `/dev/uinput` somente ao usuário da sessão local ativa. O programa não roda como root.
- A única operação com privilégio de administrador é instalar um pacote atualizado, pelo polkit.
- No Chrome e em navegadores semelhantes, o preenchimento de logins depende de uma opção de acessibilidade, desligada até que a pessoa a ligue.

[SECURITY.md](SECURITY.md) explica a proteção dos logins e a forma de relatar um problema.

## Limites conhecidos

- As telas de login e de bloqueio pertencem ao ambiente e não aceitam teclados externos.
- O GNOME não tem layer-shell; ali a janela usa o XWayland.
- Em ambientes sem classe específica, o layout é o do sistema e não é acompanhado.
- No modo game do Steam, o teclado precisa da depuração remota já ligada e do InputPlumber. Ele depende de partes internas do Steam, que podem mudar. Não há registro de teste dessa função em aparelhos reais em [TESTED.md](docs/TESTED.md).
- Até o gamescope 3.17.1, os toques não chegam ao joystick na tela nesse modo.
- A maior parte dos testes registrados usou máquinas virtuais e toque simulado. Hyprland, COSMIC, SteamOS e Cinnamon constam como não testados.
- A maioria das traduções foi feita sem um falante nativo, e correções são bem-vindas.
- Os pacotes não têm assinatura própria; a integridade é conferida por SHA-256.

## Licença e créditos

- TuxKeys: [GPL-3.0-or-later](LICENSE).
- Listas de palavras: derivadas do FrequencyWords, de Hermit Dave, contadas no OpenSubtitles 2018, sob [CC BY-SA 4.0](tuxkeys/words/README.md). As alterações feitas estão descritas no mesmo arquivo.
- [Vosk](https://alphacephei.com/vosk/): Apache 2.0, conforme anotado no código. A biblioteca e os modelos são baixados a pedido e não estão no pacote.
- Lista de emojis: gerada a partir do arquivo `emoji-test.txt` do Unicode.
- libxkbcommon, xkeyboard-config, GTK, Cairo, Pango e AT-SPI são usados a partir do sistema e não são distribuídos com o projeto.
- O site usa as fontes Atkinson e Routed Gothic, [SIL Open Font License 1.1](docs/fontes), que não fazem parte do programa.

Projeto independente, sem vínculo com ambientes, distribuições ou fabricantes.
