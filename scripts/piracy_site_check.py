"""Measure the piracy site name matcher (decision D61) -> reports/piracy_site_check.md

  1. made-up mirror addresses built from every approved stem (hits wanted), and a harder set of variants the rule does not cover (misses expected)
  2. hand-written near-miss addresses that look legitimate (no hits wanted)
  3. every domain of the Tranco list the repo keeps (each match is listed; the verdicts are read by hand, piracy_site_verdicts.json)

Strings only: no address is opened, resolved or looked up.    .venv/bin/python scripts/piracy_site_check.py
"""
import csv, json, sys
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
NORMAL_SHAPES = [("word beside the name", "{s}-telugu.{e}"), ("word beside the name", "watch-{s}.{e}"), ("filler glued on", "new{s}.{e}")]
HARD = ["{s}hd.{e}", "{s}free.{e}", "my{s}.{e}", "{d}.{e}"]   # words glued on, and a doubled last letter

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

def verdicts():
    """domain -> (verdict, why), read by hand from the address alone (piracy_site_verdicts.json). A match that is not in it makes the script fail."""
    v = json.loads((ROOT / "scripts" / "piracy_site_verdicts.json").read_text(encoding="utf-8"))
    return {**{d: ("real piracy site", "") for d in v["real"]}, **{d: ("mirror", "") for d in v["mirror"]},
            **{d: ("unclear", why) for d, why in v["unclear"].items()}, **{d: ("false alarm", why) for d, why in v["false_alarm"].items()}}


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
        hard += [(fill(shape, n), name, mode, shape) for n, shape in enumerate(HARD)]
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
    out += ["", f"**Harder variants: {len(caught)} of {len(hard)} matched.** A word glued to the name (`movierulzhd`, `movierulzfree`, `mymovierulz`) or a doubled last letter "
            "is not covered, by design: the rule never matches inside a longer word. Real mirrors do use such names, so these are known misses.", ""]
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

    with open(LINKLISTS_DIR / "tranco_top1m.csv", encoding="utf-8", newline="") as f:
        ranks = [(int(r), d) for r, d in csv.reader(f)]
    matches = [(r, d, n) for r, d in ranks if (n := hit(d))]
    read = verdicts()
    unread = [d for _, d, _ in matches if d not in read]
    tally = Counter(read[d][0] for _, d, _ in matches if d in read)
    held = [(r, d, h["name"]) for r, d in ranks[:100_000] if not hit(d) and (h := piracy_site(f"https://{d}/", Unranked()))]
    out += ["", "## 3. Every match in the Tranco list", "",
            f"List of {lists.updated('tranco'):%d %b %Y}, {len(ranks):,} domains. **{len(matches)} matches ({100 * len(matches) / len(ranks):.4f}%)**, "
            f"{sum(r <= 100_000 for r, *_ in matches)} of them in the top 100k. Verdicts: " + ", ".join(f"{k} {v}" for k, v in tally.most_common()) + ".", "",
            "The verdicts are read from the address alone. Nobody opened these sites, so they are a judgement, not a check. \"Real piracy site\" means an address the site itself "
            "is known, from memory, to have used. \"Mirror\" means the name with a number, filler or another ending. The catalog and the allowlist were not changed after this run.", "",
            f"**Held back by the strict rule ({len(held)}).** These top-100k addresses carry a strict name but are not in `own_domains`, so they are not flagged: "
            + ", ".join(f"`{d}` (#{r:,})" for r, d, _ in held) + ".", "",
            "| Rank | Domain | Matched site | Verdict | Why |", "|---|---|---|---|---|"]
    out += [f"| {r:,} | `{d}` | {n} | {' | '.join(read.get(d, ('NOT READ', '')))} |" for r, d, n in matches]
    by_site = Counter(n for *_, n in matches)
    out += ["", "By site: " + ", ".join(f"{n} {c}" for n, c in by_site.most_common()) + "."]
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"mirrors {len(made) - len(missed)}/{len(made)}; hard {len(caught)}/{len(hard)}; near-miss flagged {len(flagged)}/{len(near)} (risk {len(risk)}/{len(RISK)}); "
          f"Tranco {len(matches)}/{len(ranks)}; unread {len(unread)}")
    print("verdicts:", dict(tally), "| held back:", held)
    if unread:
        sys.exit(f"no verdict yet for: {unread}")


if __name__ == "__main__":
    main()
