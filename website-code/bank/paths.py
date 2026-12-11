"""The repository's layout: the one place that knows where things are.

    <repo>/
      association-documents/  the club's documents, logo/
      problem-bank/           problems/, appendix/, competitions/, miscellaneous/: what the club writes, and nothing else
                              preamble.tex, and what puts it around one file: preview.tex (a problem, a shared result),
                              paper.tex (a competition); templates/: a blank problem, shared result and competition
                              tags.yml, references.bib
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
PAPER_FILE = os.path.join(BANK_DIR, "paper.tex")                          # the preamble and the page of a paper around a competition
BANK_TEMPLATES_DIR = os.path.join(BANK_DIR, "templates")                  # problem.tex, shared-result.tex, competition.tex
BIB_FILE = os.path.join(BANK_DIR, "references.bib")
RIDDLES_DIR = os.path.join(BANK_DIR, "miscellaneous", "calendrier-mathematique")   # the riddles of the day: riddles/, texts/ (bank/riddles.py)
COMPETITIONS_DIR = os.path.join(BANK_DIR, "competitions")                 # the club's own competitions, a folder each (bank/competitions.py)
LOGO_DIR = os.path.join(REPO, "association-documents", "logo")            # logo.pdf, the seal in the papers' mastheads
SITE_DIR = os.path.join(WEBSITE, "site")
STATIC_DIR = os.path.join(SITE_DIR, "static")
BANK_DATA_DIR = os.path.join(STATIC_DIR, "bank")
RIDDLES_DATA_DIR = os.path.join(STATIC_DIR, "riddles")                    # written by the build: a riddle per file
COMPETITIONS_DATA_DIR = os.path.join(STATIC_DIR, "competitions")          # written by the build: what the Events page compiles, a .json each
BUSYTEX_DIR = os.path.join(STATIC_DIR, "busytex")
TEMPLATES_DIR = os.path.join(WEBSITE, "templates")
CACHE_DIR = os.path.join(WEBSITE, ".cache")

# The repository on GitHub (the site is served at /<its name>/; the engine's notice links to it)
GITHUB_REPO = "math-olympiad-club-ethz/math-olympiad-club-ethz"
