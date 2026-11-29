# systems/dialogue/__init__.py

'''
ПАКЕТ СИСТЕМЫ ДИАЛОГОВ
Публичный API пакета. Внешний код (GameEngine, UI) импортирует
DialogueController и модели DialogueNode / DialogueChoice / DialogueSnapshot,
не залезая во внутренние движки.
'''

from systems.dialogue.snapshot import DialogueSnapshot
from systems.dialogue.node import DialogueNode, DialogueChoice
from systems.dialogue.controller import DialogueController

__all__ = [
    "DialogueSnapshot",
    "DialogueNode",
    "DialogueChoice",
    "DialogueController",
]