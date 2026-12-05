# world/class_data.py
# =============================================================================
# ДАННЫЕ КЛАССОВ ПЕРСОНАЖА (SINGLETON)
# =============================================================================
# Читает data/classes.json. Используется:
#   - ClassSelectMenu — для показа списка классов при «Новая игра»;
#   - Player — для инициализации статов из выбранного класса.
# =============================================================================

import json
import os
from settings import DATA_DIR
from logger import log


class ClassData:
    _instance = None
    _data = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if ClassData._data is None:
            self._load_data()

    def _load_data(self):
        path = os.path.join(DATA_DIR, "classes.json")
        if not os.path.exists(path):
            log.error(f"CLASS_DATA: файл не найден: {path}")
            ClassData._data = {}
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                ClassData._data = json.load(f)
            log.info(f"CLASS_DATA: загружено {len(ClassData._data)} классов")
        except Exception as e:
            log.error(f"CLASS_DATA: ошибка загрузки {path}: {e}")
            ClassData._data = {}

    def get(self, class_id: str) -> dict:
        """Возвращает данные класса по ID или пустой dict."""
        if ClassData._data is None:
            self._load_data()
        return ClassData._data.get(class_id, {})

    def get_all_ids(self) -> list[str]:
        if ClassData._data is None:
            self._load_data()
        return list(ClassData._data.keys())