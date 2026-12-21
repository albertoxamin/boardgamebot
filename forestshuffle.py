"""Forest Shuffle engine (FB-0308).

Pure, serialisable-dict engine for Forest Shuffle (Kosch,
Lookout Games, 2023), base game only, following the Lookout
rulebook/appendix and the Board Game Arena implementation
(version 261030-1057, table 965893393; art and card data in
sources/forestshuffle/bga/).

161 cards: 66 trees (8 species), 48 vertical dweller cards
(top/bottom halves), 44 horizontal dweller cards (left/right
halves) and 3 winter cards.  Setup removes 30/20/10/0 cards
unseen for 2/3/4/5 players; the winter cards go into the bottom
third of the deck (2 shuffled into the bottom pile, 1 on top of
it, the other piles on top).  Everyone is dealt 6 and may
mulligan once if they hold no tree.  A turn is either draw 2
cards one at a time from the deck and/or the clearing (hand
limit 10) or play 1 card: pay its cost into the clearing (any
card may instead be played face down free as a tree sapling).
Playing a real tree reveals the top deck card into the clearing.
Dwellers tuck into the top/bottom (vertical cards) or left/right
(horizontal cards) slot of a tree or sapling; European Hares may
share a slot without limit, Common Toads up to 2.  If every
payment card shows the played card's tree symbol (on either
half), the card's bonus applies after its effect.  At the end of
a turn a clearing of 10+ cards is emptied into the box.  The
first two winter cards drawn/revealed are set aside and replaced;
the third ends the game immediately and forests are scored
(cave cards 1 point each; ties go to the most cave cards).

Documented choices where the appendix is silent: receiving cards
is capped by the 10-card hand limit; mushroom triggers fire on
any later play (paid, free, Mole or Gnat) once the mushroom is
in the forest, including later in the same turn, and the draw
happens after paying, before the played card's effect/bonus;
a sapling (face down) has no tree symbol, so it does not trigger
Chanterelle and does not count for Red Deer's tree symbols,
while it does count as a tree for Sycamore, Moss and the Great
Spotted Woodpecker (appendix); Roe Deer counts every forest
card showing its tree symbol (trees of that species plus
dwellers whose played half bears it); Mole sub-plays resolve
one at a time (place, pay, effect, bonus) restricted to the
hand held when the Mole was played, instead of the appendix's
place-all-then-pay-all-then-effects batching.
"""
import copy
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 5
HAND_LIMIT = 10
REMOVE = {2: 30, 3: 20, 4: 10, 5: 0}
TREE_SPECIES = ("Linden", "Oak", "Silver Fir", "Birch", "Beech",
                "Sycamore", "Douglas Fir", "Horse Chestnut")
SLOTS = ("top", "bottom", "left", "right")
# Which slots each dweller half may occupy, by card type + half.
HALF_SLOTS = {("vCard", 0): "top", ("vCard", 1): "bottom",
              ("hCard", 0): "left", ("hCard", 1): "right"}

# Generated from BGA modules/js/card.js (SPECIES_DATA /
# CARDS_DATA, basic deck) - see sources/forestshuffle/bga/.
# name: (cost, tags, type, effect, bonus, points)
SPECIES = {
    'Barbastelle Bat': (1, ('Bat',), 'hCard',
        '', '', 'Gain 5 points if you have at least 3 different bat species'),
    "Bechstein's Bat": (1, ('Bat',), 'hCard',
        '', '', 'Gain 5 points if you have at least 3 different bat species'),
    'Beech': (1, ('Tree',), 'Tree',
        'Receive 1 card', '', 'Gain 5 points if you have at least 4 Beeches'),
    'Beech Marten': (1, ('Paw',), 'hCard',
        'Receive 1 card', '', 'Gain 5 points per fully occupied tree'),
    'Birch': (0, ('Tree',), 'Tree',
        'Receive 1 card', '', 'Gain 1 point'),
    'Blackberries': (0, ('Plant',), 'vCard',
        '', '', 'Gain 2 points for each card with a plant symbol'),
    'Brown Bear': (3, ('Paw',), 'hCard',
        'Place all cards from the clearing in your cave', 'Receive 1 card and take another turn after this one', ''),
    'Brown Long-Eared Bat': (1, ('Bat',), 'hCard',
        '', '', 'Gain 5 points if you have at least 3 different bat species'),
    'Bullfinch': (1, ('Bird',), 'vCard',
        '', '', 'Gain 2 points for each card with an insect symbol'),
    'Camberwell Beauty': (0, ('Insect', 'Butterfly'), 'vCard',
        '', '', 'Gain points for each set of different butterflies'),
    'Chaffinch': (1, ('Bird',), 'vCard',
        '', '', "5 points if it's on a Beech"),
    'Chanterelle': (2, ('Mushroom',), 'vCard',
        'Whenever you play a card with a tree symbol receive 1 card', '', ''),
    'Common Toad': (0, ('Amphibian',), 'vCard',
        'Up to 2 Common Toads may share this spot', '', 'Gain 5 points if 2 Common Toads share this spot'),
    'Douglas Fir': (2, ('Tree',), 'Tree',
        '', 'Take another turn after this one', 'Gain 5 points'),
    'Eurasian Jay': (1, ('Bird',), 'vCard',
        'Take another turn after this one', '', 'Gain 3 points'),
    'European Badger': (1, ('Paw',), 'hCard',
        '', 'Play a card with a paw symbol for free (you can’t use its effect or bonus)', 'Gain 2 points'),
    'European Fat Dormouse': (1, ('Paw',), 'hCard',
        '', '', 'Gain 15 points if a bat also occupies this tree'),
    'European Hare': (0, ('Paw',), 'hCard',
        'Any number of European Hares may share this spot', '', 'Gain 1 point for each European Hare'),
    'Fallow Deer': (2, ('Cloven-hoofed animal', 'Deer'), 'hCard',
        '', 'Receive 2 cards', 'Gain 3 points for each card with cloven-hoofed animal symbol'),
    'Fire Salamander': (1, ('Amphibian',), 'vCard',
        '', 'Play a card with a paw symbol for free (you can’t use its effect or bonus)', 'Gain points according to the number of Fire Salamander you have'),
    'Fireflies': (0, ('Insect',), 'vCard',
        '', '', 'Gain points according to the number of Fireflies you have'),
    'Fly Agaric': (2, ('Mushroom',), 'vCard',
        'Whenever you play a card with a paw symbol receive 1 card', '', ''),
    'Gnat': (0, ('Insect',), 'hCard',
        'Play any number of bat cards for free', '', 'Gain 1 point for each card with a bat symbol'),
    'Goshawk': (2, ('Bird',), 'vCard',
        '', '', 'Gain 3 points for each card with a bird symbol'),
    'Great Spotted Woodpecker': (1, ('Bird',), 'vCard',
        'Receive 1 card', '', 'Gain 10 points if no other forest has more trees'),
    'Greater Horseshoe Bat': (1, ('Bat',), 'hCard',
        '', '', 'Gain 5 points if you have at least 3 different bat species'),
    'Hedgehog': (1, ('Paw',), 'vCard',
        '', 'Receive 1 card', 'Gain 2 points for each card with a butterfly symbol'),
    'Horse Chestnut': (1, ('Tree',), 'Tree',
        '', '', 'Gain points according to the number of Horse Chestnuts you have'),
    'Large Tortoiseshell': (0, ('Insect', 'Butterfly'), 'vCard',
        '', '', 'Gain points for each set of different butterflies'),
    'Linden': (1, ('Tree',), 'Tree',
        '', '', 'Gain 1 point or 3 points if no other forest has more Linden Trees'),
    'Lynx': (1, ('Paw',), 'hCard',
        '', '', 'Gain 10 points if you have at least 1 Roe Deer'),
    'Mole': (2, ('Paw',), 'vCard',
        'immediately play any number of cards by paying their cost', '', ''),
    'Moss': (0, ('Plant',), 'vCard',
        '', '', 'Gain 10 points if you have at least 10 trees'),
    'Oak': (2, ('Tree',), 'Tree',
        '', 'Take another turn after this one', 'Gain 10 points if you have all 8 different tree species'),
    'Parasol Mushroom': (2, ('Mushroom',), 'vCard',
        'Whenever you play a card below a tree receive 1 card', '', ''),
    'Peacock Butterfly': (0, ('Insect', 'Butterfly'), 'vCard',
        '', '', 'Gain points for each set of different butterflies'),
    'Penny Bun': (2, ('Mushroom',), 'vCard',
        'Whenever you play a card atop a tree receive 1 card', '', ''),
    'Pond Turtle': (2, ('Amphibian',), 'vCard',
        'Receive 1 card', '', 'Gain 5 points'),
    'Purple Emperor': (0, ('Insect', 'Butterfly'), 'vCard',
        '', '', 'Gain points for each set of different butterflies'),
    'Raccoon': (1, ('Paw',), 'hCard',
        'Place any number of cards from hand in your cave; draw an equal number of cards from the deck', '', ''),
    'Red Deer': (2, ('Cloven-hoofed animal', 'Deer'), 'hCard',
        '', 'Play a card with a deer symbol for free (you can’t use its effect or bonus)', 'Gain 1 point for each card with a tree or plant symbol'),
    'Red Fox': (2, ('Paw',), 'hCard',
        'Receive 1 card for each European Hare', '', 'Gain 2 points for each European Hare'),
    'Red Squirrel': (0, ('Paw',), 'vCard',
        '', '', 'Gain 5 points if it’s on an Oak'),
    'Roe Deer': (2, ('Cloven-hoofed animal', 'Deer'), 'hCard',
        '', 'Receive 1 card', 'Gain 3 points for each card with a matching tree symbol'),
    'Silver Fir': (2, ('Tree',), 'Tree',
        '', 'Play a card with a paw symbol for free (you can’t use its effect or bonus)', 'Gain 2 points for each card attached to this Silver Fir'),
    'Silver-Washed Fritillary': (0, ('Insect', 'Butterfly'), 'vCard',
        '', '', 'Gain points for each set of different butterflies'),
    'Squeaker': (0, ('Cloven-hoofed animal',), 'hCard',
        '', '', 'Gain 1 point'),
    'Stag Beetle': (2, ('Insect',), 'vCard',
        '', 'Play a card with a bird symbol for free (you can’t use its effect or bonus)', 'Gain 1 point for each card with a paw symbol'),
    'Sycamore': (2, ('Tree',), 'Tree',
        '', '', 'Gain 1 point for each card with a tree symbol'),
    'Tawny Owl': (2, ('Bird',), 'vCard',
        'Receive 1 card', 'Receive 2 cards', 'Gain 5 points'),
    'Tree Ferns': (1, ('Plant',), 'vCard',
        'Receive 1 card', '', 'Gain 6 point for each card with an amphibian symbol'),
    'Tree Frog': (0, ('Amphibian',), 'vCard',
        '', '', 'Gain 5 points for each Gnat'),
    'Violet Carpenter Bee': (1, ('Insect',), 'hCard',
        'The tree this bee occupies counts as one additional tree of its type', '', ''),
    'Wild Boar': (2, ('Cloven-hoofed animal',), 'hCard',
        '', '', 'Gain 10 points if you have at least 1 Squeaker'),
    'Wild Strawberries': (0, ('Plant',), 'vCard',
        '', '', 'Gain 10 points if you have all 8 different tree species'),
    'Wolf': (3, ('Paw',), 'hCard',
        'Receive 1 card for each Deer', 'Take another turn after this one', 'Gain 5 points for each card with a deer symbol'),
    'Wood Ant': (1, ('Insect',), 'vCard',
        '', '', 'Gain 2 points for each card below a tree'),
}

