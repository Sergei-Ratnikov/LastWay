# main.py
# =============================================================================
# ТОЧКА ВХОДА В ИГРУ
# =============================================================================
# Дирижёр: запускает главное меню, затем создаёт GameEngine.
# Главное меню возвращает:
#   - ("new_game", class_id) — новая игра с выбранным классом;
#   - ("load_game", save_name) — загрузить сохранение;
#   - "exit" — выйти.
# =============================================================================

import sys
import os
import pygame

# Добавляем корень проекта в sys.path (на случай запуска из другого места)
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from logger import log
from game_engine import GameEngine
from game_state import GameState


def main():
    """Главная функция: показывает меню, затем запускает игру."""
    log.info("=" * 60)
    log.info("ЗАПУСК ИГРЫ: Last Way")
    log.info("=" * 60)

    # --- 1. ИНИЦИАЛИЗИРУЕМ PYGAME ---
    pygame.init()
    from settings import WIDTH, HEIGHT

    # Borderless windowed: окно без рамки на весь экран 1920×1080.
    # Позиция окна должна быть задана ДО set_mode, иначе не сработает.
    os.environ['SDL_VIDEO_WINDOW_POS'] = "0,0"
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.NOFRAME)
    pygame.display.set_caption("The Last Way")

    # --- 2. ПОКАЗЫВАЕМ ГЛАВНОЕ МЕНЮ ---
    from ui.main_menu_ui import MainMenu
    menu = MainMenu(screen)
    result = menu.run()

    # --- 3. ОБРАБАТЫВАЕМ ВЫБОР ИГРОКА ---
    if result == "exit":
        log.info("МЕНЮ: игрок выбрал 'Выйти'")
        pygame.quit()
        return

    # Определяем стартовую локацию (пока хардкод 001_hospital)
    start_location_id = "001_hospital"

    # --- 3a. НОВАЯ ИГРА (с выбором класса) ---
    if isinstance(result, tuple) and result[0] == "new_game":
        class_id = result[1]
        log.info(f"МЕНЮ: 'Новая игра', класс='{class_id}'")
        game_state = GameState(player_class_id=class_id)
        engine = GameEngine(start_location_id, game_state)

    # --- 3b. Обратная совместимость: просто "new_game" (без класса) ---
    elif result == "new_game":
        log.info("МЕНЮ: 'Новая игра' (без выбора класса, дефолт hidalgo)")
        game_state = GameState(player_class_id="hidalgo")
        engine = GameEngine(start_location_id, game_state)

    # --- 3c. ЗАГРУЗКА ---
    elif isinstance(result, tuple) and result[0] == "load_game":
        save_name = result[1]
        log.info(f"МЕНЮ: 'Загрузить' — {save_name}")
        # Создаём движок (с дефолтным классом), затем загружаем сейв —
        # SaveSystem.load перезапишет player из сейва (включая class_id).
        game_state = GameState()
        engine = GameEngine(start_location_id, game_state)
        if not engine.save_system.load(save_name):
            log.error(f"МЕНЮ: не удалось загрузить сохранение '{save_name}'")
            pygame.quit()
            return

    # --- 3d. Неизвестный результат ---
    else:
        log.error(f"МЕНЮ: неизвестный результат '{result}'")
        pygame.quit()
        return

    # --- 4. ЗАПУСКАЕМ ИГРОВОЙ ЦИКЛ ---
    exit_code = engine.run()
    log.info(f"ИГРА: завершена с кодом '{exit_code}'")

    pygame.quit()


if __name__ == "__main__":
    main()