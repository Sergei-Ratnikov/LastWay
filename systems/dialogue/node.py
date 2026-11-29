# systems/dialogue/node.py


'''
МОДЕЛИ ГРАФА ДИАЛОГА
DialogueChoice — вариант ответа игрока:
  - text             : что видит игрок;
  - conditions       : список жёстких условий (Strategy-ключи);
  - modifiers        : список мягких модификаторов (Strategy-ключи);
  - effects          : список эффектов при выборе (Command-ключи);
  - next_node        : ID следующего узла или "close".

DialogueNode — реплика NPC:
  - id               : уникальный ID внутри диалога;
  - text             : текст реплики;
  - choices          : список DialogueChoice;
  - entry_effects    : эффекты при входе в узел (Command-ключи).
'''

from dataclasses import dataclass, field


@dataclass
class DialogueChoice:
    """Вариант ответа игрока в узле диалога."""
    text: str
    next_node: str = "close"            # "close" = завершить диалог
    # Жёсткие условия: список словарей вида {"type": "...", ...}.
    # Все условия должны вернуть True, иначе выбор скрыт.
    conditions: list = field(default_factory=list)
    # Мягкие модификаторы: список словарей вида {"type": "...", "value": ...}.
    # Влияют на шанс/цену, но не скрывают выбор.
    modifiers: list = field(default_factory=list)
    # Эффекты при выборе: список словарей вида {"type": "...", ...}.
    # Применяются до перехода к next_node.
    effects: list = field(default_factory=list)
    # Базовые значения для расчёта шанса (используются модификаторами).
    base_skill: str = ""                # навык игрока, например "charisma"
    base_attribute: str = ""            # атрибут игрока, например "strength"
    base_difficulty: int = 0            # сложность проверки (0 = без проверки)


@dataclass
class DialogueNode:
    """Реплика NPC с набором возможных ответов игрока."""
    id: str
    text: str = ""
    choices: list = field(default_factory=list)     # list[DialogueChoice]
    entry_effects: list = field(default_factory=list)  # эффекты при входе