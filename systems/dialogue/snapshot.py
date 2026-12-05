# systems/dialogue/snapshot.py
# =============================================================================
# СНИМОК СОСТОЯНИЯ (DIALOGUE SNAPSHOT)
# =============================================================================
# Иммутабельный «фотопортрет» мира на момент проверки условий/модификаторов.
# Движки условий и модификаторов НЕ ходят в GameEngine/Map напрямую —
# они получают только этот снимок. Это:
#   - упрощает тестирование (можно собрать снимок руками);
#   - исключает побочные эффекты во время проверки условий;
#   - фиксирует состояние на момент открытия диалога (нет «мигания»
#     условий, если NPC успел двинуться, пока игрок читает реплику).
#
# ВАЖНО (после переезда humanity в Player):
#   все статы игрока (humanity, strength, agility, knowledge, status,
#   attack, defense, persuasion) живут в Player/Person, а не в GameState.
#   Поэтому PlayerSnapshot берёт их из player, а не из game_state.
# =============================================================================

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PlayerSnapshot:
    """
    Данные игрока на момент диалога.
    frozen=True: после создания изменить нельзя — только собрать новый.
    """
    player_class: str = ""              # class_id из data/classes.json
    level: int = 1
    # Константы класса (не меняются в игре, но полезны для условий).
    strength: int = 0
    agility: int = 0
    max_health: int = 0
    health: int = 0
    # Изменяемые характеристики (стартуют из класса, меняются в игре).
    humanity: int = 50
    knowledge: int = 0
    status: int = 0
    attack: int = 0
    defense: int = 0
    persuasion: int = 0
    # Краткий срез инвентаря: id -> количество. Полные Item-объекты
    # движкам не нужны, только факт наличия и количество.
    inventory: dict = field(default_factory=dict)   # {"id_inv_que_002_boot": 1}
    # Текущие статусы/дебаффы: имя -> сила/длительность.
    # (Пока не используются, но поле оставлено на будущее.)
    statuses: dict = field(default_factory=dict)    # {"poisoned": 2}


@dataclass(frozen=True)
class EnvironmentSnapshot:
    """Окружение: время суток и локация."""
    time_of_day: str = "day"            # "morning" | "day" | "evening" | "night"
    location_id: str = ""


@dataclass(frozen=True)
class NPCSnapshot:
    """
    Данные NPC на момент диалога.
    Репутация — число (может быть отрицательным).
    Память — множество тегов из прошлых диалогов ("Aggressive", "Lied" и т.п.).
    """
    npc_id: str = ""
    name: str = ""
    reputation: int = 0
    memory: frozenset = frozenset()     # неизменяемое множество тегов


@dataclass(frozen=True)
class DialogueSnapshot:
    """
    Полный снимок: игрок + окружение + NPC.
    Собирается DialogueController'ом перед фильтрацией реплик.
    """
    player: PlayerSnapshot = field(default_factory=PlayerSnapshot)
    environment: EnvironmentSnapshot = field(default_factory=EnvironmentSnapshot)
    npc: NPCSnapshot = field(default_factory=NPCSnapshot)