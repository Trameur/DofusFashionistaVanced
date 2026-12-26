from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence


@dataclass(frozen=True)
class ItemEffect:
    """An effect as described on the item card."""

    #: When set, only one elemental line takes effect.
    element_alternatives: bool = False
    stacks: int = 0
    #: Trigger keys are shared with spells_view._CONDITIONAL_LABELS.
    conditional_trigger: str = ''
    cast_by_the_player: bool = True


@dataclass(frozen=True)
class DefaultSpellSpec:
    """A spell granted by an item to any class."""

    name: str
    prefer_variant: bool = False
    ankama_id: int = 0
    #: The client has no damage lines for this spell.
    hand_written: bool = False
    level_requirement: int = 0
    #: The client grades are charge states.
    grades_are_charges: bool = False
    item_effect: Optional[ItemEffect] = None


DEFAULT_DAMAGE_SPELL_SPECS: Sequence[DefaultSpellSpec] = (
    DefaultSpellSpec("Burnt Pie", prefer_variant=True, ankama_id=24006),
    DefaultSpellSpec("Leek Pie", prefer_variant=True),
    DefaultSpellSpec("Grunob's Lightning Strike"),
    DefaultSpellSpec("Grunob's Lesson"),
    DefaultSpellSpec("Kannibubble"),
    DefaultSpellSpec("Kanniboil"),
    DefaultSpellSpec("Mantiscroc"),
    DefaultSpellSpec("Dart Mocles"),
    DefaultSpellSpec("Moon Hammer", prefer_variant=True),
    DefaultSpellSpec("Darkli Moon Hammer"),
    DefaultSpellSpec("Perfidious Boomerang"),
    DefaultSpellSpec("Diamondine Boomerang"),
    # In the client, but with no damage line
    DefaultSpellSpec("Weapon Skill", ankama_id=3506, hand_written=True),
    # Triggering both effects in one turn makes the next attack apply a two-turn poison in its element.
    DefaultSpellSpec("Ebony Dofus", ankama_id=18645, level_requirement=180,
                     grades_are_charges=True,
                     item_effect=ItemEffect(element_alternatives=True,
                                            stacks=2,
                                            conditional_trigger='melee_and_ranged',
                                            cast_by_the_player=False)),
    DefaultSpellSpec("Crocobur's Appetite"),
    DefaultSpellSpec("Pestilential Fog", ankama_id=18898),
    DefaultSpellSpec("Scurvion Toxicity", ankama_id=12505),
)


DEFAULT_DAMAGE_SPELL_NAMES: Sequence[str] = tuple(spec.name for spec in DEFAULT_DAMAGE_SPELL_SPECS)
