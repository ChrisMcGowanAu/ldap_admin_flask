# Kid password word list

`kid_words.txt` contains 1,114 lowercase words of 3-5 letters used by
`password_utils.generate_kid_password()`.

## Source and licence

Derived from the EFF Short Wordlist 1:

- https://www.eff.org/files/2016/09/08/eff_short_wordlist_1.txt
- EFF Short Wordlist, licensed CC BY 3.0
  (https://creativecommons.org/licenses/by/3.0/)

The upstream list was designed for memorability: short words, with no two
words sharing their first three letters.

## Curation

The upstream list has 1,296 words. This copy removes 182 entries that are not
suitable for a school password handout, in these categories:

- violence and harm
- sexual or body-related terms
- insults and negative words
- religious, cultural and political terms
- brand names and technology terms
- alcohol, drugs and gambling
- medical and clinical terms

The shipped file contains only the kept words. Review this list before
deploying to a new school, and add a combination blocklist if your community
needs one.

## Entropy

With 1,114 words:

- 4 words + 3 digits + fixed `?` = about 50.4 bits
- 3 words + 3 digits + fixed `?` = about 40.3 bits (default)
- 3 words + 2 digits + fixed `?` = about 37.0 bits

The fixed suffix satisfies the symbol requirement but contributes no entropy.

Words are selected without replacement.

## Replacing the list

Replace `kid_words.txt` with one word per line (lowercase, 3-6 letters, no
duplicates) and keep at least 512 words. `password_utils` fails at import if
the file is missing or too small, so a broken list cannot silently weaken
passwords.
