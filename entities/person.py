# entities/person.py

'''
БАЗОВЫЙ КЛАСС PERSON

Общий предок: Player, NPC. Содержит:
  - общие свойства (инвентарь, faction);
  - константы класса (strength, agility, max_health) — если class_id задан;
  - изменяемые характеристики (health, knowledge, humanity, status,
    attack, defense, persuasion);
  - пол (gender) — жёстко из класса, если class_id задан.

'''


from entities.actor import Actor
from objects.inventory import Inventory


class Person(Actor):
    """
    Базовый человек.
    Если class_id задан — статы берутся из data/classes.json.
    Если None (NPC без класса) — используются дефолтные значения.
    """

    # Дефолтные значения, если class_id не задан (для NPC, которых
    # пока не привязываем к классам).
    DEFAULT_STRENGTH = 5
    DEFAULT_AGILITY = 5
    DEFAULT_MAX_HEALTH = 100
    DEFAULT_KNOWLEDGE = 0
    DEFAULT_HUMANITY = 50
    DEFAULT_STATUS = 0
    DEFAULT_ATTACK = 0
    DEFAULT_DEFENSE = 0
    DEFAULT_PERSUASION = 0

    def __init__(self, actor_id: str, name: str, gender: str,
                 x: int = 0, y: int = 0, class_id: str | None = None):
        super().__init__(actor_id=actor_id, name=name, gender=gender, x=x, y=y)
        self.inventory = Inventory()
        self.faction: str = "neutral"

        # --- Класс и статы ---
        self.class_id = class_id

        if class_id:
            from world.class_data import ClassData
            cls = ClassData().get(class_id)
            if not cls:
                from logger import log
                log.error(f"PERSON: класс '{class_id}' не найден в classes.json, "
                          f"использую дефолтные статы")
                cls = {}
            # Пол жёстко из класса.
            self.gender = cls.get("sex", gender)
            # Константы.
            self.strength = int(cls.get("strength", self.DEFAULT_STRENGTH))
            self.agility = int(cls.get("agility", self.DEFAULT_AGILITY))
            self.max_health = int(cls.get("max_health", self.DEFAULT_MAX_HEALTH))
            # Изменяемые характеристики (стартуют из класса).
            self.knowledge = int(cls.get("knowledge", self.DEFAULT_KNOWLEDGE))
            self.humanity = int(cls.get("humanity", self.DEFAULT_HUMANITY))
            self.status = int(cls.get("status", self.DEFAULT_STATUS))
            self.attack = int(cls.get("attack", self.DEFAULT_ATTACK))
            self.defense = int(cls.get("defense", self.DEFAULT_DEFENSE))
            self.persuasion = int(cls.get("persuasion", self.DEFAULT_PERSUASION))
        else:
            # NPC без класса.
            self.strength = self.DEFAULT_STRENGTH
            self.agility = self.DEFAULT_AGILITY
            self.max_health = self.DEFAULT_MAX_HEALTH
            self.knowledge = self.DEFAULT_KNOWLEDGE
            self.humanity = self.DEFAULT_HUMANITY
            self.status = self.DEFAULT_STATUS
            self.attack = self.DEFAULT_ATTACK
            self.defense = self.DEFAULT_DEFENSE
            self.persuasion = self.DEFAULT_PERSUASION

        # Здоровье стартует с максимума.
        self.health = self.max_health

    # =========================================================================
    # СЕРИАЛИЗАЦИЯ
    # =========================================================================

    def to_dict(self) -> dict:
        data = super().to_dict()
        data.update({
            "class_id": self.class_id,
            "faction": self.faction,
            "strength": self.strength,
            "agility": self.agility,
            "max_health": self.max_health,
            "knowledge": self.knowledge,
            "humanity": self.humanity,
            "status": self.status,
            "attack": self.attack,
            "defense": self.defense,
            "persuasion": self.persuasion,
            "inventory": self.inventory.to_dict_list(),
            "equipped": self.inventory.equipped_to_dict(),
        })
        return data

    @classmethod
    def from_dict(cls, data: dict):
        person = cls(
            actor_id=data.get("id", "unknown"),
            name=data.get("name", "Безымянный"),
            gender=data.get("gender", "any"),
            x=data.get("x", 0),
            y=data.get("y", 0),
            class_id=data.get("class_id"),  # может быть None
        )
        person.facing = data.get("facing", "south")
        person.health = data.get("health", person.max_health)
        person.max_health = data.get("max_health", person.max_health)
        person.faction = data.get("faction", "neutral")
        # Статы: из сейва (они могли измениться в игре).
        person.strength = data.get("strength", person.strength)
        person.agility = data.get("agility", person.agility)
        person.knowledge = data.get("knowledge", person.knowledge)
        person.humanity = data.get("humanity", person.humanity)
        person.status = data.get("status", person.status)
        person.attack = data.get("attack", person.attack)
        person.defense = data.get("defense", person.defense)
        person.persuasion = data.get("persuasion", person.persuasion)
        # Инвентарь.
        person.inventory.load_from_dict_list(data.get("inventory", []))
        person.inventory.load_equipped_from_dict(data.get("equipped", {}))
        return person