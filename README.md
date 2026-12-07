<p align="right">
  <strong>Português</strong> |
  <a href="./README-EN.md">English</a> |
  <a href="./README-ES.md">Español</a>
</p>

# Firmware de capas para EverDrive-MD V2

Firmware para o EverDrive-MD V2 que mostra a **capa do jogo no file browser**. Ao passar o cursor sobre uma ROM, a capa aparece ao lado da lista, como nos menus de flashcarts modernos.

Junto vem o **EDMD Cover Tools**, um programa para Windows que instala a firmware no cartão SD e coloca as capas dos seus jogos.

<h2 align="center">🎥 Demonstração em vídeo</h2>

<p align="center">
  <a href="https://www.youtube.com/watch?v=ZBZwvmXG3as&t=1s">
    <img
      src="https://i.imgur.com/IX8iTHN.jpeg"
      alt="Assistir à demonstração em vídeo"
      width="700"
    >
  </a>
</p>

<p align="center">
  Clique na imagem para assistir no YouTube.
</p>

## O que você precisa

- Um EverDrive-MD V2 com cartão SD.
- Um PC com Windows 10 ou 11 (64 bits) e internet.

## Download

- **EDMD Cover Tools:** baixe o [`EDMD-Cover-Tools.exe`](https://github.com/Guga-Tavinho/Tavinho-edmd-covers/releases/tag/Cover-Tools-2.0). Não precisa instalar, é só abrir.
- **Firmware:** o próprio EDMD Cover Tools baixa e instala. Se preferir fazer à mão, ela está nas [releases](https://github.com/Guga-Tavinho/Tavinho-edmd-covers/releases), em português (`COVERS-PTBR.BIN`), inglês (`COVERS-EN.BIN`) e espanhol (`COVERS-ES.BIN`).

Como o `.exe` não é assinado, o Windows pode mostrar o aviso do SmartScreen. Clique em **Mais informações → Executar assim mesmo**.

## Como usar

### 1. Instalar a firmware

1. Coloque o cartão SD do EverDrive no PC e abra o **EDMD Cover Tools**. Ele acha o cartão sozinho; se não achar, escolha o cartão no topo da janela.
2. Em **Instalar firmware**, escolha o idioma e clique em **Instalar no cartão**. O `.BIN` é copiado para a raiz do SD.
3. Coloque o SD no EverDrive, abra o menu **OS Update** e escolha o arquivo `.BIN`.

Só é preciso fazer isso uma vez. Para adicionar ou trocar capas depois, não é preciso atualizar a firmware de novo.

### 2. Colocar as capas

1. Em **Meus jogos**, aparecem os jogos do cartão e quais já têm capa.
2. Para buscar as capas, use uma destas opções:
   - **Buscar capas online:** baixa as capas da pasta [`covers-pack`](https://github.com/Guga-Tavinho/Tavinho-edmd-covers/tree/main/covers-pack), com mais de 800 jogos.
   - **Buscar capas localmente:** usa imagens de uma pasta do seu computador, pelo nome do jogo.
   - **Escolher capa…:** escolhe a capa de um jogo só. Em **Ajustar recorte…** dá para mudar o enquadramento.
3. Em **Gerar .PAK**, clique em **Gerar .PAK**. As capas são gravadas no cartão.
4. Coloque o SD no EverDrive e abra o file browser.

A prévia mostra como a capa vai ficar no EverDrive antes de gravar.

## Bom saber

- As capas aparecem para ROMs `.bin`.
- As capas ficam em arquivos `0.PAK` e `A.PAK` a `Z.PAK` na raiz do SD, separados pela primeira letra do nome do jogo (`0.PAK` é para nomes que começam com número).
- Cada `.PAK` guarda até **150 capas**, o que dá até **4050 capas** no total.
- Na tela, a capa tem 128x160 pixels e 16 cores. O programa faz a conversão a partir de PNG ou JPG.
- A firmware também corrige a troca de página do file browser: ao avançar ou voltar de página, o cursor vai para o primeiro jogo da página.
- O EDMD Cover Tools também pode gravar a capa de um jogo só, apagar todas as capas do cartão (com cópia de segurança) e exportar a lista de jogos sem capa.
- A firmware não altera a área de recuperação do EverDrive. Se o console não iniciar depois da atualização, ligue-o segurando **A+B+C** para voltar à firmware de recuperação.

# Créditos

Firmware de capas e ferramenta por: Tavinho Games

Siga no Instagram: **[@tavinho.games](https://instagram.com/tavinho.games)**  
Inscreva-se no canal: **[youtube.com/@tavinho-games](https://youtube.com/@tavinho-games)**
