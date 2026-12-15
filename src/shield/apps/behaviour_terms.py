"""Hand-written metadata clues only; never merge downloaded URL lists here."""
# Snapshot of the hand-written SHORTENERS + SHORTENERS_ADDED declarations in
# shield/links/platforms.py. That module merges a downloaded list at import.
SHORTENERS = frozenset(('bit.ly', 'tinyurl.com', 't.co', 'goo.gl', 'is.gd', 'cutt.ly', 'rb.gy',
    'shorturl.at', 'ow.ly', 'tiny.cc', 'rebrand.ly', 's.id', 't.ly', 'buff.ly', 'v.gd', 'bl.ink',
    'short.io', 'j.mp', 'adf.ly', 'shorte.st', 'clck.ru', 'tiny.one', 'bit.do', 'soo.gd',
    'zd.lc', 'g5.lu', 'lnk.ink', 'gg.gg', 'x.gd', 'qrco.de', 'tr.ee', 'shorturl.asia',
    'cutt.us', 'ouo.io', 'kutt.it', 'short.gy'))
# Filename clues verified against RedNaga APKiD's APK rules/maintainer issue:
# https://github.com/rednaga/APKiD/blob/master/apkid/rules/apk/packers.yara
# https://github.com/rednaga/APKiD/issues/1
# We use exact filename facts as weak clues, not the YARA rules/code. The
# handoff's libexec.so example is not in that source, so it is not asserted.
PACKER_LIBRARIES = frozenset(('libjiagu.so', 'libmobisec.so', 'libDexHelper.so', 'libprotectClass.so'))
TINY_CLASSES = 3
OPAQUE_MIN_BYTES = 1024 * 1024
