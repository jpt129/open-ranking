# Proofs

- `PREREGISTRATION_2026.tsr`: RFC 3161 timestamp token over the SHA-256 of `docs/PREREGISTRATION_2026.md`,
  `6ff0dafbcde6dd571124b30f195a6858e5a00c2d567851330bcefe83971ae412`, issued by https://freetsa.org/tsr. The same hash is carried by the signed tag
  `prereg/2026-market`. Check the file with `shasum -a 256 docs/PREREGISTRATION_2026.md` and the token with
  `openssl ts -reply -in docs/proofs/PREREGISTRATION_2026.tsr -text`.
- `PREREGISTRATION_2026_CLARIFICATIONS.tsr`: RFC 3161 timestamp token over the SHA-256 of
  `docs/PREREGISTRATION_2026_CLARIFICATIONS.md`,
  `856e026d386494d491f7f2aa31dfadedbb997143171e17f14c7badf5772229bc`, issued by https://freetsa.org/tsr on
  28 Nov 2026 03:05:48 UTC. The same hash is carried by the signed tag `prereg/2026-market-clarifications`.
  The preregistration itself is unchanged.
- `issues/scw-2026-r05-sun0200-e1.tsr`: RFC 3161 timestamp token over the SHA-256 of Issue 1's edition file,
  `caef506bab387e596b26a6bde8caaa84782f04decf48c09a575a33e16adf90e8`, issued by https://freetsa.org/tsr on
  29 Nov 2026 07:00:06 UTC. The same hash is carried by the signed tag `issue/scw-2026-r05-sun0200-e1`. Copied
  by hand from the data repository; check with `openssl ts -reply -in <file> -text`.
- `issues/scw-2026-r05-tminus60-e1.tsr`: RFC 3161 timestamp token over the SHA-256 of Issue 2's edition file,
  `47a0a8ee4aa8612ca589cb47421a57bb2e54119bebeec863af6132020b6cd36e`, issued by https://freetsa.org/tsr on
  1 Dec 2026 23:00:08 UTC. The same hash is carried by the signed tag `issue/scw-2026-r05-tminus60-e1`. Copied
  by hand from the data repository; check with `openssl ts -reply -in <file> -text`.
- `open-ranking/or-2026-20261130t1100z-e1.tsr`: RFC 3161 timestamp token over the SHA-256 of the Open Ranking
  edition `or-2026-20261130t1100z-e1` (cutoff 30 Nov 2026 11:00 UTC),
  `7326156923d781a06767063de88a1231064f08fbb4306918d345257d47e53152`, issued by https://freetsa.org/tsr on
  30 Nov 2026 18:41:37 UTC. The same hash is carried by the signed tag `edition/or-2026-20261130t1100z-e1`.
  This edition lacks one result, Hawai'i 16, Sacramento State 13 (29 Nov), worth zero points to Hawai'i; a
  correction (revision 2) will follow with its own tag and token.
