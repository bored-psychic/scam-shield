"""Measure the piracy site name matcher (decision D61) -> reports/piracy_site_check.md

  1. made-up mirror addresses built from every approved stem (hits wanted), and a harder set of variants the rule does not cover (misses expected)
  2. hand-written near-miss addresses that look legitimate (no hits wanted)
  3. the first run over the Tranco list the repo keeps: the headline result, a fixed record that this script copies unchanged
  4. the same list again with the owner's later changes: what appeared and what went (verdicts read by hand, piracy_site_verdicts.json)

Strings only: no address is opened, resolved or looked up.    .venv/bin/python scripts/piracy_site_check.py
"""
import csv, hashlib, json, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from shield.config import LINKLISTS_DIR, PIRACY_SITES_PATH
from shield.links.lists import load_lists
from shield.links.piracy import piracy_site

OUT = ROOT / "reports" / "piracy_site_check.md"
ENDINGS = ["ms", "vip", "foo", "wiki", "lol", "cyou", "ink", "rsvp"]
# One shape per kind of mirror; {s} is the stem, {h} the stem with a hyphen in the middle, {e} an ending.
SHAPES = [("number prefix", "7{s}.{e}"), ("number suffix", "{s}2.{e}"), ("new ending", "{s}.{e}"), ("ww4 subdomain", "ww4.{s}.{e}"),
          ("new / proxy subdomain", "new.{s}.{e}"), ("filler piece", "{s}-proxy.{e}"), ("hyphen inside the name", "{h}.{e}"),
          ("number and subdomain", "www3.5{s}.{e}")]
NORMAL_SHAPES = [("word beside the name", "{s}-telugu.{e}"), ("word beside the name", "watch-{s}.{e}"), ("filler glued on", "new{s}.{e}"),
                 ("hd joined after the name", "{s}hd.{e}"), ("hd joined before the name", "hd{s}.{e}")]
HARD = ["{s}hd.{e}", "{s}free.{e}", "my{s}.{e}", "{d}.{e}"]   # words glued on, and a doubled last letter; hd is hard for strict names only
# The first run is only comparable with a rerun on the same list, and its section of the report must never change.
TRANCO_SHA256 = "8871bc75f6b400dd7556cf11b408a192670b942c361b19493e24251ac20aae40"
FIRST_RUN_SHA256 = "2ede205ab34e7650849a9130c01878a3510f9a8bc8fea8cb14c51ccfc4eb4d5a"

RISK = """tamilyogi.in tamilyogi.org tamil-yogi.com tamilyogi-classes.com tamilyogastudio.com yogitamil.com tamilyogis.com tamilyogini.com
piratebay.golf piratebay-resort.com piratebay-minigolf.com piratebayresort.com piratebaygolf.com pirate-bay.club piratesbay.com piratesbaywaterpark.com thepiratesbay.com
yts.co.in yts.com yts.company yts-engineering.com ytsindia.com ytsgroup.com yts-group.in ytslogistics.com mail.yts-group.in yts.somecompany.in
movies-da.dk movies-da.com movies.da.com moviesdanmark.dk moviesdaily.com
vegamovies.in vegamovies.studio vega-movies.com vega-movies-production.com vegafilms.com vegaentertainment.in vegamoviestudio.com vegacinemas.com vega.com vegaindustries.in
tamilrockerz.com tamil-rockerz.com tamilrockerz.sonyliv.com tamilrockerz-series.in sonyliv.com tamilrockersband.com tamilrockers-band.com
9xm.in 9xmedia.in 9xjalwa.com 9xtashan.com 9x-media.in 9xmusic.com jalshamovies.com jalsha-movies.com jalshamovies.hotstar.com starjalsha.com jalshamovieshd.com
what-is-movierulz.com movierulz-alternatives.com movierulz-explained.com is-1337x-safe.com why-is-yts-blocked.com""".split()
ORDINARY = """movies.com movierules.com movierule.com movierulesquiz.com therulesmovie.com movies123.com 123.com 123moviesclub.com movies-123.com 4umovies.com
tamilmovies.com tamilmv.gov.in tamilmusicvideos.com tamilrocks.com tamilrock.com tamilblast.com tamilblaster.com blasterstamil.com tamilgunners.com tamilguns.com
isai.com isaimusic.com miniisai.com isaiminis.com filmyfans.com filmy.com filmygyan.com filmyzillas.com filmibeat.com filmywaves.com filmywrap.com
ibommai.com bomma.com ibom.com ibommaa.com bommalu.com katmovies.com katmovie.com katcinema.com mkvplayer.com mkvcinema.com mkvtoolnix.download
bollywood.com bolly.com bolly4you.com bollywood4u.com hdhub.com hdhub4you.com hub4u.com mp4movies.com mp4.com khatri.com khatrimasala.com khatrimazaa.com
filmy4u.com filmy4.com skymovies.com sky.com sky-movies.com skymovie.com skymoviesuk.com tamilgunn.com kuttymovie.com kutty.com kuttystory.com
worldfree.com worldfree4you.com free4u.com cinevo.com cinewood.com cinevoodoo.com cinemavood.com pagal.com pagalworldcup.com pagalpanti.com pagalmovie.com
7star.com starhd.com 7starhotel.com 7starhdtv.com filmyhits.com filmhit.com filmyhitsongs.com piratebooks.com piratebays.com bay.com thebay.com
1337.com 1337.school x.com 1337xyz.com leet1337.com l337x.com ytsubtitles.com bytes.com ytsaves.com yifyshop.com yiffy.com torrent.com torrents.com galaxy.com
galaxytorrent.com torrentgalaxys.com kickass.com kickassgear.com kickass-coaching.com kat.com kat.edu katcreative.com katcrafts.com lime.com limetorrent.com limegreentorrents.com
rarb.com rarbgs.com rar.com eztvs.com ezpass.com eztravel.com eztvbox.com movies.fm ofmovies.com filmmovies.com fmovie.com fmoviesclub.com
soap.com soap2go.com soap4day.com soapday.com putlock.com lockerput.com putlockerroom.com gogo.com gogoanimal.com anime.com animegogo.com gogoanimes.com
flix.com flixbus.com flixhqq.com netflix.com hqflix.com hotstar.com jiohotstar.com zee5.com primevideo.com mxplayer.in sunnxt.com aha.video hoichoi.tv erosnow.com
youtube.com bookmyshow.com imdb.com pvrcinemas.com inoxmovies.com ubuntu.com debian.org archive.org jamendo.com linuxmint.com qbittorrent.org bittorrent.com utorrent.com
unblocked.com mirror.com proxy.com official.com mirror.co.uk newproxy.com sbi.co.in amazon.in""".split()