# id: (type, species halves, tree symbols per half).
# Trees/winter have one entry; vCards top/bottom;
# hCards left/right (verified against the sprite sheets).
CARDS = {
    1: ('Tree', ('Linden',), ('Linden',)),
    2: ('Tree', ('Linden',), ('Linden',)),
    3: ('Tree', ('Linden',), ('Linden',)),
    4: ('Tree', ('Linden',), ('Linden',)),
    5: ('Tree', ('Linden',), ('Linden',)),
    6: ('Tree', ('Linden',), ('Linden',)),
    7: ('Tree', ('Linden',), ('Linden',)),
    8: ('Tree', ('Linden',), ('Linden',)),
    9: ('Tree', ('Linden',), ('Linden',)),
    10: ('Tree', ('Oak',), ('Oak',)),
    11: ('Tree', ('Oak',), ('Oak',)),
    12: ('Tree', ('Oak',), ('Oak',)),
    13: ('Tree', ('Oak',), ('Oak',)),
    14: ('Tree', ('Oak',), ('Oak',)),
    15: ('Tree', ('Oak',), ('Oak',)),
    16: ('Tree', ('Oak',), ('Oak',)),
    17: ('Tree', ('Silver Fir',), ('Silver Fir',)),
    18: ('Tree', ('Silver Fir',), ('Silver Fir',)),
    19: ('Tree', ('Silver Fir',), ('Silver Fir',)),
    20: ('Tree', ('Silver Fir',), ('Silver Fir',)),
    21: ('Tree', ('Silver Fir',), ('Silver Fir',)),
    22: ('Tree', ('Silver Fir',), ('Silver Fir',)),
    23: ('Tree', ('Birch',), ('Birch',)),
    24: ('Tree', ('Birch',), ('Birch',)),
    25: ('Tree', ('Birch',), ('Birch',)),
    26: ('Tree', ('Birch',), ('Birch',)),
    27: ('Tree', ('Birch',), ('Birch',)),
    28: ('Tree', ('Birch',), ('Birch',)),
    29: ('Tree', ('Birch',), ('Birch',)),
    30: ('Tree', ('Birch',), ('Birch',)),
    31: ('Tree', ('Birch',), ('Birch',)),
    32: ('Tree', ('Birch',), ('Birch',)),
    33: ('Tree', ('Beech',), ('Beech',)),
    34: ('Tree', ('Beech',), ('Beech',)),
    35: ('Tree', ('Beech',), ('Beech',)),
    36: ('Tree', ('Beech',), ('Beech',)),
    37: ('Tree', ('Beech',), ('Beech',)),
    38: ('Tree', ('Beech',), ('Beech',)),
    39: ('Tree', ('Beech',), ('Beech',)),
    40: ('Tree', ('Beech',), ('Beech',)),
    41: ('Tree', ('Beech',), ('Beech',)),
    42: ('Tree', ('Beech',), ('Beech',)),
    43: ('Tree', ('Sycamore',), ('Sycamore',)),
    44: ('Tree', ('Sycamore',), ('Sycamore',)),
    45: ('Tree', ('Sycamore',), ('Sycamore',)),
    46: ('Tree', ('Sycamore',), ('Sycamore',)),
    47: ('Tree', ('Sycamore',), ('Sycamore',)),
    48: ('Tree', ('Sycamore',), ('Sycamore',)),
    49: ('Tree', ('Douglas Fir',), ('Douglas Fir',)),
    50: ('Tree', ('Douglas Fir',), ('Douglas Fir',)),
    51: ('Tree', ('Douglas Fir',), ('Douglas Fir',)),
    52: ('Tree', ('Douglas Fir',), ('Douglas Fir',)),
    53: ('Tree', ('Douglas Fir',), ('Douglas Fir',)),
    54: ('Tree', ('Douglas Fir',), ('Douglas Fir',)),
    55: ('Tree', ('Douglas Fir',), ('Douglas Fir',)),
    56: ('Tree', ('Horse Chestnut',), ('Horse Chestnut',)),
    57: ('Tree', ('Horse Chestnut',), ('Horse Chestnut',)),
    58: ('Tree', ('Horse Chestnut',), ('Horse Chestnut',)),
    59: ('Tree', ('Horse Chestnut',), ('Horse Chestnut',)),
    60: ('Tree', ('Horse Chestnut',), ('Horse Chestnut',)),
    61: ('Tree', ('Horse Chestnut',), ('Horse Chestnut',)),
    62: ('Tree', ('Horse Chestnut',), ('Horse Chestnut',)),
    63: ('Tree', ('Horse Chestnut',), ('Horse Chestnut',)),
    64: ('Tree', ('Horse Chestnut',), ('Horse Chestnut',)),
    65: ('Tree', ('Horse Chestnut',), ('Horse Chestnut',)),
    66: ('Tree', ('Horse Chestnut',), ('Horse Chestnut',)),
    67: ('wCard', ('',), ('',)),
    68: ('wCard', ('',), ('',)),
    69: ('wCard', ('',), ('',)),
    70: ('hCard', ('European Hare', 'European Badger'), ('Linden', 'Douglas Fir')),
    71: ('hCard', ('European Hare', 'Greater Horseshoe Bat'), ('Oak', 'Linden')),
    72: ('hCard', ('European Hare', 'Red Fox'), ('Silver Fir', 'Oak')),
    73: ('hCard', ('Raccoon', 'European Hare'), ('Douglas Fir', 'Sycamore')),
    74: ('hCard', ('Wild Boar', 'European Hare'), ('Sycamore', 'Silver Fir')),
    75: ('hCard', ('Brown Long-Eared Bat', 'European Hare'), ('Sycamore', 'Linden')),
    76: ('hCard', ('Raccoon', 'Roe Deer'), ('Silver Fir', 'Beech')),
    77: ('hCard', ('Brown Long-Eared Bat', 'European Badger'), ('Sycamore', 'Douglas Fir')),
    78: ('hCard', ('Barbastelle Bat', 'Wild Boar'), ('Horse Chestnut', 'Oak')),
    79: ('hCard', ('Brown Bear', 'Raccoon'), ('Linden', 'Silver Fir')),
    80: ('hCard', ('Beech Marten', 'Brown Bear'), ('Sycamore', 'Horse Chestnut')),
    81: ('hCard', ('Red Deer', 'Brown Bear'), ('Linden', 'Beech')),
    82: ('hCard', ('Barbastelle Bat', 'Beech Marten'), ('Silver Fir', 'Horse Chestnut')),
    83: ('hCard', ('Lynx', 'European Hare'), ('Douglas Fir', 'Birch')),
    84: ('hCard', ('Wild Boar', 'Beech Marten'), ('Birch', 'Oak')),
    85: ('hCard', ('European Badger', 'Gnat'), ('Horse Chestnut', 'Oak')),
    86: ('hCard', ('Red Fox', 'Violet Carpenter Bee'), ('Linden', 'Douglas Fir')),
    87: ('hCard', ('Wild Boar', 'Roe Deer'), ('Sycamore', 'Horse Chestnut')),
    88: ('hCard', ('Fallow Deer', 'Wild Boar'), ('Linden', 'Douglas Fir')),
    89: ('hCard', ('Fallow Deer', 'Roe Deer'), ('Linden', 'Birch')),
    90: ('hCard', ('Red Deer', 'Fallow Deer'), ('Silver Fir', 'Sycamore')),
    91: ('hCard', ('Violet Carpenter Bee', 'Lynx'), ('Douglas Fir', 'Beech')),
    92: ('hCard', ('European Fat Dormouse', 'Barbastelle Bat'), ('Beech', 'Oak')),
    93: ('hCard', ('Greater Horseshoe Bat', 'European Fat Dormouse'), ('Beech', 'Douglas Fir')),
    94: ('hCard', ('Red Fox', 'Wolf'), ('Linden', 'Silver Fir')),
    95: ('hCard', ('European Fat Dormouse', 'Brown Long-Eared Bat'), ('Silver Fir', 'Beech')),
    96: ('hCard', ("Bechstein's Bat", 'European Fat Dormouse'), ('Beech', 'Oak')),
    97: ('hCard', ('Gnat', 'Violet Carpenter Bee'), ('Birch', 'Douglas Fir')),
    98: ('hCard', ('Wolf', 'Gnat'), ('Douglas Fir', 'Horse Chestnut')),
    99: ('hCard', ('Roe Deer', 'Squeaker'), ('Linden', 'Sycamore')),
    100: ('hCard', ("Bechstein's Bat", 'Wolf'), ('Oak', 'Silver Fir')),
    101: ('hCard', ('Roe Deer', 'Lynx'), ('Silver Fir', 'Linden')),
    102: ('hCard', ('Beech Marten', "Bechstein's Bat"), ('Beech', 'Birch')),
    103: ('hCard', ('European Hare', 'Red Deer'), ('Beech', 'Horse Chestnut')),
    104: ('hCard', ('Wolf', 'Greater Horseshoe Bat'), ('Sycamore', 'Linden')),
    105: ('hCard', ('Squeaker', 'Red Deer'), ('Horse Chestnut', 'Oak')),
    106: ('hCard', ('Red Fox', 'Squeaker'), ('Beech', 'Oak')),
    107: ('hCard', ('Lynx', 'Raccoon'), ('Douglas Fir', 'Birch')),
    108: ('hCard', ('Squeaker', 'Lynx'), ('Oak', 'Silver Fir')),
    109: ('hCard', ('European Hare', 'Beech Marten'), ('Birch', 'Horse Chestnut')),
    110: ('hCard', ('Lynx', 'Red Fox'), ('Horse Chestnut', 'Douglas Fir')),
    111: ('hCard', ('European Hare', 'Red Deer'), ('Birch', 'Horse Chestnut')),
    112: ('hCard', ('Violet Carpenter Bee', 'European Hare'), ('Silver Fir', 'Sycamore')),
    113: ('hCard', ('European Badger', 'Fallow Deer'), ('Horse Chestnut', 'Birch')),
    114: ('vCard', ('Goshawk', 'Moss'), ('Douglas Fir', 'Linden')),
    115: ('vCard', ('Great Spotted Woodpecker', 'Wood Ant'), ('Linden', 'Birch')),
    116: ('vCard', ('Chaffinch', 'Wood Ant'), ('Birch', 'Beech')),
    117: ('vCard', ('Tawny Owl', 'Stag Beetle'), ('Beech', 'Sycamore')),
    118: ('vCard', ('Silver-Washed Fritillary', 'Fire Salamander'), ('Oak', 'Horse Chestnut')),
    119: ('vCard', ('Purple Emperor', 'Pond Turtle'), ('Horse Chestnut', 'Sycamore')),
    120: ('vCard', ('Camberwell Beauty', 'Pond Turtle'), ('Sycamore', 'Birch')),
    121: ('vCard', ('Large Tortoiseshell', 'Fire Salamander'), ('Silver Fir', 'Douglas Fir')),
    122: ('vCard', ('Bullfinch', 'Tree Frog'), ('Douglas Fir', 'Linden')),
    123: ('vCard', ('Chaffinch', 'Stag Beetle'), ('Sycamore', 'Birch')),
    124: ('vCard', ('Goshawk', 'Wood Ant'), ('Silver Fir', 'Beech')),
    125: ('vCard', ('Great Spotted Woodpecker', 'Common Toad'), ('Linden', 'Oak')),
    126: ('vCard', ('Eurasian Jay', 'Tree Ferns'), ('Birch', 'Horse Chestnut')),
    127: ('vCard', ('Tawny Owl', 'Wild Strawberries'), ('Beech', 'Sycamore')),
    128: ('vCard', ('Silver-Washed Fritillary', 'Blackberries'), ('Oak', 'Silver Fir')),
    129: ('vCard', ('Purple Emperor', 'Moss'), ('Horse Chestnut', 'Douglas Fir')),
    130: ('vCard', ('Camberwell Beauty', 'Fireflies'), ('Sycamore', 'Linden')),
    131: ('vCard', ('Large Tortoiseshell', 'Blackberries'), ('Silver Fir', 'Birch')),
    132: ('vCard', ('Bullfinch', 'Hedgehog'), ('Douglas Fir', 'Beech')),
    133: ('vCard', ('Peacock Butterfly', 'Hedgehog'), ('Silver Fir', 'Oak')),
    134: ('vCard', ('Red Squirrel', 'Common Toad'), ('Douglas Fir', 'Horse Chestnut')),
    135: ('vCard', ('Red Squirrel', 'Fireflies'), ('Horse Chestnut', 'Sycamore')),
    136: ('vCard', ('Chaffinch', 'Common Toad'), ('Beech', 'Silver Fir')),
    137: ('vCard', ('Eurasian Jay', 'Fireflies'), ('Birch', 'Douglas Fir')),
    138: ('vCard', ('Silver-Washed Fritillary', 'Moss'), ('Beech', 'Linden')),
    139: ('vCard', ('Peacock Butterfly', 'Chanterelle'), ('Oak', 'Silver Fir')),
    140: ('vCard', ('Peacock Butterfly', 'Fireflies'), ('Horse Chestnut', 'Beech')),
    141: ('vCard', ('Large Tortoiseshell', 'Mole'), ('Sycamore', 'Oak')),
    142: ('vCard', ('Goshawk', 'Hedgehog'), ('Silver Fir', 'Horse Chestnut')),
    143: ('vCard', ('Great Spotted Woodpecker', 'Wild Strawberries'), ('Douglas Fir', 'Sycamore')),
    144: ('vCard', ('Eurasian Jay', 'Fly Agaric'), ('Sycamore', 'Silver Fir')),
    145: ('vCard', ('Tawny Owl', 'Penny Bun'), ('Birch', 'Douglas Fir')),
    146: ('vCard', ('Red Squirrel', 'Fire Salamander'), ('Beech', 'Linden')),
    147: ('vCard', ('Purple Emperor', 'Tree Frog'), ('Birch', 'Oak')),
    148: ('vCard', ('Peacock Butterfly', 'Common Toad'), ('Linden', 'Beech')),
    149: ('vCard', ('Camberwell Beauty', 'Tree Frog'), ('Birch', 'Oak')),
    150: ('vCard', ('Bullfinch', 'Parasol Mushroom'), ('Douglas Fir', 'Horse Chestnut')),
    151: ('vCard', ('Goshawk', 'Common Toad'), ('Oak', 'Sycamore')),
    152: ('vCard', ('Eurasian Jay', 'Tree Ferns'), ('Horse Chestnut', 'Silver Fir')),
    153: ('vCard', ('Tawny Owl', 'Common Toad'), ('Sycamore', 'Douglas Fir')),
    154: ('vCard', ('Bullfinch', 'Tree Ferns'), ('Silver Fir', 'Linden')),
    155: ('vCard', ('Red Squirrel', 'Wild Strawberries'), ('Oak', 'Birch')),
    156: ('vCard', ('Silver-Washed Fritillary', 'Blackberries'), ('Oak', 'Beech')),
    157: ('vCard', ('Purple Emperor', 'Fly Agaric'), ('Linden', 'Oak')),
    158: ('vCard', ('Camberwell Beauty', 'Chanterelle'), ('Horse Chestnut', 'Birch')),
    159: ('vCard', ('Large Tortoiseshell', 'Mole'), ('Beech', 'Sycamore')),
    160: ('vCard', ('Chaffinch', 'Parasol Mushroom'), ('Sycamore', 'Silver Fir')),
    161: ('vCard', ('Great Spotted Woodpecker', 'Penny Bun'), ('Linden', 'Douglas Fir')),
}


