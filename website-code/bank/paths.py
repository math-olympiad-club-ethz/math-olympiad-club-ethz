"""Repository layout — the ONE place that knows where things are.

    <repo>/
      association-documents/  club documents (statutes, founding minutes), logo/ (the seal for documents)
      problem-bank/           problems/, appendix/, miscellaneous/, competitions/, tags.yml, preamble.tex, references.bib, work-in-progress/, inspiration/
      website-code/           build.py, bank/ (this package), templates/, tools/, tests/, site/ (the site as served)
"""
import os

WEBSITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(WEBSITE)
BANK_DIR = os.path.join(REPO, "problem-bank")
PROBLEMS_DIR = os.path.join(BANK_DIR, "problems")
APPENDIX_DIR = os.path.join(BANK_DIR, "appendix")      # shared results, cited with \appendixref{<name>}
TAGS_FILE = os.path.join(BANK_DIR, "tags.yml")
PREAMBLE_FILE = os.path.join(BANK_DIR, "preamble.tex")
BIB_FILE = os.path.join(BANK_DIR, "references.bib")
RIDDLES_DIR = os.path.join(BANK_DIR, "miscellaneous", "calendrier-mathematique")   # the riddles of the Miscellaneous corner: riddles/, texts/ (bank/riddles.py)
COMPETITIONS_DIR = os.path.join(BANK_DIR, "competitions")                 # the club's own competitions, a folder each (bank/competitions.py)
LOGO_DIR = os.path.join(REPO, "association-documents", "logo")            # logo.pdf, the seal in the papers' mastheads
SITE_DIR = os.path.join(WEBSITE, "site")
STATIC_DIR = os.path.join(SITE_DIR, "static")
BANK_DATA_DIR = os.path.join(STATIC_DIR, "bank")
RIDDLES_DATA_DIR = os.path.join(STATIC_DIR, "riddles")                    # written by the build: a riddle per file
COMPETITIONS_DATA_DIR = os.path.join(STATIC_DIR, "competitions")          # written by the build: each paper and its solutions, as PDFs
BUSYTEX_DIR = os.path.join(STATIC_DIR, "busytex")
TEMPLATES_DIR = os.path.join(WEBSITE, "templates")
CACHE_DIR = os.path.join(WEBSITE, ".cache")

# Where the repository lives on GitHub (the site is served at /<its name>/; the engine's notice links to it)
GITHUB_REPO = "math-olympiad-club-ethz/math-olympiad-club-ethz"
