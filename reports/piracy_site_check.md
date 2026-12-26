# Piracy site names in an address: mirror hits and false alarms (D61, D66)

Made by `scripts/piracy_site_check.py`. Strings only: no address was opened, resolved or looked up.

## 1. Made-up mirror addresses

**759 of 759 matched the right site; 0 missed.** The shapes are the ones the rule was written for, so this checks the code against its specification. It is not a catch rate on real mirrors.

| Shape | Matched | Total |
|---|---|---|
| number prefix | 63 | 63 |
| number suffix | 63 | 63 |
| new ending | 63 | 63 |
| ww4 subdomain | 63 | 63 |
| new / proxy subdomain | 63 | 63 |
| filler piece | 63 | 63 |
| hyphen inside the name | 63 | 63 |
| number and subdomain | 63 | 63 |
| word beside the name | 102 | 102 |
| filler glued on | 51 | 51 |
| hd joined after the name | 51 | 51 |
| hd joined before the name | 51 | 51 |

**Harder variants: 0 of 201 matched.** A word glued to the name (`movierulzfree`, `mymovierulz`), a doubled last letter, or `hd` joined to a strict name (`123movieshd`) is not covered, by design: the rule never matches inside a longer word. Real mirrors do use such names, so these are known misses.

Before `hd` became a joined filler for normal names, the same test gave 542 of 542 and 0 of 208. The 42 `hd` addresses of normal names moved from the second set to the first, and 42 with `hd` before the name were added.


## 2. Near-miss addresses that look legitimate

**218 of 237 correctly not flagged; 19 flagged.** 65 are deliberate risk cases (19 flagged) and 172 are ordinary names, brands and streaming services (0 flagged). The addresses are written by hand; some may not exist.

| Flagged address | Read as | Set |
|---|---|---|
| `tamilyogi.in` | Tamilyogi | risk case |
| `tamilyogi.org` | Tamilyogi | risk case |
| `tamil-yogi.com` | Tamilyogi | risk case |
| `tamilyogi-classes.com` | Tamilyogi | risk case |
| `piratebay.golf` | The Pirate Bay | risk case |
| `pirate-bay.club` | The Pirate Bay | risk case |
| `yts.co.in` | YTS/YIFY | risk case |
| `yts.com` | YTS/YIFY | risk case |
| `yts.company` | YTS/YIFY | risk case |
| `yts.somecompany.in` | YTS/YIFY | risk case |
| `movies-da.dk` | Moviesda | risk case |
| `movies-da.com` | Moviesda | risk case |
| `vegamovies.in` | Vegamovies | risk case |
| `vegamovies.studio` | Vegamovies | risk case |
| `vega-movies.com` | Vegamovies | risk case |
| `tamilrockers-band.com` | TamilRockers | risk case |
| `what-is-movierulz.com` | Movierulz | risk case |
| `movierulz-alternatives.com` | Movierulz | risk case |
| `movierulz-explained.com` | Movierulz | risk case |

Risk cases not flagged: `tamilyogastudio.com`, `yogitamil.com`, `tamilyogis.com`, `tamilyogini.com`, `piratebay-resort.com`, `piratebay-minigolf.com`, `piratebayresort.com`, `piratebaygolf.com`, `piratesbay.com`, `piratesbaywaterpark.com`, `thepiratesbay.com`, `yts-engineering.com`, `ytsindia.com`, `ytsgroup.com`, `yts-group.in`, `ytslogistics.com`, `mail.yts-group.in`, `movies.da.com`, `moviesdanmark.dk`, `moviesdaily.com`, `vega-movies-production.com`, `vegafilms.com`, `vegaentertainment.in`, `vegamoviestudio.com`, `vegacinemas.com`, `vega.com`, `vegaindustries.in`, `tamilrockerz.com`, `tamil-rockerz.com`, `tamilrockerz.sonyliv.com`, `tamilrockerz-series.in`, `sonyliv.com`, `tamilrockersband.com`, `9xm.in`, `9xmedia.in`, `9xjalwa.com`, `9xtashan.com`, `9x-media.in`, `9xmusic.com`, `jalshamovies.com`, `jalsha-movies.com`, `jalshamovies.hotstar.com`, `starjalsha.com`, `jalshamovieshd.com`, `is-1337x-safe.com`, `why-is-yts-blocked.com`.

## 3. Headline result: the first Tranco run

This is the result to quote. It was made before anyone had seen which Tranco sites the rule matches. Section 4 has the rerun after the owner's changes.

List of 17 Dec 2026, 1,000,000 domains. **460 matches (0.0460%)**, 112 of them in the top 100k. Verdicts: mirror 426, real piracy site 26, unclear 7, false alarm 1.

The verdicts are read from the address alone. Nobody opened these sites, so they are a judgement, not a check. "Real piracy site" means an address the site itself is known, from memory, to have used. "Mirror" means the name with a number, filler or another ending. The catalog and the allowlist were not changed until this run was reported.

