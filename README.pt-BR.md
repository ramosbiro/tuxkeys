<p align="center"><img src="data/io.github.ramosbiro.TuxKeys.svg" width="96" alt=""></p>
<h1 align="center">TuxKeys</h1>
<p align="center">Teclado completo na tela para Linux, com todas as teclas e todos os layouts.<br>
<a href="https://ramosbiro.github.io/tuxkeys/?lang=pt">Site</a> · <a href="https://github.com/ramosbiro/tuxkeys/releases/latest">Baixar</a> · <a href="README.md">English</a></p>

![TuxKeys no KDE Plasma](docs/shots/plasma.png)

A maioria dos teclados na tela imita o celular: letras e pouco mais. O TuxKeys é um teclado de PC. F1 a F12, setas, Ctrl, Super, Alt, AltGr e Del estão todos lá, então atalhos, terminal e programas de computador funcionam no monitor de toque, no tablet e no portátil de jogos.

- **Todos os layouts.** Os símbolos das teclas vêm da base XKB do seu sistema (cerca de 600 layouts e variantes). O que a tecla mostra é o que ela digita, e dá para adicionar qualquer um pelo próprio TuxKeys.
- **Palavras enquanto você digita**, em mais de 40 idiomas e sem internet: completa, devolve o acento e conserta a letra trocada.
- **Ele se ajeita às suas mãos.** Largura toda, flutuante, uma mão só ou dividido para os dois polegares. Arraste até uma borda da tela e ele se encaixa; puxe um canto e ele muda de tamanho. Ao encolher, recolhe teclas em vez de deixá-las ilegíveis.
- **Emojis, figurinhas e área de transferência.** Todo o Unicode 18, suas próprias imagens e GIFs, e tudo o que você copiou, pronto para colar de novo.
- **Atalhos com um dedo.** Toque em Ctrl, depois em Shift, depois em T. Ou segure, como num teclado de verdade: ele aceita vários dedos.
- **Gestos de celular.** Segure uma letra para ver os acentos, deslize na barra de espaço para mover o cursor.
- **Modo jogo.** W A S D acesas, teclas que ficam presas enquanto você toca, troca de direção sem levantar o dedo e o jogo visível atrás do teclado dividido. Do toque à tecla em 0,27 ms (mediana de 800 toques simulados na nossa máquina de teste).
- **Joystick na tela.** Analógicos, direcional, A B X Y, ombros e gatilhos por cima do jogo, nas laterais ou embaixo. Os jogos enxergam um controle de Xbox 360. Veja [abaixo](#o-joystick).
- **Touchpad ao lado das teclas**, do lado que você quiser: clique por metade, arrastar, rolar, pinça, gestos de três e quatro dedos, rodinha entre os dois cliques e oito botões que seguram uma tecla ou tocam uma macro.
- **Jogos em tela cheia.** O teclado fica por cima, com a transparência que você quiser (o teclado todo, só as teclas ou só o fundo, até zero), ou o jogo sobe e o teclado ocupa a parte de baixo.
- **Ditado por voz, sem internet**, em 31 idiomas. Baixe a voz uma vez; daí em diante, o que você fala nunca sai do computador.
- **Logins preenchidos**, como no celular. Entre uma vez e ele pergunta se deve guardar; na próxima, toque no campo e o login está na barrinha. Veja [abaixo](#logins).
- **Do seu jeito.** Doze temas prontos e quantos seus você quiser, com todas as cores, degradê ou foto, formatos e fontes. Letras e números, símbolos e teclas especiais têm cores próprias, na tecla, na letra e na borda. Um arquivo de backup traz tudo de volta.
- **O formato certo.** ANSI, ISO, ABNT2 brasileiro, JIS japonês e KS coreano, com interface em 81 idiomas.

## Instalar

Baixe o pacote na [versão mais recente](https://github.com/ramosbiro/tuxkeys/releases/latest).

| Sistema | Comando |
|---|---|
| Debian, Ubuntu, Mint, Pop!_OS | `sudo apt install ./tuxkeys_*_all.deb` |
| Fedora, Nobara | `sudo dnf install ./tuxkeys-*.noarch.rpm` |
| openSUSE | `sudo zypper install --allow-unsigned-rpm ./tuxkeys-*.noarch.rpm` |
| Bazzite, Silverblue, Kinoite | `sudo rpm-ostree install ./tuxkeys-*.noarch.rpm` e reinicie |
| Arch, CachyOS | `makepkg -si` com [este PKGBUILD](packaging/PKGBUILD) |
| Sem mexer no sistema | `make install-user` na pasta do código |

Abra o **TuxKeys** pelo menu. O mesmo ícone esconde. É um programa só, com dois ícones: o **TuxKeys Joystick** é um atalho que abre direto o [joystick](#o-joystick). Para um atalho ou botão do aparelho, use `tuxkeys toggle`.

Para ter o teclado sempre à mão, ligue **Configurações → Teclas → Ícone na área de notificação**: um toque no ícone ao lado do relógio mostra ou oculta o teclado, e o botão direito abre um menu curto. O GNOME mostra esses ícones com a [extensão AppIndicator](https://extensions.gnome.org/extension/615/appindicator-support/).

## Logins

![Duas contas de uma loja na barrinha, a um toque](docs/shots/logins.webp)

Digite o login e a senha, seja e-mail, CPF ou o que o site pedir, e o TuxKeys pergunta se deve guardar. Na próxima vez que você tocar no campo, as contas daquele site estão na barrinha: um toque preenche o login e a senha. Podem ser várias no mesmo site. Se a senha digitada for diferente da guardada, ele pergunta se deve atualizar.

- **Configurações, Contas** mostra tudo por site: buscar, ver, mudar, remover ou adicionar à mão. O "Nunca neste site" também se desfaz ali.
- Tudo fica no cofre de senhas do seu sistema (KWallet, GNOME Keyring, KeePassXC), nunca em arquivos nossos, na área de transferência ou no backup.
- O login só é oferecido no endereço exato em que foi guardado, e o campo é conferido de novo logo antes de digitar. Uma página com nome parecido não recebe nada.
- O **Firefox** funciona como está. **Chrome, Edge, Brave** e parecidos só informam o campo tocado quando abertos com uma opção de acessibilidade: uma chave na mesma tela põe a opção para você, e tira.

## O joystick

![O joystick por cima de um jogo](docs/shots/gamepad.webp)

Abra o **TuxKeys Joystick** pelo menu, ou pelas ferramentas do teclado, antes do jogo. É o mesmo programa: configurações, backup e atualização são um só, e os botões dele podem apertar teclas, mover o mouse ou tocar as suas macros. O botãozinho com dois controles deslizantes, embaixo, abre o menu dele: opacidade, tamanho de todos os botões, disposições.

- **Editar controle** deixa todos os botões amarelos. Toque num deles e ele fica verde: arraste para onde quiser, puxe o canto ou use dois dedos para mudar o tamanho. Dá para duplicar, remover e adicionar botões, analógicos e direcionais.
- **Alterar função** dá ao botão qualquer comando do joystick, do mouse ou do teclado, vários apertados juntos ou um depois do outro, como macro. Ele pode valer enquanto você segura, ligar e desligar, ou repetir.
- Um analógico também pode mover o mouse ou apertar W A S D ou as setas, para jogos que não aceitam controle.
- O toque que não cai num botão vai para o jogo.
- **Disposições** com nome, uma para cada jogo ou pessoa: um toque troca de uma para outra. Tudo entra no backup.

Bom saber: num portátil que já tem controles, os jogos podem tratar este como jogador 2. O modo jogo da Steam (gamescope) mostra outros programas por cima, mas até a versão 3.17.1 não entrega os toques a eles; ali o joystick precisa de uma versão mais nova, e no modo desktop não há esse limite. As letras de PlayStation e Nintendo são só desenho: o jogo continua vendo um controle de Xbox.

## No modo game do Steam

No Bazzite, no SteamOS e parecidos, o botão de teclado do Steam pode abrir o TuxKeys por cima do jogo. Escolha em **Configurações → Teclas → Teclado no modo game**. Ele é usado com o controle, como o teclado do Steam:

- o direcional ou o analógico anda;
- **A** digita (segure para acentos) e **B** fecha;
- **X** apaga, **Y** é espaço e **L2** é maiúscula;
- **R2** é enter e **L1**/**R1** movem o cursor.

Precisa do Steam com a depuração remota ligada, como o Decky Loader deixa, e do InputPlumber. O TuxKeys não liga nenhum dos dois. Sem eles, o Steam continua com o teclado dele.

## Toco na tecla e nada acontece

Rode `tuxkeys doctor`. Se aparecer *no access to /dev/uinput*, saia da sessão e entre de novo depois de instalar. O TuxKeys digita criando um teclado virtual, e o pacote só libera isso para quem está usando aquele computador. Para sugerir palavras, acompanha só o que é digitado nas próprias teclas, na memória.

Ele usa a internet para duas coisas: algumas vezes por dia pergunta ao GitHub se há versão nova (dá para desligar em Configurações, Sobre) e baixa uma voz quando você pede. Nada sobre você é enviado.

## Feito com

- **Janela e teclas:** Python 3, GTK 3, Cairo e Pango; layer-shell do Wayland ou X11 para ficar por cima sem tirar o foco.
- **Entrada:** uinput do kernel para digitar e para ser um controle; libinput, por um touchpad virtual, nos gestos.
- **Layouts:** libxkbcommon e a base XKB.
- **Serviços:** [Vosk](https://alphacephei.com/vosk/) para entender a fala; Secret Service nas contas; D-Bus e AT-SPI para conversar com o ambiente.
- **Ideia central:** o sistema vê dispositivos comuns, e os símbolos vêm da mesma base que o ambiente usa; por isso, o que a tecla mostra é o que ela digita.

Arquitetura, decisões, números e limites: **[TECNOLOGIA.md](TECNOLOGIA.md)**.

## Participar

Traduções, relatos de teste e código são bem-vindos: veja [CONTRIBUTING.md](CONTRIBUTING.md).

## Apoie
Este projeto é feito por uma pessoa só, nas horas livres, e é gratuito, sem anúncios e sem cadastro. Se ele foi útil para você, o seu apoio, de qualquer valor, ajuda a dar continuidade ao trabalho. **[Apoiar por Pix](https://ramosbiro.github.io/apoio/?lang=pt)**

Licença [GPL-3.0-or-later](LICENSE). Sem vínculo com ambientes, distribuições ou fabricantes.
