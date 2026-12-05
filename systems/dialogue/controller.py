# systems/dialogue/controller.py
# =============================================================================
# ГЛАВНЫЙ КОНТРОЛЛЕР ДИАЛОГА
# =============================================================================
# Жизненный цикл:
#   1. start(dialog_id, npc) — загружает граф, собирает снимок, входит в start.
#   2. get_visible_choices() — фильтрует выборы через движок жёстких условий,
#      считает шансы через движок мягких модификаторов.
#   3. choose(index) — применяет эффекты выбора, переходит к next_node
#      (или закрывает диалог). Обновляет память NPC через эффекты.
#   4. close() — завершает диалог, чистит состояние.
#
# ВАЖНО (после переезда статов в Person/Player):
#   - humanity живёт в Player (не в GameState).
#   - skills больше нет; вместо них — persuasion, knowledge, status,
#     attack, defense и константы strength/agility/max_health/health.
#   - PlayerSnapshot собирается из player, а не из game_state.
# =============================================================================

from logger import log
from systems.dialogue.loader import DialogueLoader
from systems.dialogue.snapshot import (
    DialogueSnapshot, PlayerSnapshot, EnvironmentSnapshot, NPCSnapshot,
)
from systems.dialogue.conditions import evaluate_conditions
from systems.dialogue.modifiers import calculate_chance
from systems.dialogue.effects import apply_effects