def first_run():
    """Section 3 of the report as it stands, and its domains."""
    text = re.search(r"^## 3\..*?(?=^## 4\.|\Z)", OUT.read_text(encoding="utf-8"), re.S | re.M).group().rstrip()
    assert hashlib.sha256(text.encode()).hexdigest() == FIRST_RUN_SHA256, "the first run's section was changed"
    return text, re.findall(r"^\| [\d,]+ \| `([^`]+)`", text, re.M)


def verdicts():
    """(first run, rerun), read by hand from the address alone (piracy_site_verdicts.json). First run: domain -> (verdict, why).
    Rerun: the change that made a match appear -> {domain: verdict}. A match that is in neither makes the script fail."""
    v = json.loads((ROOT / "scripts" / "piracy_site_verdicts.json").read_text(encoding="utf-8"))
    return {**{d: ("real piracy site", "") for d in v["real"]}, **{d: ("mirror", "") for d in v["mirror"]},
            **{d: ("unclear", why) for d, why in v["unclear"].items()}, **{d: ("false alarm", why) for d, why in v["false_alarm"].items()}}, v["rerun"]


class Unranked:
    """The lists as if no site were popular: shows what the top-100k rule holds back."""
    has_tranco = True

    def tranco_rank(self, reg):
        return None


def mirrors():
    sites = json.loads(PIRACY_SITES_PATH.read_text(encoding="utf-8"))["sites"]
    stems = [(site["name"], s["stem"], s["mode"]) for site in sites for s in site["stems"]]
    main, hard = [], []
    for i, (name, stem, mode) in enumerate(stems):
        mid = len(stem) // 2
        fill = lambda shape, n: shape.format(s=stem, h=stem[:mid] + "-" + stem[mid:], d=stem + stem[-1], e=ENDINGS[(i + n) % len(ENDINGS)])
        shapes = SHAPES + (NORMAL_SHAPES if mode == "normal" else [])
        main += [(fill(shape, n), name, mode, kind) for n, (kind, shape) in enumerate(shapes)]
        hard += [(fill(shape, n), name, mode, shape) for n, shape in enumerate(HARD) if (mode, shape) != ("normal", "{s}hd.{e}")]
    return main, hard


