from chardata.wakfu_invented_sublimation_model import SublimationModelCase, block, state, use_block
from chardata.wakfu_invented_sublimations import RED, Piece, Structure, socket_row
from fashionistapulp import wakfu_legality, wakfu_sublimations

RECORDED, UNRECORDED, ONLY_UNRECORDED = 7001, 7000, 7002
STATES = {1: state(lines=[('A', 'hp', 0, 100, ())], cap=2),
          2: state(lines=[('A', 'hp', 0, 900, ())], cap=2)}
SCROLLS = {UNRECORDED: (1, 1, 'normal', ()), RECORDED: (1, 1, 'normal', ()),
           ONLY_UNRECORDED: (2, 1, 'normal', ())}


class TheSearchNeverPlacesAScrollTheClientHasNoRecordOfTests(SublimationModelCase):
    def placed(self, unrecorded):
        found = self.invent(STATES, SCROLLS)
        found.UNRECORDED_SCROLLS = unrecorded
        _build, worn = self.sublimate({'hp': 1})
        return {one[0] for one in worn.sublimations.values() if one}

    def test_the_twin_with_a_record_is_the_one_placed(self):
        self.assertEqual({RECORDED}, self.placed((UNRECORDED, ONLY_UNRECORDED)))

    def test_the_same_scrolls_are_placed_once_the_client_has_them(self):
        self.assertIn(ONLY_UNRECORDED, self.placed(()))

    def test_one_that_is_worn_is_still_read(self):
        found = block(STATES, SCROLLS)
        found.UNRECORDED_SCROLLS = (UNRECORDED, ONLY_UNRECORDED)
        use_block(self, found)
        lines, _reports = wakfu_sublimations.fight_lines(
            [(wakfu_sublimations.SUBLIMATION, ONLY_UNRECORDED)], {}, 100, 1)
        self.assertEqual({'hp': 900}, lines)
