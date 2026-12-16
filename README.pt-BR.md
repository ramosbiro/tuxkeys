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
- **Touchpad ao lado das teclas**, do lado que você quiser: clique por metade, arrastar, rolar, pinça, gestos de três e quatro dedos, rodinha entre os dois cliques e oito botões que seguram uma tecla ou tocam uma macro.
- **Jogos em tela cheia.** O teclado fica por cima, com a transparência que você quiser, ou o jogo sobe e o teclado ocupa a parte de baixo.
- **Ditado por voz, sem internet**, em 31 idiomas. Baixe a voz uma vez; daí em diante, o que você fala nunca sai do computador.
- **Contas.** Logins e senhas digitados com um toque, guardados no cofre do seu sistema, nunca copiados, mostrados ou postos no backup.
- **Do seu jeito.** Doze temas, todas as cores, degradê ou foto, formatos e fontes. Um arquivo de backup traz tudo de volta.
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

Abra o **TuxKeys** pelo menu. O mesmo ícone esconde. Para um atalho ou botão do aparelho, use `tuxkeys toggle`.

## Toco na tecla e nada acontece

Rode `tuxkeys doctor`. Se aparecer *no access to /dev/uinput*, saia da sessão e entre de novo depois de instalar. O TuxKeys digita criando um teclado virtual, e o pacote só libera isso para quem está usando aquele computador. Para sugerir palavras, acompanha só o que é digitado nas próprias teclas, na memória.

Ele usa a internet para duas coisas: uma vez por dia pergunta ao GitHub se há versão nova (dá para desligar em Configurações, Sobre) e baixa uma voz quando você pede. Nada sobre você é enviado.

## Feito com

Python 3, GTK 3, Cairo e Pango na janela e nas teclas; layer-shell do Wayland ou X11 para ficar por cima sem roubar o foco; libxkbcommon e a base XKB nos layouts; uinput do kernel para digitar; libinput, por um touchpad virtual, nos gestos; [Vosk](https://alphacephei.com/vosk/) para entender a fala; Secret Service nas contas; D-Bus e AT-SPI para conversar com o ambiente.

A seguir: um controle de jogo na tela, reconhecido pelos jogos como um controle de verdade.

## Participar

Traduções, relatos de teste e código são bem-vindos: veja [CONTRIBUTING.md](CONTRIBUTING.md).

Licença [GPL-3.0-or-later](LICENSE). Sem vínculo com ambientes, distribuições ou fabricantes.
