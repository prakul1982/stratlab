# before any module starts a thread: freed memory goes back to the system instead of staying with one arena per thread (MEM-001)
import logging as _logging

from . import memguard as _memguard

_memguard.tune_malloc()
_memguard.tune_gc()
_memguard.tune_switching()

# pypdf's notes about a file it read anyway ("fontTools is required to fully parse the encoding of a CFF Type1 font…", "Multiple
# definitions in dictionary at byte … for key /Subtype") are warnings that no handler takes, so Python's last-resort handler wrote them to
# stderr, and Railway lists every stderr line as an error: since 1 Dec they were the only "errors" in production's logs (ops104). The
# filings, transcripts and decks read the same either way; pypdf's real errors still show.
_logging.getLogger("pypdf").setLevel(_logging.ERROR)
