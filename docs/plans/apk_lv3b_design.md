# Lv3b design: APK signature verification (v1, v2, v3, v3.1)

Written by Claude (design role, `docs/plans/apk_levels.md` section 15) on 2026-11-24, on branch `apk-lv3b` cut from `apk-levels` at `16ab13c` (Lv4a). Design only: no code, test or dependency has changed. The build runs in Claude Code with Opus (tool split of 2026-11-23, plan section 15) on its own branch cut from `apk-levels`. The build prompt is the owner's approval. A point the owner has not decided is marked **OWNER DECISION** with a recommendation. The build follows the recommendation unless its prompt says otherwise.

## 1. Problem

The App file check reads signer certificates from the v1 signature files and the APK Signing Block (Lv3d: `apk_format.signer_metadata`, `_signing_block_metadata`). It never checks a digest or a signature. The internal `signature_verification` coverage row is always `not_assessed`. The small print says "The signature is not verified, so the file's integrity and publisher are not confirmed." Two kinds of file go unreported: one whose contents were changed after signing (a repackaged app with added code), and one whose certificate was copied from another app and does not belong to the signing key.

Lv3b verifies v1 (JAR), v2, v3 and v3.1 signatures statically, in memory, inside the Lv4a worker. A provable failure is reported as Likely scam. Nothing is installed, run, extracted, written or sent.

## 2. Decision summary

Decided by the owner (O4 of 2026-11-22; the Lv3b prompt of 2026-11-24):
1. `cryptography` is added for the signature primitives only (section 9). No other dependency is added.
2. **Does not verify** gives Likely scam only when the signature structure parses cleanly and a digest or a signature provably fails. A file that is unparseable or truncated, or that uses an unsupported scheme or algorithm, is reported as **Signature scheme not supported here** and the level stays unchanged.
3. A verified signature never lowers a level and never counts as a good sign: no reassuring effect, no new positive wording, no change to the catalogue comparison. "Matches the known app" stays withheld (plan, Lv3b row).
4. The small print changes (section 10). The Lv1c pins are updated deliberately, with the old values kept as history (section 12.3).

Design decisions:
5. One new pure module, `src/shield/apps/apk_signature.py`, with one entry point `verify(data, archive, cd_start) -> SignatureResult`. It is called from `apk_format.read_open_apk` straight after the Lv3d certificate metadata and before the DEX pass. Lv3d metadata, its budgets and its outputs do not change.
6. **Safety property.** Only four explicit code paths produce "does not verify" (F1–F7 in section 7 group into: signature fails, digest differs after the signature that covers it verified, certificate key differs from the signing key, unlisted v1 entry). Every exception, unsupported value, budget stop and deadline maps to "not supported". `verify()` never raises, except `MemoryError`, which propagates so that Lv4a reports its memory outcome.
7. The schemes that decide are the ones Android 7.0 and later use (section 4.1). If the Signing Block holds v2, v3 or v3.1, those decide and v1 is not checked. v1 decides only when no such block exists.
8. A failure is the new evidence `apps.signature_invalid` (Likely). The other three outcomes appear only as the Signature check line in "What was read" (`coverage_signature_verification`). There are no new fact keys and no new Report field. Schema stays `"6"`. Frontend source is unchanged; only `apk.json` is regenerated.

**OWNER DECISION** points. Each one is referenced as OWNER DECISION ODn where it applies:

| OWNER DECISION | Decision | Recommendation (build default) |
|---|---|---|
| OD1 | Exact `cryptography` version | Newest stable release on PyPI on install day, at least 44.0, with a CPython 3.13 macOS arm64 wheel; pinned with `==` (section 9) |
| OD2 | Do verified, not supported and no signature add a reason line? | No. They appear only on the Signature check line. A Noted "verified" reason reads like a good sign. A Noted "not checked" reason would change the reasons of most existing Reports. |
| OD3 | Does a v1 failure count when a v2/v3/v3.1 block is present? | No. v1 is not checked then (Android 7.0+). v2 covers the v1 files, so a v1 defect under a valid v2 was already there at signing time. |
| OD4 | Id, category and source of the failure evidence | `apps.signature_invalid`, supporting information (no threat category, like `hash_malicious`), new record source `signature`, a priority reason |
| OD5 | A v1 entry outside `META-INF/` that the authentic manifest does not list | Does not verify. Android refuses to install such a file, and only a change after signing produces one. |
| OD6 | Signed inconsistencies that are not digest or signature failures (stripping S1/S2, digest and signature lists that differ, v3 SDK mismatch, key encodings) | Never raise the level in Lv3b. Stripping adds one sentence to the Signature check line. The rest are "not supported" with reason `malformed`. Revisit stripping after Lv7. |
| OD7 | Certificate key differs from the signing key (F3) | Does not verify. The signature fails against the certificate's key, which is how a forged certificate shows. |
| OD8 | Supported set (section 5) | As listed: RSA 1,024–8,192 bits, EC P-256/P-384/P-521, four DSA sizes, one v1 signer, no verity digests |
| OD9 | v1 block files or `MANIFEST.MF` with no `.SF` | No signature (Android treats the file as having no v1 signature). This keeps `tests/test_apk_lv1b.py:414` unchanged. |
| OD10 | `cryptography` cannot be imported | Not supported (`unsupported`), plus one stderr line at import. No import crash. |
| OD11 | Signature deadline | `SHIELD_APK_SIGNATURE_SECONDS`, default 5 s, on its own clock. Raise it to 10 s only if the measured worst case on the Mac exceeds 2.5 s. |
| OD12 | Certificate coverage copy | `COV-CRT-C/P/N` lose "The signature was not verified." (the Signature check line now states the result). `COV-SIG-N` gets new text. |
| OD13 | Level effect of "no signature" | None. Android refuses unsigned files anyway, and every existing fixture is unsigned. |

## 3. What Lv3d parses today and what Lv3b reuses

| Piece (file:line) | Today | Lv3b |
|---|---|---|
| `open_archive` (`apk_format.py:555`) | Bounded EOCD search, single disk, CD inside the file, `cd_start + cd_size == EOCD`, no trailing bytes, no ZIP64 | Precondition. Lv3b recomputes the EOCD offset with the same bounded `rfind` (it equals `cd_start + cd_size`). |
| `check_entry` (`:575`) | Duplicate names, declared total ≤ 250 MiB, ratio ≤ 200:1 above 1 MiB, methods 0/8, no encryption | Precondition for the v1 entry pass (no new bomb surface) |
| `_signing_block_metadata` (`:516`) | Footer, both size words, magic, ≤ 2 MiB, ≤ 64 pairs, v2/v3/v3.1 ids, duplicate scheme refused, reasons `malformed` / `budget` | Extract the footer location into `signing_block_range(data, cd_start)` with no behaviour change; reuse it |
| `_SigningFields`, `_signing_items`, `_signing_records` (`:445–483`) | Length-prefixed cursor; record boundary checks; values opaque | Reuse for a strict parse that keeps the values |
| `_signing_certificates` (`:486`) | Walks signers (≤ 10) and certificates (≤ 10); v3 SDK words skipped; one empty v2 tail field allowed | Same layout rules. Lv3b keeps signed data, digests, certificates, both SDK pairs, attributes, signatures and the public key. |
| `_der`, `_sequence`, `_certificate_tbs`, `DerBudget` (`:324–401`) | Strict definite-length DER, fixed depth, node and byte budgets; TBS from serial onward | Reuse for PKCS#7 SignedData and SignerInfo, the certificate SPKI (TBS field 6, `tbs[5]`), and ECDSA/DSA signature values, with its **own** `DerBudget` (same caps) |
| `signer_metadata` (`:404`) | Selects the v1 signer certificate by issuer and serial | Same selection. Lv3b also reads `digestAlgorithm`, `signedAttrs`, `signatureAlgorithm` and `signature`. |
| `dex_strings.read_member` (`dex_strings.py:98`) | Local header equals central entry, flags, method, exact size, CRC, complete deflate, from memory ranges | Extract the header checks (`:107–125`) into `local_extent(archive_bytes, info, directory_start)` with no behaviour change, then stream-hash entries with the same checks |
| `read_open_apk` member loop (`apk_format.py:604`) | Finds `META-INF/*.RSA`, `*.DSA` and `*.EC` (≤ 8, ≤ 1 MiB each, else unreadable) | Adds exact `META-INF/MANIFEST.MF` and `META-INF/*.SF` lookup |
| `evidence.coverage_rows` (`evidence.py:228`) | `signature_verification` always `not_assessed` | Built from `manifest.signature` |