def card_type(cid):
    return CARDS[cid][0]


def card_species(cid):
    return CARDS[cid][1]


def card_symbols(cid):
    return CARDS[cid][2]


def species_cost(name):
    return SPECIES[name][0]


def species_tags(name):
    return SPECIES[name][1]


def is_tree_card(cid):
    return CARDS[cid][0] == "Tree"


def is_winter(cid):
    return CARDS[cid][0] == "wCard"


def half_name(cid, half):
    return CARDS[cid][1][half]


def half_symbol(cid, half):
    return CARDS[cid][2][half]


def card_label(cid):
    kind, species, symbols = CARDS[cid]
    if kind == "wCard":
        return "❄️ Winter"
    if kind == "Tree":
        return f"🌳 {species[0]} (cost {species_cost(species[0])})"
    return " / ".join(
        f"{name} (cost {species_cost(name)}, {symbols[i]})"
        for i, name in enumerate(species))


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hand": [],
            "cave": [], "forest": []}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "choose",
            "players": [new_player(creator_id, creator_name)],
            "deck": [], "clearing": [], "box": [],
            "winter": 0, "starter": 0, "current": 0,
            "extra_turns": 0, "ctx": {}, "queue": [],
            "winners": [], "winner": None, "events": []}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Forest Shuffle needs 2-5 players."
    rng = rng or random
    winters = [cid for cid in CARDS if is_winter(cid)]
    rest = [cid for cid in CARDS if not is_winter(cid)]
    rng.shuffle(rest)
    removed = rest[:REMOVE[n]]
    rest = rest[REMOVE[n]:]
    # Bottom third: split the remaining cards into three piles;
    # two winters shuffled into the bottom pile, the third winter
    # on top of it, then the other two piles on top.  The deck
    # list is drawn from the end, so the bottom pile comes first.
    third = len(rest) // 3
    piles = [rest[:third], rest[third:2 * third], rest[2 * third:]]
    bottom = piles[0] + winters[:2]
    rng.shuffle(bottom)
    deck = bottom + [winters[2]] + piles[1] + piles[2]
    g["deck"] = deck
    g["clearing"] = []
    g["box"] = list(removed)
    g["winter"] = 0
    for p in g["players"]:
        p["hand"] = []
        p["cave"] = []
        p["forest"] = []
    g["starter"] = rng.randrange(n)
    g["current"] = g["starter"]
    g["extra_turns"] = 0
    g["ctx"] = {}
    g["queue"] = []
    g["winners"] = []
    g["winner"] = None
    g["phase"] = "play"
    for _ in range(6):
        for p in g["players"]:
            p["hand"].append(g["deck"].pop())
    # Mulligan once, in turn order, for anyone without a tree.
    queue = []
    for k in range(n):
        idx = (g["starter"] + k) % n
        if not any(is_tree_card(cid)
                   for cid in g["players"][idx]["hand"]):
            queue.append(idx)
    g["ctx"] = {"mulligan_queue": queue}
    g["step"] = "mulligan" if queue else "choose"
    g["events"] = ["🌲 Forest Shuffle started — "
                   f"{g['players'][g['starter']]['name']} begins. "
                   "Draw 2 cards or play 1 card!"]
    return None


