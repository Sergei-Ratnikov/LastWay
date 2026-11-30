# game_engine.py

'''
ГЛАВНЫЙ ИГРОВОЙ ДВИЖОК
Управляет циклом, событиями, обновлением и отрисовкой.
'''

import os
import pygame
from settings import *
from game_state import GameState
from world.map import Map
from systems.dialog_system import DialogSystem
from world.location_manager import LocationManager
from ui.renderer import Renderer
from input_handler import InputHandler
from logger import log
from systems.movement_system import MovementSystem
from objects.drop import ItemDrop

class GameEngine:
    """Главный игровой движок. Управляет циклом, событиями, обновлением и отрисовкой."""

    def __init__(self, location_id: str, game_state: GameState = None):
        self.temp_message = None
        self.temp_message_timer = 0

        if not pygame.get_init():
            pygame.init()

        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Last Way — пре-альфа")
        self.clock = pygame.time.Clock()

        # Состояние и системы
        self.game_state = game_state if game_state else GameState()
        # FIX: актуализируем ID локации в GameState (раньше было хардкод "hospital")
        self.game_state.location = location_id

        self.location_manager = LocationManager()
        self.current_map = Map(location_id, self.game_state, self.location_manager)

        # Диалоги
        dialogs_path = os.path.join(
            self.location_manager.get_location_path(location_id),
            "dialogs"
        )
        self.dialog_system = DialogSystem(self.game_state, dialogs_path)

        # Позиция игрока — через атрибуты объекта Player
        player_x, player_y = self.current_map.player_start
        self.game_state.player.x = player_x
        self.game_state.player.y = player_y

        # Синхронизируем лимит веса инвентаря с классом игрока
        self.game_state.inventory.max_weight = self.game_state.player.max_weight

        # Состояние движения
        self.move_queue = []
        self.player_target = None
        self.stuck_counter = 0
        self.last_move_time = 0
        # FIX: убран self.facing_direction — теперь единственный источник
        # направления — player.facing (строка, см. entities/actor.py).

        # Состояние игры
        self.running = True
        self.exit_code = None

        
        # Ввод
        self.input_handler = InputHandler()

        # Сохранения
        from systems.save_system import SaveSystem
        self.save_system = SaveSystem(self)
        self.save_menu_open = False
        self.save_menu_mode = None          # "save" или "load"
        self.save_menu_selected = 0
        self.save_menu_items = []

        # Отложенное взаимодействие (подход к объекту по клику)
        self.pending_interaction = None     # (x, y) — куда взаимодействовать после прихода
        self.pending_target_cell = None     # (x, y) — куда идти
        self.pending_npc_id = None          # ID NPC, если догоняем движущегося

        # Системы
        self.renderer = Renderer(self)
        self.movement_system = MovementSystem(self)

        # Система инвентаря (единая точка правил, живёт всё время)
        from systems.inventory_system import InventorySystem
        self.inventory_system = InventorySystem(self)

        from ui.inventory_ui import InventoryMenu
        self.inventory_menu = InventoryMenu(self)
        
        # FIX: добавляем DocumentViewer для чтения документов
        from ui.document_viewer_ui import DocumentViewer
        self.document_viewer = DocumentViewer()
        
        # FIX (#13): индекс выбранного предмета больше не нужен здесь —
        # InventoryMenu хранит свои индексы. Поле удалено.

        # Система диалогов
        self.dialog_system = DialogSystem(self.game_state, dialogs_path, engine=self)

        # Камера: левый верхний угол видимой области карты (в пикселях).
        # Инициализируем нулями; _clamp_camera выставит корректные границы.
        self.camera_x = 0
        self.camera_y = 0
        self._clamp_camera()

    # -------------------------------------------------------------------------
    # КАМЕРА
    # -------------------------------------------------------------------------

    def _map_pixel_size(self) -> tuple[int, int]:
        """Размер карты в пикселях."""
        return (self.current_map.width * TILE_SIZE,
                self.current_map.height * TILE_SIZE)

    def _camera_bounds(self) -> tuple[int, int, int, int]:
        """
        Допустимый диапазон camera_x/camera_y.
        Возвращает (min_x, max_x, min_y, max_y).
        Если карта меньше игрового поля — диапазон вырожденный (min=max),
        и камера фиксируется так, чтобы карта была по центру (см. _clamp_camera).
        """
        map_w, map_h = self._map_pixel_size()
        if map_w <= WIDTH:
            # Карта уже по ширине — центрируем, камера стоит.
            offset_x = -(WIDTH - map_w) // 2
            min_x = max_x = offset_x
        else:
            min_x = 0
            max_x = map_w - WIDTH

        if map_h <= GAME_AREA_HEIGHT:
            offset_y = -(GAME_AREA_HEIGHT - map_h) // 2
            min_y = max_y = offset_y
        else:
            min_y = 0
            max_y = map_h - GAME_AREA_HEIGHT

        return min_x, max_x, min_y, max_y

    def _clamp_camera(self):
        """Ограничивает камеру допустимым диапазоном."""
        min_x, max_x, min_y, max_y = self._camera_bounds()
        self.camera_x = max(min_x, min(max_x, self.camera_x))
        self.camera_y = max(min_y, min(max_y, self.camera_y))
        # Публикуем в game_state для InputHandler.
        self.game_state.camera_x = self.camera_x
        self.game_state.camera_y = self.camera_y

    def _update_camera(self):
        """
        Двигает камеру, если курсор у края игрового поля.
        Вызывается каждый кадр из update().
        """
        mx, my = pygame.mouse.get_pos()

        # Курсор вне игрового поля (например, над хотбаром) — не двигаем.
        if my >= GAME_AREA_HEIGHT:
            return

        min_x, max_x, min_y, max_y = self._camera_bounds()

        # Горизонталь
        if mx < CAMERA_EDGE_MARGIN:
            self.camera_x -= CAMERA_SPEED
        elif mx > WIDTH - CAMERA_EDGE_MARGIN:
            self.camera_x += CAMERA_SPEED

        # Вертикаль
        if my < CAMERA_EDGE_MARGIN:
            self.camera_y -= CAMERA_SPEED
        elif my > GAME_AREA_HEIGHT - CAMERA_EDGE_MARGIN:
            self.camera_y += CAMERA_SPEED

        self._clamp_camera()

    # -------------------------------------------------------------------------
    # ОСНОВНОЙ ЦИКЛ
    # -------------------------------------------------------------------------
    def run(self) -> str:
        while self.running:
            current_time = pygame.time.get_ticks()
            self.clock.tick(60)
            self.handle_events()
            self.update(current_time)
            self.render()
            pygame.display.flip()
        return self.exit_code or "exit"

    # -------------------------------------------------------------------------
    # СОБЫТИЯ
    # -------------------------------------------------------------------------
    def handle_events(self):
        """
        Обработка событий pygame.

        FIX (#3): когда открыт инвентарь или меню сохранений, ввод блокируется.
        Раньше события проваливались в input_handler и превращались в игровые
        команды (клик по окну инвентаря = клик по карте, E в меню сохранений
        открывал дверь и т.п.). Теперь при открытых панелях обрабатываются
        только строго их клавиши, всё остальное игнорируется.
        """
        for event in pygame.event.get():
            # Выход из игры — всегда, независимо от открытых панелей
            if event.type == pygame.QUIT:
                self.running = False
                self.exit_code = "exit"
                continue

            # --- МЕНЮ СОХРАНЕНИЙ ---
            # Пока меню открыто, слушаем только его клавиши.
            if self.save_menu_open:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        self.save_menu_open = False
                        continue
                    if event.key == pygame.K_UP:
                        self.save_menu_selected = max(0, self.save_menu_selected - 1)
                        continue
                    if event.key == pygame.K_DOWN:
                        self.save_menu_selected = min(
                            len(self.save_menu_items) - 1,
                            self.save_menu_selected + 1
                        )
                        continue
                    if event.key == pygame.K_RETURN:
                        if self.save_menu_mode == "save":
                            name = self.save_system.next_save_name()
                            if self.save_system.save(name):
                                self._show_message(f"Сохранено: {name}")
                                self.save_menu_open = False
                        elif self.save_menu_mode == "load":
                            if self.save_menu_items:
                                name = self.save_menu_items[self.save_menu_selected]
                                if self.save_system.load(name):
                                    self.current_map.reset_all_npcs_timer()
                                    self.pending_interaction = None
                                    self.pending_target_cell = None
                                    self.pending_npc_id = None
                                    self._show_message(f"Загружено: {name}")
                                self.save_menu_open = False
                        continue
                # Прочие события при открытом меню сохранений — игнорируем
                continue

            # --- ОКНО ПРОСМОТРА ДОКУМЕНТОВ ---
            # Пока окно открыто, слушаем только его клавиши.
            if self.document_viewer.is_active:
                if self.document_viewer.handle_event(event):
                    continue  # Событие обработано, дальше не передаём
                continue

            # --- ИНВЕНТАРЬ (заменяет старый LootMenu и Inventory) ---
            if self.inventory_menu.is_active:
                if self.inventory_menu.handle_event(event):
                    continue
                continue

            # --- ОБЫЧНЫЙ ВВОД (никакие панели не открыты) ---
            command = self.input_handler.handle_event(event, self.game_state, self.current_map)
            if command:
                self._process_command(command)

    def _process_command(self, command):
        log.info(f"Получена команда {command}")
        if isinstance(command, tuple):
            cmd_type = command[0]
            if cmd_type == "dialog_choice":
                self.dialog_system.choose_option(command[1])
            elif cmd_type == "interact":
                _, target_x, target_y = command
                # Сначала: если в радиусе — сразу взаимодействуем
                if self._is_in_range(target_x, target_y):
                    self.pending_npc_id = None
                    self.pending_interaction = None
                    self.pending_target_cell = None
                    self._handle_interaction(target_x, target_y)
                    return
                # Проверяем, есть ли в этой клетке NPC (движущийся или нет)
                npc = self.current_map.get_npc_at(target_x, target_y)
                if npc:
                    self.pending_npc_id = npc.id
                    self.pending_interaction = (npc.x, npc.y)
                else:
                    self.pending_npc_id = None
                    self.pending_interaction = (target_x, target_y)
                # Строим путь к текущей позиции цели
                approach = self.movement_system.find_approach_cell(
                    self.pending_interaction[0], self.pending_interaction[1]
                )
                if not approach:
                    self._show_message("Не подойти к объекту")
                    return
                from world.pathfinding import find_path
                path = find_path(
                    self.game_state.player.x,
                    self.game_state.player.y,
                    approach[0], approach[1],
                    self.current_map.is_walkable
                )
                if path:
                    self.move_queue = path
                    self.pending_target_cell = approach
                    log.info(f"АВТО-ПОДХОД: к {approach}")
                else:
                    self._show_message("Путь не найден")
            elif cmd_type == "move_to":
                _, target_x, target_y = command
                from world.pathfinding import find_path
                if not self.current_map.is_walkable(target_x, target_y):
                    return
                self.player_target = (target_x, target_y)
                path = find_path(
                    self.game_state.player.x,
                    self.game_state.player.y,
                    target_x, target_y,
                    self.current_map.is_walkable
                )
                if path:
                    self.move_queue = path
        else:
            if command == "interact":
                self._interact()
                
            # ФИКС #2: Обработка явного закрытия диалога (клавиши E, Space, Enter)
            elif command == "close_dialog":
                if self.game_state.dialog_active:
                    self.dialog_system.close_dialog()
                    
            elif command == "menu":
                # ESC тоже закрывает диалог, если он открыт, иначе выходит в меню/из игры
                if self.game_state.dialog_active:
                    self.dialog_system.close_dialog()
                else:
                    self.running = False

            elif command == "open_inventory":
                # Открываем InventoryMenu без источника (режим "inventory")
                if self.inventory_menu.is_active:
                    self.inventory_menu.close()
                else:
                    self.inventory_menu.open()

            elif command == "context_menu":
                pass
            elif command == "open_save_menu":
                self.save_menu_open = True
                self.save_menu_mode = "save"
                self.save_menu_items = self.save_system.list_saves()
                self.save_menu_selected = 0
            elif command == "open_load_menu":
                self.save_menu_open = True
                self.save_menu_mode = "load"
                self.save_menu_items = self.save_system.list_saves()
                self.save_menu_selected = 0

    def _interact(self):
        """
        Взаимодействие с клеткой перед игроком.
        FIX (#6): направление берём из player.facing (единый источник),
        а не из engine.facing_direction.
        """
        dx, dy = self.game_state.player.get_facing_delta()
        nx = self.game_state.player.x + dx
        ny = self.game_state.player.y + dy
        if not self._is_in_range(nx, ny):
            self._show_message("Слишком далеко")
            return
        self._handle_interaction(nx, ny)

    def _handle_interaction(self, x, y):
        if not self._is_in_range(x, y):
            self._show_message("Слишком далеко")
            return
        
        # 1. NPC
        npc = self.current_map.get_npc_at(x, y)
        if npc:
            self.dialog_system.load_dialog(npc.dialog_id, npc=npc)
            return
        
        # 2. Контейнер
        container = self.current_map.get_container_at(x, y)
        if container:
            if not container.can_interact_from(self.game_state.player.x, self.game_state.player.y):
                self._show_message("С этой стороны не подобраться")
                log.info(f"КОНТЕЙНЕР: {container.id} — неверная сторона доступа")
                return
            if container.locked:
                self._show_message("Контейнер заперт")
                log.info(f"КОНТЕЙНЕР: {container.id} заперт")
                return
            # Открываем контейнер (если ещё не открыт)
            if not container.is_open:
                container.open()
                log.info(f"КОНТЕЙНЕР: {container.id} открыт")
            # Открываем окно обмена
            self.inventory_menu.open(container, "container")
            
            return

        # 3. Дроп
        drop = self.current_map.get_drop_at(x, y)
        if drop:
            # Открываем окно обмена
            self.inventory_menu.open(drop, "drop")
            return

        # 4. Дверь
        tile_type = self.current_map.get_tile_type(x, y)
        if tile_type in (5, 6, 7, 9):
            self.current_map.open_door(x, y)
            self.current_map.reset_npcs_near_door(x, y)
        elif tile_type == 2:
            self.current_map.close_door(x, y)
            self.current_map.reset_npcs_near_door(x, y)

    def _is_in_range(self, target_x, target_y, radius=None):
        if radius is None:
            radius = INTERACT_RADIUS
        px, py = self.game_state.player.x, self.game_state.player.y
        return abs(px - target_x) + abs(py - target_y) <= radius

    # -------------------------------------------------------------------------
    # ОБНОВЛЕНИЕ
    # -------------------------------------------------------------------------

    def update(self, current_time):
        if (self.game_state.dialog_active
                or self.save_menu_open
                or self.inventory_menu.is_active
                or self.document_viewer.is_active):
            return

        # Камера двигается, даже если игрок стоит.
        self._update_camera()

        # Движение игрока
        self.movement_system.update_player_movement(current_time)

        # Отложенное взаимодействие
        self.movement_system.update_pending_interaction()

        # Переход между локациями
        exit_point = self.current_map.get_exit_at(
            self.game_state.player.x, self.game_state.player.y
        )
        if exit_point:
            self.switch_location(exit_point["target_location"], exit_point["target_exit_id"])
            return

        # Движение NPC
        for npc in self.current_map.npcs:
            self.movement_system.update_npc_movement(npc, current_time)

        # Животные
        self.current_map.update_animals(current_time)

    # -------------------------------------------------------------------------
    # ПЕРЕХОД МЕЖДУ ЛОКАЦИЯМИ
    # -------------------------------------------------------------------------
    def switch_location(self, target_location_id, target_exit_id):
        # --- 1. СОХРАНЯЕМ СОСТОЯНИЕ ТЕКУЩЕЙ ЛОКАЦИИ ---
        current_location_id = self.current_map.location_id
        state_data = {
            "doors": dict(self.game_state.door_states),
            "npcs": [],
            "containers": [],
            "drops": [],
        }

        for npc in self.current_map.npcs:
            state_data["npcs"].append({
                "id": npc.id, "x": npc.x, "y": npc.y,
                "patrol_index": npc.patrol_index,
                "path": npc.path,
            })

        # сохраняем состояние животных при уходе из локации,
        # иначе при возврате они сбрасываются к дефолтам из actors.json.
        state_data["animals"] = []
        for animal in self.current_map.animals:
            state_data["animals"].append({
                "id": animal.id,
                "x": animal.x,
                "y": animal.y,
                "hunger": animal.hunger,
                "energy": animal.energy,
                "boredom": animal.boredom,
                "wanderlust": animal.wanderlust,
                "fear": animal.fear,
                "aggression": animal.aggression,
                "action": animal.action,
                "target": list(animal.target) if animal.target else None,
                "action_timer": animal.action_timer,
                "path": [list(p) for p in animal.path],
            })            

        for container in self.current_map.containers:
            state_data["containers"].append({
                "id": container.id,
                "x": container.x,
                "y": container.y,
                "width": container.width,
                "height": container.height,
                "is_open": container.is_open,
                "items": container.items_to_dict_list(),  # Сериализуем предметы
                "access_side": container.access_side,
            })
            
        for drop in self.current_map.drops:
            state_data["drops"].append({
                "id": drop.id, "x": drop.x, "y": drop.y,
                "items": drop.items_to_dict_list()  # Сериализуем предметы
            })


        self.location_manager.save_location_state(current_location_id, state_data)
        log.info(f"ПЕРЕХОД: сохранено состояние {current_location_id}")

        # --- 2. ЗАГРУЖАЕМ НОВУЮ ЛОКАЦИЮ ---
        self.current_map = Map(target_location_id, self.game_state, self.location_manager)

        # Сброс камеры к новой карте: центрируем на игроке (или (0,0)).
        self._center_camera_on_player()
        self._clamp_camera()
        
        self.game_state.door_states = {}
        # FIX: обновляем ID локации в GameState
        self.game_state.location = target_location_id

        # Пересоздаём dialog_system под новую локацию
        dialogs_path = os.path.join(
            self.location_manager.get_location_path(target_location_id),
            "dialogs"
        )
        self.dialog_system = DialogSystem(self.game_state, dialogs_path, engine=self)

        # --- 3. ПРИМЕНЯЕМ СОХРАНЁННОЕ СОСТОЯНИЕ ---
        saved_state = self.location_manager.get_location_state(target_location_id)
        if saved_state:
            log.info(f"ПЕРЕХОД: восстановлено состояние {target_location_id}")

            for coord, tile_type in saved_state["doors"].items():
                if "," in coord:
                    xs, ys = coord.split(",")
                    x, y = int(xs), int(ys)
                    if 0 <= x < self.current_map.width and 0 <= y < self.current_map.height:
                        self.current_map.tiles[y][x] = tile_type
                        self.game_state.door_states[coord] = tile_type

            for npc_save in saved_state["npcs"]:
                for npc in self.current_map.npcs:
                    if npc.id == npc_save["id"]:
                        npc.x = npc_save["x"]
                        npc.y = npc_save["y"]
                        npc.patrol_index = npc_save["patrol_index"]
                        npc.path = [tuple(p) for p in npc_save["path"]]
                        npc.wait_until = 0
                        break

            # FIX (#14): восстанавливаем состояние животных
            for animal_save in saved_state.get("animals", []):
                for animal in self.current_map.animals:
                    if animal.id == animal_save["id"]:
                        animal.x = animal_save["x"]
                        animal.y = animal_save["y"]
                        animal.hunger = animal_save["hunger"]
                        animal.energy = animal_save["energy"]
                        animal.boredom = animal_save["boredom"]
                        animal.wanderlust = animal_save["wanderlust"]
                        animal.fear = animal_save["fear"]
                        animal.aggression = animal_save["aggression"]
                        animal.action = animal_save["action"]
                        animal.target = tuple(animal_save["target"]) if animal_save["target"] else None
                        animal.action_timer = animal_save["action_timer"]
                        animal.path = [tuple(p) for p in animal_save["path"]]
                        break

            for cont_save in saved_state["containers"]:
                for container in self.current_map.containers:
                    if container.id == cont_save["id"]:
                        container.is_open = cont_save["is_open"]
                        container.load_items_from_dict_list(cont_save["items"])
                        break
            
            self.current_map.drops.clear()
            for drop_save in saved_state["drops"]:
                new_drop = ItemDrop(
                    drop_id=drop_save["id"], x=drop_save["x"], y=drop_save["y"],
                    items=[]
                )
                new_drop.load_items_from_dict_list(drop_save["items"])
                self.current_map.drops.append(new_drop)            

        # --- 4. СТАВИМ ИГРОКА НА ТОЧКУ ВЫХОДА ---
        for exit_data in self.current_map.exits:
            if exit_data.get("id") == target_exit_id:
                self.game_state.player.x = exit_data["spawn_x"]
                self.game_state.player.y = exit_data["spawn_y"]
                break

        self.last_move_time = pygame.time.get_ticks()
        self.move_queue = []

        # Сброс отложенного взаимодействия
        self.pending_interaction = None
        self.pending_target_cell = None
        self.pending_npc_id = None

    # =============================================================================
    # ОТРИСОВКА
    # =============================================================================
    def render(self):
        """Отрисовка кадра."""
        self.screen.fill(BLACK)

        # 1. Карта в игровое поле
        map_w_px, map_h_px = self._map_pixel_size()
        map_surface = pygame.Surface((map_w_px, map_h_px))
        map_surface.fill(BLACK)
        self.renderer.render_map_to(map_surface)
        src_rect = pygame.Rect(self.camera_x, self.camera_y, WIDTH, GAME_AREA_HEIGHT)
        self.screen.blit(map_surface, (0, 0), area=src_rect)

        # 2. Фон хотбара (до UI, чтобы HUD лёг поверх)
        self._render_hotbar_background(self.screen)

        # 3. UI (HUD внутри хотбара, диалог над хотбаром)
        self.renderer.render_ui(self.screen)
        self.inventory_menu.render(self.screen)
        self.document_viewer.render(self.screen)
        self.renderer.render_temp_message(self.screen)

        # 4. Рамка хотбара (поверх всего, кроме модальных окон)
        self._render_hotbar_border(self.screen)

    def _render_hotbar(self, screen):
        """
        Нижняя панель (заглушка). Чёрный прямоугольник 1920×120
        с красной рамкой 3 px.
        """
        from settings import (GAME_AREA_HEIGHT, HOTBAR_HEIGHT,
                              HOTBAR_BORDER, HOTBAR_BORDER_COLOR)
        bar_rect = pygame.Rect(0, GAME_AREA_HEIGHT, WIDTH, HOTBAR_HEIGHT)
        # Фон — чёрный
        pygame.draw.rect(screen, BLACK, bar_rect)
        # Красная рамка 3 px
        pygame.draw.rect(screen, HOTBAR_BORDER_COLOR, bar_rect, HOTBAR_BORDER)

    def _render_hotbar_background(self, screen):
        """Чёрный фон хотбара (нижние HOTBAR_HEIGHT px)."""
        bar_rect = pygame.Rect(0, GAME_AREA_HEIGHT, WIDTH, HOTBAR_HEIGHT)
        pygame.draw.rect(screen, BLACK, bar_rect)

    def _render_hotbar_border(self, screen):
        """Красная рамка 3 px вокруг хотбара."""
        bar_rect = pygame.Rect(0, GAME_AREA_HEIGHT, WIDTH, HOTBAR_HEIGHT)
        pygame.draw.rect(screen, HOTBAR_BORDER_COLOR, bar_rect, HOTBAR_BORDER)

    def _show_message(self, text):
        self.temp_message = text
        self.temp_message_timer = pygame.time.get_ticks()

    def _center_camera_on_player(self):
        """Ставит камеру так, чтобы игрок был в центре игрового поля."""
        px = self.game_state.player.x * TILE_SIZE + TILE_SIZE // 2
        py = self.game_state.player.y * TILE_SIZE + TILE_SIZE // 2
        self.camera_x = px - WIDTH // 2
        self.camera_y = py - GAME_AREA_HEIGHT // 2