Not parsed today, and added by Lv3b: digest and signature values, public keys, signed attributes, `MANIFEST.MF`, `.SF`, entry digests.

## 4. The four schemes

### 4.1 Which scheme decides

| Signing Block state | Deciding set | v1 |
|---|---|---|
| Footer valid, at least one v2 (`0x7109871a`), v3 (`0xf05368c0`) or v3.1 (`0x1b93ad61`) pair | Those block schemes | Not checked (OWNER DECISION OD3) |
| No footer (ordinary ZIP), or a valid block holding none of the three ids (padding, source stamp, channel data) | v1 | Decides |
| Footer damaged or over budget (Lv3d reason `malformed` / `budget`) | none: outcome not supported with that reason | Not used |

### 4.2 Phases and stops

- **Phase A, parse:** the whole deciding set, cheap and bounded. This covers the block (every signer of every present scheme) or, for v1, `MANIFEST.MF`, `.SF` and the PKCS#7 block.
- **Phase B, signatures:** every signer, with no content hashing yet.
- **Phase C, digests:** block content digests, or the v1 entry pass.
- A failure counts only if nothing in the deciding set was `malformed` in any phase, and no stop (budget or deadline) happened. A stop discards any failure seen before it, and the outcome is not supported with the stop's reason. An `unsupported` signer does not block a failure found in another signer.

### 4.3 v2, in order (source.android.com, APK Signature Scheme v2, verification steps)

A1. The footer checks pass (Lv3d) and the v2 pair appears once.
A2. The pair holds 1 to 10 signers. Each signer is exactly {length-prefixed signed data, length-prefixed signatures, length-prefixed public key}. Signed data is exactly {digests, certificates (1 to 10), additional attributes}, plus at most one trailing empty field (the Lv3d quirk). Digest and signature records are each {u32 algorithm id, length-prefixed value} (≤ 16 each). Attributes are {u32 id, value} (≤ 64).
B1. Choose the strongest supported algorithm among the signer's signature records (section 5): CHUNKED_SHA512 ranks above CHUNKED_SHA256, and the first in list order wins a tie. If no algorithm is supported, the signer is `unsupported`.
B2. Check the public key as SubjectPublicKeyInfo DER (our DER walker), then `load_der_public_key`. The key type must match the algorithm family, and the size or curve must be in section 5. Otherwise the signer is `malformed` or `unsupported`.
B3. Pre-check the signature value. RSA: the length equals the modulus length in bytes. ECDSA and DSA: a strict DER SEQUENCE of two positive INTEGERs. Otherwise `malformed`.
B4. Verify the signature over the signed-data bytes (the field without its length prefix). `InvalidSignature` is **F1**.
B5. The ordered algorithm-id list of the digests equals that of the signatures. Otherwise `malformed` (OWNER DECISION OD6).
B6. Parse the first certificate with `_certificate_tbs` and take its SPKI. Bytes equal to the public key field: continue. Otherwise parse both keys: different public numbers is **F3**; equal numbers, or an unparseable certificate key, is `malformed`.
B7. The digest record for the chosen algorithm exists and is 32 bytes (SHA-256) or 64 bytes (SHA-512). Otherwise `malformed`. Compare it with the content digest (below, cached per algorithm). A mismatch is **F2**.
B8. Stripping S2: a signer that verified has attribute `0xbeeff00d` (AOSP `V2SchemeConstants.STRIPPING_PROTECTION_ATTR_ID`) with u32 value 3, and the block has no v3 pair. This sets the stripped bit for v3 (a fact only, OWNER DECISION OD6).
The scheme is **verified** when every signer verified, **failed** when any signer failed, and **unchecked** otherwise.

**Content digest (CHUNKED_SHA256 / CHUNKED_SHA512),** from the same v2 page. The three sections are: [0, block start); the Central Directory [cd_start, EOCD); and the EOCD to the end of the file, with its CD-offset field (EOCD + 16, 4 bytes) replaced by the little-endian block start. Each section is split into 1,048,576-byte chunks (a chunk never spans sections; the last chunk of a section may be shorter). Chunk digest = H(`0xa5` ‖ u32le(chunk length) ‖ chunk). Top level = H(`0x5a` ‖ u32le(total chunk count) ‖ every chunk digest in file order). The digests are computed with `hashlib` over `memoryview` slices, with no copy of the upload.

### 4.4 v3, in order (source.android.com, APK Signature Scheme v3)

As v2, with this layout. Signer = {signed data, u32 minSDK, u32 maxSDK, signatures, public key}. Signed data = {digests, certificates, u32 minSDK, u32 maxSDK, additional attributes}. After B4, the inner and outer (minSDK, maxSDK) must be equal with minSDK ≤ maxSDK; otherwise `malformed`. Every signer is checked, whatever its SDK range. The proof-of-rotation attribute (`0x3ba06f8c`) is recognised and skipped: the lineage is not verified (section 14). Stripping protection for v3.1 is not read (section 14).

### 4.5 v3.1, in order

Identical to v3 under block id `0x1b93ad61` (Android 13 and later). v3 and v3.1 are both checked when present.

### 4.6 v1 (JAR signing), in order (only when it decides)