def actor_index(g):
    if g["phase"] != "play":
        return None
    if g["step"] == "mulligan":
        queue = g["ctx"].get("mulligan_queue") or []
        return queue[0] if queue else g["current"]
    return g["current"]


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ---------------------------------------------------------------- scoring

def _forest_entries(forest):
    """(tree_index, slot, cid, half, species) for every dweller."""
    out = []
    for ti, tree in enumerate(forest):
        for slot in SLOTS:
            for cid, half in tree["slots"][slot]:
                out.append((ti, slot, cid, half,
                            half_name(cid, half)))
    return out


def _forest_stats(g, idx, forest=None, cave_count=None):
    """Counts the scoring rules need for one player's forest."""
    p = g["players"][idx]
    forest = p["forest"] if forest is None else forest
    if cave_count is None:
        cave_count = len(p["cave"])
    species = {}
    tags = {}
    tree_counts = {name: 0 for name in TREE_SPECIES}
    symbols = {name: 0 for name in TREE_SPECIES}
    bees_on = {name: 0 for name in TREE_SPECIES}
    bees = 0
    real_trees = 0
    fully = 0
    below = 0
    for tree in forest:
        if not tree["sapling"]:
            real_trees += 1
            name = card_species(tree["card"])[0]
            tree_counts[name] += 1
            symbols[name] += 1
            species[name] = species.get(name, 0) + 1
            tags["Tree"] = tags.get("Tree", 0) + 1
        if all(tree["slots"][slot] for slot in SLOTS):
            fully += 1
        below += len(tree["slots"]["bottom"])
    for ti, slot, cid, half, name in _forest_entries(forest):
        species[name] = species.get(name, 0) + 1
        for tag in species_tags(name):
            tags[tag] = tags.get(tag, 0) + 1
        symbol = half_symbol(cid, half)
        if symbol in symbols:
            symbols[symbol] += 1
        if name == "Violet Carpenter Bee":
            bees += 1
            host = forest[ti]
            if not host["sapling"]:
                bees_on[card_species(host["card"])[0]] += 1
    # Bee-adjusted counts for Linden/Beech/Horse Chestnut scoring.
    adjusted = dict(tree_counts)
    for name in ("Linden", "Beech", "Horse Chestnut"):
        adjusted[name] += bees_on[name]
    return {"species": species, "tags": tags,
            "tree_counts": tree_counts, "adjusted": adjusted,
            "symbols": symbols, "bees": bees,
            "trees": len(forest), "real_trees": real_trees,
            "fully": fully, "below": below,
            "cave": cave_count, "forest": forest}


def _butterfly_points(counts):
    """Sets of different butterflies: 1/2/3/4/5 different score
    0/3/6/12/20; several sets allowed, each card in one set."""
    values = [0, 0, 3, 6, 12, 20]
    remaining = sorted((c for c in counts if c), reverse=True)
    total = 0
    while remaining:
        size = len(remaining)
        total += values[min(size, 5)]
        remaining = [c - 1 for c in remaining if c - 1 > 0]
    return total


def _score_stats(g, idx, st, others):
    sp, tags = st["species"], st["tags"]
    total = st["cave"]  # 1 point per cave card
    # Trees.
    linden_each = 3 if all(st["adjusted"]["Linden"]
                           >= o["adjusted"]["Linden"]
                           for o in others) else 1
    total += linden_each * st["tree_counts"]["Linden"]
    all_eight = all(st["tree_counts"][name] for name in TREE_SPECIES)
    if all_eight:
        total += 10 * st["tree_counts"]["Oak"]
        total += 10 * sp.get("Wild Strawberries", 0)
    for tree in st["forest"]:
        if not tree["sapling"] \
                and card_species(tree["card"])[0] == "Silver Fir":
            total += 2 * sum(len(tree["slots"][slot])
                             for slot in SLOTS)
    total += st["tree_counts"]["Birch"]
    if st["adjusted"]["Beech"] >= 4:
        total += 5 * st["tree_counts"]["Beech"]
    total += st["trees"] * st["tree_counts"]["Sycamore"]
    total += 5 * st["tree_counts"]["Douglas Fir"]
    hc = min(st["adjusted"]["Horse Chestnut"], 7)
    total += [0, 1, 4, 9, 16, 25, 36, 49][hc]
    # Per-tag and per-species dwellers.
    total += 2 * sp.get("Blackberries", 0) * tags.get("Plant", 0)
    total += 2 * sp.get("Bullfinch", 0) * tags.get("Insect", 0)
    total += 3 * sp.get("Goshawk", 0) * tags.get("Bird", 0)
    total += 2 * sp.get("Hedgehog", 0) * tags.get("Butterfly", 0)
    total += sp.get("Stag Beetle", 0) * tags.get("Paw", 0)
    total += 6 * sp.get("Tree Ferns", 0) * tags.get("Amphibian", 0)
    total += 2 * sp.get("Wood Ant", 0) * st["below"]
    total += sp.get("Red Deer", 0) * (st["real_trees"]
                                      + tags.get("Plant", 0))
    total += 3 * sp.get("Fallow Deer", 0) \
        * tags.get("Cloven-hoofed animal", 0)
    total += 5 * sp.get("Wolf", 0) * tags.get("Deer", 0)
    total += sp.get("Gnat", 0) * tags.get("Bat", 0)
    total += 5 * sp.get("Tree Frog", 0) * sp.get("Gnat", 0)
    total += 2 * sp.get("Red Fox", 0) \
        * sp.get("European Hare", 0)
    if sp.get("Roe Deer", 0):
        for ti, slot, cid, half, name in _forest_entries(st["forest"]):
            if name == "Roe Deer":
                total += 3 * st["symbols"][half_symbol(cid, half)]
    if sp.get("Lynx", 0) and sp.get("Roe Deer", 0):
        total += 10 * sp["Lynx"]
    if sp.get("Wild Boar", 0) and sp.get("Squeaker", 0):
        total += 10 * sp["Wild Boar"]
    total += sp.get("Squeaker", 0)
    total += 2 * sp.get("European Badger", 0)
    total += 3 * sp.get("Eurasian Jay", 0)
    total += 5 * sp.get("Pond Turtle", 0)
    total += 5 * sp.get("Tawny Owl", 0)
    total += 5 * sp.get("Beech Marten", 0) * st["fully"]
    # Position-dependent dwellers.
    for ti, slot, cid, half, name in _forest_entries(st["forest"]):
        host = st["forest"][ti]
        host_name = None if host["sapling"] \
            else card_species(host["card"])[0]
        if name == "Chaffinch" and host_name == "Beech":
            total += 5
        elif name == "Red Squirrel" and host_name == "Oak":
            total += 5
        elif name == "European Fat Dormouse":
            if any(half_name(c, h) and "Bat" in species_tags(
                    half_name(c, h))
                   for s in SLOTS for c, h in host["slots"][s]):
                total += 15
        elif name == "Common Toad" \
                and len(host["slots"][slot]) >= 2:
            total += 5
    # Majority / threshold dwellers (bees help Moss/Woodpecker).
    if st["trees"] + st["bees"] >= 10:
        total += 10 * sp.get("Moss", 0)
    if all(st["trees"] + st["bees"] >= o["trees"] + o["bees"]
           for o in others):
        total += 10 * sp.get("Great Spotted Woodpecker", 0)
    # Sets and shared slots.
    hares = sp.get("European Hare", 0)
    total += hares * hares
    bat_species = sum(1 for name, count in sp.items()
                      if count and "Bat" in species_tags(name))
    if bat_species >= 3:
        total += 5 * tags.get("Bat", 0)
    butterfly_counts = [count for name, count in sp.items()
                        if count and "Butterfly" in species_tags(name)]
    total += _butterfly_points(butterfly_counts)
    total += [0, 0, 10, 15, 20][min(sp.get("Fireflies", 0), 4)]
    total += [0, 5, 15, 25][min(sp.get("Fire Salamander", 0), 3)]
    return total


def score(g, idx, forest=None, cave_count=None):
    stats = [_forest_stats(g, i,
                           forest if i == idx else None,
                           cave_count if i == idx else None)
             for i in range(len(g["players"]))]
    others = [st for i, st in enumerate(stats) if i != idx]
    return _score_stats(g, idx, stats[idx], others)


def scores(g):
    if not g["players"]:
        return []
    stats = [_forest_stats(g, i) for i in range(len(g["players"]))]
    return [_score_stats(g, i, stats[i],
                         [st for j, st in enumerate(stats) if j != i])
            for i in range(len(g["players"]))]


