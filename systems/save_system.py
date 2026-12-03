# systems/save_system.py

'''
СИСТЕМА СОХРАНЕНИЙ ИГРЫ
'''

import json
import os
import sys

import pygame
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from logger import log
from objects.item import Item, create_item
from objects.drop import ItemDrop


class SaveSystem:
    """Система сохранений игры. Работает напрямую с движком."""
    
    def __init__(self, game_engine):
        self.engine = game_engine
        self.last_save_name = None
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.saves_dir = os.path.join(base_dir, "saves")
        os.makedirs(self.saves_dir, exist_ok=True)
    
    def get_save_filename(self, name):
        return os.path.join(self.saves_dir, f"{name}.json")
    
    # -------------------------------------------------------------------------
    # СБОР ДАННЫХ
    # -------------------------------------------------------------------------
    
    def collect_data(self):
        """Собирает все данные игры (игрок + локация + флаги) в один словарь."""
        game_state = self.engine.game_state
        current_map = self.engine.current_map
        log.info("СБОР ДАННЫХ: начинаю сбор")
        
        # Данные игрока
        player_data = game_state.player.to_dict()
        player_data["humanity"] = game_state.humanity
        player_data["days_left"] = game_state.days_left
        log.info(f"СБОР: игрок на ({player_data['x']},{player_data['y']}), "
                 f"предметов в инвентаре: {len(player_data['inventory'])}, "
                 f"экипировано: {len(player_data['equipped'])}")


        # Данные локации
        location_data = {
            "location_id": current_map.location_id,
            "doors": dict(game_state.door_states),
            "npcs": [],
            "animals": [],
            "containers": [],
            "drops": [],
        }
        log.info(f"СБОР: двери: {location_data['doors']}")
        
        # for npc in current_map.npcs:
        #     location_data["npcs"].append({
        #         "id": npc.id,
        #         "x": npc.x,
        #         "y": npc.y,
        #         "patrol_index": npc.patrol_index,
        #         "path": npc.path,
        #     })
        for npc in current_map.npcs:
            npc_data = npc.to_dict()
            npc_data["patrol_index"] = npc.patrol_index  # уже в to_dict
            location_data["npcs"].append(npc_data)

            log.info(f"СБОР: NPC {npc.id} на ({npc.x},{npc.y}), patrol_index={npc.patrol_index}")
        
        for animal in current_map.animals:
            location_data["animals"].append({
                "id": animal.id,
                "x": animal.x,
                "y": animal.y,
                "species": animal.species,
                "behavior_type": animal.behavior_type,
                "hunger": animal.hunger,
                "energy": animal.energy,
                "boredom": animal.boredom,
                "wanderlust": animal.wanderlust,
                "fear": animal.fear,
                "aggression": animal.aggression,
                "points_of_interest": animal.points_of_interest,
                "action": animal.action,
                "target": animal.target,
                "action_timer": animal.action_timer,
                "path": animal.path,
            })
            log.info(f"СБОР: животное {animal.id} ({animal.species}) на ({animal.x},{animal.y})")
        
        # ВАЖНО: сериализуем предметы контейнеров как список словарей
        for container in current_map.containers:
            location_data["containers"].append({
                "id": container.id,
                "x": container.x,
                "y": container.y,
                "width": container.width,
                "height": container.height,
                "is_open": container.is_open,
                "items": container.items_to_dict_list(),  # Список словарей
                "access_side": container.access_side,
            })
        
        # ВАЖНО: сериализуем предметы дропов как список словарей
        for drop in current_map.drops:
            location_data["drops"].append({
                "id": drop.id,
                "x": drop.x,
                "y": drop.y,
                "items": drop.items_to_dict_list(),  # Список словарей
            })
            log.info(f"СБОР: дроп {drop.id} на ({drop.x},{drop.y}), "
                     f"предметов={len(drop.items)}")
        
        return {
            "player": player_data,
            "location": location_data,
            "flags": dict(game_state.flags),
        }
    
    # -------------------------------------------------------------------------
    # СОХРАНЕНИЕ
    # -------------------------------------------------------------------------
    
    def save(self, name):
        log.info(f"СОХРАНЕНИЕ: начинаю '{name}'")
        data = self.collect_data()
        filename = self.get_save_filename(name)
        try:
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            log.info(f"СОХРАНЕНИЕ: успешно записано в {filename}")
            self.last_save_name = name
            return True
        except Exception as e:
            log.info(f"СОХРАНЕНИЕ: ОШИБКА {e}")
            return False
    
    # -------------------------------------------------------------------------
    # ЗАГРУЗКА
    # -------------------------------------------------------------------------
    
    def load(self, name):
        log.info(f"ЗАГРУЗКА: начинаю '{name}'")
        filename = self.get_save_filename(name)
        if not os.path.exists(filename):
            log.info(f"ЗАГРУЗКА: файл не найден {filename}")
            return False
        try:
            with open(filename, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            log.info(f"ЗАГРУЗКА: ОШИБКА чтения {e}")
            return False
        
        game_state = self.engine.game_state
        location_data = data["location"]
        
        # --- 1. СОЗДАЁМ НОВУЮ КАРТУ ---
        from world.map import Map
        new_map = Map(location_data["location_id"], game_state, self.engine.location_manager)
        log.info(f"ЗАГРУЗКА: создана карта {location_data['location_id']}")
        
        # --- 2. ВОССТАНАВЛИВАЕМ ИГРОКА ---
        from entities.player import Player
        game_state.player = Player.from_dict(data["player"])
        game_state.humanity = data["player"].get("humanity", 50)
        game_state.days_left = data["player"].get("days_left", 14)
        # # Загружаем инвентарь из списка словарей
        # inventory_data = data["player"].get("inventory", [])
        # game_state.inventory.load_from_dict_list(inventory_data)
        # # FIX: загружаем экипировку
        # equipped_data = data["player"].get("equipped", {})
        # game_state.inventory.load_equipped_from_dict(equipped_data)
        
        game_state.location = location_data["location_id"]
        log.info(f"ЗАГРУЗКА: игрок на ({game_state.player.x},{game_state.player.y}), "
                 f"класс={game_state.player.player_class}, "
                 f"предметов в инвентаре={len(game_state.player.inventory.items)}, "
                 f"экипировано={len(game_state.player.inventory.equipped)}")


        # --- 2.1. ВОССТАНАВЛИВАЕМ ФЛАГИ ---
        game_state.flags = dict(data.get("flags", {}))
        log.info(f"ЗАГРУЗКА: флаги восстановлены: {game_state.flags}")
        
        # --- 3. ВОССТАНАВЛИВАЕМ ДВЕРИ ---
        game_state.door_states = dict(location_data["doors"])
        for coord, tile_type in location_data["doors"].items():
            if "," in coord:
                x_str, y_str = coord.split(",")
                x, y = int(x_str), int(y_str)
                if 0 <= x < new_map.width and 0 <= y < new_map.height:
                    new_map.tiles[y][x] = tile_type
        log.info(f"ЗАГРУЗКА: двери восстановлены: {location_data['doors']}")
        
        # --- 4. ВОССТАНАВЛИВАЕМ NPC ---
        # Источник — location_data["npcs"] (то, что было сохранено в
        # collect_data через npc.to_dict()). Каждый NPC теперь содержит
        # свой inventory + equipped — восстанавливаем их.
        for npc_save in location_data.get("npcs", []):
            for npc in new_map.npcs:
                if npc.id == npc_save.get("id"):
                    npc.x = npc_save.get("x", npc.x)
                    npc.y = npc_save.get("y", npc.y)
                    npc.patrol_index = npc_save.get("patrol_index", 0)
                    npc.path = [tuple(p) for p in npc_save.get("path", [])]
                    npc.wait_until = 0
                    # Восстанавливаем инвентарь NPC из сейва.
                    npc.inventory.load_from_dict_list(
                        npc_save.get("inventory", []))
                    npc.inventory.load_equipped_from_dict(
                        npc_save.get("equipped", {}))
                    log.info(f"ЗАГРУЗКА: NPC {npc.id} восстановлен на "
                             f"({npc.x},{npc.y}), предметов="
                             f"{len(npc.inventory.items)}")
                    break          
        
        # --- 5. ВОССТАНАВЛИВАЕМ ЖИВОТНЫХ ---
        new_map.animals.clear()
        from entities.animal import Animal
        for animal_save in location_data.get("animals", []):
            animal = Animal(
                animal_id=animal_save["id"],
                name="Животное",
                x=animal_save["x"],
                y=animal_save["y"],
                species=animal_save.get("species", "cat"),
                behavior_type=animal_save.get("behavior_type", "emergent_needs")
            )
            animal.hunger = animal_save.get("hunger", 50)
            animal.energy = animal_save.get("energy", 80)
            animal.boredom = animal_save.get("boredom", 30)
            animal.wanderlust = animal_save.get("wanderlust", 0)
            animal.fear = animal_save.get("fear", 0)
            animal.aggression = animal_save.get("aggression", 0)
            animal.points_of_interest = animal_save.get("points_of_interest", {})
            for key in animal.points_of_interest:
                val = animal.points_of_interest[key]
                if isinstance(val, list):
                    animal.points_of_interest[key] = tuple(val)
            animal.action = animal_save.get("action", "idle")
            animal.target = animal_save.get("target")
            if isinstance(animal.target, list):
                animal.target = tuple(animal.target)
            animal.action_timer = animal_save.get("action_timer", 0)
            animal.path = [tuple(p) for p in animal_save.get("path", [])]
            new_map.animals.append(animal)
            log.info(f"ЗАГРУЗКА: животное {animal.id} ({animal.species}) восстановлено на ({animal.x},{animal.y})")
        
        # --- 6. ВОССТАНАВЛИВАЕМ КОНТЕЙНЕРЫ ---
        # ВАЖНО: загружаем предметы контейнеров из списка словарей
        for cont_save in location_data["containers"]:
            for container in new_map.containers:
                if container.id == cont_save["id"]:
                    container.is_open = cont_save["is_open"]
                    container.load_items_from_dict_list(cont_save["items"])
                    container.access_side = cont_save.get("access_side", "all")
                    container.width = cont_save.get("width", 1)
                    container.height = cont_save.get("height", 1)
                    log.info(f"ЗАГРУЗКА: контейнер {container.id} восстановлен, "
                             f"предметов={len(container.items)}")
                    break
        
        # --- 7. ВОССТАНАВЛИВАЕМ ДРОПЫ ---
        # ВАЖНО: загружаем предметы дропов из списка словарей
        new_map.drops.clear()
        for drop_save in location_data["drops"]:
            new_drop = ItemDrop(
                drop_id=drop_save["id"],
                x=drop_save["x"],
                y=drop_save["y"],
                items=[]  # Сначала пустой список
            )
            # Загружаем предметы из словарей
            new_drop.load_items_from_dict_list(drop_save["items"])
            new_map.drops.append(new_drop)
            log.info(f"ЗАГРУЗКА: дроп {new_drop.id} восстановлен на ({new_drop.x},{new_drop.y}), "
                     f"предметов={len(new_drop.items)}")
        
        # --- 8. ПРИСВАИВАЕМ КАРТУ ДВИЖКУ ---
        self.engine.current_map = new_map
        
        # --- 9. ПЕРЕСОЗДАЁМ DIALOG_SYSTEM ---
        dialogs_path = os.path.join(
            self.engine.location_manager.get_location_path(location_data["location_id"]),
            "dialogs"
        )
        from systems.dialog_system import DialogSystem
        self.engine.dialog_system = DialogSystem(game_state, dialogs_path, engine=self.engine)
        log.info(f"ЗАГРУЗКА: dialog_system пересоздан под {location_data['location_id']}")
        
        # --- 10. СБРАСЫВАЕМ СОСТОЯНИЯ ---
        self.engine.move_queue = []
        self.engine.player_target = None
        self.engine.location_manager.location_states = {}
        
        # FIX: сбрасываем отложенные состояния движения/взаимодействия.
        # Иначе после загрузки во время игры (F9) игрок может пойти
        # к старой цели или «зависнуть» в pending_interaction.
        self.engine.move_queue = []
        self.engine.player_target = None
        self.engine.pending_interaction = None
        self.engine.pending_target_cell = None
        self.engine.pending_npc_id = None
        self.engine.stuck_counter = 0
        self.engine.last_move_time = pygame.time.get_ticks()


        log.info(f"ЗАГРУЗКА: успешно завершено")
        return True
    
    def load_last(self):
        if not self.last_save_name:
            log.info("ЗАГРУЗКА: нет last_save_name")
            return False
        return self.load(self.last_save_name)
    
    def list_saves(self):
        if not os.path.isdir(self.saves_dir):
            return []
        files = [f for f in os.listdir(self.saves_dir) if f.endswith(".json")]
        return sorted([f[:-5] for f in files])
    
    def next_save_name(self):
        base = self.engine.game_state.player.player_class or "Идальго"
        loc = self.engine.current_map.location_id
        existing = self.list_saves()
        n = 1
        while True:
            candidate = f"{base}_{n:03d}_{loc}"
            if candidate not in existing:
                return candidate
            n += 1