class DialogueController:
    """Управляет одним активным диалогом."""

    def __init__(self, engine, dialogs_dir: str):
        """
        engine — GameEngine (доступ к game_state, current_map).
        dialogs_dir — папка с JSON-диалогами текущей локации.
        """
        self.engine = engine
        self.loader = DialogueLoader(dialogs_dir)

        # Состояние активного диалога
        self.is_active = False
        self.dialog_id = None
        self.npc = None                    # объект NPC (или None)
        self.nodes = {}                    # dict[node_id, DialogueNode]
        self.current_node = None           # DialogueNode
        self.snapshot = None               # DialogueSnapshot
        # Кэш видимых выборов: список dict {text, chance, choice_index}
        self.visible_choices = []

    # -------------------------------------------------------------------------
    # СБОР СНИМКА
    # -------------------------------------------------------------------------

    def _build_snapshot(self) -> DialogueSnapshot:
        """
        Собирает снимок мира на текущий момент.
        Инвентарь превращаем в {id: qty} — движкам нужен только факт/количество.
        Память и репутацию NPC читаем из GameState.flags (см. effects.py).
        Статы игрока берём из player (humanity, persuasion, knowledge и т.д.),
        а не из game_state.
        """
        gs = self.engine.game_state
        player = gs.player

        # Инвентарь: агрегируем quantity по id (стаки уже объединены,
        # но на всякий случай суммируем).
        inv_map = {}
        for item in player.inventory.get_items():
            inv_map[item.id] = inv_map.get(item.id, 0) + item.quantity
        # Экипировка тоже считается «в инвентаре» для условий has_item.
        for item in player.inventory.get_all_equipped().values():
            inv_map[item.id] = inv_map.get(item.id, 0) + item.quantity

        player_snap = PlayerSnapshot(
            player_class=player.class_id or "",
            level=1,  # player.level пока нет — оставлено на будущее
            # Константы класса
            strength=player.strength,
            agility=player.agility,
            max_health=player.max_health,
            health=player.health,
            # Изменяемые характеристики
            humanity=player.humanity,
            knowledge=player.knowledge,
            status=player.status,
            attack=player.attack,
            defense=player.defense,
            persuasion=player.persuasion,
            # Инвентарь
            inventory=inv_map,
            # Дебаффы — пока нет поля у Player, оставлено на будущее.
            statuses={},
        )

        env_snap = EnvironmentSnapshot(
            time_of_day=gs.time_of_day,
            location_id=gs.location,
        )

        npc_id = self.npc.id if self.npc else ""
        npc_name = self.npc.name if self.npc else ""
        memory = frozenset(gs.flags.get(f"npc_memory:{npc_id}", []))
        reputation = gs.flags.get(f"npc_reputation:{npc_id}", 0)

        npc_snap = NPCSnapshot(
            npc_id=npc_id,
            name=npc_name,
            reputation=int(reputation),
            memory=memory,
        )

        return DialogueSnapshot(player=player_snap, environment=env_snap, npc=npc_snap)

    # -------------------------------------------------------------------------
    # ЗАПУСК / ЗАВЕРШЕНИЕ
    # -------------------------------------------------------------------------

    def start(self, dialog_id: str, npc=None) -> bool:
        """
        Запускает диалог.
        Возвращает True, если диалог успешно загружен и активен.
        """
        if not dialog_id:
            log.warning("DIALOGUE: пустой dialog_id, диалог не запущен")
            return False

        nodes = self.loader.load(dialog_id)
        if not nodes:
            log.error(f"DIALOGUE: не удалось загрузить '{dialog_id}'")
            return False

        self.dialog_id = dialog_id
        self.nodes = nodes
        self.npc = npc
        self.is_active = True

        self._enter_node("start")
        log.info(f"DIALOGUE: старт '{dialog_id}' (NPC={npc.id if npc else '—'})")
        return True

    def close(self):
        """Завершает диалог и очищает состояние."""
        log.info(f"DIALOGUE: закрыт '{self.dialog_id}'")
        self.is_active = False
        self.dialog_id = None
        self.npc = None
        self.nodes = {}
        self.current_node = None
        self.snapshot = None
        self.visible_choices = []

    # -------------------------------------------------------------------------
    # ПЕРЕХОДЫ
    # -------------------------------------------------------------------------

    def _enter_node(self, node_id: str):
        """
        Входит в узел: применяет entry_effects, пересобирает снимок,
        фильтрует выборы и считает шансы.
        """
        node = self.nodes.get(node_id)
        if node is None:
            log.error(f"DIALOGUE: узел '{node_id}' не найден, закрываю диалог")
            self.close()
            return

        self.current_node = node

        # 1. Эффекты входа в узел (могут менять флаги/память NPC/человечность)
        if node.entry_effects:
            apply_effects(self.engine, node.entry_effects)

        # 2. Пересобираем снимок ПОСЛЕ эффектов (важно: память NPC и
        #    человечность уже новые).
        self.snapshot = self._build_snapshot()

        # 3. Фильтруем выборы и считаем шансы
        self._rebuild_visible_choices()

    def _rebuild_visible_choices(self):
        """
        Проходит по всем choices текущего узла:
          - отбрасывает те, где жёсткие условия не выполнены;
          - для оставшихся считает шанс.
        Результат кэшируется в self.visible_choices — список dict.
        """
        self.visible_choices = []
        if self.current_node is None:
            return

        for idx, choice in enumerate(self.current_node.choices):
            if not evaluate_conditions(self.snapshot, choice.conditions):
                continue
            chance = calculate_chance(self.snapshot, choice)
            self.visible_choices.append({
                "index": idx,              # индекс в исходном списке choices
                "text": choice.text,
                "chance": chance,
            })

    # -------------------------------------------------------------------------
    # ВЫБОР ИГРОКА
    # -------------------------------------------------------------------------

    def choose(self, visible_index: int):
        """
        Игрок выбрал реплику по индексу в visible_choices.
        Применяет эффекты выбора, переходит к следующему узлу или закрывает.
        """
        if not self.is_active:
            return
        if visible_index < 0 or visible_index >= len(self.visible_choices):
            log.warning(f"DIALOGUE: неверный индекс выбора {visible_index}")
            return

        # visible_index — позиция в отфильтрованном списке;
        # получаем исходный DialogueChoice.
        raw_index = self.visible_choices[visible_index]["index"]
        choice = self.current_node.choices[raw_index]

        # 1. Эффекты выбора
        if choice.effects:
            apply_effects(self.engine, choice.effects)

        # 2. Переход
        next_id = choice.next_node
        if next_id == "close" or not next_id:
            self.close()
            return

        # 3. Вход в следующий узел (внутри — новые эффекты, снимок, выборы)
        self._enter_node(next_id)

    # -------------------------------------------------------------------------
    # ДОСТУП ДЛЯ UI
    # -------------------------------------------------------------------------

    def get_current_text(self) -> str:
        """Текст текущей реплики NPC (пустая строка, если диалог закрыт)."""
        return self.current_node.text if self.current_node else ""

    def get_visible_choices(self) -> list:
        """Список видимых выборов: [{index, text, chance}, ...]."""
        return list(self.visible_choices)