def _winners(g):
    """Highest score; ties go to the most cave cards."""
    totals = scores(g)
    best = max(totals)
    tied = [i for i, total in enumerate(totals) if total == best]
    if len(tied) > 1:
        most_cave = max(len(g["players"][i]["cave"]) for i in tied)
        tied = [i for i in tied
                if len(g["players"][i]["cave"]) == most_cave]
    return [g["players"][i]["name"] for i in tied], tied[0]


# ---------------------------------------------------------------- helpers

def _slot_for(cid, half):
    return HALF_SLOTS[(card_type(cid), half)]


def _legal_placements(p, cid, half):
    """[(tree_index, slot)] a dweller half may tuck into."""
    slot = _slot_for(cid, half)
    name = half_name(cid, half)
    out = []
    for ti, tree in enumerate(p["forest"]):
        occupants = tree["slots"][slot]
        if not occupants:
            out.append((ti, slot))
        elif name == "European Hare" and all(
                half_name(c, h) == "European Hare"
                for c, h in occupants):
            out.append((ti, slot))
        elif name == "Common Toad" and len(occupants) == 1 \
                and half_name(*occupants[0]) == "Common Toad":
            out.append((ti, slot))
    return out


def _playable(p, cid, half):
    """Can this half be played (paid for + somewhere to put it)?"""
    name = half_name(cid, half)
    if len(p["hand"]) - 1 < species_cost(name):
        return False
    if is_tree_card(cid):
        return True
    return bool(_legal_placements(p, cid, half))


def _end_game(g, reason):
    if g["phase"] == "game_end":
        return
    g["phase"] = "game_end"
    g["step"] = "choose"
    g["ctx"] = {}
    g["queue"] = []
    g["winners"], g["winner"] = _winners(g)
    totals = scores(g)
    _event(g, f"❄️ {reason} Game end — "
           + ", ".join(f"{p['name']} {totals[i]}"
                       for i, p in enumerate(g["players"]))
           + f". {', '.join(g['winners'])} wins!")


def _winter_found(g, cid):
    """Set a winter card aside; the third ends the game."""
    g["winter"] += 1
    g["box"].append(cid)
    if g["winter"] >= 3:
        _end_game(g, "The third winter card appeared!")
        return True
    _event(g, f"❄️ Winter card {g['winter']} of 3 — set aside.")
    return False


def _draw_from_deck(g, idx, rng):
    """Draw one card into a hand, replacing winter cards.
    Returns True if a card was taken."""
    p = g["players"][idx]
    while g["deck"]:
        cid = g["deck"].pop()
        if is_winter(cid):
            if _winter_found(g, cid):
                return False
            continue
        p["hand"].append(cid)
        return True
    return False


def _receive(g, idx, count, rng):
    """Receive up to count cards from the deck (hand limit 10)."""
    p = g["players"][idx]
    got = 0
    for _ in range(count):
        if len(p["hand"]) >= HAND_LIMIT or g["phase"] != "play":
            break
        if not _draw_from_deck(g, idx, rng):
            break
        got += 1
    if got:
        _event(g, f"🃏 {p['name']} receives {got} card"
               f"{'s' if got != 1 else ''}.")
    return got


def _reveal_to_clearing(g, rng):
    """A played tree reveals the top deck card into the clearing
    (winter cards are set aside and replaced)."""
    while g["deck"]:
        cid = g["deck"].pop()
        if is_winter(cid):
            if _winter_found(g, cid):
                return
            continue
        g["clearing"].append(cid)
        _event(g, f"🌿 Revealed into the clearing: {card_label(cid)}.")
        return


def _effect_tasks(g, idx, name):
    p = g["players"][idx]
    if name in ("Birch", "Beech", "Great Spotted Woodpecker",
                "Pond Turtle", "Tawny Owl", "Tree Ferns",
                "Beech Marten"):
        return [{"t": "receive", "n": 1}]
    if name == "Eurasian Jay":
        return [{"t": "extra"}]
    if name == "Mole":
        return [{"t": "mole", "allowed": list(p["hand"])}]
    if name == "Gnat":
        return [{"t": "gnat"}]
    if name == "Raccoon":
        return [{"t": "raccoon", "selected": []}]
    if name == "Brown Bear":
        return [{"t": "bear"}]
    if name == "Red Fox":
        hares = sum(1 for _, _, _, _, n
                    in _forest_entries(p["forest"])
                    if n == "European Hare")
        return [{"t": "receive", "n": hares}] if hares else []
    if name == "Wolf":
        deer = sum(1 for _, _, _, _, n
                   in _forest_entries(p["forest"])
                   if "Deer" in species_tags(n))
        return [{"t": "receive", "n": deer}] if deer else []
    return []


def _bonus_tasks(name):
    if name in ("Hedgehog", "Roe Deer"):
        return [{"t": "receive", "n": 1}]
    if name in ("Tawny Owl", "Fallow Deer"):
        return [{"t": "receive", "n": 2}]
    if name in ("Oak", "Douglas Fir", "Wolf"):
        return [{"t": "extra"}]
    if name in ("Fire Salamander", "European Badger", "Silver Fir"):
        return [{"t": "free", "tag": "Paw"}]
    if name == "Stag Beetle":
        return [{"t": "free", "tag": "Bird"}]
    if name == "Red Deer":
        return [{"t": "free", "tag": "Deer"}]
    if name == "Brown Bear":
        return [{"t": "receive", "n": 1}, {"t": "extra"}]
    return []


def _free_candidates(p, tag):
    """[(cid, half)] in hand playable free for a tag bonus."""
    out = []
    for cid in p["hand"]:
        if is_tree_card(cid) or is_winter(cid):
            continue
        for half in (0, 1):
            name = half_name(cid, half)
            if tag in species_tags(name) \
                    and _legal_placements(p, cid, half):
                out.append((cid, half))
    return out


def _bat_candidates(p):
    return _free_candidates(p, "Bat")


def _mushroom_draws(g, idx, cid, half, slot, forest_before):
    """Ongoing mushrooms already in the forest draw after a
    matching play (paid for first, before effect/bonus)."""
    names = [n for _, _, _, _, n in _forest_entries(forest_before)]
    name = half_name(cid, half) if half is not None else None
    triggers = 0
    if is_tree_card(cid):
        triggers += names.count("Chanterelle")
    if name and "Paw" in species_tags(name):
        triggers += names.count("Fly Agaric")
    if slot == "bottom":
        triggers += names.count("Parasol Mushroom")
    if slot == "top":
        triggers += names.count("Penny Bun")
    return triggers


def _finish_play(g, idx, rng, slot=None):
    """Place the ctx card, move payment to the clearing, reveal /
    mushroom draws, then queue effect + bonus (normal/Mole plays
    only; free and Gnat plays get neither)."""
    ctx = g["ctx"]
    cid, half, mode = ctx["cid"], ctx["half"], ctx["mode"]
    payment = list(ctx.get("payment") or [])
    p = g["players"][idx]
    forest_before = copy.deepcopy(p["forest"])
    p["hand"].remove(cid)
    for pay in payment:
        p["hand"].remove(pay)
        g["clearing"].append(pay)
    if ctx.get("sapling"):
        p["forest"].append({"card": cid, "sapling": True,
                            "slots": {s: [] for s in SLOTS}})
        _event(g, f"🌱 {p['name']} plays a tree sapling.")
    elif is_tree_card(cid):
        p["forest"].append({"card": cid, "sapling": False,
                            "slots": {s: [] for s in SLOTS}})
        _event(g, f"🌳 {p['name']} plays {half_name(cid, 0)}"
               + (f", paying {len(payment)}." if payment else "."))
        _reveal_to_clearing(g, rng)
    else:
        ti = ctx["tree"]
        p["forest"][ti]["slots"][slot].append([cid, half])
        host = p["forest"][ti]
        host_name = "sapling" if host["sapling"] \
            else card_species(host["card"])[0]
        _event(g, f"🦉 {p['name']} plays {half_name(cid, half)} "
               f"{slot} of {host_name}"
               + (f", paying {len(payment)}." if payment else "."))
    g["ctx"] = {}
    if g["phase"] != "play":
        return
    if not ctx.get("sapling"):
        draws = _mushroom_draws(g, idx, cid, half, slot,
                                forest_before)
        if draws:
            _event(g, f"🍄 Mushrooms draw {draws} card"
                   f"{'s' if draws != 1 else ''} for {p['name']}.")
            _receive(g, idx, draws, rng)
            if g["phase"] != "play":
                return
    if mode in ("normal", "mole") and not ctx.get("sapling"):
        name = half_name(cid, half)
        symbol = half_symbol(cid, half)
        tasks = _effect_tasks(g, idx, name)
        if payment and all(symbol in card_symbols(pay)
                           for pay in payment):
            bonus = _bonus_tasks(name)
            if bonus:
                _event(g, f"⭐ {p['name']} paid with matching "
                       f"{symbol} symbols — bonus!")
            tasks += bonus
        g["queue"] = tasks + g["queue"]
    _advance(g, rng)


def _end_turn(g, rng):
    if g["phase"] != "play":
        return
    if len(g["clearing"]) >= 10:
        g["box"].extend(g["clearing"])
        g["clearing"] = []
        _event(g, "🧹 The clearing (10+ cards) is emptied "
               "into the box.")
    g["ctx"] = {}
    if g["extra_turns"] > 0:
        g["extra_turns"] -= 1
        _event(g, f"🔁 {g['players'][g['current']]['name']} "
               "takes another turn.")
    else:
        g["current"] = (g["current"] + 1) % len(g["players"])
    g["step"] = "choose"
    if not pending_options(g):
        _end_game(g, "No cards remain to draw or play.")


