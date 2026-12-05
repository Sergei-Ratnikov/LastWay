# ui/main_menu_ui.py
# =============================================================================
# ГЛАВНОЕ МЕНЮ (MAIN MENU)
# =============================================================================
# Запускается ДО создания GameEngine. Возвращает выбор игрока:
#   - ("new_game", class_id) — начать новую игру с выбранным классом;
#   - ("load_game", save_name) — загрузить сохранение;
#   - "exit" — выйти.
#
# Режимы:
#   "main"         — главное меню (Новая игра / Загрузить / Выйти)
#   "load"         — список сохранений
#   "class_select" — выбор класса при «Новая игра» (из data/classes.json)
# =============================================================================

import pygame
import os
import sys
from settings import WIDTH, HEIGHT, BLACK, WHITE, YELLOW, GREEN

# Путь к корню проекта (для импорта ClassData)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from world.class_data import ClassData

BG_IMAGE_PATH = os.path.join(
    PROJECT_ROOT, "assets", "images", "main_menu_bg.png"
)
SAVES_DIR = os.path.join(PROJECT_ROOT, "saves")


class MainMenu:
    """
    Главное меню игры.

    Возвращаемые значения run():
        - ("new_game", class_id) — начать новую игру с классом;
        - ("load_game", save_name) — загрузить сохранение;
        - "exit" — выйти.
    """

    def __init__(self, screen):
        self.screen = screen
        self.clock = pygame.time.Clock()

        # Режим: "main" | "load" | "class_select"
        self.mode = "main"
        self.selected_index = 0

        self.bg_image = self._load_background()
        self._fonts = {}

        # Пункты главного меню
        self.main_items = ["Новая игра", "Загрузить", "Выйти"]

        # Список сохранений (заполняется при входе в режим load)
        self.save_names = []

        # Список классов (заполняется при входе в режим class_select)
        self.class_ids = []
        self.class_data = {}   # id -> dict (для отображения характеристик)

        # Прямоугольники пунктов меню (для мыши). Заполняется в _render.
        self._button_rects = []

    # =========================================================================
    # ВСПОМОГАТЕЛЬНЫЕ
    # =========================================================================

    def _get_font(self, size: int):
        if size not in self._fonts:
            self._fonts[size] = pygame.font.Font(None, size)
        return self._fonts[size]

    def _load_background(self):
        if os.path.exists(BG_IMAGE_PATH):
            try:
                image = pygame.image.load(BG_IMAGE_PATH)
                return pygame.transform.scale(image, (WIDTH, HEIGHT))
            except Exception as e:
                print(f"MainMenu: не удалось загрузить фон {BG_IMAGE_PATH}: {e}")
        return None

    def _load_save_names(self):
        if not os.path.isdir(SAVES_DIR):
            return []
        files = [f for f in os.listdir(SAVES_DIR) if f.endswith(".json")]
        return sorted([f[:-5] for f in files])

    def _load_classes(self):
        """Читает классы из ClassData. Возвращает [(id, data), ...]."""
        cd = ClassData()
        ids = cd.get_all_ids()
        self.class_ids = ids
        self.class_data = {cid: cd.get(cid) for cid in ids}

    def _get_current_items(self) -> list:
        if self.mode == "main":
            return self.main_items
        elif self.mode == "load":
            items = list(self.save_names)
            if not items:
                items = ["(нет сохранений)"]
            items.append("← Назад")
            return items
        elif self.mode == "class_select":
            # Возвращаем id классов + "← Назад" (для Esc).
            # Отображаем по-другому (см. _render_class_select).
            return list(self.class_ids) + ["← Назад"]
        return []

    # =========================================================================
    # ГЛАВНЫЙ ЦИКЛ
    # =========================================================================

    def run(self):
        running = True
        while running:
            self.clock.tick(60)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "exit"

                if event.type == pygame.KEYDOWN:
                    result = self._handle_key(event.key)
                    if result is not None:
                        return result

                if event.type == pygame.MOUSEMOTION:
                    self._handle_mouse_motion(event.pos)

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    result = self._handle_mouse_click(event.pos)
                    if result is not None:
                        return result

            self._render()
            pygame.display.flip()

    # =========================================================================
    # ВВОД
    # =========================================================================

    def _handle_key(self, key):
        items = self._get_current_items()

        if key == pygame.K_UP:
            self.selected_index = max(0, self.selected_index - 1)
            return None
        if key == pygame.K_DOWN:
            self.selected_index = min(len(items) - 1, self.selected_index + 1)
            return None

        if key == pygame.K_ESCAPE:
            if self.mode == "load":
                self.mode = "main"
                self.selected_index = 0
                return None
            if self.mode == "class_select":
                self.mode = "main"
                self.selected_index = 0
                return None
            return "exit"

        if key in (pygame.K_RETURN, pygame.K_SPACE):
            return self._confirm_current_selection()

        return None

    def _confirm_current_selection(self):
        if self.mode == "main":
            return self._handle_main_selection()
        elif self.mode == "load":
            return self._handle_load_selection()
        elif self.mode == "class_select":
            return self._handle_class_selection()
        return None

    def _handle_main_selection(self):
        choice = self.main_items[self.selected_index]
        if choice == "Новая игра":
            # Переходим к выбору класса.
            self._load_classes()
            if not self.class_ids:
                # Нет классов в classes.json — некуда идти.
                print("MainMenu: нет классов в data/classes.json")
                return None
            self.mode = "class_select"
            self.selected_index = 0
            return None
        elif choice == "Загрузить":
            self.mode = "load"
            self.save_names = self._load_save_names()
            self.selected_index = 0
            return None
        elif choice == "Выйти":
            return "exit"
        return None

    def _handle_load_selection(self):
        items = self._get_current_items()
        choice = items[self.selected_index]
        if choice == "← Назад":
            self.mode = "main"
            self.selected_index = 0
            return None
        if choice == "(нет сохранений)":
            return None
        return ("load_game", choice)

    def _handle_class_selection(self):
        items = self._get_current_items()
        choice = items[self.selected_index]
        if choice == "← Назад":
            self.mode = "main"
            self.selected_index = 0
            return None
        # choice — это class_id (hidalgo/abbess/monk).
        return ("new_game", choice)

    # =========================================================================
    # МЫШЬ
    # =========================================================================

    def _handle_mouse_motion(self, pos):
        mx, my = pos
        for rect, idx in self._button_rects:
            if rect.collidepoint(mx, my):
                if self.selected_index != idx:
                    self.selected_index = idx
                return

    def _handle_mouse_click(self, pos):
        mx, my = pos
        for rect, idx in self._button_rects:
            if rect.collidepoint(mx, my):
                self.selected_index = idx
                return self._confirm_current_selection()
        return None

    # =========================================================================
    # ОТРИСОВКА
    # =========================================================================

    def _render(self):
        # --- ФОН ---
        if self.bg_image:
            self.screen.blit(self.bg_image, (0, 0))
        else:
            self.screen.fill((20, 15, 10))
            overlay = pygame.Surface((WIDTH, HEIGHT))
            overlay.set_alpha(180)
            overlay.fill(BLACK)
            self.screen.blit(overlay, (0, 0))

        # Очищаем прямоугольники кнопок — заполним в этом кадре.
        self._button_rects = []

        if self.mode == "class_select":
            self._render_class_select()
        else:
            self._render_standard_list()

        self._render_hints()
        self._update_cursor()

    def _render_standard_list(self):
        """Отрисовка режимов main и load (вертикальный список кнопок)."""
        items = self._get_current_items()

        button_x = 50
        button_height = 50
        button_spacing = 15
        total_height = len(items) * button_height + (len(items) - 1) * button_spacing
        start_y = HEIGHT // 2 - total_height // 2

        font = self._get_font(32)
        button_width = 300

        for i, item_text in enumerate(items):
            y = start_y + i * (button_height + button_spacing)
            is_selected = (i == self.selected_index)

            button_rect = pygame.Rect(button_x, y, button_width, button_height)
            self._button_rects.append((button_rect, i))

            bg_color = (60, 50, 20, 220) if is_selected else (0, 0, 0, 180)
            button_surf = pygame.Surface((button_width, button_height),
                                         pygame.SRCALPHA)
            button_surf.fill(bg_color)
            self.screen.blit(button_surf, button_rect)

            if is_selected:
                pygame.draw.rect(self.screen, YELLOW, button_rect, 3)
            else:
                pygame.draw.rect(self.screen, (100, 100, 100), button_rect, 2)

            if is_selected:
                marker = font.render(">>", True, YELLOW)
                self.screen.blit(
                    marker,
                    (button_x + 15,
                     y + button_height // 2 - marker.get_height() // 2)
                )

            text_color = YELLOW if is_selected else WHITE
            text_surf = font.render(item_text, True, text_color)
            text_x = button_x + 50 if is_selected else button_x + 25
            text_y = y + button_height // 2 - text_surf.get_height() // 2
            self.screen.blit(text_surf, (text_x, text_y))

    def _render_class_select(self):
        """
        Отрисовка выбора класса.
        Слева — список классов (id + name), справа — характеристики
        выбранного класса (для наглядности).
        """
        items = self._get_current_items()  # [class_id, ..., "← Назад"]

        button_x = 50
        button_height = 50
        button_spacing = 10
        total_height = len(items) * button_height + (len(items) - 1) * button_spacing
        start_y = HEIGHT // 2 - total_height // 2

        title_font = self._get_font(36)
        font = self._get_font(28)
        info_font = self._get_font(22)
        button_width = 350

        # Заголовок
        title = title_font.render("Выбор класса", True, YELLOW)
        self.screen.blit(title, (button_x, start_y - 70))

        for i, item in enumerate(items):
            y = start_y + i * (button_height + button_spacing)
            is_selected = (i == self.selected_index)

            button_rect = pygame.Rect(button_x, y, button_width, button_height)
            self._button_rects.append((button_rect, i))

            bg_color = (60, 50, 20, 220) if is_selected else (0, 0, 0, 180)
            button_surf = pygame.Surface((button_width, button_height),
                                         pygame.SRCALPHA)
            button_surf.fill(bg_color)
            self.screen.blit(button_surf, button_rect)

            if is_selected:
                pygame.draw.rect(self.screen, YELLOW, button_rect, 3)
            else:
                pygame.draw.rect(self.screen, (100, 100, 100), button_rect, 2)

            # Подпись: "id — name" или "← Назад".
            if item == "← Назад":
                label = "← Назад"
            else:
                cdata = self.class_data.get(item, {})
                label = f"{cdata.get('name', item)} ({item})"

            text_color = YELLOW if is_selected else WHITE
            text_surf = font.render(label, True, text_color)
            self.screen.blit(
                text_surf,
                (button_x + 20, y + button_height // 2 - text_surf.get_height() // 2)
            )

        # Справа — характеристики выбранного класса.
        if 0 <= self.selected_index < len(self.class_ids):
            cid = self.class_ids[self.selected_index]
            cdata = self.class_data.get(cid, {})
            self._render_class_info(cdata, button_x + button_width + 60, start_y)

    def _render_class_info(self, cdata: dict, x: int, y: int):
        """Отрисовка характеристик класса справа."""
        if not cdata:
            return
        font = self._get_font(24)
        title_font = self._get_font(28)

        screen_title = title_font.render(
            f"{cdata.get('name', '?')} ({cdata.get('sex', '?')})", True, YELLOW
        )
        self.screen.blit(screen_title, (x, y))

        # Поля, которые показываем.
        rows = [
            ("Сила", cdata.get("strength", 0)),
            ("Проворность", cdata.get("agility", 0)),
            ("Макс. здоровье", cdata.get("max_health", 0)),
            ("Знания", cdata.get("knowledge", 0)),
            ("Человечность", cdata.get("humanity", 0)),
            ("Статус", cdata.get("status", 0)),
            ("Атака", cdata.get("attack", 0)),
            ("Защита", cdata.get("defense", 0)),
            ("Убеждение", cdata.get("persuasion", 0)),
        ]
        for i, (label, value) in enumerate(rows):
            line = font.render(f"{label}: {value}", True, WHITE)
            self.screen.blit(line, (x + 10, y + 50 + i * 30))

    def _render_hints(self):
        hint_font = self._get_font(20)
        if self.mode == "main":
            hint = "↑ ↓ / мышь — выбор   |   Enter / ЛКМ — подтвердить   |   ESC — выйти"
        elif self.mode == "load":
            hint = "↑ ↓ / мышь — выбор   |   Enter / ЛКМ — загрузить   |   ESC — назад"
        else:  # class_select
            hint = "↑ ↓ / мышь — выбор   |   Enter / ЛКМ — начать игру   |   ESC — назад"
        hint_surf = hint_font.render(hint, True, (180, 180, 180))
        self.screen.blit(
            hint_surf,
            (WIDTH // 2 - hint_surf.get_width() // 2, HEIGHT - 30)
        )

    def _update_cursor(self):
        hovering = False
        mx, my = pygame.mouse.get_pos()
        for rect, _idx in self._button_rects:
            if rect.collidepoint(mx, my):
                hovering = True
                break
        try:
            pygame.mouse.set_cursor(
                pygame.SYSTEM_CURSOR_HAND if hovering else pygame.SYSTEM_CURSOR_ARROW
            )
        except Exception:
            pass