# systems/dialog_system.py


'''
АДАПТЕР СТАРОГО API DialogSystem ПОВЕРХ НОВОГО DialogueController
GameEngine и InputHandler исторически зовут:
  dialog_system.load_dialog(npc.dialog_id)
  dialog_system.choose_option(i)
  dialog_system.close_dialog()
  game_state.dialog_active / dialog_text / dialog_options
Чтобы не переписывать движок и ввод, сохраняем этот фасад.
Внутри — новый DialogueController. Поля game_state синхронизируются.
'''




from logger import log
from systems.dialogue.controller import DialogueController


class DialogSystem:
    """
    Фасад над DialogueController.
    Держит controller и синхронизирует game_state для UI/ввода.
    """

    def __init__(self, game_state, dialogs_dir: str, engine=None):
        """
        game_state — GameState (для синхронизации полей).
        dialogs_dir — папка JSON-диалогов локации.
        engine — GameEngine (нужен контроллеру для эффектов). Если None,
                 эффекты не смогут менять мир (используется в тестах).
        """
        self.game_state = game_state
        self.engine = engine
        self.controller = DialogueController(engine, dialogs_dir) if engine else None
        # Если engine не передан, создадим лениво при первом load_dialog.
        self._dialogs_dir = dialogs_dir

    # -------------------------------------------------------------------------
    # СИНХРОНИЗАЦИЯ В GameState
    # -------------------------------------------------------------------------

    def _sync_to_game_state(self):
        """Переносит состояние контроллера в поля game_state для UI."""
        if self.controller is None:
            return
        self.game_state.dialog_active = self.controller.is_active
        self.game_state.dialog_text = self.controller.get_current_text()
        # Для обратной совместимости UI ждёт список dict с ключом "text".
        self.game_state.dialog_options = [
            {"text": vc["text"]} for vc in self.controller.get_visible_choices()
        ]

    # -------------------------------------------------------------------------
    # СТАРЫЙ API
    # -------------------------------------------------------------------------

    def load_dialog(self, dialog_id: str, npc=None) -> bool:
        """Загружает диалог. npc можно не передавать (старый вызов)."""
        if not dialog_id:
            log.warning("DIALOG_SYSTEM: пустой dialog_id")
            return False

        # Ленивая инициализация контроллера, если engine появился позже.
        if self.controller is None:
            if self.engine is None:
                log.error("DIALOG_SYSTEM: нет engine, диалог невозможен")
                return False
            self.controller = DialogueController(self.engine, self._dialogs_dir)

        ok = self.controller.start(dialog_id, npc)
        if ok:
            self._sync_to_game_state()
        return ok

    def choose_option(self, index: int):
        """Выбор игрока по индексу видимой реплики."""
        if self.controller is None:
            return
        self.controller.choose(index)
        self._sync_to_game_state()

    def close_dialog(self):
        """Закрывает диалог."""
        if self.controller is not None:
            self.controller.close()
        self.game_state.dialog_active = False
        self.game_state.dialog_text = ""
        self.game_state.dialog_options = []