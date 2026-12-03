# systems/dialogue/effects.py


'''
ЭФФЕКТЫ ВЫБОРА (COMMAND)
Каждый эффект — команда с методом execute(engine, snapshot) -> None.
Эффекты применяются, когда игрок выбрал вариант (или при входе в узел).
Реестр EFFECT_COMMANDS связывает ключ из JSON с классом.

ВАЖНО: эффекты меняют МИР (флаги, память NPC, человечность), но не
снимок — снимок иммутабельный. Изменения уходят в GameEngine/NPC,
а следующий снимок соберётся уже с новыми данными.

'''


from logger import log


class BaseEffect:
    """Базовый интерфейс эффекта-команды."""
    type_key: str = ""

    def execute(self, engine, params: dict):
        """Применяет эффект. engine — GameEngine (доступ к game_state, map)."""
        raise NotImplementedError


# -----------------------------------------------------------------------------
# КОНКРЕТНЫЕ ЭФФЕКТЫ
# -----------------------------------------------------------------------------

class SetFlagEffect(BaseEffect):
    """
    Устанавливает сюжетный флаг в GameState.flags.
    JSON: {"type": "set_flag", "key": "guard_encountered", "value": true}
    """
    type_key = "set_flag"
    param_spec = [("key", "str", ""), ("value", "bool", True)]

    def execute(self, engine, params):
        key = params.get("key")
        value = params.get("value", True)
        engine.game_state.flags[key] = value
        log.info(f"EFFECT: флаг {key} = {value}")


class AddHumanityEffect(BaseEffect):
    """
    Меняет человечность (с клампом 0..100).
    JSON: {"type": "add_humanity", "value": -5}
    """
    type_key = "add_humanity"
    param_spec = [("value", "int", 0)]

    def execute(self, engine, params):
        delta = int(params.get("value", 0))
        gs = engine.game_state
        gs.humanity = max(0, min(100, gs.humanity + delta))
        log.info(f"EFFECT: человечность {delta:+d} -> {gs.humanity}")


class AddNPCMemoryEffect(BaseEffect):
    """
    Добавляет тег в память NPC.
    JSON: {"type": "add_npc_memory", "npc_id": "id_act_npc_001_guard", "tag": "Aggressive"}
    """
    type_key = "add_npc_memory"
    param_spec = [("npc_id", "str", ""), ("tag", "str", "")]

    def execute(self, engine, params):
        npc_id = params.get("npc_id")
        tag = params.get("tag")
        # Память NPC храним в GameState.flags под ключом "npc_memory:<id>".
        # Это проще, чем отдельный менеджер, и переживает сейв.
        key = f"npc_memory:{npc_id}"
        memory = set(engine.game_state.flags.get(key, []))
        memory.add(tag)
        engine.game_state.flags[key] = sorted(memory)
        log.info(f"EFFECT: NPC {npc_id} запомнил тег '{tag}'")


class AddReputationEffect(BaseEffect):
    """
    Меняет репутацию NPC.
    JSON: {"type": "add_reputation", "npc_id": "...", "value": 5}
    """
    type_key = "add_reputation"
    param_spec = [("npc_id", "str", ""), ("value", "int", 0)]

    def execute(self, engine, params):
        npc_id = params.get("npc_id")
        delta = int(params.get("value", 0))
        key = f"npc_reputation:{npc_id}"
        current = engine.game_state.flags.get(key, 0)
        engine.game_state.flags[key] = current + delta
        log.info(f"EFFECT: репутация NPC {npc_id} {delta:+d} -> {engine.game_state.flags[key]}")


class OpenTradeEffect(BaseEffect):
    """
    Открывает обмен с текущим NPC.
    JSON: {"type": "open_trade"}
    Закрывает диалог, открывает InventoryMenu в режиме exchange
    с источником 'npc'. Возвращает "abort", чтобы контроллер
    не переходил к следующему узлу (диалог уже закрыт).
    """
    type_key = "open_trade"
    param_spec = []  # параметров нет

    def execute(self, engine, params):
        # Достаём NPC из текущего диалога.
        dialog_system = getattr(engine, "dialog_system", None)
        controller = getattr(dialog_system, "controller", None) if dialog_system else None
        npc = getattr(controller, "npc", None) if controller else None
        if npc is None:
            log.warning("EFFECT: open_trade без NPC в контексте — пропускаю")
            return None

        # Закрываем диалог (сбрасывает game_state.dialog_active и т.п.).
        if dialog_system is not None:
            dialog_system.close_dialog()

        # Открываем обмен с инвентарём NPC.
        inventory_menu = getattr(engine, "inventory_menu", None)
        if inventory_menu is None:
            log.error("EFFECT: open_trade — нет engine.inventory_menu")
            return None
        inventory_menu.open(npc, "npc")
        log.info(f"EFFECT: открыт обмен с NPC {npc.id} ({npc.name})")

        # Прерываем переход к следующему узлу диалога.
        return "abort"

    
# -----------------------------------------------------------------------------
# РЕЕСТР КОМАНД
# -----------------------------------------------------------------------------
EFFECT_COMMANDS: dict[str, BaseEffect] = {
    "set_flag":        SetFlagEffect(),
    "add_humanity":    AddHumanityEffect(),
    "add_npc_memory":  AddNPCMemoryEffect(),
    "add_reputation":  AddReputationEffect(),
    "open_trade":      OpenTradeEffect(),
}


def apply_effects(engine, effects: list):
    """
    Применяет список эффектов по порядку.
    Возвращает "abort", если какой-то эффект потребовал прервать
    дальнейшую обработку (например, open_trade открыл модальное окно),
    иначе None.
    """
    for eff in effects:
        etype = eff.get("type")
        command = EFFECT_COMMANDS.get(etype)
        if command is None:
            log.warning(f"EFFECTS: неизвестный эффект '{etype}', пропускаю")
            continue
        try:
            result = command.execute(engine, eff)
        except Exception as e:
            log.error(f"EFFECTS: ошибка выполнения '{etype}': {e}")
            continue
        if result == "abort":
            return "abort"
    return None