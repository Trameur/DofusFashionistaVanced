# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The cards a class draws, holds and plays through a turn, from the client's rows: the Ecaflip's hand."""
from __future__ import annotations

from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Sequence, Set, Tuple

try:
    from .caster_gauges import (GIVES_STATE, REMOVES_STATE, _mask, _now, _on_the_caster, _run, _state_gates, _value)
except ImportError:
    from caster_gauges import (GIVES_STATE, REMOVES_STATE, _mask, _now, _on_the_caster, _run, _state_gates, _value)

# {class: the spell that draws a random hand when it holds none}
DECKS_BY_VERSION: Dict[str, Dict[str, int]] = {version: {"Ecaflip": 29785} for version in ("dofus3", "beta")}

DISPELS_A_SPELL, RAISES_A_SPELL = 406, 293
LARGEST_HAND = 10


class _Deck:
    """The cards, read from the rows of the spell that draws them at random."""

    def __init__(self, spell: Mapping[str, Any], by_id) -> None:
        self.by_id = by_id
        self.label = "spell %s" % spell["ankama_id"]
        draws = [effect for effect in _now(spell["levels"][0]) if _on_the_caster(effect)
                 and any(row.get("random") for row in _now(_run(effect, by_id)))]
        if not draws or len({(_value(effect), tuple(_mask(effect))) for effect in draws}) != 1:
            self.fails("its draws are not alike")
        gates = _state_gates(draws[0])
        if len(gates) != 1 or gates[0][0]:
            self.fails("it does not draw on an empty hand alone")
        self.held = gates[0][1]
        self.random = _value(draws[0])
        self.cards: Dict[int, Dict[str, Any]] = {}
        own: Dict[int, FrozenSet[int]] = {}
        for effect in _now(_run(draws[0], by_id)):
            if _run(effect, by_id) is None:
                continue
            card = _run(effect, by_id)
            own[_value(effect)] = frozenset(row["value"] for row in _now(card) if row.get("effect_id") == GIVES_STATE)
            self.cards[_value(effect)] = {
                "barred": frozenset(state for held, state in _state_gates(effect) if not held),
                "raises": {_value(row): row["value"] for row in _now(card)
                           if row.get("effect_id") == RAISES_A_SPELL}}
        shared = [state for state in frozenset().union(*own.values())
                  if 1 < sum(state in states for states in own.values()) < len(own)]
        self.full = next(iter(frozenset.intersection(*(card["barred"] for card in self.cards.values()))), None)
        self.holds = self._room()
        self.states = {}
        for card, found in self.cards.items():
            alone = own[card] - set(shared)
            if len(alone) != 1 or found["barred"] != alone | {self.full}:
                self.fails("card %s has no state of its own" % card)
            self.states[next(iter(alone))] = card
        played = self._played_together(shared, own)
        self.suits = {state: sorted(card for card in own if state in own[card]) for state in played}
        if sorted(sum(self.suits.values(), [])) != sorted(self.cards):
            self.fails("its cards are not one suit each")

    def fails(self, why: str) -> None:
        raise SystemExit("%s: %s" % (self.label, why))

    def _room(self) -> int:
        """How many cards it takes for the state no card is drawn in."""
        states: Set[int] = set()
        counting = {_value(effect) for card in self.cards for effect in _now(self.by_id[card]["levels"][0])
                    if _run(effect, self.by_id) is not None
                    and any(row.get("effect_id") == GIVES_STATE and row["value"] == self.held
                            for row in _now(_run(effect, self.by_id)))}
        if len(counting) != 1:
            self.fails("its cards are not counted alike")
        level = self.by_id[next(iter(counting))]["levels"][0]
        for held in range(1, LARGEST_HAND):
            before = set(states)
            for effect in _now(level):
                if effect.get("effect_id") in (GIVES_STATE, REMOVES_STATE) and all(
                        (state in before) == wanted for wanted, state in _state_gates(effect)):
                    (states.add if effect["effect_id"] == GIVES_STATE else states.discard)(effect["value"])
            if self.full in states:
                return held
        self.fails("its hand is never full")

    def _played_together(self, shared: Sequence[int], own: Mapping[int, FrozenSet[int]]) -> List[int]:
        """The shared states naming a suit: a card raises the spell of its own suit alone."""
        out = []
        for state in sorted(shared):
            cards = [card for card in own if state in own[card]]
            common = set.intersection(*(set(self.cards[card]["raises"]) for card in cards))
            others = set().union(*(set(self.cards[card]["raises"]) for card in own if card not in cards))
            if common - others:
                out.append(state)
        return out

    def dispelled(self, level: Optional[Mapping[str, Any]]) -> Set[int]:
        """The cards this level takes out of the hand."""
        return {row["value"] for row in _now(level) if row.get("effect_id") == DISPELS_A_SPELL
                and _on_the_caster(row) and row["value"] in self.cards}

    def empties(self, level: Optional[Mapping[str, Any]], depth: int = 3) -> bool:
        """Whether the level surely takes every card out, itself or through one it runs."""
        if self.dispelled(level) == set(self.cards):
            return True
        return depth > 0 and any(
            self.empties(_run(effect, self.by_id), depth - 1) for effect in _now(level)
            if _run(effect, self.by_id) is not None and _mask(effect) == ["C"])

    def may_draw(self, level: Optional[Mapping[str, Any]], depth: int = 3) -> bool:
        """Whether the level can put a card in the hand, whatever it asks."""
        return any(_value(effect) in self.cards or depth > 0 and self.may_draw(_run(effect, self.by_id), depth - 1)
                   for effect in _now(level) if _run(effect, self.by_id) is not None)

    def straights(self) -> Dict[int, Tuple[int, int]]:
        """{spell: (suit, base damage every card of it held adds)}."""
        found: Dict[int, Tuple[int, int]] = {}
        seen = set()

        def walk(level, depth):
            for effect in _now(level):
                if effect.get("effect_id") == RAISES_A_SPELL:
                    states = {state for held, state in _state_gates(effect) if held}
                    for suit, cards in self.suits.items():
                        if states == {state for state, card in self.states.items() if card in cards}:
                            found[_value(effect)] = (suit, effect["value"])
                run = _run(effect, self.by_id)
                if run is not None and depth and id(run) not in seen:
                    seen.add(id(run))
                    walk(run, depth - 1)

        for card in self.cards:
            walk(self.by_id[card]["levels"][0], 3)
        return found

    def moves(self, spell: Mapping[str, Any], level: Mapping[str, Any]) -> Dict[str, Any]:
        """What a cast of this rank does to the hand, the effects of the card in the order they run."""
        out: Dict[str, Any] = {}
        for effect in _now(level):
            run = _run(effect, self.by_id)
            if run is None or not _on_the_caster(effect):
                continue
            gates = _state_gates(effect)
            if _value(effect) in self.cards:
                if effect.get("random") or {state for held, state in gates if not held} != self.cards[_value(effect)]["barred"] \
                        or any(held for held, _state in gates) or "draws" in out:
                    out["unsure"] = True
                else:
                    out["draws"] = _value(effect)
            elif _value(effect) == self.random and gates == [(False, self.held)]:
                out["from_empty"] = True
            elif len(gates) == 1 and gates[0][0] and gates[0][1] in self.suits and self.dispelled(run):
                if self.dispelled(run) != set(self.suits[gates[0][1]]) or "draws" not in out:
                    self.fails("spell %s no longer plays one suit after its draw" % spell["ankama_id"])
                out["plays"] = gates[0][1]
            elif not gates and self.empties(run):
                out["empties"] = True
                if self.may_draw(run) and not out.get("from_empty"):
                    out["unsure"] = True
            elif self.may_draw(run) or self.empties(run) or self.dispelled(run):
                out["unsure"] = True
        return out


