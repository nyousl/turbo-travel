# -*- coding: utf-8 -*-
"""Conversao automatica em segundo plano (roda em um PROCESSO separado, a janela nunca trava).

Para cada arquivo:
  1. descompacta ao lado do original (X-0-converted.package, X-1-converted.package ...);
  2. confere o resultado (nenhum recurso compactado e a mesma quantidade de recursos);
  3. guarda o original no backup (opcional) e renomeia: X-0-converted -> X.package,
     X-N-converted -> X-N.package.
Se algo falhar, o original continua intacto. Tudo fica registrado em manifest.json (para restaurar).
"""
import glob
import json
import os
import re
import shutil
import sys
import time

from auto.detect import inspect_package
from auto.i18n import t

MANIFEST_NAME = "manifest.json"
CONVERTED_RE = re.compile(r"-\d+-converted\.package$", re.I)


# --------------------------- utilidades ----------------------------------
def work_dir(root):
    return os.path.join(root, "TurboTravel")


def backup_dir(root):
    return os.path.join(work_dir(root), "backup")


def manifest_path(root):
    return os.path.join(work_dir(root), MANIFEST_NAME)


def load_manifest(root):
    try:
        with open(manifest_path(root), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def save_manifest(root, entries):
    os.makedirs(work_dir(root), exist_ok=True)
    tmp = manifest_path(root) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=1, ensure_ascii=False)
    os.replace(tmp, manifest_path(root))


def partial_outputs(package_path):
    """Sobras X-N-converted.package de uma conversao interrompida."""
    stem = package_path[:-len(".package")]
    return [p for p in glob.glob(glob.escape(stem) + "-*-converted.package") if CONVERTED_RE.search(p)]


def cleanup_partial(package_path):
    for p in partial_outputs(package_path):
        try:
            os.remove(p)
        except OSError:
            pass


def _strip_drive(path):
    return os.path.splitdrive(os.path.abspath(path))[1].lstrip("\\/")


def stale_chunks(package_path, keep):
    """Pedacos X-N.package antigos que nao fazem parte do novo resultado."""
    d, base = os.path.split(package_path)
    stem = base[:-len(".package")]
    rx = re.compile(re.escape(stem) + r"-\d+\.package$", re.I)
    keep = {os.path.normcase(k) for k in keep}
    out = []
    for name in os.listdir(d):
        full = os.path.join(d, name)
        if rx.fullmatch(name) and os.path.normcase(full) not in keep:
            out.append(full)
    return out


# --------------------------- troca de arquivos ---------------------------
def swap_in(path, outputs, original_info, backup_root):
    """Verifica as saidas e troca pelo original. Retorna a entrada do manifesto.

    Se qualquer passo falhar, tudo e desfeito e o original volta para o lugar.
    """
    total_entries = 0
    for out in outputs:
        info = inspect_package(out)
        if not info.ok or info.compressed != 0:
            raise RuntimeError(t("w.bad_output", name=os.path.basename(out), why=info.error or t("w.still_compressed")))
        total_entries += info.entries
    if total_entries != original_info.entries:
        raise RuntimeError(t("w.count_mismatch", a=original_info.entries, b=total_entries))

    d, base = os.path.split(path)
    stem = base[:-len(".package")]
    targets = [path] + [os.path.join(d, "{}-{}.package".format(stem, k)) for k in range(1, len(outputs))]
    stale = stale_chunks(path, targets)

    entry = {"path": path, "extras": targets[1:], "backup": None, "stale_backups": [], "time": time.time()}
    moved_away = []          # (lugar original, onde ficou guardado)
    placed = []              # (nome -converted, destino final)

    def put_away(src, dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst):
            os.remove(dst)
        shutil.move(src, dst)
        moved_away.append((src, dst))

    try:
        for src in [path] + stale:
            if backup_root:
                put_away(src, os.path.join(backup_root, _strip_drive(src)))
            else:
                put_away(src, src + ".turbotravel-old")
        if backup_root:
            entry["backup"] = moved_away[0][1]
            entry["stale_backups"] = [[a, b] for a, b in moved_away[1:]]
        for out, target in zip(outputs, targets):
            os.replace(out, target)
            placed.append((out, target))
    except Exception:
        for out, target in reversed(placed):               # devolve os convertidos
            try:
                os.replace(target, out)
            except OSError:
                pass
        for src, dst in reversed(moved_away):              # devolve os originais
            try:
                if os.path.exists(dst) and not os.path.exists(src):
                    shutil.move(dst, src)
            except OSError:
                pass
        raise
    if not backup_root:
        for _, dst in moved_away:
            try:
                os.remove(dst)
            except OSError:
                pass
    return entry


