# systems/dialogue/modifiers.py

'''
ДВИЖОК МЯГКИХ МОДИФИКАТОРОВ (STRATEGY)
Модификатор не скрывает выбор, а меняет итоговое число (шанс/цену).
Каждый модификатор — класс с методом apply(snapshot, params, current) -> int.
current — текущее накопленное значение; модификатор возвращает новое.
Реестр MODIFIER_STRATEGIES связывает ключ из JSON с классом.

Итоговый шанс считается как:
  base = base_skill_value + base_attribute_value - base_difficulty
  затем по очереди применяются модификаторы из choice.modifiers.
'''



from logger import log


class BaseModifier:
    """Базовый интерфейс мягкого модификатора."""
    type_key: str = ""

    def apply(self, snapshot, params: dict, current: int) -> int:
        """
        Применяет модификатор к current и возвращает новое значение.
        snapshot — DialogueSnapshot.
        params   — параметры из JSON (без "type").
        current  — накопленное значение до этого модификатора.
        """
        raise NotImplementedError


# -----------------------------------------------------------------------------
# КОНКРЕТНЫЕ МОДИФИКАТОРЫ
# -----------------------------------------------------------------------------

class FlatModifier(BaseModifier):
    """
    Простое прибавление/вычитание.
    JSON: {"type": "flat", "value": 5}   -> current + 5
    """
    type_key = "flat"
    param_spec = [("value", "int", 0)]

    def apply(self, snapshot, params, current):
        return current + int(params.get("value", 0))


class ReputationModifier(BaseModifier):
    """
    Бонус/штраф от репутации NPC.
    JSON: {"type": "reputation", "factor": 1}
    -> current + reputation * factor
    factor по умолчанию 1, можно указать -1 для инверсии.
    """
    type_key = "reputation"
    param_spec = [("factor", "int", 1)]

    def apply(self, snapshot, params, current):
        factor = int(params.get("factor", 1))
        return current + snapshot.npc.reputation * factor


class HumanityModifier(BaseModifier):
    """
    Бонус/штраф от человечности.
    JSON: {"type": "humanity", "threshold": 50, "bonus": 5}
    Если humanity >= threshold -> +bonus, иначе -bonus.
    """
    type_key = "humanity"
    param_spec = [("threshold", "int", 50), ("bonus", "int", 5)]

    def apply(self, snapshot, params, current):
        threshold = int(params.get("threshold", 50))
        bonus = int(params.get("bonus", 5))
        if snapshot.player.humanity >= threshold:
            return current + bonus
        return current - bonus


class SkillModifier(BaseModifier):
    """
    Бонус/штраф от значения навыка (сверх базового).
    JSON: {"type": "skill", "skill": "charisma", "factor": 1}
    -> current + skills[skill] * factor
    """
    type_key = "skill"
    param_spec = [("skill", "str", ""), ("factor", "int", 1)]

    def apply(self, snapshot, params, current):
        skill = params.get("skill")
        factor = int(params.get("factor", 1))
        return current + snapshot.player.skills.get(skill, 0) * factor


class StatusModifier(BaseModifier):
    """
    Бонус/штраф за наличие статуса.
    JSON: {"type": "status", "status": "blessed", "value": 3}
    Если статус есть -> current + value.
    """
    type_key = "status"
    param_spec = [("status", "str", ""), ("value", "int", 0)]

    def apply(self, snapshot, params, current):
        if params.get("status") in snapshot.player.statuses:
            return current + int(params.get("value", 0))
        return current


# -----------------------------------------------------------------------------
# РЕЕСТР СТРАТЕГИЙ
# -----------------------------------------------------------------------------
MODIFIER_STRATEGIES: dict[str, BaseModifier] = {
    "flat":       FlatModifier(),
    "reputation": ReputationModifier(),
    "humanity":   HumanityModifier(),
    "skill":      SkillModifier(),
    "status":     StatusModifier(),
}


def calculate_chance(snapshot, choice) -> int:
    """
    Считает итоговый шанс/цену для выбора.
    Возвращает int (может быть отрицательным — это нормально, UI решит,
    как отображать; контроллер может клампить при необходимости).

    База: значение навыка + значение атрибута - сложность.
    Затем применяются модификаторы из choice.modifiers по очереди.
    """
    base = 0
    if choice.base_skill:
        base += snapshot.player.skills.get(choice.base_skill, 0)
    if choice.base_attribute:
        base += snapshot.player.attributes.get(choice.base_attribute, 0)
    base -= choice.base_difficulty

    current = base
    for mod in choice.modifiers:
        mtype = mod.get("type")
        strategy = MODIFIER_STRATEGIES.get(mtype)
        if strategy is None:
            log.warning(f"MODIFIERS: неизвестный модификатор '{mtype}', пропускаю")
            continue
        current = strategy.apply(snapshot, mod, current)
    return current