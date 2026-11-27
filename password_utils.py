"""Password generation helpers.

Student passwords are four-word passphrases drawn from a school-filtered
subset of the EFF Short Wordlist 1, plus a three-digit number and a symbol.
See ``wordlists/README.md`` for the source and curation notes.

The older adjective+noun scheme is kept as ``generate_legacy_kid_password``
so existing bulk-import workflows can opt into it with ``kind="legacy"``.
"""

import math
import secrets
from pathlib import Path

try:
    import config as _config
except ModuleNotFoundError:
    _config = None

# Adjectives for the first word of kid-friendly passwords.
# No duplicates; all lowercase (will be capitalised on use).
WORDS1 = [
    "big",
    "small",
    "large",
    "little",
    "full",
    "empty",
    "good",
    "nice",
    "fine",
    "easy",
    "hard",
    "strong",
    "clean",
    "new",
    "bright",
    "wet",
    "dry",
    "fast",
    "quick",
    "early",
    "quiet",
    "happy",
    "glad",
    "kind",
    "polite",
    "brave",
    "funny",
    "serious",
    "honest",
    "black",
    "white",
    "red",
    "blue",
    "green",
    "yellow",
    "tall",
    "short",
    "long",
    "tiny",
]

# Nouns for the second word of kid-friendly passwords.
# Duplicates removed to maximise entropy; mixed case preserved as-is.
WORDS2 = [
    "River",
    "Forest",
    "Mountain",
    "Ocean",
    "Koala",
    "Wattle",
    "Sunrise",
    "Galaxy",
    "Comet",
    "Tiger",
    "Lion",
    "Elephant",
    "Dog",
    "Cat",
    "Bird",
    "Fish",
    "Bear",
    "Whale",
    "Kangaroo",
    "Wombat",
    "Platypus",
    "Echidna",
    "Quokka",
    "Wallaby",
    "Dingo",
    "Emu",
    "Zebra",
    "Giraffe",
    "Monkey",
    "Wolf",
    "Panda",
    "Hippo",
    "Deer",
    "Fox",
    "Eagle",
    "Owl",
    "Parrot",
    "Sparrow",
    "Penguin",
    "Crow",
    "Duck",
    "Pigeon",
]


WORDLIST_PATH = Path(__file__).resolve().parent / "wordlists" / "kid_words.txt"
SYMBOLS = "!@#$%&*?"