def main():
    lists = load_lists()
    assert lists.has_tranco, "the Tranco list is missing: run src/update_link_lists.py"
    hit = lambda host: (piracy_site(f"https://{host}/", lists) or {}).get("name")
    out = ["# Piracy site names in an address: mirror hits and false alarms (D61)", "",
           "Made by `scripts/piracy_site_check.py`. Strings only: no address was opened, resolved or looked up.", ""]

    made, hard = mirrors()
    for rows in (made, hard):
        assert len({h for h, *_ in rows}) == len(rows)
    missed = [(h, n, k, hit(h)) for h, n, _, k in made if hit(h) != n]
    kinds = Counter(k for *_, k in made)
    bad = Counter(k for _, _, k, _ in missed)
    out += ["## 1. Made-up mirror addresses", "",
            f"**{len(made) - len(missed)} of {len(made)} matched the right site; {len(missed)} missed.** The shapes are the ones the rule was written for, so this "
            "checks the code against its specification. It is not a catch rate on real mirrors.", "", "| Shape | Matched | Total |", "|---|---|---|"]
    out += [f"| {k} | {n - bad[k]} | {n} |" for k, n in kinds.items()]
    if missed:
        out += ["", "Missed:", ""] + [f"- `{h}` (wanted {n}, got {g})" for h, n, _, g in missed]
    caught = [(h, hit(h)) for h, *_ in hard if hit(h)]
    out += ["", f"**Harder variants: {len(caught)} of {len(hard)} matched.** A word glued to the name (`movierulzfree`, `mymovierulz`), a doubled last letter, or `hd` joined to a "
            "strict name (`123movieshd`) is not covered, by design: the rule never matches inside a longer word. Real mirrors do use such names, so these are known misses.", "",
            "Before `hd` became a joined filler for normal names, the same test gave 542 of 542 and 0 of 208. The 42 `hd` addresses of normal names moved from the second set to the "
            "first, and 42 with `hd` before the name were added.", ""]
    out += [f"- `{h}`: {n}" for h, n in caught]

    near = list(dict.fromkeys(RISK + ORDINARY))
    flagged = [(h, hit(h)) for h in near if hit(h)]
    risk = [(h, n) for h, n in flagged if h in RISK]
    out += ["", "## 2. Near-miss addresses that look legitimate", "",
            f"**{len(near) - len(flagged)} of {len(near)} correctly not flagged; {len(flagged)} flagged.** {len(RISK)} are deliberate risk cases ({len(risk)} flagged) "
            f"and {len(near) - len(RISK)} are ordinary names, brands and streaming services ({len(flagged) - len(risk)} flagged). The addresses are written by hand; some may "
            "not exist.", "", "| Flagged address | Read as | Set |", "|---|---|---|"]
    out += [f"| `{h}` | {n} | {'risk case' if h in RISK else 'ordinary'} |" for h, n in flagged]
    out += ["", "Risk cases not flagged: " + ", ".join(f"`{h}`" for h in RISK if not hit(h)) + "."]

    tranco = LINKLISTS_DIR / "tranco_top1m.csv"
    assert hashlib.sha256(tranco.read_bytes()).hexdigest() == TRANCO_SHA256, "the Tranco list is not the one the first run used"
    with open(tranco, encoding="utf-8", newline="") as f:
        ranks = [(int(r), d) for r, d in csv.reader(f)]
    matches = {d: (r, n) for r, d in ranks if (n := hit(d))}
    text, first = first_run()
    read, rerun = verdicts()
    assert set(first) == set(read)
    gone = [d for d in first if d not in matches]
    new = {d: (why, v) for why, rows in rerun.items() for d, v in rows.items()}
    unread = [d for d in matches if d not in read and d not in new] + [d for d in new if d not in matches]
    tally = Counter(read[d][0] if d in read else new[d][1] for d in matches if d in read or d in new)
    held = [(r, d, h["name"]) for r, d in ranks[:100_000] if d not in matches and (h := piracy_site(f"https://{d}/", Unranked()))]
    out += ["", text, "", "## 4. Rerun after the owner's changes (tuned after seeing Tranco)", "",
            "**Do not quote this as the false-alarm rate.** The allowlist entry and the five own domains were picked from the first run's own results, so on the same list this run can only "
            "look better. `hd` was asked for because of section 1, but its matches here had been seen before the rule was settled on both sides of the name. Section 3 stays the headline "
            "result.", "",
            f"Same list, {len(ranks):,} domains: **{len(matches)} matches ({100 * len(matches) / len(ranks):.4f}%)**, {sum(r <= 100_000 for r, _ in matches.values())} of them in the top 100k. "
            "Verdicts: " + ", ".join(f"{k} {v}" for k, v in tally.most_common()) + f", false alarm {tally['false alarm']}" * (not tally["false alarm"]) + ".", "",
            "| Change | Chosen after seeing Tranco | Effect on the first run's matches |", "|---|---|---|",
            f"| `yts.co.jp` added to the allowlist | yes | {-len(gone)} ({', '.join(f'`{d}`' for d in gone)}) |",
            f"| Five held-back addresses added to `own_domains` | yes | +{len(rerun['own_domains'])} |",
            f"| `hd` joined to a normal name | no: it was a known miss in section 1 | +{len(rerun['hd'])} |", "",
            f"Still held back by the strict rule ({len(held)}): " + ", ".join(f"`{d}` (#{r:,})" for r, d, _ in held) + ". The owner left these out on purpose.", "",
            "Every new match, with a verdict read from the address alone:", "", "| Rank | Domain | Matched site | Verdict | Because of |", "|---|---|---|---|---|"]
    label = {"own_domains": "own domain added", "hd": "`hd` joined to the name"}
    out += [f"| {r:,} | `{d}` | {n} | {new[d][1]} | {label[new[d][0]]} |" for d, (r, n) in matches.items() if d in new]
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"mirrors {len(made) - len(missed)}/{len(made)}; hard {len(caught)}/{len(hard)}; near-miss flagged {len(flagged)}/{len(near)} (risk {len(risk)}/{len(RISK)}); "
          f"Tranco first run {len(first)}, rerun {len(matches)}/{len(ranks)}; new {len(new)}, gone {gone}; unread {len(unread)}")
    print("verdicts:", dict(tally), "| held back:", held)
    if unread:
        sys.exit(f"verdicts and matches differ: {unread}")


if __name__ == "__main__":
    main()
