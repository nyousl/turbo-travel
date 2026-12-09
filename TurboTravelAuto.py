# -*- coding: utf-8 -*-
# Abra com:  python TurboTravelAuto.py   (ou de dois cliques em Iniciar.bat / TurboTravel.exe)
# Modo sem janela:  TurboTravel.exe --auto "C:\Pasta\The Sims 3" [--sem-backup]
import multiprocessing
import os
import sys


def run_cli(root, backup):
    from auto import detect, pipeline
    from auto.i18n import t
    files = sorted((f for p in detect.scan_install(root) for f in p.pending), key=lambda f: f.size)
    print(t("cli.files", n=len(files), root=root), flush=True)
    cfg = {"root": root, "mode": "convert", "backup": backup, "cores": max(1, (os.cpu_count() or 2) - 2),
           "files": [{"path": f.path, "size": f.size} for f in files]}
    q, ev, phase = multiprocessing.Queue(), multiprocessing.Event(), multiprocessing.Value("i", 0)
    proc = multiprocessing.Process(target=pipeline.run_worker, args=(cfg, q, ev, phase))
    proc.start()
    result = None
    while proc.is_alive() or not q.empty():
        try:
            m = q.get(timeout=0.5)
        except Exception:
            continue
        if m[0] in ("log", "status"):
            print(m[1], flush=True)
        elif m[0] in ("done", "fatal"):
            result = m
    proc.join()
    print(t("cli.end"), result, flush=True)
    return 0 if result and result[0] == "done" and not result[1].get("failed") else 1


if __name__ == "__main__":
    multiprocessing.freeze_support()
    if "--auto" in sys.argv:
        i = sys.argv.index("--auto")
        sys.exit(run_cli(sys.argv[i + 1], "--sem-backup" not in sys.argv))
    from ui.TurboTravelAuto import main
    main()
