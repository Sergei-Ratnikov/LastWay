# entities/player.py

'''
ИГРОК (PLAYER)
Наследуется от Person. Имеет класс
ВАЖНО: humanity и days_left живут в GameState (единый источник истины)
'''

from entities.person import Person

class Player(Person):
    """Персонаж игрока. Статы — из data/classes.json по class_id."""

    def __init__(self, class_id: str = "hidalgo",
                 x: int = 0, y: int = 0,
                 name: str = "Герой", gender: str = "male"):
        super().__init__(
            actor_id="player",
            name=name,
            gender=gender,         # будет перезаписан на cls["sex"]
            x=x, y=y,
            class_id=class_id,
        )

    def to_dict(self) -> dict:
        # Всё уже в Person.to_dict (включая class_id и статы).
        return super().to_dict()

    @classmethod
    def from_dict(cls, data: dict):
        player = cls(
            class_id=data.get("class_id", "hidalgo"),
            x=data.get("x", 0),
            y=data.get("y", 0),
            name=data.get("name", "Герой"),
            gender=data.get("gender", "male"),
        )
        # Общие поля Person (статы, инвентарь) — вручную, т.к.
        # Person.from_dict вернул бы Person, а не Player.
        player.facing = data.get("facing", "south")
        player.health = data.get("health", player.max_health)
        player.max_health = data.get("max_health", player.max_health)
        player.faction = data.get("faction", "neutral")
        player.strength = data.get("strength", player.strength)
        player.agility = data.get("agility", player.agility)
        player.knowledge = data.get("knowledge", player.knowledge)
        player.humanity = data.get("humanity", player.humanity)
        player.status = data.get("status", player.status)
        player.attack = data.get("attack", player.attack)
        player.defense = data.get("defense", player.defense)
        player.persuasion = data.get("persuasion", player.persuasion)
        player.inventory.load_from_dict_list(data.get("inventory", []))
        player.inventory.load_equipped_from_dict(data.get("equipped", {}))
        return player