def _load_kid_words() -> tuple[str, ...]:
    """Load the curated word list, failing loudly if it is missing."""
    try:
        words = tuple(
            line.strip().lower()
            for line in WORDLIST_PATH.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    except OSError as exc:
        raise RuntimeError(
            f"Kid password word list not found at {WORDLIST_PATH}. "
            "Restore wordlists/kid_words.txt or reinstall the application."
        ) from exc

    if len(words) < 512:
        raise RuntimeError(
            f"Kid password word list at {WORDLIST_PATH} is too small "
            f"({len(words)} words); at least 512 are required."
        )
    return words


KID_WORDS = _load_kid_words()


def _config_int(name: str, default: int, minimum: int) -> int:
    if _config is None:
        return default
    raw = getattr(_config, name, default)
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"{name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise RuntimeError(f"{name} must be at least {minimum}, got {value}")
    return value


def _config_choice(name: str, default: str, allowed: set[str]) -> str:
    if _config is None:
        return default
    value = str(getattr(_config, name, default)).strip().lower()
    if value not in allowed:
        raise RuntimeError(f"{name} must be one of {sorted(allowed)}, got {value!r}")
    return value


KID_PASSWORD_STYLE = _config_choice(
    "KID_PASSWORD_STYLE", "passphrase", {"passphrase", "legacy"}
)
KID_PASSWORD_WORDS = _config_int("KID_PASSWORD_WORDS", 4, minimum=3)
KID_PASSWORD_DIGITS = _config_int("KID_PASSWORD_DIGITS", 3, minimum=1)

if KID_PASSWORD_WORDS > len(KID_WORDS):
    raise RuntimeError(
        f"KID_PASSWORD_WORDS is {KID_PASSWORD_WORDS}, but the word list only "
        f"has {len(KID_WORDS)} words."
    )


def kid_password_entropy_bits(
    n_words: int = KID_PASSWORD_WORDS,
    digits: int = KID_PASSWORD_DIGITS,
) -> float:
    """Return the entropy of the generated passphrase in bits."""
    return (
        n_words * math.log2(len(KID_WORDS))
        + digits * math.log2(10)
        + math.log2(len(SYMBOLS))
    )


def _pick_word1() -> str:
    return secrets.choice(WORDS1).capitalize()


def _pick_word2() -> str:
    # Fixed: was using random.choice() (non-cryptographic); now uses secrets.choice()
    return secrets.choice(WORDS2)


def generate_legacy_kid_password() -> str:
    """Generate the old adjective+noun+number password (~17 bits).

    Kept for existing workflows only. Prefer ``generate_kid_password``.
    """
    w1 = _pick_word1()
    w2 = _pick_word2()
    num = secrets.randbelow(99) + 1
    return f"{w1}{w2}{num:02d}?"


def generate_kid_password(
    n_words: int = KID_PASSWORD_WORDS,
    digits: int = KID_PASSWORD_DIGITS,
) -> str:
    """Generate a memorable, high-entropy passphrase for a student.

    Format: four short words, a three-digit number and a symbol, for example
    ``wombat-sunrise-acorn-fox-482!``. The default is about 53 bits of entropy,
    compared with about 17 bits for the old adjective+noun scheme.

    ``n_words=3, digits=2`` gives a shorter ~40-bit variant for systems with a
    tight length limit. All random choices use ``secrets``.
    """
    if n_words < 3:
        raise ValueError("n_words must be at least 3")
    if n_words > len(KID_WORDS):
        raise ValueError("n_words exceeds the size of the word list")
    if digits < 1:
        raise ValueError("digits must be at least 1")

    words: list[str] = []
    while len(words) < n_words:
        candidate = secrets.choice(KID_WORDS)
        if candidate not in words:
            words.append(candidate)

    words[0] = words[0].capitalize()
    number = f"{secrets.randbelow(10 ** digits):0{digits}d}"
    symbol = secrets.choice(SYMBOLS)
    return "-".join(words) + f"-{number}{symbol}"


def generate_adult_password() -> str:
    """Generate a stronger temporary password for adults/staff.

    Format: XXXX-XXXX-XXXXXX  (14 characters + 2 dashes = 16 visible chars)
    Guarantees at least one uppercase, lowercase, digit, and special character.
    """
    import string

    letters = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    digits = "23456789"
    specials = "?@#%+=_"
    alphabet = letters + digits + specials

    while True:
        raw = "".join(secrets.choice(alphabet) for _ in range(14))
        if (
            any(ch in string.ascii_uppercase for ch in raw)
            and any(ch in string.ascii_lowercase for ch in raw)
            and any(ch in digits for ch in raw)
            and any(ch in specials for ch in raw)
        ):
            return f"{raw[:4]}-{raw[4:8]}-{raw[8:12]}{raw[12:]}"


def generate_password(kind: str = "kid") -> str:
    kind = (kind or "kid").strip().lower()

    if kind in {"kid", "child", "student", "school"}:
        if KID_PASSWORD_STYLE == "legacy":
            return generate_legacy_kid_password()
        return generate_kid_password()

    if kind in {"passphrase", "words"}:
        return generate_kid_password()

    if kind in {"adult", "staff", "strong"}:
        return generate_adult_password()

    if kind == "legacy":
        return generate_legacy_kid_password()

    raise ValueError(f"Unknown password kind: {kind!r}")


def generate_username(given_name: str, family_name: str) -> str:
    """Generate a username using given name plus first letter of family name."""
    given = "".join(ch for ch in given_name.strip().lower() if ch.isalpha())
    family = "".join(ch for ch in family_name.strip().lower() if ch.isalpha())
    family_part = family[:1] if len(family) >= 2 else family
    return f"{given}{family_part}"
