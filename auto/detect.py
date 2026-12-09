# -*- coding: utf-8 -*-
"""Detecta as instalacoes do The Sims 3, quais pacotes (DLCs) existem e o estado de cada arquivo."""
import os
import re
import string
import struct
import winreg
from dataclasses import dataclass, field
from typing import List, Optional

from auto.i18n import t
from auto.packs import PACKS, PACK_NAMES, folder_aliases

CHUNK_RE = re.compile(r"-\d+\.package$", re.I)          # -1, -2... (pedacos gerados pela conversao)
SKIP_MARKERS = ("-converted", ".turbotravel")
DELETED_MARK = 0xFFE0                                   # recurso "apagado" no indice
UNKNOWN_SIZE = 0xFFFFFFFF
MAX_BYTES_PER_CHUNK = 1200000000                        # igual ao dbpf_parser (tamanho de cada pedaco)


@dataclass
class PackageInfo:
    path: str
    size: int = 0
    entries: int = 0
    compressed: int = 0
    uncompressed_total: int = 0
    chunks: int = 1                                      # em quantos pedacos a conversao dividiria o arquivo
    ok: bool = True
    error: str = ""

    @property
    def is_unpacked(self):
        """Nada a fazer: sem recurso compactado e sem precisar dividir em pedacos de 1,2 GB."""
        return self.ok and self.entries > 0 and self.compressed == 0 and self.chunks <= 1


@dataclass
class PackInfo:
    code: str
    name: str
    folder: str                                          # pasta do pacote (raiz do jogo para o base)
    files: List[PackageInfo] = field(default_factory=list)
    chunk_files: int = 0                                 # arquivos -1/-2... ja existentes

    @property
    def total_size(self):
        return sum(f.size for f in self.files)

    @property
    def pending(self):
        return [f for f in self.files if f.ok and not f.is_unpacked]

    @property
    def state(self):
        if not self.files:
            return t("state.none")
        if any(not f.ok for f in self.files):
            return t("state.error")
        pend = len(self.pending)
        if pend == 0:
            return t("state.done")
        if pend == len(self.files):
            return t("state.ready")
        return t("state.partial", n=pend, m=len(self.files))


# ---------------------------------------------------------------------------
# Leitura rapida do indice DBPF (so o cabecalho e o indice; nao le os dados)
# ---------------------------------------------------------------------------
def inspect_package(path) -> PackageInfo:
    info = PackageInfo(path=path)
    try:
        info.size = os.path.getsize(path)
        with open(path, "rb") as f:
            header = f.read(96)
            if len(header) < 96 or header[:4] != b"DBPF":
                info.ok, info.error = False, t("detect.not_dbpf")
                return info
            entry_count = struct.unpack_from("<I", header, 36)[0]
            index_pos = struct.unpack_from("<Q", header, 64)[0]
            info.entries = entry_count
            if entry_count == 0:
                return info
            f.seek(index_pos)
            flags = struct.unpack("<I", f.read(4))[0]
            constants = (flags & 1) + ((flags >> 1) & 1) + ((flags >> 2) & 1)
            f.seek(index_pos + 4 + 4 * constants)
            entry_size = 32 - 4 * constants
            data = f.read(entry_size * entry_count)
            if len(data) < entry_size * entry_count:
                info.ok, info.error = False, t("detect.incomplete")
                return info
            current = 0
            for pos in range(0, len(data), entry_size):
                memsize = struct.unpack_from("<I", data, pos + entry_size - 8)[0]
                comp = struct.unpack_from("<H", data, pos + entry_size - 4)[0]
                if comp != 0 and comp != DELETED_MARK:
                    info.compressed += 1
                size = 1 if memsize == UNKNOWN_SIZE else memsize
                info.uncompressed_total += size
                current += size                          # mesma regra do dbpf_parser
                if current > MAX_BYTES_PER_CHUNK:
                    info.chunks += 1
                    current = 0
    except OSError as e:
        info.ok, info.error = False, str(e)
    return info


# ---------------------------------------------------------------------------
# Instalacoes
# ---------------------------------------------------------------------------
def _is_game_root(path):
    return bool(path) and os.path.isdir(os.path.join(path, "GameData", "Shared"))


def _registry_value(root, subkey, name, view):
    try:
        with winreg.OpenKey(root, subkey, 0, winreg.KEY_READ | view) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def registry_install_dirs():
    """{codigo do pacote: pasta} a partir do registro (chave Sims\\<nome>, valor 'Install Dir')."""
    found = {}
    for code, _, key in PACKS:
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            value = _registry_value(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Sims\{}".format(key),
                                    "Install Dir", view)
            if value:
                found[code] = os.path.normpath(value)
                break
    return found


