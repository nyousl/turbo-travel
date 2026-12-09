# -*- coding: utf-8 -*-
"""Lista dos pacotes (expansoes e kits) do The Sims 3 e como achar cada um."""

# codigo, nome, chave do registro (HKLM\SOFTWARE\WOW6432Node\Sims\<chave>)
PACKS = [
    ("BG",   "Jogo base",                         "The Sims 3"),
    ("EP01", "World Adventures",                  "The Sims 3 World Adventures"),
    ("EP02", "Ambitions",                         "The Sims 3 Ambitions"),
    ("EP03", "Late Night",                        "The Sims 3 Late Night"),
    ("EP04", "Generations",                       "The Sims 3 Generations"),
    ("EP05", "Pets",                              "The Sims 3 Pets"),
    ("EP06", "Showtime",                          "The Sims 3 Showtime"),
    ("EP07", "Supernatural",                      "The Sims 3 Supernatural"),
    ("EP08", "Seasons",                           "The Sims 3 Seasons"),
    ("EP09", "University Life",                   "The Sims 3 University Life"),
    ("EP10", "Island Paradise",                   "The Sims 3 Island Paradise"),
    ("EP11", "Into the Future",                   "The Sims 3 Into The Future"),
    ("SP01", "High-End Loft Stuff",               "The Sims 3 High-End Loft Stuff"),
    ("SP02", "Fast Lane Stuff",                   "The Sims 3 Fast Lane Stuff"),
    ("SP03", "Outdoor Living Stuff",              "The Sims 3 Outdoor Living Stuff"),
    ("SP04", "Town Life Stuff",                   "The Sims 3 Town Life Stuff"),
    ("SP05", "Master Suite Stuff",                "The Sims 3 Master Suite Stuff"),
    ("SP06", "Katy Perry Sweet Treats",           "The Sims 3 Katy Perry Sweet Treats"),
    ("SP07", "Diesel Stuff",                      "The Sims 3 Diesel Stuff"),
    ("SP08", "70s, 80s & 90s Stuff",              "The Sims 3 70s 80s & 90s Stuff"),
    ("SP09", "Movie Stuff",                       "The Sims 3 Movie Stuff"),
]

PACK_NAMES = {code: name for code, name, _ in PACKS}


def folder_aliases(code):
    """Nomes de pasta possiveis: EP2 e EP02 (Steam usa EP2, Origin usa EP02)."""
    if code == "BG":
        return []
    prefix, number = code[:2], int(code[2:])
    return ["{}{}".format(prefix, number), "{}{:02d}".format(prefix, number)]