def _advance(g, rng):
    """Run queued resolutions until a choice is needed, then
    end the turn when the queue is empty."""
    idx = g["current"]
    p = g["players"][idx]
    while g["phase"] == "play" and g["queue"]:
        task = g["queue"][0]
        kind = task["t"]
        if kind == "receive":
            g["queue"].pop(0)
            _receive(g, idx, task["n"], rng)
        elif kind == "extra":
            g["queue"].pop(0)
            g["extra_turns"] += 1
            _event(g, f"🔁 {p['name']} will take another turn.")
        elif kind == "bear":
            g["queue"].pop(0)
            if g["clearing"]:
                p["cave"].extend(g["clearing"])
                _event(g, f"🐻 {p['name']}'s Brown Bear puts "
                       f"{len(g['clearing'])} clearing cards "
                       "in the cave.")
                g["clearing"] = []
        elif kind == "free":
            if not _free_candidates(p, task["tag"]):
                g["queue"].pop(0)
                continue
            g["step"] = "free"
            return
        elif kind == "gnat":
            if not _bat_candidates(p):
                g["queue"].pop(0)
                continue
            g["step"] = "gnat"
            return
        elif kind == "mole":
            g["step"] = "mole"
            return
        elif kind == "raccoon":
            if not p["hand"]:
                g["queue"].pop(0)
                continue
            g["step"] = "raccoon"
            return
        else:
            g["queue"].pop(0)
    if g["phase"] == "play":
        _end_turn(g, rng)


def _start_play(g, idx, cid, half, mode, rng, sapling=False):
    """Begin playing a card: payment step, placement step, or
    straight to resolution for a free tree/sapling."""
    p = g["players"][idx]
    cost = 0 if (sapling or mode in ("free", "gnat")) \
        else species_cost(half_name(cid, half))
    g["ctx"] = {"cid": cid, "half": half, "mode": mode,
                "payment": [], "cost": cost, "sapling": sapling}
    if sapling:
        _finish_play(g, idx, rng)
    elif cost > 0:
        g["step"] = "pay"
    elif is_tree_card(cid):
        _finish_play(g, idx, rng)
    else:
        g["step"] = "place"
    return None


# ---------------------------------------------------------------- options

def _opt(oid, label, enabled=True):
    return {"id": oid, "label": label, "enabled": enabled}


def _draw_options(g, idx):
    p = g["players"][idx]
    opts = []
    if len(p["hand"]) >= HAND_LIMIT:
        return opts
    if g["deck"]:
        opts.append(_opt("draw_deck",
                         f"🃏 Draw from deck ({len(g['deck'])})"))
    for cid in g["clearing"]:
        opts.append(_opt(f"draw_clearing_{cid}",
                         f"🌿 Take from clearing: {card_label(cid)}"))
    return opts


def pending_options(g):
    idx = actor_index(g)
    if idx is None:
        return []
    p = g["players"][idx]
    step = g["step"]
    opts = []
    if step == "mulligan":
        return [_opt("mulligan",
                     "🔀 Mulligan — shuffle hand back, draw 6 new"),
                _opt("keep_hand", "✋ Keep this hand (no tree)")]
    if step == "choose":
        opts += _draw_options(g, idx)
        for cid in p["hand"]:
            if is_tree_card(cid):
                if _playable(p, cid, 0):
                    opts.append(_opt(
                        f"play_{cid}_0",
                        f"🌳 Play {card_label(cid)}"))
            else:
                for half in (0, 1):
                    if _playable(p, cid, half):
                        opts.append(_opt(
                            f"play_{cid}_{half}",
                            f"🦉 Play {half_name(cid, half)} "
                            f"({_slot_for(cid, half)}, cost "
                            f"{species_cost(half_name(cid, half))}, "
                            f"{half_symbol(cid, half)})"))
            opts.append(_opt(f"sapling_{cid}",
                             f"🌱 Play face down as sapling: "
                             f"{card_label(cid)}"))
        return opts
    if step == "drawing":
        left = g["ctx"].get("remaining", 1)
        for opt in _draw_options(g, idx):
            opt = dict(opt)
            opt["label"] += f" — {left} more to draw"
            opts.append(opt)
        return opts
    if step == "pay":
        ctx = g["ctx"]
        name = half_name(ctx["cid"], ctx["half"])
        symbol = half_symbol(ctx["cid"], ctx["half"])
        for cid in p["hand"]:
            if cid == ctx["cid"]:
                continue
            if len(ctx["payment"]) >= ctx["cost"] \
                    and cid not in ctx["payment"]:
                continue  # payment full: only unselect offered
            mark = "✅ " if cid in ctx["payment"] else ""
            match = " ⭐" if symbol in card_symbols(cid) else ""
            opts.append(_opt(f"pay_{cid}",
                             f"{mark}Pay with {card_label(cid)}{match}"))
        ready = len(ctx["payment"]) == ctx["cost"]
        opts.append(_opt("confirm_pay",
                         f"💰 Pay {len(ctx['payment'])}/"
                         f"{ctx['cost']} for {name}"
                         + (" (all matching ⭐ bonus!)"
                            if ready and ctx["payment"] and all(
                                symbol in card_symbols(c)
                                for c in ctx["payment"]) else ""),
                         enabled=ready))
        opts.append(_opt("cancel", "↩️ Cancel"))
        return opts
    if step == "place":
        ctx = g["ctx"]
        cid, half = ctx["cid"], ctx["half"]
        for ti, slot in _legal_placements(p, cid, half):
            host = p["forest"][ti]
            host_name = "sapling" if host["sapling"] \
                else card_species(host["card"])[0]
            shared = " (share)" if host["slots"][slot] else ""
            opts.append(_opt(
                f"place_{ti}_{slot}",
                f"📍 {half_name(cid, half)} {slot} of "
                f"tree {ti + 1} ({host_name}){shared}"))
        opts.append(_opt("cancel", "↩️ Cancel"))
        return opts
    if step == "free":
        task = g["queue"][0]
        for cid, half in _free_candidates(p, task["tag"]):
            opts.append(_opt(
                f"free_{cid}_{half}",
                f"🆓 Play {half_name(cid, half)} free "
                f"({_slot_for(cid, half)})"))
        opts.append(_opt("skip_free",
                         f"⏭️ Skip free {task['tag']} play"))
        return opts
    if step == "gnat":
        for cid, half in _bat_candidates(p):
            opts.append(_opt(
                f"free_{cid}_{half}",
                f"🦇 Play {half_name(cid, half)} free "
                f"({_slot_for(cid, half)})"))
        opts.append(_opt("done_gnat", "✅ Done playing bats"))
        return opts
    if step == "mole":
        task = g["queue"][0]
        allowed = [cid for cid in task["allowed"]
                   if cid in p["hand"]]
        for cid in allowed:
            if is_tree_card(cid):
                if _playable(p, cid, 0):
                    opts.append(_opt(
                        f"mole_{cid}_0",
                        f"🦡 Mole: play {card_label(cid)}"))
            else:
                for half in (0, 1):
                    if _playable(p, cid, half):
                        opts.append(_opt(
                            f"mole_{cid}_{half}",
                            f"🦡 Mole: play {half_name(cid, half)} "
                            f"({_slot_for(cid, half)}, cost "
                            f"{species_cost(half_name(cid, half))})"))
            opts.append(_opt(f"mole_sapling_{cid}",
                             f"🦡🌱 Mole: sapling {card_label(cid)}"))
        opts.append(_opt("done_mole", "✅ Done with Mole"))
        return opts
    if step == "raccoon":
        task = g["queue"][0]
        for cid in p["hand"]:
            mark = "✅ " if cid in task["selected"] else ""
            opts.append(_opt(f"cave_{cid}",
                             f"{mark}🦝 To cave: {card_label(cid)}"))
        opts.append(_opt("confirm_raccoon",
                         f"🦝 Put {len(task['selected'])} in cave, "
                         f"draw {len(task['selected'])}"))
        return opts
    return opts


# ---------------------------------------------------------------- actions

def _parse_card_half(action, prefix):
    parts = action[len(prefix):].split("_")
    if len(parts) != 2:
        return None
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return None


def _take_draw(g, idx, action, rng, remaining):
    p = g["players"][idx]
    if len(p["hand"]) >= HAND_LIMIT:
        return "hand is full (10)"
    if action == "draw_deck":
        if not g["deck"]:
            return "deck is empty"
        got = _draw_from_deck(g, idx, rng)
        if got:
            _event(g, f"🃏 {p['name']} draws from the deck "
                   f"({len(p['hand'])} in hand).")
    elif action.startswith("draw_clearing_"):
        try:
            cid = int(action[len("draw_clearing_"):])
        except ValueError:
            return "unknown card"
        if cid not in g["clearing"]:
            return "that card is not in the clearing"
        g["clearing"].remove(cid)
        p["hand"].append(cid)
        _event(g, f"🌿 {p['name']} takes {card_label(cid)} "
               "from the clearing.")
    else:
        return "draw from the deck or the clearing"
    if g["phase"] != "play":
        return None
    remaining -= 1
    if remaining > 0 and len(p["hand"]) < HAND_LIMIT \
            and (g["deck"] or g["clearing"]):
        g["ctx"] = {"remaining": remaining}
        g["step"] = "drawing"
    else:
        _end_turn(g, rng)
    return None