PACK_DIR_RE = re.compile(r"^(EP|SP)0*(\d+)$", re.I)


def classify(root, path):
    """Em qual grupo da janela esta um arquivo: BG, EP01.., SP01.., OUT ou BIN (mesma regra do detect)."""
    parts = os.path.relpath(path, root).split(os.sep)
    low = [x.lower() for x in parts]
    if len(low) > 2 and low[0] == "game" and low[1] == "bin":
        return "BIN"
    name = low[-1]
    in_packs = "gamedata" in low and ("packages" in low or "deltapackages" in low)
    if in_packs and (name.startswith("full") or name.startswith("delta")):
        m = PACK_DIR_RE.match(parts[0])
        return "{}{:02d}".format(m.group(1).upper(), int(m.group(2))) if m else "BG"
    return "OUT"


def restorable(root):
    """{codigo do grupo: [entradas do manifesto com backup]} para a janela de restaurar."""
    groups = {}
    for e in load_manifest(root):
        if e.get("backup") and os.path.exists(e["backup"]):
            groups.setdefault(classify(root, e["path"]), []).append(e)
    return groups


def restore_all(root, log, packs=None):
    """Devolve os originais (apaga os descompactados). packs=None restaura tudo; senao so os grupos dados."""
    entries = load_manifest(root)
    restored, remaining = 0, []
    for entry in entries:
        wanted = packs is None or classify(root, entry["path"]) in packs
        if not entry.get("backup") or not os.path.exists(entry["backup"]):
            if entry.get("backup") is None:
                remaining.append(entry)
            continue
        if not wanted:
            remaining.append(entry)
            continue
        for p in [entry["path"]] + entry.get("extras", []):
            if os.path.exists(p):
                os.remove(p)
        shutil.move(entry["backup"], entry["path"])
        for orig, sb in entry.get("stale_backups", []):
            if os.path.exists(sb):
                shutil.move(sb, orig)
        restored += 1
        log(t("w.restored", name=os.path.basename(entry["path"])))
    save_manifest(root, remaining)
    return restored


# --------------------------- conversao de um arquivo ---------------------
SMALL_LIMIT = 150 * 1000 * 1000      # abaixo disso: varios arquivos ao mesmo tempo
MAX_PARALLEL = 6


def convert_one(path, cores, backup_root):
    """Converte e troca um arquivo (roda dentro de um processo auxiliar). Retorna ('ok'|'skip', entrada)."""
    sys.stdout = sys.stderr = open(os.devnull, "w")
    cleanup_partial(path)
    info = inspect_package(path)
    if info.is_unpacked:
        return "skip", None
    from dbpf.dbpf_converter import DBPFConverter
    try:
        converter = DBPFConverter(path[:-len(".package")], "package", cores)
        return "ok", swap_in(path, converter.output_files, info, backup_root)
    except Exception:
        cleanup_partial(path)
        raise


