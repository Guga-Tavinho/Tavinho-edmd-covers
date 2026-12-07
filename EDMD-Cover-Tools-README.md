# EDMD Cover Tools 2.0

Nova versão, com interface gráfica, da ferramenta que gera os `.PAK` de capas da firmware de capas do EverDrive-MD V2.

## O que tem de novo

- **Lê as capas do cartão:** abre os `.PAK` que já estão no SD e mostra a capa de cada jogo, sem precisar de nenhuma pasta de capas. Ao gravar, essas capas são mantidas para os jogos que não ganharam capa nova (dá para desligar em Gerar .PAK).
- **Meus jogos:** lista todas as ROMs do cartão SD com a miniatura da capa, o pack (`A.PAK`…), se a capa é automática ou escolhida à mão e se o jogo já tem capa no cartão. Busca, filtros (com capa, sem capa, escolhidas à mão, capa nova, vão perder a capa do cartão) e filtro por letra.
- **Prévia no EverDrive:** simula a tela do file browser (320x224) com a pasta do jogo, o cursor no jogo e a capa já convertida (128x160, 16 cores) no lugar onde a firmware desenha (tile 24,2). A aba **Original** mostra a imagem escolhida, ou a capa gravada no cartão. Clique para ampliar e salvar como PNG. Avisa se a capa do cartão é diferente.
- **Gravar no cartão:** grava só a capa do jogo selecionado. A capa vai para o fim do `.PAK` daquele jogo e só o índice é regravado; os outros `.PAK` não são tocados.
- **Buscar capas localmente:** escolha uma pasta do computador (com subpastas); a ferramenta acha as capas dos jogos sem capa pelo nome, mostra a lista e copia as imagens para dentro dela (os arquivos originais não mudam).
- **Capas online:** busca as capas da pasta [`covers-pack`](https://github.com/Guga-Tavinho/Tavinho-edmd-covers/tree/main/covers-pack) deste repositório. “Buscar online…” abre a lista com a sugestão pelo nome do jogo, busca e prévia já convertida; “Buscar capas online” baixa de uma vez as capas de todos os jogos sem capa que têm o mesmo nome online. O cartão só muda quando você gravar. Sem a API do GitHub (limite de 60 consultas por hora), usa o espelho do jsDelivr ou a última lista salva.
- **Escolher capa…:** sugere as capas pelo nome do jogo, com busca e prévia; também aceita um arquivo de qualquer pasta (copiado para dentro da ferramenta). Também dá para deixar um jogo sem capa.
- **Ajustar recorte…:** editor de enquadramento com a prévia do Mega Drive ao vivo.
- **Gerar .PAK:** por padrão só atualiza o que mudou (capas novas, trocadas ou retiradas), pack por pack, e mostra a lista antes de gravar. A opção “Refazer todos os .PAK do zero” regrava tudo como antes e recupera o espaço deixado pelas capas trocadas. Mostra quantas capas cada pack terá (máximo 150), guarda cópia dos `.PAK` alterados e grava o relatório.
- **Relatório de jogos sem capa:** o botão “Exportar relatório de jogos sem capa”, em Meus jogos, salva um `.txt` com o nome de cada jogo sem capa, um por linha (respeitando a letra e a busca escolhidas).
- **Excluir todas as capas:** apaga todos os `.PAK` do destino (com cópia na pasta de relatório, se a opção estiver ligada), para o EverDrive ficar sem capas. Fica em “Meus jogos”, ao lado de “Buscar capas localmente” e “Buscar capas online”.
- **Instalar firmware:** consulta as [versões publicadas](https://github.com/Guga-Tavinho/Tavinho-edmd-covers/releases), mostra a firmware de capas mais recente do idioma escolhido (Português, English ou Español) e copia o `.BIN` para a raiz do cartão, conferindo byte a byte. Depois, no EverDrive, é só abrir o menu **OS Update** e escolher o arquivo. A firmware original (pasta `EDMD`) não é tocada.
- Acha o cartão do EverDrive sozinho. Português, English e Español.
- Conversões ficam em cache: depois de ver as prévias, gerar os `.PAK` é quase instantâneo.

Com “Refazer todos os .PAK do zero”, os `.PAK` gerados são **idênticos byte a byte** aos da ferramenta anterior (mesmo conversor e mesmo montador de pack), e gerar sem nenhuma capa nova reproduz os `.PAK` do cartão byte a byte. A atualização incremental grava as mesmas capas (testado: o conteúdo é igual ao de refazer do zero), mas com os dados na ordem em que foram incluídos. As escolhas manuais ficam em `cover-map.csv` (colunas `cover,rom`, o mesmo formato do CSV antigo) e os recortes em `cover-crops.json`, ambos na pasta de capas da ferramenta (`%LOCALAPPDATA%\EDMD-Cover-Tools\capas`), junto com as imagens encontradas localmente ou online.

## Arquivos

- `tools/edmd_cover_tools_gui.py` – interface.
- `tools/edmd_cover_engine.py` – biblioteca de jogos, associação, cache, leitura dos `.PAK` do cartão e geração.
- `tools/edmd_cover_tools_lang.py` – textos (PT/EN/ES).
- `tools/edmd_menu_preview.py` – simulação da tela do EverDrive.
- `tools/edmd_online.py` – lista e download das capas online.
- `tools/edmd_firmware.py` – versões da firmware no GitHub, download e cópia para o cartão.
- `tools/scimg_tool.py`, `tools/edmd_bulk_convert_covers_h160.py`, `tools/edmd_build_cover_pack*.py` – conversor e montador originais, sem mudanças.

## Rodar e compilar

```powershell
pip install -r requirements.txt
python tools\edmd_cover_tools_gui.py
powershell -ExecutionPolicy Bypass -File build.ps1   # gera dist\EDMD-Cover-Tools.exe
```

Configurações e cache ficam em `%LOCALAPPDATA%\EDMD-Cover-Tools`.

Firmware de capas e ferramenta por **Tavinho Games** – [Instagram](https://instagram.com/tavinho.games) · [YouTube](https://youtube.com/@tavinho-games)
