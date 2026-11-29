# systems/dialogue/loader.py

'''
ЗАГРУЗЧИК ДИАЛОГОВ
Читает JSON-файл диалога и превращает его в словарь DialogueNode.
Формат JSON:
{
  "start": {
    "text": "...",
    "entry_effects": [{"type": "...", ...}],
    "choices": [
      {
        "text": "...",
        "next": "node_id",
        "conditions": [{"type": "has_item", "item_id": "..."}],
        "modifiers":  [{"type": "reputation", "value": 5}],
        "effects":    [{"type": "set_flag", "key": "...", "value": true}],
        "base_skill": "charisma",
        "base_attribute": "strength",
        "base_difficulty": 10
      }
    ]
  },
  ...
}
'''

import json
import os
from logger import log
from systems.dialogue.node import DialogueNode, DialogueChoice


class DialogueLoader:
    """Загружает диалог из JSON в словарь DialogueNode."""

    def __init__(self, dialogs_dir: str):
        """
        dialogs_dir — папка, где лежат JSON-файлы диалогов
        (например, data/locations/001_hospital/dialogs).
        """
        self.dialogs_dir = dialogs_dir

    def load(self, dialog_id: str) -> dict | None:
        """
        Загружает диалог по ID (имя файла без .json).
        Возвращает dict[node_id, DialogueNode] или None при ошибке.
        """
        path = os.path.join(self.dialogs_dir, f"{dialog_id}.json")
        if not os.path.exists(path):
            log.error(f"DIALOGUE_LOADER: файл не найден: {path}")
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except Exception as e:
            log.error(f"DIALOGUE_LOADER: ошибка чтения {path}: {e}")
            return None

        nodes = {}
        for node_id, node_data in raw.items():
            nodes[node_id] = self._parse_node(node_id, node_data)
        log.info(f"DIALOGUE_LOADER: загружен диалог '{dialog_id}', узлов: {len(nodes)}")
        return nodes

    def _parse_node(self, node_id: str, data: dict) -> DialogueNode:
        """Превращает сырой dict узла в DialogueNode."""
        choices = []
        for ch in data.get("choices", []):
            choices.append(DialogueChoice(
                text=ch.get("text", ""),
                next_node=ch.get("next_node", "close"),
                conditions=list(ch.get("conditions", [])),
                modifiers=list(ch.get("modifiers", [])),
                effects=list(ch.get("effects", [])),
                base_skill=ch.get("base_skill", ""),
                base_attribute=ch.get("base_attribute", ""),
                base_difficulty=int(ch.get("base_difficulty", 0)),
            ))
        return DialogueNode(
            id=node_id,
            text=data.get("text", ""),
            choices=choices,
            entry_effects=list(data.get("entry_effects", [])),
        )