A1. Files. `META-INF/MANIFEST.MF`, and `.SF`, `.RSA`, `.DSA` and `.EC` files directly under `META-INF/`. Names are compared after upper-casing, like Lv3d's case-insensitive block regex (`apk_format.py:604`). No `.SF` at all means **no signature** (N1, N3, OWNER DECISION OD9). Two or more `.SF` files, including names that differ only in case: `unsupported` (one v1 signer only, OWNER DECISION OD8). A `.SF` without exactly one block file of the same base name, or without `MANIFEST.MF`: `malformed`.
A2. Read `MANIFEST.MF` (≤ 4 MiB), the `.SF` (≤ 4 MiB) and the block (≤ 1 MiB, the existing cap) with the strict member reader (exact size, CRC).
A3. PKCS#7 ContentInfo: `signedData` (1.2.840.113549.1.7.2) → SignedData {version, digestAlgorithms SET, encapContentInfo with `data` (1.2.840.113549.1.7.1) and **no** content (detached; content present: `unsupported`), [0] certificates (1 to 16), optional [1] CRLs (ignored), signerInfos SET with exactly one SignerInfo}. SignerInfo {version 1, issuerAndSerialNumber, digestAlgorithm, optional [0] signedAttrs, signatureAlgorithm, signature OCTET STRING, optional [1] unsignedAttrs (ignored)}. Any other shape is `malformed`; another version is `unsupported`.
A4. Parse `MANIFEST.MF` and the `.SF` by the JAR manifest rules:
- Strict UTF-8. Line ends are CR LF, LF or a lone CR. A line that starts with one space continues the previous line (the space is dropped).
- Headers are `name: value`, with names of `[A-Za-z0-9_-]`, 1 to 70 characters, compared case-insensitively.
- Blank lines separate sections. The first section is the main section; every other section starts with `Name:`.
- A duplicate `Name` or a duplicate header in one section is `malformed`. The 72-byte line limit is not enforced (Android does not enforce it either).
- **Section bytes** for a digest run from the first byte of the section's first line through the line end of the blank line that terminates it (jarsigner's "length with blank line"). At end of file without a blank line, they run through the last byte.
B1. Take the signer certificate by issuer and serial, then its SPKI. The digest and signature OIDs must be supported and consistent (section 5); otherwise `unsupported`. Key checks as in B2.
B2. The signature input is the `.SF` bytes, or the signedAttrs TLV with its first byte `0xa0` replaced by `0x31`. Pre-check the value as in B3, then verify. `InvalidSignature` is **F4**.
B3. If signedAttrs are present: exactly one `contentType` (1.2.840.113549.1.9.3) equal to `data`, and exactly one `messageDigest` (1.2.840.113549.1.9.4); otherwise `malformed`. If messageDigest ≠ digest(`.SF` bytes): **F5**.
B4. `.SF` main section. `Created-By: signtool` is `unsupported`. If an `<ALG>-Digest-Manifest-Main-Attributes` is present (the strongest present in the Android order SHA-512, SHA-384, SHA-256, SHA1), it must equal the digest of the manifest's main section, else **F6**. Then `<ALG>-Digest-Manifest`, strongest present. If it equals digest(`MANIFEST.MF`), the manifest is authentic. If it differs or is absent, check each `.SF` entry section: its name must exist in `MANIFEST.MF` (else `malformed`), it must carry a supported `<ALG>-Digest` (else `unsupported`), and that digest must equal the digest of the manifest section bytes (else **F6**).
B5. Stripping S1: the `.SF` main attribute `X-Android-APK-Signed` lists 2 or 3 (comma-separated, trimmed, integers). This sets the stripped bit for v2 or v3 (a fact only). A block scheme is absent by construction here.
C1. The entry pass, in central-directory order. For every non-directory entry whose name does not start with `META-INF/`:
- It needs a section with that exact name in `MANIFEST.MF` **and** in the `.SF`; otherwise **F7** (unlisted, OWNER DECISION OD5).
- The manifest section's strongest supported `<ALG>-Digest` (SHA-512, SHA-384, SHA-256, `SHA1-Digest`) is used. If it has none, `unsupported`.
- The entry is streamed through `local_extent` plus a bounded inflater (exact size, CRC, complete stream). A read error is `malformed`.
- A digest mismatch is **F7**.
Manifest sections for names that are not in the ZIP are ignored (as Android does).
The scheme is verified when B1–B4 and C1 all pass.

### 4.7 Combining into one outcome

Outcome precedence: any failed scheme → **does not verify**; else any verified scheme → **verified**; else signature data present → **not supported**; else **no signature**. Coverage status: `complete` when every scheme in the deciding set reached verified or failed; `partial` when some scheme was unchecked (with reason) or for not supported; `not_assessed` for no signature. Reason precedence across unchecked schemes: deadline, then budget, then malformed, then unsupported.

## 5. Algorithms and key types

APK Signing Block signature algorithm ids:

| Id | Algorithm | Content digest | Lv3b |
|---|---|---|---|
| 0x0101 | RSASSA-PSS, SHA2-256, MGF1 SHA2-256, 32-byte salt | CHUNKED_SHA256 | verified |
| 0x0102 | RSASSA-PSS, SHA2-512, MGF1 SHA2-512, 64-byte salt | CHUNKED_SHA512 | verified |
| 0x0103 | RSASSA-PKCS1-v1_5, SHA2-256 | CHUNKED_SHA256 | verified |
| 0x0104 | RSASSA-PKCS1-v1_5, SHA2-512 | CHUNKED_SHA512 | verified |
| 0x0201 | ECDSA, SHA2-256 (DER signature) | CHUNKED_SHA256 | verified |
| 0x0202 | ECDSA, SHA2-512 (DER signature) | CHUNKED_SHA512 | verified |
| 0x0301 | DSA, SHA2-256 (DER signature) | CHUNKED_SHA256 | verified |
| 0x0421, 0x0423, 0x0425 | RSA / ECDSA / DSA over the VERITY_CHUNKED_SHA256 digest | verity tree | skipped when choosing. A signer with only these is `unsupported`. |
| any other id | unknown | – | skipped when choosing |

