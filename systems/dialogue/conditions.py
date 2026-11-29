# systems/dialogue/conditions.py

'''
ДВИЖОК ЖЁСТКИХ УСЛОВИЙ (STRATEGY)
Каждое условие — класс-стратегия с методом check(snapshot, params) -> bool.
Реестр CONDITION_STRATEGIES связывает строковый ключ из JSON с классом.
Чтобы добавить новое условие — достаточно:
  1) написать класс-наследник BaseCondition;
  2) зарегистрировать его в CONDITION_STRATEGIES.
Никакой правки контроллера или лоадера не требуется.
'''


from logger import log


class BaseCondition:
    """
    Базовый интерфейс жёсткого условия.
    Наследники переопределяют check().
    """
    # Строковый ключ, по которому условие ищется в JSON ("has_item" и т.п.)
    type_key: str = ""

    def check(self, snapshot, params: dict) -> bool:
        """
        Проверяет условие.
        snapshot — DialogueSnapshot.
        params   — словарь параметров из JSON (без поля "type").
        Возвращает True, если условие выполнено.
        """
        raise NotImplementedError


# -----------------------------------------------------------------------------
# КОНКРЕТНЫЕ УСЛОВИЯ
# -----------------------------------------------------------------------------

class HasItemCondition(BaseCondition):
    """
    Проверяет наличие предмета в инвентаре игрока.
    JSON: {"type": "has_item", "item_id": "id_inv_que_002_boot", "min_qty": 1}
    """
    type_key = "has_item"
    param_spec = [("item_id", "str", ""), ("min_qty", "int", 1)]

    def check(self, snapshot, params: dict) -> bool:
        item_id = params.get("item_id")
        min_qty = int(params.get("min_qty", 1))
        qty = snapshot.player.inventory.get(item_id, 0)
        return qty >= min_qty


class PlayerClassCondition(BaseCondition):
    """
    Проверяет класс игрока.
    JSON: {"type": "player_class", "value": "Идальго"}
    или  {"type": "player_class", "in": ["Идальго", "Лекарь"]}
    """
    type_key = "player_class"
    param_spec = [("value", "str", ""), ("in", "list", [])]

    def check(self, snapshot, params: dict) -> bool:
        if "in" in params:
            return snapshot.player.player_class in params["in"]
        return snapshot.player.player_class == params.get("value")


class HasSkillCondition(BaseCondition):
    """
    Проверяет наличие навыка (и минимальный уровень, если задан).
    JSON: {"type": "has_skill", "skill": "charisma", "min_level": 2}
    """
    type_key = "has_skill"
    param_spec = [("skill", "str", ""), ("min_level", "int", 0)]

    def check(self, snapshot, params: dict) -> bool:
        skill = params.get("skill")
        min_level = int(params.get("min_level", 0))
        return snapshot.player.skills.get(skill, 0) >= min_level


class HasStatusCondition(BaseCondition):
    """
    Проверяет наличие статуса/дебаффа у игрока.
    JSON: {"type": "has_status", "status": "poisoned"}
    """
    type_key = "has_status"
    param_spec = [("status", "str", "")]

    def check(self, snapshot, params: dict) -> bool:
        return params.get("status") in snapshot.player.statuses


class NPCMemoryCondition(BaseCondition):
    """
    Проверяет наличие тега в памяти NPC.
    JSON: {"type": "npc_memory", "tag": "Aggressive"}
    """
    type_key = "npc_memory"
    param_spec = [("tag", "str", "")]

    def check(self, snapshot, params: dict) -> bool:
        return params.get("tag") in snapshot.npc.memory


class ReputationCondition(BaseCondition):
    """
    Проверяет репутацию NPC относительно порога.
    JSON: {"type": "reputation", "op": ">=", "value": 10}
    op: ">=", "<=", "==", ">", "<"
    """
    type_key = "reputation"
    param_spec = [("op", "str", ">="), ("value", "int", 0)]

    def check(self, snapshot, params: dict) -> bool:
        op = params.get("op", ">=")
        value = int(params.get("value", 0))
        rep = snapshot.npc.reputation
        return {
            ">=": rep >= value,
            "<=": rep <= value,
            "==": rep == value,
            ">":  rep > value,
            "<":  rep < value,
        }.get(op, False)


class HumanityCondition(BaseCondition):
    """
    Проверяет человечность относительно порога.
    JSON: {"type": "humanity", "op": ">=", "value": 30}
    """
    type_key = "humanity"
    param_spec = [("op", "str", ">="), ("value", "int", 0)]

    def check(self, snapshot, params: dict) -> bool:
        op = params.get("op", ">=")
        value = int(params.get("value", 0))
        h = snapshot.player.humanity
        return {
            ">=": h >= value,
            "<=": h <= value,
            "==": h == value,
            ">":  h > value,
            "<":  h < value,
        }.get(op, False)


class TimeOfDayCondition(BaseCondition):
    """
    Проверяет время суток.
    JSON: {"type": "time_of_day", "value": "night"}
    или  {"type": "time_of_day", "in": ["night", "evening"]}
    """
    type_key = "time_of_day"
    param_spec = [("value", "str", "day"), ("in", "list", [])]

    def check(self, snapshot, params: dict) -> bool:
        if "in" in params:
            return snapshot.environment.time_of_day in params["in"]
        return snapshot.environment.time_of_day == params.get("value")


class LocationCondition(BaseCondition):
    """
    Проверяет локацию.
    JSON: {"type": "location", "value": "001_hospital"}
    """
    type_key = "location"
    param_spec = [("value", "str", "")]

    def check(self, snapshot, params: dict) -> bool:
        return snapshot.environment.location_id == params.get("value")


# -----------------------------------------------------------------------------
# РЕЕСТР СТРАТЕГИЙ
# -----------------------------------------------------------------------------
# Единая точка расширения: добавил класс — добавил строку сюда.
CONDITION_STRATEGIES: dict[str, BaseCondition] = {
    "has_item":     HasItemCondition(),
    "player_class": PlayerClassCondition(),
    "has_skill":    HasSkillCondition(),
    "has_status":   HasStatusCondition(),
    "npc_memory":   NPCMemoryCondition(),
    "reputation":   ReputationCondition(),
    "humanity":     HumanityCondition(),
    "time_of_day":  TimeOfDayCondition(),
    "location":     LocationCondition(),
}


def evaluate_conditions(snapshot, conditions: list) -> bool:
    """
    Проверяет СПИСОК условий. Все должны быть True (логическое И).
    Неизвестный тип условия трактуется как False (безопасный дефолт:
    лучше скрыть реплику, чем показать недоступную).
    """
    for cond in conditions:
        ctype = cond.get("type")
        strategy = CONDITION_STRATEGIES.get(ctype)
        if strategy is None:
            log.warning(f"CONDITIONS: неизвестное условие '{ctype}', считаю False")
            return False
        if not strategy.check(snapshot, cond):
            return False
    return True