def read(books: Mapping[str, Set[Any]], all_spells: Sequence[Mapping[str, Any]], game_version: str,
         known_by_class: Mapping[str, Set[Any]]) -> Dict[str, Dict[str, Any]]:
    """{class: its hand}: 'holds' cards at most, 'suits' {state: cards}, 'moves' {spell: what its cast does to the hand}, 'raises' {spell: {card: base damage}}, 'straights' {spell: [suit, base damage]}."""
    by_id = {spell.get("ankama_id"): spell for spell in all_spells}
    out: Dict[str, Dict[str, Any]] = {}
    for class_name, deck_id in DECKS_BY_VERSION.get(game_version, {}).items():
        book = sorted(spell_id for spell_id in books[class_name]
                      if spell_id in known_by_class[class_name] and spell_id in by_id)
        deck = _Deck(by_id[deck_id], by_id)
        moves = {}
        for spell_id in book:
            levels = by_id[spell_id]["levels"]
            found = [deck.moves(by_id[spell_id], dict(level, effects=level.get(key) or level.get("effects")))
                     for level in levels for key in ("effects", "critical_effects")]
            if any(other != found[0] for other in found):
                deck.fails("spell %s does not move the hand alike at every rank" % spell_id)
            if found[0]:
                moves[spell_id] = found[0]
        raises = {spell_id: cards for spell_id in book
                  for cards in [{card: entry["raises"][spell_id] for card, entry in deck.cards.items()
                                 if spell_id in entry["raises"]}] if cards}
        straights = {spell_id: list(found) for spell_id, found in sorted(deck.straights().items()) if spell_id in raises}
        out[class_name] = {"holds": deck.holds, "suits": deck.suits, "moves": moves, "raises": raises,
                           "straights": straights}
    return out
