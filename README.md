# package_decompressor

# Turbo Travel

Ferramenta para descompactar os arquivos `.package` do The Sims 3 (jogo base, expansões e kits) de forma
automática. Ela detecta a instalação e os pacotes que você tem, converte tudo sozinha, mostra o progresso e o
tempo restante, guarda um backup dos originais e permite restaurar pacote por pacote.

## Créditos
Esta é uma **versão derivada** (fork independente, neste repositório próprio) do **Turbo Travel Software**,
criado por **simmythesim** (licença **GPL-3.0**):
- Página original do autor: https://modthesims.info/m/8442600
- Código-fonte original, publicado com o conhecimento do autor, no espelho de **OhRudi**:
  https://github.com/OhRudi/simmythesim-s-Turbo-Travel-Software

Todo o mérito do formato, do conversor e da lógica de descompactação original é do simmythesim. Este
repositório adiciona a detecção automática, a janela sem travamentos, o backup/restauração e o
descompactador nativo em C.

## Como usar

| | Código-fonte | Executável (aba Releases) |
|---|---|---|
| Como usar | `python TurboTravelAuto.py` (precisa de Python 3) | `TurboTravel.exe`, dois cliques, sem instalar nada |
| Descompactação | Python, ou a DLL em C se existir | DLL em C incluída (bem mais rápida) |

A DLL é compilada a partir de `native/refpack.c` com `native/build.bat` (Visual Studio Build Tools 2022).
Sem a DLL, a ferramenta usa a implementação em Python normalmente, só que mais lenta.

Antivírus pode apontar falso positivo em executáveis feitos com PyInstaller. O código está todo aberto aqui
para conferência.

## O que ela faz
- Procura a instalação (registro, Program Files, bibliotecas Steam, raiz dos discos).
- Lista o jogo base, as DLCs e os kits, e a pasta `Game\Bin`, com subpastas.
- Converte do menor para o maior arquivo; os pequenos em paralelo.
- Confere o resultado antes de trocar cada arquivo. Se algo falhar, o original continua intacto.
- Backup em `TurboTravel\backup` e botão **Restaurar originais...** (por pacote).
- Interface em **português, inglês e espanhol** (segue o idioma do Windows; dá para trocar na janela). Para
  adicionar outro idioma, copie `auto/locales/en.py` para `auto/locales/<codigo>.py`, traduza e inclua o código em `auto/i18n.py`.
- Modo sem janela: `TurboTravel.exe --auto "C:\Pasta\The Sims 3" [--sem-backup]`.

## Requisitos
- Windows 64 bits. Para o executável não precisa de Python nem de Visual C++.
- Espaço livre em disco (a janela calcula e avisa) e o jogo fechado durante a conversão.
- Pico de memória medido: cerca de 4,7 GB em arquivos de ~1 GB compactado, num PC com 16 GB.

## Licença
GPL-3.0, como o projeto original. Veja o arquivo `LICENSE`.