def apply_action(g, player_index, action_id, rng=None):
    rng = rng or random
    if g["phase"] != "play":
        return "game is not in play"
    idx = actor_index(g)
    if player_index != idx:
        return "not your turn"
    p = g["players"][idx]
    action = str(action_id)
    step = g["step"]

    if step == "mulligan":
        queue = g["ctx"].get("mulligan_queue") or []
        if action == "mulligan":
            hand, p["hand"] = p["hand"], []
            split = len(g["deck"]) // 3
            lower, upper = g["deck"][:split], g["deck"][split:]
            # Keep any winter in the upper part at its bottom so
            # the shuffle cannot pull winter forward.
            winters = [c for c in upper if is_winter(c)]
            upper = [c for c in upper if not is_winter(c)] + hand
            rng.shuffle(upper)
            g["deck"] = lower + winters + upper
            for _ in range(6):
                if g["deck"]:
                    p["hand"].append(g["deck"].pop())
            _event(g, f"🔀 {p['name']} mulligans (no tree).")
        elif action != "keep_hand":
            return "mulligan or keep your hand"
        queue = queue[1:]
        if queue:
            g["ctx"] = {"mulligan_queue": queue}
        else:
            g["ctx"] = {}
            g["step"] = "choose"
        return None

    if step in ("choose", "drawing"):
        if action == "draw_deck" \
                or action.startswith("draw_clearing_"):
            if step == "drawing":
                remaining = g["ctx"].get("remaining", 1)
            else:
                remaining = min(2, HAND_LIMIT - len(p["hand"]))
                if remaining <= 0:
                    return "hand is full (10) — play a card"
            return _take_draw(g, idx, action, rng, remaining)
        if step == "drawing":
            return "finish drawing"
        if action.startswith("sapling_"):
            try:
                cid = int(action[len("sapling_"):])
            except ValueError:
                return "unknown card"
            if cid not in p["hand"]:
                return "that card is not in your hand"
            return _start_play(g, idx, cid, 0, "normal", rng,
                               sapling=True)
        if action.startswith("play_"):
            parsed = _parse_card_half(action, "play_")
            if not parsed:
                return "unknown card"
            cid, half = parsed
            if cid not in p["hand"] or is_winter(cid):
                return "that card is not in your hand"
            if half not in (0, 1) \
                    or (is_tree_card(cid) and half != 0):
                return "unknown half"
            if not _playable(p, cid, half):
                return ("cannot play that (cost or no free slot; "
                        "dwellers need a tree first)")
            return _start_play(g, idx, cid, half, "normal", rng)
        return "draw 2 cards or play 1 card"

    if step == "pay":
        ctx = g["ctx"]
        if action == "cancel":
            mode = ctx["mode"]
            g["ctx"] = {}
            g["step"] = {"normal": "choose", "mole": "mole"}.get(
                mode, "choose")
            return None
        if action.startswith("pay_"):
            try:
                cid = int(action[len("pay_"):])
            except ValueError:
                return "unknown card"
            if cid == ctx["cid"] or cid not in p["hand"]:
                return "cannot pay with that card"
            if cid in ctx["payment"]:
                ctx["payment"].remove(cid)
            elif len(ctx["payment"]) < ctx["cost"]:
                ctx["payment"].append(cid)
            else:
                return "payment is already complete"
            return None
        if action == "confirm_pay":
            if len(ctx["payment"]) != ctx["cost"]:
                return f"pay exactly {ctx['cost']} card(s)"
            if is_tree_card(ctx["cid"]):
                _finish_play(g, idx, rng)
            else:
                g["step"] = "place"
            return None
        return "choose payment cards"

    if step == "place":
        ctx = g["ctx"]
        if action == "cancel":
            mode = ctx["mode"]
            g["ctx"] = {}
            g["step"] = {"normal": "choose", "mole": "mole",
                         "free": "free", "gnat": "gnat"}.get(
                             mode, "choose")
            return None
        if action.startswith("place_"):
            parts = action[len("place_"):].split("_")
            if len(parts) != 2:
                return "unknown slot"
            try:
                ti = int(parts[0])
            except ValueError:
                return "unknown slot"
            slot = parts[1]
            if (ti, slot) not in _legal_placements(
                    p, ctx["cid"], ctx["half"]):
                return "that slot is not available for this card"
            ctx["tree"] = ti
            _finish_play(g, idx, rng, slot=slot)
            return None
        return "choose a tree slot"

    if step in ("free", "gnat"):
        if action in ("skip_free", "done_gnat"):
            g["queue"].pop(0)
            _advance(g, rng)
            return None
        if action.startswith("free_"):
            parsed = _parse_card_half(action, "free_")
            if not parsed:
                return "unknown card"
            cid, half = parsed
            candidates = (_bat_candidates(p) if step == "gnat"
                          else _free_candidates(
                              p, g["queue"][0]["tag"]))
            if (cid, half) not in candidates:
                return "that card cannot be played free now"
            if step == "free":
                g["queue"].pop(0)
            return _start_play(g, idx, cid, half,
                               "gnat" if step == "gnat" else "free",
                               rng)
        return "play a card free or skip"

    if step == "mole":
        task = g["queue"][0]
        if action == "done_mole":
            g["queue"].pop(0)
            _advance(g, rng)
            return None
        if action.startswith("mole_sapling_"):
            try:
                cid = int(action[len("mole_sapling_"):])
            except ValueError:
                return "unknown card"
            if cid not in task["allowed"] or cid not in p["hand"]:
                return "Mole can only play cards held when it "
                "was played"
            return _start_play(g, idx, cid, 0, "mole", rng,
                               sapling=True)
        if action.startswith("mole_"):
            parsed = _parse_card_half(action, "mole_")
            if not parsed:
                return "unknown card"
            cid, half = parsed
            if cid not in task["allowed"] or cid not in p["hand"]:
                return "Mole can only play cards held when it "
                "was played"
            if half not in (0, 1) \
                    or (is_tree_card(cid) and half != 0) \
                    or not _playable(p, cid, half):
                return "cannot play that card now"
            return _start_play(g, idx, cid, half, "mole", rng)
        return "play cards with the Mole or finish"

    if step == "raccoon":
        task = g["queue"][0]
        if action.startswith("cave_"):
            try:
                cid = int(action[len("cave_"):])
            except ValueError:
                return "unknown card"
            if cid not in p["hand"]:
                return "that card is not in your hand"
            if cid in task["selected"]:
                task["selected"].remove(cid)
            else:
                task["selected"].append(cid)
            return None
        if action == "confirm_raccoon":
            selected = [c for c in task["selected"]
                        if c in p["hand"]]
            g["queue"].pop(0)
            for cid in selected:
                p["hand"].remove(cid)
                p["cave"].append(cid)
            if selected:
                _event(g, f"🦝 {p['name']}'s Raccoon puts "
                       f"{len(selected)} card(s) in the cave "
                       "and draws replacements.")
                _receive(g, idx, len(selected), rng)
            if g["phase"] == "play":
                _advance(g, rng)
            return None
        return "choose cards for the cave"

    return "unknown step"


# ---------------------------------------------------------------- render

