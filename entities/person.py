# entities/person.py


'''
БАЗОВЫЙ КЛАСС PERSON
Общий предок для людей: Player, NPC, (позже) Companion, KeyCharacter.
Содержит общие для людей свойства: инвентарь, навыки, фракция.
ИНВЕНТАРЬ — экземпляр Inventory, свой у каждого Person. Изменения
сохраняются в сейве (to_dict / from_dict)
'''

from entities.actor import Actor
from objects.inventory import Inventory


class Person(Actor):
    """
    Базовый человек.
    Имеет собственный инвентарь (items + Paper Doll).
    """

    def __init__(self, actor_id: str, name: str, gender: str,
                 x: int = 0, y: int = 0):
        """
        Создаёт базового человека.
        Аргументы:
            actor_id, name, gender, x, y — общие поля Actor.
        Инвентарь создаётся пустым; наполняется через Inventory.add_item.
        """
        super().__init__(actor_id=actor_id, name=name, gender=gender, x=x, y=y)
        self.inventory = Inventory()
        self.skills: dict[str, int] = {}
        self.faction: str = "neutral"

    # =========================================================================
    # СЕРИАЛИЗАЦИЯ (расширяет Actor)
    # =========================================================================
    def to_dict(self) -> dict:
        """Сериализация Person + инвентарь (items + equipped)."""
        data = super().to_dict()
        data.update({
            "skills": dict(self.skills),
            "faction": self.faction,
            "inventory": self.inventory.to_dict_list(),
            "equipped": self.inventory.equipped_to_dict(),
        })
        return data

    @classmethod
    def from_dict(cls, data: dict):
        """Десериализация Person + инвентаря."""
        person = cls(
            actor_id=data.get("id", "unknown"),
            name=data.get("name", "Безымянный"),
            gender=data.get("gender", "any"),
            x=data.get("x", 0),
            y=data.get("y", 0),
        )
        person.facing = data.get("facing", "south")
        person.health = data.get("health", 100)
        person.max_health = data.get("max_health", 100)
        person.skills = dict(data.get("skills", {}))
        person.faction = data.get("faction", "neutral")
        # Инвентарь: items + equipped. Старые сейвы (без этих полей)
        # получат пустой инвентарь — это ок, поддержка старых не нужна,
        # но не падаем.
        person.inventory.load_from_dict_list(data.get("inventory", []))
        person.inventory.load_equipped_from_dict(data.get("equipped", {}))
        return person