# --------------------------- processo de trabalho ------------------------
def run_worker(config, queue, cancel_event, phase):
    """Ponto de entrada do processo. config: root, files, cores, backup, mode ('convert'|'restore').

    phase: multiprocessing.Value('i'): 0 = convertendo (pode ser interrompido), 1 = trocando arquivos.
    """
    sys.stdout = sys.stderr = open(os.devnull, "w")

    def put(kind, *args):
        queue.put((kind,) + args)

    def log(text):
        put("log", text)

    root = config["root"]
    try:
        if config.get("mode") == "restore":
            n = restore_all(root, log, config.get("packs"))
            put("done", {"restored": n, "mode": "restore"})
            return

        from dbpf.dbpf_converter import DBPFConverter   # import aqui: o processo filho carrega so o necessario

        files = sorted(config["files"], key=lambda f: f["size"])      # menores primeiro
        backup_root = backup_dir(root) if config.get("backup") else None
        total_bytes = sum(f["size"] for f in files) or 1
        done_bytes, ok, failed = 0, [], []
        manifest = load_manifest(root)

        # --- 1) arquivos pequenos: varios ao mesmo tempo ---
        small = [f for f in files if f["size"] < SMALL_LIMIT]
        workers = max(1, min(int(config.get("cores", 2)), MAX_PARALLEL))
        if len(small) > 1 and workers > 1:
            from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
            phase.value = 1                     # trocas de arquivo em andamento: nao interromper no meio
            pending, queue_iter, finished = {}, iter(small), 0
            put("status", t("w.small_parallel", w=workers))
            with ProcessPoolExecutor(max_workers=workers) as pool:
                while True:
                    while len(pending) < workers * 2 and not cancel_event.is_set():
                        f = next(queue_iter, None)
                        if f is None:
                            break
                        pending[pool.submit(convert_one, f["path"], 1, backup_root)] = f
                    if not pending:
                        break
                    done, _ = wait(list(pending), return_when=FIRST_COMPLETED)
                    for fut in done:
                        f = pending.pop(fut)
                        name = os.path.basename(f["path"])
                        finished += 1
                        done_bytes += f["size"]
                        try:
                            kind, entry = fut.result()
                            if entry:
                                manifest.append(entry)
                                save_manifest(root, manifest)
                            ok.append(name)
                            if kind == "skip":
                                log(t("w.skip", name=name))
                        except Exception as e:      # noqa
                            failed.append((name, str(e)))
                            log(t("w.error", name=name, e=e))
                        put("status", t("w.small_progress", f=finished, n=len(small), w=workers))
                        put("progress", done_bytes / total_bytes)
            phase.value = 0
            files = [f for f in files if f["size"] >= SMALL_LIMIT]
            if cancel_event.is_set():
                files = []

        for idx, f in enumerate(files, 1):
            if cancel_event.is_set():
                break
            path, name = f["path"], os.path.basename(f["path"])
            put("file_start", idx, len(files), name, path, done_bytes / total_bytes)
            started = time.time()
            try:
                cleanup_partial(path)
                info = inspect_package(path)
                if info.is_unpacked:
                    log(t("w.skip", name=name))
                    ok.append(name)
                    done_bytes += f["size"]
                    continue
                phase.value = 0
                converter = DBPFConverter(path[:-len(".package")], "package", config["cores"],
                                          progress=lambda stage, i=idx, n=len(files), nm=name:
                                          put("stage", i, n, nm, stage))
                phase.value = 1                       # a partir daqui nao interromper
                put("stage", idx, len(files), name, "stage:check")
                entry = swap_in(path, converter.output_files, info, backup_root)
                manifest.append(entry)
                save_manifest(root, manifest)
                phase.value = 0
                ok.append(name)
                log(t("w.done", name=name, s=time.time() - started, n=1 + len(entry["extras"])))
            except Exception as e:                    # noqa - segue para o proximo arquivo
                phase.value = 0
                cleanup_partial(path)
                failed.append((name, str(e)))
                log(t("w.error", name=name, e=e))
                if isinstance(e, PermissionError):
                    log(t("w.admin_hint"))
            done_bytes += f["size"]
            put("progress", done_bytes / total_bytes)

        put("done", {"ok": len(ok), "failed": failed, "cancelled": cancel_event.is_set(), "mode": "convert"})
    except Exception as e:                            # noqa
        put("fatal", str(e))