**Held back by the strict rule (7).** These top-100k addresses carry a strict name but are not in `own_domains`, so this run did not flag them: `yts.gg` (#9,078), `1337x.la` (#22,332), `yts.pw` (#24,076), `x1337x.cc` (#62,156), `katcr.to` (#70,307), `skymovieshd.clinic` (#83,558), `1337x.tw` (#97,592).

| Rank | Domain | Matched site | Verdict | Why |
|---|---|---|---|---|
| 1,617 | `hdhub4u.cl` | Hdhub4u | mirror |  |
| 2,371 | `hdhub4u.bi` | Hdhub4u | mirror |  |
| 2,374 | `5movierulz.delivery` | Movierulz | mirror |  |
| 2,382 | `5movierulz.green` | Movierulz | mirror |  |
| 2,394 | `moviesda.ski` | Moviesda | mirror |  |
| 2,395 | `5movierulz.academy` | Movierulz | mirror |  |
| 2,396 | `5movierulz.recipes` | Movierulz | mirror |  |
| 2,401 | `filmyzilla76.com` | Filmyzilla | mirror |  |
| 2,402 | `hdhub4u.free` | Hdhub4u | mirror |  |
| 2,404 | `5movierulz.directory` | Movierulz | mirror |  |
| 2,405 | `5movierulz.works` | Movierulz | mirror |  |
| 2,408 | `filmyzilla74.com` | Filmyzilla | mirror |  |
| 2,415 | `mp4moviez.art` | Mp4moviez | mirror |  |
| 4,747 | `5movierulz.holdings` | Movierulz | mirror |  |
| 4,758 | `moviesda36.com` | Moviesda | mirror |  |
| 4,763 | `5movierulz.diamonds` | Movierulz | mirror |  |
| 4,791 | `5movierulz.supplies` | Movierulz | mirror |  |
| 4,795 | `5movierulz.dentist` | Movierulz | mirror |  |
| 4,831 | `5movierulz.furniture` | Movierulz | mirror |  |
| 4,832 | `filmyzilla79.com` | Filmyzilla | mirror |  |
| 4,836 | `5movierulz.financial` | Movierulz | mirror |  |
| 5,322 | `1337x.to` | 1337x | real piracy site |  |
| 5,578 | `thepiratebay.org` | The Pirate Bay | real piracy site |  |
| 9,597 | `tamilgun.now` | TamilGun | mirror |  |
| 9,721 | `vegamovies.lease` | Vegamovies | mirror |  |
| 12,625 | `limetorrents.fun` | LimeTorrents | mirror |  |
| 13,714 | `filmyzilla78.com` | Filmyzilla | mirror |  |
| 13,837 | `1tamilmv.style` | TamilMV | mirror |  |
| 13,867 | `filmyzilla77.com` | Filmyzilla | mirror |  |
| 13,879 | `mp4moviez.deal` | Mp4moviez | mirror |  |
| 13,914 | `hdhub4u.fast` | Hdhub4u | mirror |  |
| 13,916 | `kuttymovies.im` | Kuttymovies | mirror |  |
| 13,930 | `1tamilmv.solar` | TamilMV | mirror |  |
| 13,965 | `filmyzilla75.com` | Filmyzilla | mirror |  |
| 13,985 | `1tamilmv.capital` | TamilMV | mirror |  |
| 14,010 | `filmywap.poker` | Filmywap | mirror |  |
| 14,011 | `filmywap.si` | Filmywap | mirror |  |
| 14,012 | `filmyzilla71.com` | Filmyzilla | mirror |  |
| 14,013 | `filmyzilla72.com` | Filmyzilla | mirror |  |
| 14,014 | `filmyzilla73.com` | Filmyzilla | mirror |  |
| 14,024 | `moviesda.soy` | Moviesda | mirror |  |
| 14,026 | `mp4moviez.okinawa` | Mp4moviez | mirror |  |
| 14,057 | `vegamovies.gallery` | Vegamovies | mirror |  |
| 20,116 | `eztvx.to` | EZTV | real piracy site |  |
| 22,353 | `rarbg.to` | RARBG | real piracy site |  |
| 25,072 | `kuttymovies.email` | Kuttymovies | mirror |  |
| 25,146 | `hdhub4u.eco` | Hdhub4u | mirror |  |
| 28,941 | `1tamilmv.ceo` | TamilMV | mirror |  |
| 28,966 | `hdhub4u.fr` | Hdhub4u | mirror |  |
| 29,167 | `filmywap.codes` | Filmywap | mirror |  |
| 29,299 | `hdhub4u.kz` | Hdhub4u | mirror |  |
| 29,325 | `1tamilmv.io` | TamilMV | mirror |  |
| 29,533 | `mp4moviez.ryukyu` | Mp4moviez | mirror |  |
| 29,586 | `mp4moviez.computer` | Mp4moviez | mirror |  |
| 29,631 | `vegamovies17.co.in` | Vegamovies | mirror |  |
| 29,720 | `mp4moviez.gratis` | Mp4moviez | mirror |  |
| 29,761 | `filmyzilla89.com` | Filmyzilla | mirror |  |
| 29,775 | `filmyzilla91.com` | Filmyzilla | mirror |  |
| 29,789 | `filmyzilla86.com` | Filmyzilla | mirror |  |
| 29,819 | `filmyzilla90.com` | Filmyzilla | mirror |  |
| 29,856 | `filmyzilla80.com` | Filmyzilla | mirror |  |
| 29,878 | `filmywap.archi` | Filmywap | mirror |  |
| 29,880 | `filmyzilla85.com` | Filmyzilla | mirror |  |
| 29,917 | `filmyzilla82.com` | Filmyzilla | mirror |  |
| 29,960 | `filmyzilla84.com` | Filmyzilla | mirror |  |
| 29,968 | `hdhub4u.deal` | Hdhub4u | mirror |  |
| 29,990 | `filmywap.ceo` | Filmywap | mirror |  |
| 31,537 | `hdhub4u.fans` | Hdhub4u | mirror |  |
| 31,540 | `kuttymovies.cafe` | Kuttymovies | mirror |  |
| 31,547 | `mp4moviez5.com` | Mp4moviez | mirror |  |
| 31,718 | `moviesda.casa` | Moviesda | mirror |  |
| 31,904 | `filmywap.xin` | Filmywap | mirror |  |
| 31,905 | `filmywap27.com` | Filmywap | mirror |  |
| 31,910 | `isaimini.poker` | Isaimini | mirror |  |
| 31,930 | `mp4moviez.si` | Mp4moviez | mirror |  |
| 32,650 | `soap2day.day` | Soap2day | mirror |  |
| 46,596 | `1337x.st` | 1337x | real piracy site |  |
| 56,198 | `thepiratebay3.to` | The Pirate Bay | mirror |  |
| 58,279 | `thepiratebay.party` | The Pirate Bay | mirror |  |
| 59,669 | `hdhub4u.hot` | Hdhub4u | mirror |  |
| 59,798 | `vegamovies.latino` | Vegamovies | mirror |  |
| 60,183 | `kickasstorrents.to` | Kickass Torrents | mirror |  |
| 60,532 | `thepiratebay10.xyz` | The Pirate Bay | mirror |  |
| 61,032 | `thepiratebay0.org` | The Pirate Bay | mirror |  |
| 61,459 | `thepiratebay10.info` | The Pirate Bay | mirror |  |
| 67,228 | `moviesda.sarl` | Moviesda | mirror |  |
| 67,554 | `bolly4u.moda` | Bolly4u | mirror |  |
| 68,702 | `mp4moviez11.net` | Mp4moviez | mirror |  |
| 69,499 | `mp4moviez11.org` | Mp4moviez | mirror |  |
| 69,706 | `filmywap.moi` | Filmywap | mirror |  |
| 70,012 | `moviesda.tax` | Moviesda | mirror |  |
| 70,065 | `moviesda.pet` | Moviesda | mirror |  |
| 70,265 | `mp4moviez.boo` | Mp4moviez | mirror |  |
| 70,404 | `1tamilmv.insure` | TamilMV | mirror |  |
| 71,000 | `mp4moviez11.in` | Mp4moviez | mirror |  |
| 71,161 | `kuttymovies.zone` | Kuttymovies | mirror |  |
| 71,275 | `mp4moviez.cymru` | Mp4moviez | mirror |  |
| 71,776 | `moviesda.kids` | Moviesda | mirror |  |
| 75,441 | `gogoanime.by` | GogoAnime | mirror |  |
| 79,978 | `thepiratebay.se` | The Pirate Bay | real piracy site |  |
| 83,140 | `katmoviehd.top` | KatmovieHD | mirror |  |
| 85,559 | `vegamovies.domains` | Vegamovies | mirror |  |
| 85,861 | `putlocker.fi` | Putlocker | mirror |  |
| 87,262 | `gogoanime.or.at` | GogoAnime | mirror |  |
| 91,071 | `filmyhit.ren` | FilmyHit | mirror |  |
| 91,897 | `1filmy4wap.tattoo` | Filmy4wap | mirror |  |
| 93,121 | `isaimini.spot` | Isaimini | mirror |  |
| 93,142 | `jalshamoviez.energy` | Jalshamoviez | mirror |  |
| 93,634 | `moviesda.io.in` | Moviesda | mirror |  |
| 93,635 | `moviesda.spot` | Moviesda | mirror |  |
| 93,850 | `pagalworld.is` | PagalWorld | mirror |  |
| 95,532 | `torrentgalaxy.online` | TorrentGalaxy | mirror |  |
| 104,542 | `yts.lu` | YTS/YIFY | mirror |  |
| 106,642 | `thepiratebay.bond` | The Pirate Bay | mirror |  |
| 107,259 | `thepiratebay7.com` | The Pirate Bay | mirror |  |
| 109,287 | `yts-official.to` | YTS/YIFY | mirror |  |
| 109,454 | `proxyrarbg.to` | RARBG | real piracy site |  |
| 112,354 | `mp4moviez.chat` | Mp4moviez | mirror |  |
| 113,027 | `torrentgalaxy.info` | TorrentGalaxy | mirror |  |
| 115,443 | `thepiratebay.zone` | The Pirate Bay | mirror |  |
| 120,687 | `x1337x.eu` | 1337x | real piracy site |  |
| 122,305 | `f-movies.org` | Fmovies | mirror |  |
| 122,808 | `torrentgalaxy.one` | TorrentGalaxy | mirror |  |
| 123,874 | `1vegamovies.baby` | Vegamovies | mirror |  |
| 123,875 | `1vegamovies.pics` | Vegamovies | mirror |  |
| 124,092 | `hdhub4u.kg` | Hdhub4u | mirror |  |
| 124,246 | `moviesda.internet.in` | Moviesda | mirror |  |
| 124,399 | `skymovieshd.green` | SkymoviesHD | mirror |  |
| 124,548 | `x1337x.ws` | 1337x | real piracy site |  |
| 124,970 | `kickasstorrents.bz` | Kickass Torrents | mirror |  |
| 128,552 | `7movierulz.world` | Movierulz | mirror |  |
| 129,022 | `1tamilblasters.tech` | TamilBlasters | mirror |  |
| 129,031 | `5movierulz.institute` | Movierulz | mirror |  |
| 129,032 | `5movierulz2.xyz` | Movierulz | mirror |  |
| 129,034 | `72filmyzilla.com` | Filmyzilla | mirror |  |
| 129,047 | `7starhd.rich` | 7StarHD | mirror |  |
| 129,048 | `7starhd.supply` | 7StarHD | mirror |  |
| 129,067 | `9xmovies.bible` | 9xmovies | mirror |  |
| 129,416 | `filmyhit.fyi` | FilmyHit | mirror |  |
| 129,419 | `filmywap.exchange` | Filmywap | mirror |  |
| 129,420 | `filmywap.ventures` | Filmywap | mirror |  |
| 129,421 | `filmyzilla-74.com` | Filmyzilla | mirror |  |
| 129,422 | `filmyzilla76.in` | Filmyzilla | mirror |  |
| 129,423 | `filmyzilla81.com` | Filmyzilla | mirror |  |
| 129,562 | `isaimini.bid` | Isaimini | mirror |  |
| 129,563 | `isaimini.democrat` | Isaimini | mirror |  |
| 129,564 | `isaimini.doctor` | Isaimini | mirror |  |
| 129,565 | `isaimini.men` | Isaimini | mirror |  |
| 129,566 | `isaimini.rocks` | Isaimini | mirror |  |
| 129,567 | `isaimini.vin` | Isaimini | mirror |  |
| 129,574 | `jalshamoviez.help` | Jalshamoviez | mirror |  |
| 129,669 | `kuttymovies.win` | Kuttymovies | mirror |  |
| 129,670 | `kuttymovies.work` | Kuttymovies | mirror |  |
| 129,801 | `mkvcinemas.fo` | MkvCinemas | mirror |  |
| 129,802 | `mkvcinemas.st` | MkvCinemas | mirror |  |
| 129,803 | `mkvcinemas.tips` | MkvCinemas | mirror |  |
| 129,828 | `moviesda.club` | Moviesda | mirror |  |
| 129,829 | `moviesda.news` | Moviesda | mirror |  |
| 129,837 | `mp4moviez.channel` | Mp4moviez | mirror |  |
| 129,838 | `mp4moviez.locker` | Mp4moviez | mirror |  |
| 129,925 | `pagalmovies.info.in` | PagalMovies | mirror |  |
| 130,151 | `skymovieshd.band` | SkymoviesHD | mirror |  |
| 130,211 | `tamilyogi.institute` | Tamilyogi | unclear | Could be a yoga school |
| 130,354 | `vegamovies.estate` | Vegamovies | mirror |  |
| 130,355 | `vegamovies.network` | Vegamovies | mirror |  |
| 130,428 | `worldfree4u.events` | Worldfree4u | mirror |  |
| 130,514 | `yts-official.biz` | YTS/YIFY | mirror |  |
| 149,987 | `bolly4u.lol` | Bolly4u | mirror |  |
| 151,479 | `pagalmovies.casa` | PagalMovies | mirror |  |
| 152,600 | `piratebay.party` | The Pirate Bay | mirror |  |
| 164,774 | `eztv.wf` | EZTV | real piracy site |  |
| 184,090 | `thepiratebay3.co` | The Pirate Bay | mirror |  |
| 184,901 | `thepiratebay11.com` | The Pirate Bay | mirror |  |
| 191,885 | `rarbgproxy.to` | RARBG | real piracy site |  |
| 193,888 | `yts-official.com` | YTS/YIFY | mirror |  |
| 202,599 | `yts.vg` | YTS/YIFY | unclear | Three letters and no other sign |
| 206,029 | `ww6-fmovies.com` | Fmovies | mirror |  |
| 206,249 | `limetorrents.lol` | LimeTorrents | mirror |  |
| 206,549 | `123movies.online` | 123movies | mirror |  |
| 209,810 | `1vegamovies.com.in` | Vegamovies | mirror |  |
| 213,248 | `9xmovies.watch` | 9xmovies | mirror |  |
| 215,299 | `hdhub4u.med` | Hdhub4u | mirror |  |
| 215,570 | `isaimini.mobile` | Isaimini | mirror |  |
| 216,591 | `moviesda.space` | Moviesda | mirror |  |
| 219,796 | `1vegamovies.asia` | Vegamovies | mirror |  |
| 219,929 | `mp4moviez.observer` | Mp4moviez | mirror |  |
| 220,559 | `rarbg.com` | RARBG | unclear | The name is the site's, but as far as I know the site never used this address |
| 223,164 | `limetorrents.info` | LimeTorrents | real piracy site |  |
| 223,911 | `1tamilblasters.blog` | TamilBlasters | mirror |  |
| 224,788 | `bolly4u.fly` | Bolly4u | mirror |  |
| 228,365 | `new-fmovies.cam` | Fmovies | mirror |  |
| 232,377 | `worldfree4u.apartments` | Worldfree4u | mirror |  |
| 233,344 | `isaimini.sale` | Isaimini | mirror |  |
| 234,708 | `mp4moviez11.com` | Mp4moviez | mirror |  |
| 237,275 | `1tamilmv.money` | TamilMV | mirror |  |
| 244,270 | `yts.am` | YTS/YIFY | real piracy site |  |
| 247,467 | `mp4moviez.yokohama` | Mp4moviez | mirror |  |
| 250,667 | `movierulz5.co` | Movierulz | mirror |  |
| 251,958 | `cinevood.net` | Cinevood | mirror |  |
| 253,244 | `isaimini.ventures` | Isaimini | mirror |  |
| 253,452 | `7starhd.surgery` | 7StarHD | mirror |  |
| 253,570 | `filmyzilla86.in` | Filmyzilla | mirror |  |
| 254,199 | `limetorrents.tv` | LimeTorrents | mirror |  |
| 254,264 | `fmoviesz24.org` | Fmovies | mirror |  |
| 254,631 | `vegamoviesnew.in` | Vegamovies | mirror |  |
| 256,043 | `mp4moviez.travel` | Mp4moviez | mirror |  |
| 261,188 | `vegamovies19.co.in` | Vegamovies | mirror |  |
| 262,064 | `jalshamoviez.ventures` | Jalshamoviez | mirror |  |
| 262,166 | `vegamovies20.co.in` | Vegamovies | mirror |  |
| 262,978 | `bolly4u.lgbt` | Bolly4u | mirror |  |
| 263,517 | `vegamovies14.co.in` | Vegamovies | mirror |  |
| 263,967 | `vegamovies21.co.in` | Vegamovies | mirror |  |
| 263,968 | `kickasstorrents.cr` | Kickass Torrents | mirror |  |
| 264,200 | `vegamovies16.co.in` | Vegamovies | mirror |  |
| 265,561 | `filmyzilla91.com.in` | Filmyzilla | mirror |  |
| 265,816 | `moviesda.taxi` | Moviesda | mirror |  |
| 266,356 | `jalshamoviez.party` | Jalshamoviez | mirror |  |
| 266,376 | `vegamovies2.com` | Vegamovies | mirror |  |
| 266,795 | `piratebay.live` | The Pirate Bay | mirror |  |
| 266,910 | `9xmovies.here` | 9xmovies | mirror |  |
| 267,005 | `vegamovies12.co.in` | Vegamovies | mirror |  |
| 267,157 | `bolly4u.fans` | Bolly4u | mirror |  |
| 267,257 | `7movierulz.cyou` | Movierulz | mirror |  |
| 267,446 | `vegamovies11.com.in` | Vegamovies | mirror |  |
| 267,504 | `torrentgalaxy.hair` | TorrentGalaxy | mirror |  |
| 267,659 | `filmyzilla84.in` | Filmyzilla | mirror |  |
| 267,660 | `isaimini.republican` | Isaimini | mirror |  |
| 267,794 | `vegamovies10.co.in` | Vegamovies | mirror |  |
| 267,795 | `vegamovies11.co.in` | Vegamovies | mirror |  |
| 267,796 | `vegamovies7.co.in` | Vegamovies | mirror |  |
| 267,797 | `vegamovies8.co.in` | Vegamovies | mirror |  |
| 267,798 | `vegamovies9.co.in` | Vegamovies | mirror |  |
| 268,503 | `moviesda.si` | Moviesda | mirror |  |
| 268,843 | `filmyhit.com` | FilmyHit | mirror |  |
| 269,562 | `5movierulz.tech` | Movierulz | mirror |  |
| 269,686 | `9xmovies.exposed` | 9xmovies | mirror |  |
| 269,687 | `9xmovies.science` | 9xmovies | mirror |  |
| 270,461 | `filmyzilla1.in` | Filmyzilla | mirror |  |
| 272,908 | `moviesda.studio` | Moviesda | mirror |  |
| 272,959 | `filmyhit.fly` | FilmyHit | mirror |  |
| 273,056 | `vegamovies15.co.in` | Vegamovies | mirror |  |
| 274,537 | `filmyzilla90.com.in` | Filmyzilla | mirror |  |
| 275,053 | `vegamovies13.co.in` | Vegamovies | mirror |  |
| 275,150 | `vegamovies11.in` | Vegamovies | mirror |  |
| 275,160 | `vegamovies.fail` | Vegamovies | mirror |  |
| 275,872 | `9xmovies.shiksha` | 9xmovies | mirror |  |
| 275,886 | `filmyzilla80.in` | Filmyzilla | mirror |  |
| 275,887 | `filmyzilla82.in` | Filmyzilla | mirror |  |
| 275,900 | `jalshamoviez.futbol` | Jalshamoviez | mirror |  |
| 275,938 | `vegamovies1.co.in` | Vegamovies | mirror |  |
| 275,939 | `vegamovies2.co.in` | Vegamovies | mirror |  |
| 275,940 | `vegamovies5.co.in` | Vegamovies | mirror |  |
| 275,941 | `vegamovies6.co.in` | Vegamovies | mirror |  |
| 277,809 | `filmyzilla92.com` | Filmyzilla | mirror |  |
| 280,375 | `80filmyzilla.com` | Filmyzilla | mirror |  |
| 280,676 | `kuttymovies2.com` | Kuttymovies | mirror |  |
| 280,677 | `kuttymovies2.net` | Kuttymovies | mirror |  |
| 280,737 | `mkvcinemas.blue` | MkvCinemas | mirror |  |
| 280,738 | `mkvcinemas.la` | MkvCinemas | mirror |  |
| 280,746 | `moviesda.place` | Moviesda | mirror |  |
| 280,984 | `vegamovies4.co.in` | Vegamovies | mirror |  |
| 284,640 | `eztv.re` | EZTV | real piracy site |  |
| 287,003 | `7starhd.forum` | 7StarHD | mirror |  |
| 287,517 | `eztv.yt` | EZTV | real piracy site |  |
| 290,625 | `new-123movies.live` | 123movies | mirror |  |
| 294,515 | `1337x.bz` | 1337x | mirror |  |
| 295,199 | `eztv.tf` | EZTV | real piracy site |  |
| 297,334 | `1vegamovies.beer` | Vegamovies | mirror |  |
| 297,352 | `5movierulz.forex` | Movierulz | mirror |  |
| 297,373 | `7starhd.dentist` | 7StarHD | mirror |  |
| 297,396 | `9xmovies.condos` | 9xmovies | mirror |  |
| 297,397 | `9xmovies.fishing` | 9xmovies | mirror |  |
| 297,398 | `9xmovies.rich` | 9xmovies | mirror |  |
| 297,650 | `cinevood.beer` | Cinevood | mirror |  |
| 297,651 | `cinevood.dog` | Cinevood | mirror |  |
| 297,879 | `filmy-zilla.autos` | Filmyzilla | mirror |  |
| 297,880 | `filmy-zilla.motorcycles` | Filmyzilla | mirror |  |
| 297,882 | `filmyzilla.army` | Filmyzilla | mirror |  |
| 297,883 | `filmyzilla.holiday` | Filmyzilla | mirror |  |
| 297,884 | `filmyzilla72.com.in` | Filmyzilla | mirror |  |
| 298,597 | `pagalmovies.design` | PagalMovies | mirror |  |
| 298,598 | `pagalmovies.fit` | PagalMovies | mirror |  |
| 299,021 | `tamilyogi.recipes` | Tamilyogi | mirror |  |
| 299,169 | `vegamovies.ninja` | Vegamovies | mirror |  |
| 299,170 | `vegamovies3.business` | Vegamovies | mirror |  |
| 301,328 | `putlocker.ws` | Putlocker | mirror |  |
| 313,946 | `putlocker.pics` | Putlocker | mirror |  |
| 313,984 | `rarbgmirror.com` | RARBG | real piracy site |  |
| 320,059 | `eztv1.xyz` | EZTV | mirror |  |
| 321,333 | `kickasstorrent.cr` | Kickass Torrents | mirror |  |
| 329,071 | `soap2day-tv.xyz` | Soap2day | mirror |  |
| 332,359 | `fmovies.co` | Fmovies | mirror |  |
| 344,073 | `rarbg.me` | RARBG | mirror |  |
| 344,107 | `yts.lt` | YTS/YIFY | real piracy site |  |
| 344,771 | `fmovies.cab` | Fmovies | mirror |  |
| 345,949 | `123movies.domains` | 123movies | mirror |  |
| 349,695 | `putlocker.digital` | Putlocker | mirror |  |
| 350,087 | `1337x.pro` | 1337x | mirror |  |
| 352,779 | `123movies.digital` | 123movies | mirror |  |
| 355,830 | `worldfree4u.business` | Worldfree4u | mirror |  |
| 360,912 | `thepiratebay.ee` | The Pirate Bay | mirror |  |
| 372,312 | `fmovies-co.org` | Fmovies | mirror |  |
| 382,443 | `fmovies00.org` | Fmovies | mirror |  |
| 384,539 | `thepiratebay.sx` | The Pirate Bay | mirror |  |
| 385,127 | `123movies.college` | 123movies | mirror |  |
| 388,544 | `yts.rs` | YTS/YIFY | mirror |  |
| 399,007 | `limetorrents.cc` | LimeTorrents | real piracy site |  |
| 403,423 | `ww2-fmovies.org` | Fmovies | mirror |  |
| 404,388 | `fmovies-online.net` | Fmovies | mirror |  |
| 411,185 | `yts.mx` | YTS/YIFY | real piracy site |  |
| 412,465 | `isaimini.news` | Isaimini | mirror |  |
| 412,837 | `moviesda.top` | Moviesda | mirror |  |
| 412,838 | `mp4moviez.me.in` | Mp4moviez | mirror |  |
| 425,553 | `flixhq.to` | FlixHQ | real piracy site |  |
| 432,633 | `123putlocker.pro` | Putlocker | mirror |  |
| 432,727 | `vegamovies.free` | Vegamovies | mirror |  |
| 436,423 | `thepiratebay.xyz` | The Pirate Bay | mirror |  |
| 436,742 | `thepiratebay.foundation` | The Pirate Bay | mirror |  |
| 438,965 | `fmovies.style` | Fmovies | mirror |  |
| 444,687 | `hdhub4u.glass` | Hdhub4u | mirror |  |
| 460,324 | `new-fmovies.net` | Fmovies | mirror |  |
| 462,146 | `fmovies12.co` | Fmovies | mirror |  |
| 463,280 | `flixhq.app` | FlixHQ | mirror |  |
| 464,662 | `filmyzilla09.com` | Filmyzilla | mirror |  |
| 465,752 | `fmovies.fi` | Fmovies | mirror |  |
| 466,169 | `1vegamovies.shop` | Vegamovies | mirror |  |
| 466,454 | `123movies.ltd` | 123movies | mirror |  |
| 483,867 | `filmyzilla-78.com` | Filmyzilla | mirror |  |
| 489,442 | `eztv.it` | EZTV | real piracy site |  |
| 491,960 | `fmovies-v1.com` | Fmovies | mirror |  |
| 492,666 | `putlocker.watch` | Putlocker | mirror |  |
| 493,347 | `1vegamovies.buzz` | Vegamovies | mirror |  |
| 505,623 | `kickasstorrents.id` | Kickass Torrents | mirror |  |
| 512,529 | `fmovies.to` | Fmovies | real piracy site |  |
| 513,469 | `vegamovies-nl.cfd` | Vegamovies | mirror |  |
| 513,692 | `filmywap.baby` | Filmywap | mirror |  |
| 519,772 | `putlocker.com` | Putlocker | real piracy site |  |
| 528,769 | `7starhd.io` | 7StarHD | mirror |  |
| 535,424 | `7starhd.domains` | 7StarHD | mirror |  |
| 543,264 | `fmovies.do` | Fmovies | mirror |  |
| 552,860 | `filmy-zilla.baby` | Filmyzilla | mirror |  |
| 568,925 | `1337x.uno` | 1337x | mirror |  |
| 570,261 | `fmovies-hd.to` | Fmovies | mirror |  |
| 588,525 | `thepiratebay.asia` | The Pirate Bay | mirror |  |
| 590,067 | `tamilyogi.shopping` | Tamilyogi | mirror |  |
| 595,480 | `yts.do` | YTS/YIFY | mirror |  |
| 598,867 | `flixhq.life` | FlixHQ | mirror |  |
| 608,523 | `movierulz.media` | Movierulz | mirror |  |
| 608,546 | `tamilyogi.charity` | Tamilyogi | unclear | Could be a yoga charity |
| 611,218 | `123-movies.baby` | 123movies | mirror |  |
| 621,260 | `pagalmovies.garden` | PagalMovies | mirror |  |
| 622,566 | `eztv.ag` | EZTV | real piracy site |  |
| 622,849 | `movierulz.solutions` | Movierulz | mirror |  |
| 623,062 | `yts.co.jp` | YTS/YIFY | false alarm | Only a company registered in Japan can hold a .co.jp name, so this is almost certainly an ordinary company |
| 629,572 | `putlocker.red` | Putlocker | mirror |  |
| 634,066 | `1cinevood.baby` | Cinevood | mirror |  |
| 634,067 | `1cinevood.beer` | Cinevood | mirror |  |
| 634,496 | `filmyzilla79.co.in` | Filmyzilla | mirror |  |
| 634,638 | `isaimini.fast` | Isaimini | mirror |  |
| 634,639 | `isaimini.fly` | Isaimini | mirror |  |
| 634,640 | `isaimini.free` | Isaimini | mirror |  |
| 634,641 | `isaimini.here` | Isaimini | mirror |  |
| 634,642 | `isaimini.style` | Isaimini | mirror |  |
| 634,848 | `mkvcinemas.fans` | MkvCinemas | mirror |  |
| 634,849 | `mkvcinemas.observer` | MkvCinemas | mirror |  |
| 634,865 | `moviesda.codes` | Moviesda | mirror |  |
| 634,870 | `mp4moviez.co.in` | Mp4moviez | mirror |  |
| 635,300 | `vegamovies3.boats` | Vegamovies | mirror |  |
| 637,107 | `fmovies-go.pics` | Fmovies | mirror |  |
| 641,499 | `fmovies.pink` | Fmovies | mirror |  |
| 641,902 | `hdhub4u.info` | Hdhub4u | mirror |  |
| 647,826 | `newfmovies.com` | Fmovies | mirror |  |
| 653,920 | `putlocker-is.org` | Putlocker | mirror |  |
| 654,470 | `hdhub4u.ec` | Hdhub4u | mirror |  |
| 659,672 | `fmovies.life` | Fmovies | mirror |  |
| 660,207 | `0123movies.nl` | 123movies | mirror |  |
| 661,479 | `1tamilmv.fr` | TamilMV | mirror |  |
| 665,895 | `gogoanime.is` | GogoAnime | mirror |  |
| 667,290 | `thepiratebay.plus` | The Pirate Bay | mirror |  |
| 674,247 | `yify.sc` | YTS/YIFY | mirror |  |
| 679,484 | `yts.bz` | YTS/YIFY | mirror |  |
| 685,717 | `tamilgun.group` | TamilGun | mirror |  |
| 686,275 | `kickasstorrents.cc` | Kickass Torrents | mirror |  |
| 691,878 | `fmovies.today` | Fmovies | mirror |  |
| 692,835 | `123-movies.life` | 123movies | mirror |  |
| 696,102 | `thepiratebay.skin` | The Pirate Bay | mirror |  |
| 697,756 | `pagalworld.com.pk` | PagalWorld | mirror |  |
| 709,096 | `cinevood.garden` | Cinevood | mirror |  |
| 709,354 | `ibomma.ca` | iBomma | mirror |  |
| 712,649 | `fmovies24.online` | Fmovies | mirror |  |
| 720,611 | `limetorrents.pro` | LimeTorrents | mirror |  |
| 721,779 | `putlocker.men` | Putlocker | mirror |  |
| 730,955 | `flixhq.gd` | FlixHQ | mirror |  |
| 733,903 | `thepiratebay.study` | The Pirate Bay | mirror |  |
| 734,083 | `123movies.pics` | 123movies | mirror |  |
| 743,824 | `rarbg.bg` | RARBG | mirror |  |
| 748,526 | `1337x.tube` | 1337x | mirror |  |
| 748,942 | `1vegamovies.tw` | Vegamovies | mirror |  |
| 749,446 | `2hdhub4u.today` | Hdhub4u | mirror |  |
| 752,360 | `7movierulz.cc` | Movierulz | mirror |  |
| 769,467 | `cinevood.vip` | Cinevood | mirror |  |
| 782,522 | `filmyhit.mobile` | FilmyHit | mirror |  |
| 782,524 | `filmywap.delhi.in` | Filmywap | mirror |  |
| 782,527 | `filmyzilla.art` | Filmyzilla | mirror |  |
| 782,528 | `filmyzilla.digital` | Filmyzilla | mirror |  |
| 789,149 | `hdhub4u.af` | Hdhub4u | mirror |  |
| 789,150 | `hdhub4u.boo` | Hdhub4u | mirror |  |
| 789,151 | `hdhub4u.catering` | Hdhub4u | mirror |  |
| 789,152 | `hdhub4u.delivery` | Hdhub4u | mirror |  |
| 789,153 | `hdhub4u.gd` | Hdhub4u | mirror |  |
| 789,154 | `hdhub4u.gives` | Hdhub4u | mirror |  |
| 789,155 | `hdhub4u.gs` | Hdhub4u | mirror |  |
| 789,156 | `hdhub4u.hn` | Hdhub4u | mirror |  |
| 789,157 | `hdhub4u.motorcycles` | Hdhub4u | mirror |  |
| 789,158 | `hdhub4u.pro.in` | Hdhub4u | mirror |  |
| 809,197 | `mkvcinemas.makeup` | MkvCinemas | mirror |  |
| 809,198 | `mkvcinemas1.cyou` | MkvCinemas | mirror |  |
| 810,381 | `moviesda.com` | Moviesda | mirror |  |
| 817,966 | `pagal-world.com.co` | PagalWorld | mirror |  |
| 817,968 | `pagalmovies.com.co` | PagalMovies | mirror |  |
| 817,970 | `pagalworld.net.im` | PagalWorld | mirror |  |
| 817,971 | `pagalworld.video` | PagalWorld | mirror |  |
| 820,633 | `piratebay-proxy.com` | The Pirate Bay | mirror |  |
| 837,804 | `tamilgun.me` | TamilGun | mirror |  |
| 837,805 | `tamilgun.so` | TamilGun | mirror |  |
| 837,825 | `tamilyogi.dev` | Tamilyogi | mirror |  |
| 845,412 | `vegamovies.hot` | Vegamovies | mirror |  |
| 849,040 | `worldfree4u.forum` | Worldfree4u | mirror |  |
| 849,306 | `www-vegamovies.cv` | Vegamovies | mirror |  |
| 851,639 | `yts-official.am` | YTS/YIFY | mirror |  |
| 851,640 | `yts.hair` | YTS/YIFY | unclear | Three letters and no other sign |
| 855,753 | `2moviesda.net` | Moviesda | mirror |  |
| 863,669 | `fmovies24.org` | Fmovies | mirror |  |
| 863,824 | `soap2day-hd.icu` | Soap2day | mirror |  |
| 867,027 | `fmovies.tube` | Fmovies | mirror |  |
| 871,695 | `x1337x.info` | 1337x | mirror |  |
| 873,263 | `123movies.link` | 123movies | mirror |  |
| 877,153 | `gogoanime.fit` | GogoAnime | mirror |  |
| 882,982 | `putlocker.style` | Putlocker | mirror |  |
| 894,151 | `123movies36.online` | 123movies | mirror |  |
| 907,580 | `kickasstorrents.ee` | Kickass Torrents | mirror |  |
| 914,325 | `123movies.io` | 123movies | mirror |  |
| 914,877 | `bolly4u.store` | Bolly4u | mirror |  |
| 916,185 | `fmoviesz.today` | Fmovies | mirror |  |
| 916,651 | `123movies.to` | 123movies | real piracy site |  |
| 921,041 | `thepiratebay.com` | The Pirate Bay | unclear | The name is the site's, but as far as I know the site never used this address |
| 931,771 | `isaimini.institute` | Isaimini | mirror |  |
| 934,651 | `fmovies24.info` | Fmovies | mirror |  |
| 937,567 | `torrentgalaxy-official.is` | TorrentGalaxy | mirror |  |
| 940,458 | `gogoanime.me.uk` | GogoAnime | mirror |  |
| 948,220 | `gogoanime.com.by` | GogoAnime | mirror |  |
| 971,628 | `putlocker-online.me` | Putlocker | mirror |  |
| 976,579 | `7starhd.shiksha` | 7StarHD | mirror |  |
| 979,809 | `cinevood.forum` | Cinevood | mirror |  |
| 982,129 | `filmy-zilla.com.co` | Filmyzilla | mirror |  |
| 983,036 | `gogoanime.biz.in` | GogoAnime | mirror |  |
| 987,378 | `mkvcinemas.qpon` | MkvCinemas | mirror |  |
| 990,305 | `rarbg.tw` | RARBG | mirror |  |
| 994,139 | `vegamovies.agency` | Vegamovies | unclear | Could be a film business named Vega |
| 998,133 | `soap2day.taxi` | Soap2day | mirror |  |

By site: Vegamovies 46, Filmyzilla 42, Fmovies 28, Hdhub4u 26, The Pirate Bay 24, Movierulz 22, Moviesda 22, Mp4moviez 22, Isaimini 19, YTS/YIFY 15, 123movies 14, Filmywap 12, Putlocker 12, MkvCinemas 10, 1337x 9, 9xmovies 9, TamilMV 8, Kuttymovies 8, EZTV 8, RARBG 8, 7StarHD 8, Cinevood 8, Kickass Torrents 7, GogoAnime 7, LimeTorrents 6, Bolly4u 6, PagalMovies 6, FilmyHit 5, Jalshamoviez 5, PagalWorld 5, TorrentGalaxy 5, Tamilyogi 5, TamilGun 4, Soap2day 4, Worldfree4u 4, FlixHQ 4, SkymoviesHD 2, TamilBlasters 2, KatmovieHD 1, Filmy4wap 1, iBomma 1.

## 4. Rerun after the owner's changes (tuned after seeing Tranco)

**Do not quote this as the false-alarm rate.** The allowlist entry and the five own domains were picked from the first run's own results, so on the same list this run can only look better. `hd` was asked for because of section 1, but its matches here had been seen before the rule was settled on both sides of the name. Section 3 stays the headline result.

Same list, 1,000,000 domains: **477 matches (0.0477%)**, 117 of them in the top 100k. Verdicts: mirror 444, real piracy site 26, unclear 7, false alarm 0.

| Change | Chosen after seeing Tranco | Effect on the first run's matches |
|---|---|---|
| `yts.co.jp` added to the allowlist | yes | -1 (`yts.co.jp`) |
| Five held-back addresses added to `own_domains` | yes | +5 |
| `hd` joined to a normal name | no: it was a known miss in section 1 | +13 |

Still held back by the strict rule (2): `yts.gg` (#9,078), `yts.pw` (#24,076). The owner left these out on purpose.

Every new match, with a verdict read from the address alone:

| Rank | Domain | Matched site | Verdict | Because of |
|---|---|---|---|---|
| 22,332 | `1337x.la` | 1337x | mirror | own domain added |
| 62,156 | `x1337x.cc` | 1337x | mirror | own domain added |
| 70,307 | `katcr.to` | Kickass Torrents | mirror | own domain added |
| 83,558 | `skymovieshd.clinic` | SkymoviesHD | mirror | own domain added |
| 97,592 | `1337x.tw` | 1337x | mirror | own domain added |
| 129,525 | `hdfilmyzilla.in` | Filmyzilla | mirror | `hd` joined to the name |
| 275,894 | `hdfilmywap.in` | Filmywap | mirror | `hd` joined to the name |
| 280,596 | `hdmovierulz.shop` | Movierulz | mirror | `hd` joined to the name |
| 412,378 | `hdhub4uhd.online` | Hdhub4u | mirror | `hd` joined to the name |
| 472,977 | `soap2dayhd.net` | Soap2day | mirror | `hd` joined to the name |
| 542,330 | `movierulzhd.online` | Movierulz | mirror | `hd` joined to the name |
| 544,388 | `soap2dayhd.cc` | Soap2day | mirror | `hd` joined to the name |
| 656,453 | `fmovieshd.rest` | Fmovies | mirror | `hd` joined to the name |
| 789,138 | `hdbolly4u.click` | Bolly4u | mirror | `hd` joined to the name |
| 860,119 | `fmovieshd.one` | Fmovies | mirror | `hd` joined to the name |
| 899,538 | `hdsoap2day.site` | Soap2day | mirror | `hd` joined to the name |
| 964,305 | `soap2dayhd.fyi` | Soap2day | mirror | `hd` joined to the name |
| 983,513 | `hdbolly4u.lat` | Bolly4u | mirror | `hd` joined to the name |

## 5. The nine flix names (D66), on the refreshed list (tuned after seeing Tranco)

**Do not quote this as a false-alarm rate.** The nine names were picked from this same list, so the run can only look good. Section 3 stays the headline result.

Tranco list as refreshed after D61, 1,000,000 domains (SHA-256 `9d7a549ce68a...`). Every number below is tuned after seeing Tranco.

| Tuned after seeing Tranco | Before | After | New | Lost |
|---|---|---|---|---|
| Matches, top 1M | 482 (0.0482%) | 578 (0.0578%) | 96 | 0 |
| Matches, top 100k | 116 | 135 | 19 | 0 |

This script takes "before" as the matches of the other 43 sites. On 2026-12-26 the list was also scanned with the old catalog, before the change: the same 482 matches, none lost and none read as another site.

The "before" is 482 and not the 477 of section 4 because the list changed, not the catalog: 26 matches came in with the refresh and 21 dropped out. The 26 have not been given a verdict: `fmoviesz.gratis`, `moviesda37.com`, `soap2day.cafe`, `1tamilmv.de`, `5movierulz.training`, `ww7-fmovies.com`, `fmoviesz.autos`, `hdhub4u.eat`, `fmovieshd-to.site`, `023yts.com`, `5movierulz.boutique`, `soap2day2.dev`, `5movierulz.mortgage`, `best-putlocker.pw`, `fmovies1.org`, `fmovies24.fun`, `thepiratebay10.org`, `123movies9.food`, `torrentgalaxy.net`, `123movies9.living`, `free-putlockers.com`, `movierulz7.live`, `fmovies11.world`, `mp4moviez.eat`, `putlocker.bz`, `123movies.im`.

Verdicts on the new matches, read from the address alone: mirror 91, unclear 5, false alarm 0. Nobody opened a site. New matches by site: PelisFlix 26, SFlix 13, BollyFlix 12, MoviesFlix 11, MyFlixer 11, Flixtor 9, 9xflix 8, Braflix 3, BFlix 3.

Held back by the strict rule (2): `yts.gg` (#9,353), `yts.pw` (#13,782).

| Rank | Domain | Matched site | Verdict | Why |
|---|---|---|---|---|
| 15,047 | `bollyflix.church` | BollyFlix | mirror |  |
| 15,502 | `bollyflix.tours` | BollyFlix | mirror |  |
| 20,256 | `flixtor.to` | Flixtor | mirror |  |
| 22,943 | `bollyflix.co.za` | BollyFlix | unclear | Could be a local business: a South African company ending on a name that reads as Bollywood + flix |
| 23,852 | `bollyflix.vote` | BollyFlix | mirror |  |
| 34,145 | `9xflix.futbol` | 9xflix | mirror |  |
| 34,996 | `bollyflix.deal` | BollyFlix | mirror |  |
| 35,189 | `9xflix.review` | 9xflix | mirror |  |
| 36,173 | `9xflix.tokyo` | 9xflix | mirror |  |
| 36,184 | `themoviesflix.surf` | MoviesFlix | mirror |  |
| 53,126 | `9xflix.esq` | 9xflix | mirror |  |
| 53,138 | `bollyflix.bi` | BollyFlix | mirror |  |
| 53,139 | `bollyflix.photo` | BollyFlix | mirror |  |
| 53,140 | `bollyflix1.lol` | BollyFlix | mirror |  |
| 68,687 | `flixtor.li` | Flixtor | mirror |  |
| 70,361 | `myflixerz.day` | MyFlixer | mirror |  |
| 75,830 | `flixtor.vip` | Flixtor | mirror |  |
| 77,062 | `myflixer.win` | MyFlixer | mirror |  |
| 92,468 | `bollyflix.nz` | BollyFlix | unclear | Could be a local business: a New Zealand ending on a name that reads as Bollywood + flix |
| 104,246 | `sflix.rocks` | SFlix | mirror |  |
| 134,701 | `themoviesflix.xin` | MoviesFlix | mirror |  |
| 136,043 | `sflix.today` | SFlix | mirror |  |
| 147,039 | `themoviesflix.here` | MoviesFlix | mirror |  |
| 147,811 | `bolly-flix.club` | BollyFlix | mirror |  |
| 147,897 | `themoviesflix.fly` | MoviesFlix | mirror |  |
| 149,385 | `pelisflix1.kim` | PelisFlix | mirror |  |
| 178,461 | `sflix.run` | SFlix | mirror |  |
| 201,150 | `pelisflixhd.love` | PelisFlix | mirror |  |
| 201,250 | `sflix.win` | SFlix | mirror |  |
| 214,424 | `9xflix.fi` | 9xflix | mirror |  |
| 214,425 | `9xflix.now` | 9xflix | mirror |  |
| 214,426 | `9xflix.tools` | 9xflix | mirror |  |
| 215,323 | `pelisflix1.cool` | PelisFlix | mirror |  |
| 215,324 | `pelisflix1.dog` | PelisFlix | mirror |  |
| 215,325 | `pelisflix200.dog` | PelisFlix | mirror |  |
| 215,624 | `themoviesflix.ceo` | MoviesFlix | mirror |  |
| 215,625 | `themoviesflix.fast` | MoviesFlix | mirror |  |
| 292,214 | `pelisflix200.team` | PelisFlix | mirror |  |
| 294,020 | `braflix.help` | Braflix | mirror |  |
| 300,710 | `myflixer.art` | MyFlixer | mirror |  |
| 314,636 | `pelisflix200.food` | PelisFlix | mirror |  |
| 314,637 | `themoviesflix.com.cv` | MoviesFlix | mirror |  |
| 316,009 | `pelisflix200.men` | PelisFlix | mirror |  |
| 318,634 | `pelisflix1.team` | PelisFlix | mirror |  |
| 323,548 | `pelisflix1.guru` | PelisFlix | mirror |  |
| 326,088 | `myflixer.sc` | MyFlixer | mirror |  |
| 328,704 | `pelisflix1.center` | PelisFlix | mirror |  |
| 328,705 | `pelisflix200.date` | PelisFlix | mirror |  |
| 330,349 | `pelisflix200.loan` | PelisFlix | mirror |  |
| 338,224 | `1moviesflix.lol` | MoviesFlix | mirror |  |
| 339,256 | `pelisflix200.rest` | PelisFlix | mirror |  |
| 346,136 | `sflix.direct` | SFlix | mirror |  |
| 367,932 | `themoviesflix.sarl` | MoviesFlix | mirror |  |
| 412,463 | `sflix.blue` | SFlix | mirror |  |
| 421,807 | `sflix.to` | SFlix | mirror |  |
| 439,649 | `sflix.film` | SFlix | unclear | One letter + flix, and an ending a film company could use |
| 440,133 | `pelisflixhd.win` | PelisFlix | mirror |  |
| 450,839 | `pelisflix.best` | PelisFlix | mirror |  |
| 472,168 | `myflixerhd.buzz` | MyFlixer | mirror |  |
| 481,406 | `bollyflix.autos` | BollyFlix | mirror |  |
| 485,237 | `9xflix.li` | 9xflix | mirror |  |
| 485,437 | `bollyflix.mobi` | BollyFlix | mirror |  |
| 486,489 | `pelisflix1.tech` | PelisFlix | mirror |  |
| 486,490 | `pelisflix1.today` | PelisFlix | mirror |  |
| 486,491 | `pelisflix200.city` | PelisFlix | mirror |  |
| 486,492 | `pelisflix200.dev` | PelisFlix | mirror |  |
| 486,493 | `pelisflix200.store` | PelisFlix | mirror |  |
| 486,934 | `themoviesflix.garden` | MoviesFlix | mirror |  |
| 549,852 | `flixtor.nu` | Flixtor | mirror |  |
| 583,949 | `sflix.ws` | SFlix | mirror |  |
| 630,307 | `braflix.me` | Braflix | mirror |  |
| 650,054 | `myflixerz.stream` | MyFlixer | mirror |  |
| 671,546 | `sflix.icu` | SFlix | mirror |  |
| 699,140 | `flixtor.guru` | Flixtor | mirror |  |
| 718,829 | `flixtor.it` | Flixtor | mirror |  |
| 740,018 | `flixtor.ch` | Flixtor | mirror |  |
| 740,555 | `bflix.mx` | BFlix | unclear | One letter + flix, and a Mexican ending a local business could use |
| 745,566 | `bflix.gold` | BFlix | mirror |  |
| 768,561 | `braflix.uk` | Braflix | unclear | Could be an ordinary shop or service: a UK ending on a short name |
| 786,423 | `flixtor.fi` | Flixtor | mirror |  |
| 786,424 | `flixtor.info` | Flixtor | mirror |  |
| 815,341 | `myflixerz.page` | MyFlixer | mirror |  |
| 823,117 | `pelisflix.im` | PelisFlix | mirror |  |
| 823,118 | `pelisflix1.love` | PelisFlix | mirror |  |
| 834,925 | `sflix2.me` | SFlix | mirror |  |
| 858,354 | `myflixer.vg` | MyFlixer | mirror |  |
| 868,410 | `pelisflix1.gold` | PelisFlix | mirror |  |
| 871,845 | `myflixerz.to` | MyFlixer | mirror |  |
| 872,236 | `moviesflix.boo` | MoviesFlix | mirror |  |
| 919,426 | `myflixer.men` | MyFlixer | mirror |  |
| 960,905 | `myflixerz.app` | MyFlixer | mirror |  |
| 966,235 | `sflix.gd` | SFlix | mirror |  |
| 987,331 | `pelisflix200.bond` | PelisFlix | mirror |  |
| 991,938 | `bflix.vg` | BFlix | mirror |  |
| 996,495 | `sflix3.com` | SFlix | mirror |  |
| 999,533 | `pelisflix1.forum` | PelisFlix | mirror |  |