def _forest_text(p):
    parts = []
    for tree in p["forest"]:
        name = "🌱 sapling" if tree["sapling"] \
            else card_species(tree["card"])[0]
        dwellers = [half_name(c, h) for slot in SLOTS
                    for c, h in tree["slots"][slot]]
        parts.append(name + (f" [{', '.join(dwellers)}]"
                             if dwellers else ""))
    return "; ".join(parts) or "—"


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🌲 <b>Forest Shuffle lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Forest Shuffle, add NPCs if you like, "
                "then ▶️ Start game — or open the Mini App below.")
    lines = [f"🌲 <b>Forest Shuffle</b> — deck {len(g['deck'])} · "
             f"clearing {len(g['clearing'])} · "
             f"❄️ winter {g['winter']}/3"]
    if g["clearing"]:
        lines.append("🌿 Clearing: " + ", ".join(
            card_label(cid) for cid in g["clearing"]))
    totals = scores(g)
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        lines.append(
            f"{turn}<b>{p['name']}</b> — ⭐ {totals[i]} · "
            f"✋ {len(p['hand'])} · 🕳️ cave {len(p['cave'])}\n"
            f"   {_forest_text(p)}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def _card_meta(cid):
    kind, species, symbols = CARDS[cid]
    return {"id": cid, "type": kind, "species": list(species),
            "symbols": list(symbols)}


def _species_meta():
    return {name: {"name": name, "cost": data[0],
                   "tags": list(data[1]), "type": data[2],
                   "effect": data[3], "bonus": data[4],
                   "points": data[5]}
            for name, data in SPECIES.items()}


def state_for_player(g, viewer_index):
    """Board JSON: only the viewer's hand card ids are sent;
    other players show hand counts, the deck only a count, and
    pending options (which name hand cards) only to the actor."""
    totals = scores(g) if g["players"] else []
    actor = actor_index(g)
    players = []
    visible = set(g["clearing"])
    for i, p in enumerate(g["players"]):
        forest = []
        for tree in p["forest"]:
            visible.add(tree["card"])
            slots = {}
            for slot in SLOTS:
                slots[slot] = [list(pair)
                               for pair in tree["slots"][slot]]
                for cid, _half in tree["slots"][slot]:
                    visible.add(cid)
            forest.append({"card": tree["card"],
                           "sapling": tree["sapling"],
                           "slots": slots})
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "score": totals[i],
            "hand": list(p["hand"]) if i == viewer_index else [],
            "hand_count": len(p["hand"]),
            "cave_count": len(p["cave"]),
            "forest": forest, "tree_count": len(p["forest"]),
        })
    if viewer_index is not None \
            and 0 <= viewer_index < len(g["players"]):
        visible.update(g["players"][viewer_index]["hand"])
    ctx = {}
    if viewer_index == actor and g["ctx"]:
        ctx = {key: (list(value) if isinstance(value, list)
                     else value)
               for key, value in g["ctx"].items()}
        if ctx.get("cid") is not None:
            visible.add(ctx["cid"])
    return {
        "chat_id": g["chat_id"], "phase": g["phase"],
        "step": g["step"], "current": g["current"],
        "actor": actor, "starter": g["starter"],
        "me": viewer_index, "max_players": MAX_PLAYERS,
        "deck_count": len(g["deck"]),
        "clearing": list(g["clearing"]),
        "winter": g["winter"], "box_count": len(g["box"]),
        "extra_turns": g["extra_turns"], "ctx": ctx,
        "players": players,
        "cards": {str(cid): _card_meta(cid) for cid in visible},
        "species": _species_meta(),
        "pending_options": pending_options(g)
        if viewer_index == actor else [],
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC

def _hand_value(cid):
    if is_tree_card(cid):
        return 4.0 if half_name(cid, 0) in ("Oak", "Douglas Fir") \
            else 3.2
    return max(1.6 + 0.5 * species_cost(name)
               for name in card_species(cid))


def _play_delta(g, idx, cid, half, ti=None, slot=None):
    """Forest score change from adding this card (best slot when
    ti is not given)."""
    p = g["players"][idx]
    before = score(g, idx)
    if is_tree_card(cid):
        forest = copy.deepcopy(p["forest"])
        forest.append({"card": cid, "sapling": False,
                       "slots": {s: [] for s in SLOTS}})
        return score(g, idx, forest=forest) - before
    placements = [(ti, slot)] if ti is not None \
        else _legal_placements(p, cid, half)
    best = None
    for tree_i, slot_name in placements:
        forest = copy.deepcopy(p["forest"])
        forest[tree_i]["slots"][slot_name].append([cid, half])
        # Prefer filling a tree's last empty slot a little.
        filled = sum(1 for s in SLOTS if forest[tree_i]["slots"][s])
        value = score(g, idx, forest=forest) - before \
            + 0.15 * filled
        if best is None or value > best:
            best = value
    return best if best is not None else -99


def _effect_value(g, idx, name, bonus=False):
    p = g["players"][idx]
    text = SPECIES[name][4 if bonus else 3]
    if not text:
        return 0.0
    if "another turn" in text:
        value = 4.0
    elif "for free" in text:
        value = 3.0
    elif "any number of bat" in text:
        value = 1.5 * sum(1 for cid in p["hand"]
                          if not is_tree_card(cid)
                          and any("Bat" in species_tags(n)
                                  for n in card_species(cid)))
    elif "any number of cards" in text:  # Mole
        value = 3.0
    elif "clearing in your cave" in text:
        value = float(len(g["clearing"]))
    elif "cave" in text:  # Raccoon
        value = 2.0
    elif "for each" in text:
        value = 3.0
    elif "Receive 2" in text:
        value = 5.0
    elif "Receive 1" in text:
        value = 2.5
    else:
        value = 0.0
    if "Receive 1 card and" in text:
        value += 2.5
    return value


def _can_pay_matching(p, cid, half):
    symbol = half_symbol(cid, half)
    cost = species_cost(half_name(cid, half))
    matching = [c for c in p["hand"] if c != cid
                and symbol in card_symbols(c)]
    return cost > 0 and len(matching) >= cost


def _play_value(g, idx, cid, half):
    p = g["players"][idx]
    name = half_name(cid, half)
    cost = species_cost(name)
    value = _play_delta(g, idx, cid, half) \
        + _effect_value(g, idx, name) - 0.9 * cost
    if _can_pay_matching(p, cid, half):
        value += _effect_value(g, idx, name, bonus=True)
    return value


def _desired_payment(g, idx):
    ctx = g["ctx"]
    p = g["players"][idx]
    symbol = half_symbol(ctx["cid"], ctx["half"])
    name = half_name(ctx["cid"], ctx["half"])
    pool = [c for c in p["hand"] if c != ctx["cid"]]
    matching = sorted((c for c in pool
                       if symbol in card_symbols(c)),
                      key=_hand_value)
    if _effect_value(g, idx, name, bonus=True) > 0 \
            and len(matching) >= ctx["cost"]:
        return matching[:ctx["cost"]]
    return sorted(pool, key=_hand_value)[:ctx["cost"]]


def _npc_choose(g, rng):
    idx = actor_index(g)
    if idx is None:
        return None
    p = g["players"][idx]
    step = g["step"]
    opts = [o for o in pending_options(g) if o.get("enabled", True)]
    if step == "mulligan":
        return "mulligan"
    if step == "pay":
        desired = _desired_payment(g, idx)
        selected = g["ctx"]["payment"]
        for cid in selected:
            if cid not in desired:
                return f"pay_{cid}"
        for cid in desired:
            if cid not in selected:
                return f"pay_{cid}"
        return "confirm_pay"
    if step == "place":
        ctx = g["ctx"]
        best, best_value = None, None
        for ti, slot in _legal_placements(p, ctx["cid"],
                                          ctx["half"]):
            value = _play_delta(g, idx, ctx["cid"], ctx["half"],
                                ti, slot)
            if best_value is None or value > best_value:
                best, best_value = (ti, slot), value
        return f"place_{best[0]}_{best[1]}" if best else "cancel"
    if step in ("free", "gnat"):
        candidates = (_bat_candidates(p) if step == "gnat"
                      else _free_candidates(p, g["queue"][0]["tag"]))
        best, best_value = None, 0.0 if step == "free" else -0.1
        for cid, half in candidates:
            value = _play_delta(g, idx, cid, half)
            if value > best_value:
                best, best_value = (cid, half), value
        if best:
            return f"free_{best[0]}_{best[1]}"
        return "done_gnat" if step == "gnat" else "skip_free"
    if step == "mole":
        task = g["queue"][0]
        best, best_value = None, 0.5
        for cid in task["allowed"]:
            if cid not in p["hand"]:
                continue
            halves = (0,) if is_tree_card(cid) else (0, 1)
            for half in halves:
                if _playable(p, cid, half):
                    value = _play_value(g, idx, cid, half)
                    if value > best_value:
                        best, best_value = (cid, half), value
        if best:
            return f"mole_{best[0]}_{best[1]}"
        return "done_mole"
    if step == "raccoon":
        desired = [cid for cid in sorted(p["hand"],
                                         key=_hand_value)
                   if _hand_value(cid) < 2.2][:3]
        selected = g["queue"][0]["selected"]
        for cid in selected:
            if cid not in desired:
                return f"cave_{cid}"
        for cid in desired:
            if cid not in selected:
                return f"cave_{cid}"
        return "confirm_raccoon"
    if step == "drawing":
        clearing = sorted(g["clearing"], key=_hand_value,
                          reverse=True)
        if clearing and (_hand_value(clearing[0]) >= 3.0
                         or not g["deck"]):
            return f"draw_clearing_{clearing[0]}"
        return "draw_deck" if g["deck"] else \
            f"draw_clearing_{clearing[0]}"
    if step == "choose":
        best, best_value = None, None
        for cid in p["hand"]:
            halves = (0,) if is_tree_card(cid) else (0, 1)
            for half in halves:
                if _playable(p, cid, half):
                    value = _play_value(g, idx, cid, half)
                    if best_value is None or value > best_value:
                        best, best_value = (cid, half), value
        can_draw = len(p["hand"]) < HAND_LIMIT \
            and bool(g["deck"] or g["clearing"])
        if best and (not can_draw or len(p["hand"]) >= 8
                     or best_value >= 3.0):
            return f"play_{best[0]}_{best[1]}"
        if can_draw:
            clearing = sorted(g["clearing"], key=_hand_value,
                              reverse=True)
            if clearing and (_hand_value(clearing[0]) >= 3.4
                             or not g["deck"]):
                return f"draw_clearing_{clearing[0]}"
            return "draw_deck"
        if best:
            return f"play_{best[0]}_{best[1]}"
        if p["hand"]:
            return f"sapling_{p['hand'][0]}"
    return opts[0]["id"] if opts else None


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act
    or the game ends.

    Replay ticks (as Point Salad): when on_step is given it is
    called with the game once before the first NPC decision, then
    after each distinct decision, so the Mini App can tick
    through the turn.  on_step must not mutate the game."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play":
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 10000:
            break
        action = _npc_choose(g, rng)
        if action is None:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)
        if apply_action(g, idx, action, rng=rng):
            break
        if on_step is not None:
            on_step(g)
    if events is not None:
        events.extend(g["events"][-6:])
    return g


RULES = (
    "🌲 <b>Forest Shuffle</b> (2-5 players) — grow the "
    "highest-scoring forest before the third winter card.\n"
    "• Setup: 30/20/10/0 cards removed unseen for 2/3/4/5 "
    "players; the 3 winter cards hide in the bottom third of "
    "the deck. Everyone is dealt 6 cards and may mulligan once "
    "with no tree in hand.\n"
    "• Your turn: <b>draw 2 cards</b> one at a time from the "
    "deck and/or the clearing (hand limit 10, so 1 card at 9), "
    "<b>or play 1 card</b>. Playing costs that many hand cards "
    "into the clearing; any card may instead be played face "
    "down free as a tree sapling.\n"
    "• Trees stand alone; dwellers tuck into a tree/sapling "
    "slot — vertical cards above/below, horizontal cards "
    "left/right. Hares share a slot freely, toads up to 2. "
    "Playing a real tree reveals the top deck card into the "
    "clearing.\n"
    "• If <b>every</b> payment card shows the played card's "
    "tree symbol, you also get its ⭐ bonus after its effect "
    "(extra turns, free plays, more cards…). Cards played "
    "free give no effect or bonus of their own.\n"
    "• A clearing of 10+ cards is emptied into the box at the "
    "end of the turn. The first two ❄️ winter cards are set "
    "aside and replaced; the third ends the game at once.\n"
    "• Scoring: every tree and dweller scores as printed "
    "(butterfly/firefly/salamander/horse-chestnut sets, hares "
    "score their count each, bats need 3 species, cave cards "
    "1 point each…). Highest score wins; ties go to the most "
    "cave cards.\n"
    "Commands: /forestshuffle /forestshuffle_join "
    "/forestshuffle_join_npc /forestshuffle_start "
    "/forestshuffle_act &lt;action&gt; /forestshuffle_cancel "
    "/forestshuffle_rules /forestshuffle_rematch — or tap the "
    "cards in the Mini App."
)