v1 (PKCS#7): the digestAlgorithm is SHA-1 (1.3.14.3.2.26), SHA-256, SHA-384 or SHA-512 (2.16.840.1.101.3.4.2.1/.2/.3), with NULL or absent parameters. The signatureAlgorithm is one of the following, and an OID that embeds a digest must name the same digest as digestAlgorithm, else `unsupported`:
- RSA PKCS#1 v1.5: rsaEncryption 1.2.840.113549.1.1.1, or sha1/sha256/sha384/sha512WithRSAEncryption …1.5/.11/.12/.13.
- ECDSA: id-ecPublicKey 1.2.840.10045.2.1, or ecdsa-with-SHA1/256/384/512 1.2.840.10045.4.1/4.3.2/4.3.3/4.3.4.
- DSA: id-dsa 1.2.840.10040.4.1, dsa-with-sha1 1.2.840.10040.4.3 or dsa-with-sha256 2.16.840.1.101.3.4.3.2.

Unsupported in v1: RSA-PSS (1.2.840.113549.1.1.10), SHA-224, MD5 and anything else. JAR digest attributes: `SHA-512-Digest`, `SHA-384-Digest`, `SHA-256-Digest`, `SHA1-Digest` and their `-Manifest` / `-Manifest-Main-Attributes` forms. Any other spelling is treated as absent.

Keys (OWNER DECISION OD8). Each must match its algorithm family (an RSA id with an EC key is `unsupported`, never a failure):

| Key | Accepted | Outside |
|---|---|---|
| RSA (1.2.840.113549.1.1.1) | modulus 1,024–8,192 bits; odd exponent 3 ≤ e < 2^64 | `unsupported` |
| EC (1.2.840.10045.2.1), named curve | P-256 (1.2.840.10045.3.1.7), P-384 (1.3.132.0.34), P-521 (1.3.132.0.35) | `unsupported`. Explicit parameters, an invalid point, or a key that does not parse: `malformed`. |
| DSA (1.2.840.10040.4.1) | (p, q) bits (1024, 160), (2048, 224), (2048, 256), (3072, 256) | `unsupported` |

Every unsupported id, OID, key or size leaves that signer unchecked with reason `unsupported`. It never counts as a failure, and the level stays unchanged unless another signer provably fails.

## 6. Outcome table

| Outcome | When | Level effect | Reason line (Why, top three) | Signature check line (`coverage_signature_verification`) | Other Report fields | Tests |
|---|---|---|---|---|---|---|
| **Verified** | the deciding set has a verified scheme, no failure, no stop | none (OWNER DECISION OD2) | none: no reason line is added (OWNER DECISION OD2) | `COV-SIG-V`, plus `COV-SIG-X` if a block scheme was unchecked, plus `COV-SIG-S1`/`-S2` if stripped; status `ok` | `signer.why` = `CRT-NOTE-V`; `coverage_certificate` = `COV-CRT-*`; `details.note` = `NOTE-3B` | B1, B2, B3, B4, B14, B18 |
| **Does not verify** | nothing in the deciding set `malformed`, no stop (section 4.2), at least one of F1–F7 | raised to at least Likely scam (`signal(..., strong=True)`) | `EV-SIG-T`, always the first reason | `COV-SIG-F`, status `ok` | evidence `apps.signature_invalid` (effect danger, tag "APK warning", source `EV-SIG-SRC`, detail `EV-SIG-D`); `signer.why` = `CRT-NOTE-F`; category facts as usual (`category_none` when it is the only raising record); Likely scam advice | B5, B6, B7, B8, B9, B13, B19, B21, B22 |
| **Signature scheme not supported here** | signature data present, nothing verified or failed, or a stop | none | none: no reason line is added (OWNER DECISION OD2) | `COV-SIG-U` with the reason phrase; status `ok` | `signer.why` = `CERTIFICATE_NOTE` (unchanged) | B10, B11, B15, B16, B17 |
| **No signature** | no `.SF` and no v2/v3/v3.1 pair (N1–N3) | none (OWNER DECISION OD13) | none: no reason line is added (OWNER DECISION OD2) | `COV-SIG-N`; status `skipped` | `signer.why` = `CERTIFICATE_NOTE` (unchanged) | B12 |

Every outcome keeps schema `"6"`, the same fact keys and the same fact order. `details.note` is `NOTE-3B` on every App file Report, readable or not. No outcome adds an effect `reassuring`.

Internal records (never serialised beyond the existing Evidence fields):
- `SignatureResult` (frozen dataclass in `apk_signature.py`): `outcome`, `status`, `reason` (`malformed` | `unsupported` | `budget` | `deadline` | None), integer bitmasks `schemes_failed`, `schemes_verified`, `schemes_unchecked`, `schemes_stripped` (v1 = 1, v2 = 2, v3 = 4, v3.1 = 8), `signers_checked`, and an internal `failure` kind (`signature` | `digest` | `key` | `unlisted` | None) that is used by tests and the worklog only.
- Coverage row `signature_verification`: status and reason as in section 4.7. The counts are the five integers, with keys `schemes_failed`, `schemes_stripped`, `schemes_unchecked`, `schemes_verified`, `signers_checked`. "No signature" keeps `counts == ()`.
- The `apps.signature_invalid` record: tier `likely`, category None, source `signature`, scope `unknown`, coverage = the row status, counts `()`.

## 7. Failure rules

**Provably failed: does not verify (Likely scam).** Each case requires that nothing in the deciding set was `malformed` and that no stop happened (section 4.2).

| Rule | Case | Example |
|---|---|---|
| F1 | Block signature over signed data fails (well-formed value, supported key) | a flipped signature byte, or a digest record edited inside signed data |
| F2 | Block content digest differs after the signer's signature verified | one byte changed in an entry, a local header, the Central Directory or the EOCD comment; bytes inserted before the block |
| F3 | Record public key and first certificate key both parse and have different numbers (OWNER DECISION OD7) | a certificate copied from a known app, with the signature made by another key |
| F4 | v1 signature over the `.SF` or the signed attributes fails | a flipped byte in the `.SF` or in the PKCS#7 signature |
| F5 | v1 `messageDigest` ≠ digest(`.SF`) after F4 passed | the `.SF` edited after signing, with signed attributes in use |
| F6 | v1 main-attributes digest differs, or both the whole-manifest digest and a per-section digest differ | `MANIFEST.MF` edited after signing |
| F7 | v1 entry digest differs, or a non-`META-INF/` entry has no section in `MANIFEST.MF` or the `.SF` (OWNER DECISION OD5) | `classes.dex` replaced; `classes2.dex` added after signing |

**Not supported: Signature scheme not supported here (level unchanged).**

| Rule | Case | Reason |
|---|---|---|
| U1 | Truncated or inconsistent Signing Block: size words differ, a field runs past its parent, an empty signer list, trailing bytes in a record | `malformed` |
| U2 | Over a Lv3d block budget or a new per-signer cap (section 8) | `budget` |
| U3 | Damaged footer magic with matching size words; v1 not used | `malformed` |
| U4 | No supported algorithm in a signer (verity only, unknown ids) | `unsupported` |
| U5 | Public key not SPKI DER, or an invalid point or modulus: `malformed`. Type does not match the family, or size or curve outside section 5: `unsupported`. The Lv3d fixtures (key `b'not a public key'`) fall here. | as stated |
| U6 | Signature value malformed: RSA length ≠ modulus length; ECDSA or DSA value not strict DER | `malformed` |
| U7 | Signed inconsistency (OWNER DECISION OD6): digest list ≠ signature list, no digest record or a wrong digest length for the chosen id, v3 inner SDK ≠ outer SDK or min > max, key bytes differ but numbers are equal, certificate unparseable | `malformed` |
| U8 | v1 structure: a `.SF` without exactly one matching block file, a `.SF` without `MANIFEST.MF`, bad UTF-8, bad header or continuation, duplicate `Name`, a section without `Name`, PKCS#7 not as in 4.6 A3 | `malformed` |
| U9 | v1 outside the supported set: two or more `.SF`, encapsulated content, SignerInfo version ≠ 1, unsupported or inconsistent OID, `Created-By: signtool`, a needed section without a supported digest attribute | `unsupported` |
| U10 | v1 entry read: local header ≠ central entry, incomplete deflate, size or CRC mismatch | `malformed` |
| U11 | Any budget of section 8; a failure seen before the stop is discarded | `budget` |
| U12 | Deadline; a failure seen before the stop is discarded | `deadline` |
| U13 | `cryptography` not importable (OWNER DECISION OD10) | `unsupported` |
| U14 | Any other exception inside `verify()` (except `MemoryError`, which propagates) | `malformed` |

**No signature (level unchanged):**
- **N1:** no `META-INF/*.SF` and no Signing Block footer.
- **N2:** a valid block with no v2/v3/v3.1 pair, and no `.SF`.
- **N3:** `.RSA`/`.DSA`/`.EC` files or `MANIFEST.MF` with no `.SF` (OWNER DECISION OD9). The Lv1b corpus cases C11 and C12 fall here.

**Precedence:**
- **P1:** a block scheme is present, so v1 is not checked, even if v1 is broken (OWNER DECISION OD3).
- **P2:** any block scheme failure means does not verify, even if another scheme verifies. For example, v2 fails and v3 verifies: Android 7.0–8.1 use v2.
- **P3:** v1 and v2 certificates differ and both are readable: not a failure and no extra copy. The existing signer fact already lists each fingerprint with its schemes (Lv3d). v2 and v3 certificates may differ legitimately after key rotation.
- **P4:** v3 verifies and v2 is unsupported: verified, `partial`, `COV-SIG-X`.

**Rollback and stripping.** Rollback here means a newer scheme was removed, so that an older scheme decides. These cases are a fact only (OWNER DECISION OD6), shown only when the outcome is verified:
- **S1:** v1 decides, its `.SF` signature verified, and `X-Android-APK-Signed` lists 2 or 3 (documented on the source.android.com v2 page).
- **S2:** a verified v2 signer carries `0xbeeff00d` with value 3, and the block has no v3 pair.

In both cases the bit is set in `schemes_stripped`, and `COV-SIG-S1` (one scheme) or `COV-SIG-S2` (two schemes) is appended.

## 8. Limits and budgets

| Budget | Value | When exceeded |
|---|---:|---|
| Signing Block, pairs, signers per scheme, certificates per signer | 2 MiB, 64, 10, 10 (Lv3d, unchanged) | `budget` (as Lv3d) |
| Signature records / digest records per signer | 16 / 16 | `budget` |
| Additional attributes per signer | 64 | `budget` |
| Signature verifications per file | 32 | `budget` |
| Content digests | at most two algorithms (SHA-256, SHA-512), each computed once over the upload (≤ 100 MiB) in 1 MiB chunks | n/a |
| v1 `MANIFEST.MF`, the `.SF` | 4 MiB each | `budget` |
| v1 block file | 1 MiB (existing `MAX_SIGNATURE`; larger is already unreadable) | unchanged |
| v1 manifest sections / headers per section / logical line | 10,001 / 64 / 64 KiB | `budget` |
| v1 bytes inflated for entry digests | 250 MiB actually produced (`MAX_TOTAL`) | `budget` |
| v1 inflate step | 64 KiB of output per call (`dex_strings.BLOCK`) | n/a |
| DER for PKCS#7, certificates, SPKI and signature values | its own `DerBudget`: 8,192 nodes, 16 MiB visited (Lv3d caps) | `budget` |
| RSA, EC and DSA parameters | section 5 | `unsupported` |
| Deadline | `SHIELD_APK_SIGNATURE_SECONDS`, default 5 s, own clock (OWNER DECISION OD11). Same parsing as `SHIELD_APK_DEX_WALK_SECONDS` (finite positive, otherwise the default). Checked between chunks, between entries, every 1 MiB inside an entry, and between verifications. | `deadline` |

**Decompression bombs.** `check_entry` has already bounded the declared sizes, the ratio and the methods. The inflater uses `max_length`. Output beyond an entry's declared size stops the read (`malformed`). Total actual output is capped. No `zipfile` extraction is used, and nothing is written.

**Time.** Estimated worst case on the M2 is under 2 s: SHA-256 and SHA-512 over 100 MiB, or a v1 pass inflating and hashing 250 MiB. The build measures it (section 13). Worst-case sum inside the Lv4a 60 s timeout: 5 s signature + 15 s DEX walk + 30 s content + parsing.

**Memory.** Streaming with ~1 MiB of buffers, plus at most 8 MiB of manifest text and 10,001 sections. Importing `cryptography` adds roughly 10–20 MiB per worker, well under the 1,536 MiB watchdog.

**Placement.** `verify()` runs inside the Lv4a worker as part of `check_apk`, before the DEX pass. The worker module boundary (`tests/test_apk_lv4a.py` test 7) is unchanged.

## 9. The `cryptography` dependency

- **Version (OWNER DECISION OD1):** pinned with `==`. Recommended: the newest stable release on PyPI on the day the owner installs it, at least 44.0, with a CPython 3.13 macOS arm64 (abi3) wheel. Not a pre-release.
- **Install (owner, network):** `.venv/bin/pip install 'cryptography==X.Y.Z'`. The build records pip's "Successfully installed …" line.
- **`requirements.txt`:** add exactly the lines for `cryptography` and the packages pip installed with it (on CPython, expected `cffi` and `pycparser`; take whatever pip names). Pin them `==` with versions from `pip freeze`, in the file's existing order. Do **not** run a blind refreeze. The `.venv` holds packages that are not in `requirements.txt` (for example asn1crypto, gradio, lxml, pytest), and a full `pip freeze` would add them. The build shows the diff, and it must contain only those lines.
- **`pyproject.toml`:** add `"cryptography==X.Y.Z",   # shield/apps/apk_signature.py: Lv3b signature verification only (O4)`. Transitive packages are not listed (they are not direct imports). `requirements-finetune.txt`, `requirements-translate.txt` and `requirements-dev.txt` are unchanged.
- **Production calls, all in `src/shield/apps/apk_signature.py` (AST-checked allowlist, B27):**
  - `serialization.load_der_public_key`.
  - `RSAPublicKey.verify(signature, data, padding.PKCS1v15() | padding.PSS(mgf=padding.MGF1(h), salt_length=n), h)`.
  - `EllipticCurvePublicKey.verify(signature, data, ec.ECDSA(h))` and `DSAPublicKey.verify(signature, data, h)`.
  - `.public_numbers()`, `.key_size` and `.curve.name`, plus `isinstance` against `rsa.RSAPublicKey`, `ec.EllipticCurvePublicKey` and `dsa.DSAPublicKey`.
  - `hashes.SHA1`, `SHA256`, `SHA384` and `SHA512`, passed to `verify` only.
  - `cryptography.exceptions.InvalidSignature` and `UnsupportedAlgorithm`.
- **Content, chunk, manifest and `.SF` digests** use `hashlib` (standard library).
- **Not used:** x509, PKCS#7 or CMS loaders, PEM, private keys, key generation, encryption, randomness, `Prehashed`, OpenSSL bindings. asn1crypto (installed, but not a declared dependency) is not used anywhere.
- **Test-only calls (`tests/apk_signing.py`):** `rsa`/`ec`/`dsa` key generation, `private_key.sign`, and `public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)`. Keys live in memory per pytest session, are never written, and are never committed.
- **Import (OWNER DECISION OD10):** at module top, inside `try/except ImportError`. If the import fails, `CRYPTO = None`, one stderr line at import names the package, and every signer is `unsupported` (U13). The tests import `cryptography` unconditionally, so a missing install fails them loudly.

## 10. Copy changes

Formal English and no contractions. Counted with Python `len()` on 2026-11-24. Every string passes the Lv1c `BANNED` pattern (`tests/test_apk_lv1c.py`) and the e2e "unsupported claim" pattern (`frontend/e2e/apps.mjs:229`). `{schemes}` is built from the bitmasks as the names `v1`, `v2`, `v3` and `v3.1`, in that order, joined by `apk_summary._join` (for example "v2, v3 and v3.1").

| Id | Constant | Where | Text | Chars |
|---|---|---|---|---:|
| `NOTE-3B` | `apk.LIMITATION` | `details.note`, every App file Report | This check reads the file in memory. It does not install or run the app. It reads the declared manifest, signer-certificate details, the supported default resource text, supported bundled text files and the list of native libraries. In code files (DEX) it reads the string tables, the class and method lists, and the instructions that call methods or load text, within fixed limits; no instruction is run. Other instructions, native library contents, images and content loaded while the app runs are not read. For an app bundle, only the main app is read. It checks the v1, v2, v3 and v3.1 signatures where it supports their format and algorithms. A signature that verifies shows only that the signed contents are unchanged, not who published the app. Permissions and text matches do not establish how the app behaves. This check cannot establish ownership, lending authorisation or the absence of harmful behaviour. | 916 (was 808) |
| `EV-SIG-T` | `apk.SIGNATURE_TITLE` | Evidence title and the first reason (the "Why" line) | The signature does not verify: the file was changed after it was signed, or the signature is forged. | 100 |
| `EV-SIG-D` | `apk.SIGNATURE_DETAIL` | Evidence detail (Why) | A digest or signature in the file fails its check against the file's contents or certificate. The check cannot tell who changed the file or why. | 144 |
| `EV-SIG-SRC` | `apk.SIGNATURE_SOURCE` | Evidence source; `evidence.SHOWN_SOURCES` maps it to `signature` | APK signature check | 19 |
| `CRT-NOTE-V` | `apk.CERTIFICATE_NOTE_VERIFIED` | `signer` fact `why`, verified | Certificate metadata was read from the v1 signature files and the APK Signing Block. The signature verifies, but a certificate does not identify the publisher. | 159 |
| `CRT-NOTE-F` | `apk.CERTIFICATE_NOTE_FAILED` | `signer` fact `why`, does not verify | Certificate metadata was read from the v1 signature files and the APK Signing Block. The signature does not verify. | 115 |
| `COV-SIG-V` | `apk_summary.COV_SIG_V` | Signature check, verified | Verified ({schemes}). The signed contents are unchanged. This does not identify the publisher. | 94 / 87 |
| `COV-SIG-X` | `apk_summary.COV_SIG_X` | appended when a block scheme was unchecked | Not checked here: {schemes}. | 28 / 21 |
| `COV-SIG-S1` | `apk_summary.COV_SIG_S1` | appended, one stripped scheme | The signature also states that the file was signed with {schemes}, but that signature is missing. Recent Android versions refuse to install such a file. | 152 / 145 |
| `COV-SIG-S2` | `apk_summary.COV_SIG_S2` | appended, two stripped schemes | The signature also states that the file was signed with {schemes}, but those signatures are missing. Recent Android versions refuse to install such a file. | 155 / 148 |
| `COV-SIG-F` | `apk_summary.COV_SIG_F` | Signature check, does not verify | Does not verify ({schemes}). The file was changed after it was signed, or the signature is forged. | 98 / 91 |
| `COV-SIG-U` | `apk_summary.COV_SIG_U` | Signature check, not supported; `{reason}` from `REASONS` | Signature scheme not supported here: {reason}. The file's integrity and publisher are not confirmed. | 100 / 128 |
| `COV-SIG-N` | `apk_summary.COV_SIG_N` (text replaced; was "Not performed. The file's integrity and publisher are not confirmed.") | Signature check, no signature | No complete signature was found, so the file's integrity and publisher are not confirmed. | 89 |
| `RSN-UNSUPPORTED` | `apk_summary.REASONS['unsupported']` | reason phrase | its format, key or algorithm is outside the supported set | 57 |
| `COV-CRT-C` | `apk_summary.COV_CRT_C` (was "Read: {n} signer certificates. The signature was not verified.") | Signer certificates, complete | Read: {n} signer certificates. | 30 / 28 |
| `COV-CRT-P` | `apk_summary.COV_CRT_P` (was "Read in part: {reason}. The signature was not verified.") | Signer certificates, partial | Read in part: {reason}. | 23 / 51 |
| `COV-CRT-N` | `apk_summary.COV_CRT_N` (was "No readable signer certificate was found. The signature was not verified.") | Signer certificates, not assessed | No readable signer certificate was found. | 41 |

- **The replaced note sentence** (87 characters): "The signature is not verified, so the file's integrity and publisher are not confirmed." The new sentences are 195 characters. Nothing else in the 808-character note changes.
- **Unchanged:** the label `COV-L-SIG` "Signature check". `CERTIFICATE_NOTE` (123 characters; still true for not supported and no signature). The `signer_comparison` values. The `debug_certificate` copy. The withheld "Matches the known app".
- **Longest Signature check value:** `COV-SIG-V` + `COV-SIG-X` = 122 characters; `COV-SIG-U` with `RSN-UNSUPPORTED` = 149 characters.
- **Neutral `why` is not rendered** (`FactRows.tsx:20`), so `CRT-NOTE-*` changes are visible only in the JSON.

## 11. Where the code goes

- **New `src/shield/apps/apk_signature.py`:** constants (block ids, the algorithm table, OIDs, budgets, the deadline variable), `SignatureResult`, `verify()`, private parsers (block signers, v1 files, PKCS#7 signer, JAR manifest), the content digest and the entry digests. It imports `hashlib`, `struct`, `zlib`, `os`, `math`, `time.monotonic`, `dataclasses`, `typing`, `shield.apps.apk_format` (helpers and caps) and `shield.apps.dex_strings` (`local_extent`, `BLOCK`), plus `cryptography`.
- **`apk_format.py`:**
  - `Manifest.signature: object = None`.
  - Extract `signing_block_range()`, with no behaviour change.
  - In `read_open_apk`, after `manifest.debug_signer`, add `from shield.apps.apk_signature import verify` (a local import, the existing pattern at `:646`) and `manifest.signature = verify(data, archive, cd_start)`.
  - The module docstring's "No archive signatures or contents are verified." is updated.
- **`dex_strings.py`:** extract `local_extent()` from `read_member`, with no behaviour change.
- **`evidence.py`:**
  - `Source` gains `signature`, and `SOURCE_PART['signature'] = 'signature_verification'`.
  - `_SOURCES_BY_KEY['signature'] = ('signature_invalid',)`, and `SHOWN_SOURCES['APK signature check'] = 'signature'`.
  - The `CoverageRow` reasons gain `unsupported`.
  - `coverage_rows` builds the signature row from `getattr(manifest, 'signature', None)` (None gives `not_assessed`).
- **`threat_labels.py`:** `signature_invalid` joins `_SUPPORTING` (OWNER DECISION OD4); the assert 67 → 68.
- **`apk.py`:**
  - The `NOTE-3B` and `EV-SIG-*` / `CRT-NOTE-*` constants.
  - The `signer` fact `why` by outcome.
  - When `manifest.signature.outcome == 'does_not_verify'`: `signal('signature_invalid', SIGNATURE_TITLE, SIGNATURE_DETAIL, strong=True, source=SIGNATURE_SOURCE)`, immediately before the catalogue comparison (`apk.py:445`), so it precedes `signer_mismatch`.
  - `'apps.signature_invalid'` joins `PRIORITY_IDS`.
  - The literal stays in `apk.py`, so the Lv1b L2 literal scan finds it.
- **`apk_summary.py`:** the constants of section 10, and the `signature_verification` branch of `coverage_value` (outcome from the counts: failed, then verified, then not supported; `not_assessed` gives `COV-SIG-N`).
- **Interplay, with no extra code:**
  - Answers raise from the raised level: `loan_answer` becomes strong.
  - A file with no DEX stays Likely scam, with the no-code record as Noted.
  - The protected-code rule does not apply, because the level is not No warning signs.
  - A bundle verifies its base APK only. The outer container is not signed, and split APKs are not read.
  - An unreadable file (`_failed`) shows no signature result.
- **`requirements.txt` and `pyproject.toml`:** as in section 9.
- **`frontend/src/lib/__fixtures__/apk.json`:** regenerated with `frontend/scripts/dump_apk_fixture.py` (the script is unchanged). No other frontend file changes.
- **Docs:**
  - `docs/apk_checks.md`: a Lv3b section, the limits rows, the dependency, and a rewrite of "Cryptographic APK signature verification is reserved for Lv3b" and of the Scope differences paragraph.
  - `docs/plans/apk_levels.md`: rule 4 (installed list), 3.1 (supporting list), 3.2 (source list), and the section 14 row.
  - `docs/plans/apk_lv1b_design.md`: a Table A row for the new id.
  - `docs/plans/apk_lv1c_copy.md`: one line pointing to section 10 here for the superseded strings.
  - The worklog entry and its STATE block.

## 12. Tests

### 12.1 Fixtures (fake keys only)

- **`tests/apk_signing.py`** is a test-only signer, written from the specifications. It must **not** import `apk_signature` (an independent implementation, so that a shared bug cannot pass), and it reuses the Lv3d test helpers `prefix`, `pair`, `signing_block` and `with_block`.
- **Keys:** RSA 2048 and 1024, EC P-256 and P-384, and DSA 2048/256 are generated once per session (`functools.cache`). Private keys are never written.
- **Certificates** are built with the existing DER helpers: subject and issuer CN "Synthetic Release Test" (never "Android Debug", except in a debug test) and self-signed with the same key.
- **Base APKs** come from `test_apk.archive()`.
- **Builders:**
  - `sign_v1(data, key, cert, digest, signed_attributes, sf_header)` rebuilds the ZIP in memory with `META-INF/MANIFEST.MF`, `CERT.SF` and `CERT.RSA|EC|DSA`.
  - `sign_block(data, schemes, signers, attributes, sdk)` inserts a real v2/v3/v3.1 block before the CD and patches the EOCD offset.
  - For v1 together with a block, v1 is applied first (as apksigner does).
  - `tamper(data, offset)` flips one byte.
- **No real APK and no file from `data/demo_apks/`** is used in a test.

### 12.2 New tests: `tests/test_apk_lv3b.py`, appended to the section 12 gate list

| Test | Rules | Checks |
|---|---|---|
| B1 `test_v2_rsa_pkcs1_verifies` | 4.3 | outcome verified, row `complete`, `COV-SIG-V` "(v2)", level No warning signs, no new evidence, `signer.why` = `CRT-NOTE-V`, the signer fact lists the fingerprint "(v2)" |
| B2 `test_each_block_algorithm_verifies[0x0101…0x0301]` | 5 | every supported id verifies; the strongest is chosen when several are present |
| B3 `test_v3_and_v31_verify_and_name_schemes` | 4.4, 4.5 | v3 alone, v3.1 with v3, v2 + v3 + v3.1 gives "(v2, v3 and v3.1)"; SDK ranges respected |
| B4 `test_v1_verifies[rsa-sha256, rsa-sha256-attrs, ec-sha256, dsa-sha1, rsa-sha1-manifest-sections]` | 4.6 | v1 verifies through both the whole-manifest and the per-section paths |
| B5 `test_block_digest_failure[entry, local_header, central_directory, eocd_comment]` | F2 | does not verify, Likely scam, `apps.signature_invalid` is the first reason, `category_none`, `COV-SIG-F`, `CRT-NOTE-F` |
| B6 `test_block_signature_failure[pkcs1, pss, ecdsa, dsa]` | F1 | a flipped signature value (same length / still DER) fails. A case with both a wrong signature and a wrong digest reports failure kind `signature`, because the digest is never compared before its covering signature verified. |
| B7 `test_certificate_key_mismatch_is_forged` | F3, OWNER DECISION OD7 | certificate of key B, signature and record key of key A |
| B8 `test_v1_failures[sf_signature, signed_attr_digest, main_attributes, manifest_and_section, entry_digest]` | F4–F7 | each one gives does not verify |
| B9 `test_v1_unlisted_entry[outside → fails, inside_meta_inf → verifies]` | F7, OWNER DECISION OD5 | |
| B10 `test_malformed_is_not_a_failure[…]` | U1, U3, U5, U6, U7, U8, U10 | each gives not supported with `malformed`, the level equals the unsigned baseline, and `analyse_apk` never raises |
| B11 `test_unsupported_is_not_a_failure[…]` | U4, U5, U9 | verity only, unknown id, RSA 512 and 16384, secp256k1, RSA id with an EC key, two `.SF`, RSA-PSS in v1, SHA-224, signtool, MD5-only section |
| B12 `test_no_signature[unsigned, manifest_only, orphan_block, padding_only_block]` | N1–N3, OWNER DECISION OD13 | `not_assessed`, `counts == ()`, `COV-SIG-N`, status `skipped` |
| B13 `test_scheme_precedence[p1_v1_broken_v2_ok, p1_block_unsupported_v1_broken, p2_v2_fails_v3_ok, p3_cert_mismatch, p4_v3_ok_v2_unsupported]` | P1–P4 | |
| B14 `test_stripping_is_a_fact_only[s1_v2, s1_v2_v3, s2_v3]` | S1, S2, OWNER DECISION OD6 | verified, level unchanged, `COV-SIG-S1` / `-S2`; the header with a v2 block present adds nothing |
| B15 `test_budgets[records, attributes, verifications, manifest_size, sections, line, inflated]` | U2, U11 | monkeypatched caps give `budget`; a failure before the stop is discarded |
| B16 `test_deadline_and_settings` | U12, OWNER DECISION OD11 | `SHIELD_APK_SIGNATURE_SECONDS=1e-9` gives `deadline`; invalid values fall back to 5 |
| B17 `test_crypto_missing_and_unexpected_errors` | U13, U14 | `CRYPTO = None` gives `unsupported`; an injected `ValueError` gives `malformed`; `MemoryError` propagates |
| B18 `test_verified_never_lowers_or_reassures` | decision 3 | Suspicious, Likely and Can't judge (no DEX) fixtures keep their level when signed; no `reassuring` effect; no "Matches the known app"; `signer_comparison` unchanged; `signer_mismatch` still fires on a catalogue mismatch |
| B19 `test_corpus_signed_and_tampered` | golden property | every readable Lv1b corpus case signed with v2 keeps its level, reasons and evidence ids. Every fact is identical except `signer`, `coverage_certificate` and `coverage_signature_verification`. The same case with the first local header's modification time changed after signing becomes Likely scam: new ids = {`apps.signature_invalid`}, removed ⊆ {`apps.apk_no_signals`, `apps.code_visibility`} |
| B20 `test_bundle_base_is_verified` | 11 | `.xapk` with a signed base verifies; a tampered base does not verify |
| B21 `test_failure_on_no_code_file` | 11 | Likely scam, with the no-code record as Noted |
| B22 `test_failure_with_answers` | 11 | `loan_access = yes` gives a strong `loan_answer` |
| B23 `test_byte_flip_fuzz` | 2.6 | 300 seeded single-byte flips over a v1 + v2 signed fixture that also holds a padding pair. `analyse_apk` never raises. While the file stays readable, its level is never below the unsigned baseline. The outcome is verified only when the flip lies inside the value of a pair that is not v2, v3 or v3.1. |
| B24 `test_coverage_rows_and_copy` | 6, 10 | counts and bitmasks; `{schemes}` joining; each `COV-SIG-*` per outcome; all lengths of section 10; `BANNED` |
| B25 `test_schema_and_fact_keys_unchanged` | 6 | schema `"6"`; the fact key list of each outcome equals the unsigned one |
| B26 `test_pool_matches_in_process_for_signed_files` | 8 | `ApkPool(PoolConfig(workers=1), "shield.apps.apk.check_apk")`; signed and tampered Reports are byte-identical to in-process |
| B27 `test_scope_and_crypto_allowlist` | 9 | AST: `cryptography` is imported only by `apk_signature.py` in `src/`, with only the section 9 names. No `subprocess`, `os.system`, `eval`/`exec`, `extract`/`extractall`, `open` or writes, and no network import in the module. |

### 12.3 Deliberate updates to existing tests (rule 10: the worklog states old vs new)

1. `tests/test_apk_lv3c.py:256`: the full-Report pin `529fc992d6ad420b8289d1d3c6fff28e93b6400c8c9d6b0b47c8761f6a667f94` becomes the new value. The old value is kept in a comment ("Lv1c pin, before Lv3b"). The pin at `:254` (`a378d072…`, via `without_lv1c`) **must not change**. If it does, something besides the note and the coverage facts moved, and that is a bug.
2. `tests/test_apk_lv1c.py:295`: `len(apk.LIMITATION) == 808` becomes `== 916`. Add `LV1C_NOTE` (the 808-character text, kept as history), `assert len(LV1C_NOTE) == 808` and `assert apk.LIMITATION == LV1C_NOTE.replace(OLD_SENTENCE, NEW_SENTENCES)`.
3. `tests/test_apk_lv1c.py:245–248`: three certificate literals become `COV-CRT-*` (old texts in a comment).
4. The `tests/test_apk_lv1c.py` L24 `apk.json` lock passes on the regenerated fixture. `test_apk_fixture_levels_and_reasons_are_unchanged_by_lv1c` passes unchanged.
5. `tests/test_apk_lv3d.py:83`: `== 'not_assessed'` becomes `(status, reason) == ('partial', 'malformed')` (U5: that fixture's key is `b'not a public key'`).
6. `tests/test_apk_lv1b.py:195`: `signature_invalid` joins `supporting`; 67 → 68, 20 → 21, 47 unchanged.

`tests/test_apk_lv1b.py:414` (C11: `not_assessed`, `counts == ()`) stays as it is (N3). Any other existing test that fails is a bug. Never loosen, skip or delete a test.

### 12.4 Golden (no verdict changes except provable failures)

- **G1:** capture every App file Report from the section 12 modules (both heads), the India suite and `dump_apk_fixture.py`, before (`apk-levels`) and after. The allowed differences are:
  - D1: `details.note` on every Report.
  - D2: the `coverage_signature_verification` value. Its status changes only for Lv3d block fixtures (`skipped` → `ok`).
  - D3: the `coverage_certificate` value.

  Zero level, reason, evidence, category or other fact changes are allowed.
- **G2:** B19.
- **G3:** messages and links golden W1, 69 inputs per head, 0 differences, 0 network attempts.

## 13. Verification the build must report

1. The `requirements.txt` and `pyproject.toml` diffs (section 9 lines only) and pip's install line.
2. The section 12 gate on both heads with `tests/test_apk_lv3b.py` appended: counts per head ≥ the last baseline in the worklog STATE block plus the new cases, zero skips.
3. G1 as a table of difference classes with counts, plus every Report outside D1–D3 (expected: none). G3 counts.
4. The pins: old and new hashes for item 12.3.1, and confirmation that `a378d072…` did not change.
5. **Owner files** (`~/scam-project/data/demo_apks/`, locally only; nothing from them in tests, commits or quotes):
   - Outcome, schemes verified, signers, added seconds, and level and reasons unchanged.
   - Also force each scheme with an internal call (v1 alone, then each block scheme). Every one is expected to verify. **Any "does not verify" on an owner file stops the build** (almost certainly a verifier bug).
6. **apksigner oracle**, run if `$ANDROID_HOME/build-tools/*/apksigner` exists; build-tools 36.0.0 and OpenJDK 21 were present on the Mac on 2026-11-24. apksigner is an SDK tool and does not run the APK. Everything stays in the session scratchpad; nothing is committed.
   - (a) `apksigner verify -v` on the B1–B4 fixtures (expected: verifies, same schemes) and on the B5–B9 fixtures (expected: fails).
   - (b) `apksigner sign` with scratch test keys (RSA, EC, DSA; v1 only, v2 only, v1 + v2 + v3; `--min-sdk-version` given) over `archive()` bytes: Lv3b must report verified. One flipped entry byte must give does not verify.

   Report the counts and any disagreement. A disagreement is a blocker unless explained by a documented limit (section 14).
7. **Timing on the Mac:**
   - worst-case synthetic files: 100 MiB stored v2 with SHA-256 and SHA-512 records; v1 only with 10,000 entries and 250 MiB inflated;
   - the two owner files;
   - against OWNER DECISION OD11's 2.5 s threshold.
8. Peak worker RSS for the two owner files (Lv4a watchdog reading).
9. Three mutations, caught and reverted:
   - `verify` always returns verified: B5–B9 fail;
   - any exception counts as a failure: B10, B11 and B23 fail;
   - the digest is compared before the covering signature: B6 checks the failure kind.
10. The B27 AST result. `git status --short` lists only the files of section 11. `git diff --check` passes.
11. The owner runs `npm test && npm run build`, then `apps.mjs`, `axe.mjs` and `contrast.mjs` with `./run.sh` (pool on).

## 14. Not in Lv3b

- **Not verified:**
  - v3 proof-of-rotation lineage and its signatures;
  - v3.1 stripping protection (the v3 rotation-min-SDK attribute);
  - the source stamp block;
  - v4 (`.idsig`) and verity / fs-verity digests (`0x0421`, `0x0423`, `0x0425`);
  - more than one v1 signer;
  - certificate chains, validity dates, self-signatures and revocation.
- **No level change** for no signature, stripping or signed inconsistencies (OWNER DECISIONS OD6 and OD13). No new evidence beyond `apps.signature_invalid`.
- **No positive use:** no "Matches the known app", no exemption, nothing that lowers a level.
- **Not shown or not read:** no signature result on the unreadable path (`_failed`); outer bundle containers and split APKs are not verified.
- **Not changed:** no frontend source change (only `apk.json`); no Hindi or Kannada copy (D31, D33).
- **No Android-version logic:** per-SDK algorithm sets (apksig's minimum-SDK rules) and v3 signer selection by device SDK are not modelled; all v3 signers are checked.
- **No mechanism to run code:** no network, no install, no running of an APK, no extraction, no file written.
