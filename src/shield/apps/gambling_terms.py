"""L1b keyword data only. These terms are clues, not a list of unlawful apps."""

PHRASES = (
    ('betting',), ('bet',), ('satta',), ('matka',), ('teen', 'patti'),
    ('teenpatti',), ('colour', 'prediction'), ('color', 'prediction'),
    ('colourprediction',), ('colorprediction',), ('casino',), ('jackpot',),
    ('lottery',), ('aviator',), ('crash', 'game'), ('crashgame',),
)
RUMMY = frozenset(('rummy',))
MONEY = frozenset(('cash', 'earn'))
RUMMY_COMPOUNDS = frozenset(('rummycash', 'cashrummy', 'rummyearn', 'earnrummy'))