def _steam_libraries():
    libs = []
    steam = _registry_value(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath", 0)
    if not steam:
        return libs
    libs.append(os.path.normpath(steam))
    vdf = os.path.join(steam, "steamapps", "libraryfolders.vdf")
    try:
        with open(vdf, encoding="utf-8", errors="ignore") as f:
            for m in re.finditer(r'"path"\s+"([^"]+)"', f.read()):
                libs.append(os.path.normpath(m.group(1).replace("\\\\", "\\")))
    except OSError:
        pass
    return libs


def find_installs() -> List[str]:
    """Pastas que parecem uma instalacao do The Sims 3 (tem GameData\\Shared)."""
    candidates = []
    reg = registry_install_dirs()
    if "BG" in reg:
        candidates.append(reg["BG"])

    pf = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")]
    for base in filter(None, pf):
        for sub in ("EA Games", "Origin Games", "Electronic Arts"):
            candidates.append(os.path.join(base, sub, "The Sims 3"))
    for lib in _steam_libraries():
        candidates.append(os.path.join(lib, "steamapps", "common", "The Sims 3"))
    for letter in string.ascii_uppercase:
        drive = "{}:\\".format(letter)
        if not os.path.exists(drive):
            continue
        for sub in ("The Sims 3", os.path.join("Games", "The Sims 3"), os.path.join("EA Games", "The Sims 3"),
                    os.path.join("Origin Games", "The Sims 3"),
                    os.path.join("SteamLibrary", "steamapps", "common", "The Sims 3"),
                    os.path.join("Steam", "steamapps", "common", "The Sims 3")):
            candidates.append(os.path.join(drive, sub))

    result, seen = [], set()
    for c in candidates:
        c = os.path.normpath(c)
        key = os.path.normcase(os.path.realpath(c))
        if key not in seen and _is_game_root(c):
            seen.add(key)
            result.append(c)
    return result


# ---------------------------------------------------------------------------
# Pacotes (DLCs) de uma instalacao
# ---------------------------------------------------------------------------
def _convertible_files(pack_dir):
    """Full*.package e Delta*.package de GameData\\Shared\\(Packages|DeltaPackages)."""
    files, chunks = [], 0
    for sub in ("Packages", "DeltaPackages"):
        top = os.path.join(pack_dir, "GameData", "Shared", sub)
        if not os.path.isdir(top):
            continue
        for dirpath, _, names in os.walk(top):
            for name in sorted(names):
                low = name.lower()
                if not low.endswith(".package"):
                    continue
                if not (low.startswith("full") or low.startswith("delta")):
                    continue
                if any(m in low for m in SKIP_MARKERS):
                    continue
                if CHUNK_RE.search(name):
                    chunks += 1
                    continue
                files.append(os.path.join(dirpath, name))
    return files, chunks


def pack_directories(root) -> dict:
    """{codigo: pasta} dos pacotes presentes. O base e a propria raiz."""
    dirs = {}
    if _is_game_root(root):
        dirs["BG"] = root
    try:
        entries = {e.lower(): e for e in os.listdir(root)}
    except OSError:
        entries = {}
    for code, _, _ in PACKS:
        for alias in folder_aliases(code):
            real = entries.get(alias.lower())
            if real and os.path.isdir(os.path.join(root, real, "GameData")):
                dirs[code] = os.path.join(root, real)
                break
    # Pacotes que o registro aponta para fora da raiz (instalacoes antigas do Origin)
    for code, path in registry_install_dirs().items():
        if code != "BG" and code not in dirs and os.path.isdir(os.path.join(path, "GameData")):
            dirs[code] = path
    return dirs


def scan_install(root, progress=None, should_stop=None) -> List[PackInfo]:
    """Lista os pacotes encontrados com o estado de cada arquivo (le so os indices)."""
    packs = []
    dirs = pack_directories(root)
    order = [code for code, _, _ in PACKS if code in dirs]
    for code in order:
        if should_stop and should_stop():
            break
        pack = PackInfo(code, PACK_NAMES[code], dirs[code])
        paths, pack.chunk_files = _convertible_files(dirs[code])
        for p in paths:
            if progress:
                progress(t("detect.reading", name=os.path.basename(p)))
            pack.files.append(inspect_package(p))
        packs.append(pack)
    other, binpack = _other_packages(root, packs, progress, should_stop)
    for extra in (other, binpack):
        if extra.files:
            packs.append(extra)
    return packs


def _other_packages(root, packs, progress=None, should_stop=None):
    """Todo .package da instalacao que nao e Full*/Delta* (miniaturas, bibliotecas). A pasta Game/Bin vai em um grupo a parte (experimental)."""
    known = {os.path.normcase(f.path) for p in packs for f in p.files}
    other = PackInfo("OUT", "Outros .package (miniaturas, bibliotecas...)", root)
    binpack = PackInfo("BIN", "Pasta Game/Bin (com subpastas)", root)
    bin_dir = os.path.normcase(os.path.join(root, "Game", "Bin")) + os.sep
    for dirpath, dirnames, names in os.walk(root):
        if should_stop and should_stop():
            break
        dirnames[:] = [d for d in dirnames if d.lower() not in ("turbotravel", "caches")]
        for name in sorted(names):
            low = name.lower()
            full = os.path.join(dirpath, name)
            if not low.endswith(".package") or os.path.normcase(full) in known:
                continue
            if CHUNK_RE.search(name) or any(m in low for m in SKIP_MARKERS):
                other.chunk_files += 1
                continue
            if progress:
                progress(t("detect.reading", name=name))
            target = binpack if (os.path.normcase(full) + "").startswith(bin_dir) else other
            target.files.append(inspect_package(full))
    return other, binpack
