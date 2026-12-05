# game_state.py
'''
СОСТОЯНИЕ ИГРЫ
Единый контейнер для всех данных, которые должны сохраняться:
- прогресс игрока (объект Player)
- флаги квестов и сюжетные состояния
- состояние диалога (активен, текст, варианты)
- состояния дверей (открыты/закрыты)
- время (оставшиеся дни, время суток)
'''

from objects.inventory import Inventory
from entities.player import Player


class GameState:
    """
    Класс, хранящий всё состояние игры.
    Может быть сохранён в JSON и загружен обратно.
    """

    def __init__(self, player_class_id: str = "hidalgo"):
        """
        player_class_id — ID класса из data/classes.json (hidalgo/abbess/monk).
        Передаётся из main.py после выбора класса в меню.
        """
        self.location = ""
        self.player = Player(class_id=player_class_id)
        self.flags = {}
        self.dialog_active = False
        self.dialog_text = ""
        self.dialog_options = []
        self.dialog_current_node = "start"
        self.game_over = False
        self.time_of_day = "night"
        self.days_left = 14
        self.door_states = {}
        self.camera_x = 0
        self.camera_y = 0
    # -------------------------------------------------------------------------
    # РАБОТА С ДВЕРЯМИ
    # -------------------------------------------------------------------------

    def set_door_state(self, x, y, tile_type):
        """Сохраняет состояние двери в клетке (x, y)."""
        self.door_states[f"{x},{y}"] = tile_type

    def get_door_state(self, x, y):
        """Возвращает сохранённое состояние двери или None."""
        return self.door_states.get(f"{x},{y}", None)