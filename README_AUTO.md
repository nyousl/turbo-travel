# Turbo Travel

Versão automática da ferramenta. Detecta sozinha a instalação do The Sims 3 e as DLCs (kits e expansões),
descompacta os pacotes e **não trava a janela** (a conversão roda em outro processo).

## Como usar
1. Feche o jogo.
2. Dê dois cliques em `dist\TurboTravel.exe` (não precisa ter Python instalado).
   Para quem desenvolve: `Iniciar.bat` ou `python TurboTravelAuto.py`.
3. Confira a instalação e os pacotes marcados. Pacotes já descompactados aparecem como "Ja descompactado".
4. Clique em **Iniciar (automatico)**. Dá para **Cancelar** a qualquer momento: o original continua intacto.
5. **Restaurar originais...** abre uma lista dos pacotes que têm backup (jogo base, cada DLC/kit, Outros, Bin). Escolha só os que quiser voltar ao original, ou marque tudo. Precisa do backup ligado.

## O que ela faz
- Procura a instalação no registro, em Program Files, nas bibliotecas da Steam e na raiz dos discos.
- Lê só o índice de cada `.package` para saber se está compactado (rápido).
- Converte cada arquivo ao lado do original, confere (nenhum recurso compactado, mesma quantidade de
  recursos) e só então troca. Se algo falhar, volta tudo.
- Arquivos grandes viram pedaços de até 1,2 GB: `X.package`, `X-1.package`, `X-2.package`...
  (são pedaços gerados pela descompactação, não os originais renomeados).
- Backup em `<instalação>\TurboTravel\backup` e registro em `manifest.json`.

## Mudanças em relação à versão original
- Sem `bitarray` (escrita de bits em Python puro) e sem mensagens soltas no console.
- `progress` nas classes `DBPFParser` e `DBPFConverter`; pool de processos fechado corretamente.
- Código novo em `auto/` (`packs.py`, `detect.py`, `pipeline.py`) e `ui/TurboTravelAuto.py`.

## Testado
Cópia nova de 14 pacotes pequenos da instalação recém-baixada: todos os recursos idênticos ao original e
restauração igual ao original. Não foi testado ainda com arquivos de vários GB (usa bastante memória).

## Velocidade
- A descompactação do formato antigo da EA (RefPack) é feita por uma DLL em C (`native/refpack.dll`),
  cerca de 70x mais rápida que o Python. Se a DLL não carregar, a ferramenta usa o Python (mais lento).
- Arquivos pequenos (< 150 MB) são convertidos vários ao mesmo tempo; os grandes, um por vez.
- Tudo é feito do menor para o maior.
- Medido: jogo base + World Adventures em 5,7 min (antes ~11 min); resultado idêntico byte a byte.

## Como gerar de novo (quem desenvolve)
- DLL: `native/build.bat` (precisa do Visual Studio Build Tools 2022).
- `.exe`: `pip install pyinstaller` e depois
  `python -m PyInstaller --onefile --windowed --name TurboTravel --paths . --add-data "native/refpack.dll;native" --collect-submodules dbpf --collect-submodules auto --collect-submodules reader --collect-submodules ui TurboTravelAuto.py`
- Sem janela: `TurboTravel.exe --auto "F:\The Sims 3" [--sem-backup]`.
- Antivírus pode reclamar de `.exe` feito com PyInstaller (alerta falso comum).
