# tools/map_creator.py
# =============================================================================
# MAP CREATOR — редактор локаций для Last Way
# =============================================================================
# Читает:
#   data/tiles.json       — тайлы (id → name, color, walkable)
#   data/containers.json  — шаблоны контейнеров (id → name, width, height, ...)
#   data/items.json       — предметы (id → name, category, ...)
#   data/actors.json      — NPC (id → name, dialog_id, ...)
# Пишет:
#   location.json в формате world/map.py:
#     { name, width, height, player_start, tiles, npcs, containers,
#       animals, drops, hidden_containers, exits }
#
# Режимы (радиокнопки вверху): "tiles" | "containers" | "npcs"
#   tiles      — ЛКМ ставит выбранный тайл, ПКМ ставит тайл 0.
#   containers — ЛКМ ставит выбранный контейнер, ПКМ удаляет контейнер
#                под курсором.
#   npcs       — ЛКМ ставит выбранного NPC, ПКМ удаляет NPC под курсором.
#
# Прочее:
#   Колесо мыши         — вертикальная прокрутка
#   Shift + колесо      — горизонтальная прокрутка
#   Ctrl+S              — сохранить
#   Ctrl+Z              — отменить последний штрих (только для тайлов)
#
# Запуск: python tools/map_creator.py (из корня проекта)
# =============================================================================

import sys
import os
import json
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
TILES_JSON = os.path.join(DATA_DIR, "tiles.json")
CONTAINERS_JSON = os.path.join(DATA_DIR, "containers.json")
ITEMS_JSON = os.path.join(DATA_DIR, "items.json")
ACTORS_JSON = os.path.join(DATA_DIR, "actors.json")
LOCATIONS_DIR = os.path.join(DATA_DIR, "locations")

CELL_PX = 32
CANVAS_PAD = 10


class MapCreatorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Last Way — Map Creator")
        self.root.geometry("1500x950")
        self.root.minsize(1100, 750)

        # --- Статические данные ---
        self.tiles_data = self._load_json(TILES_JSON, {})
        self.tile_ids = sorted(self.tiles_data.keys(), key=lambda s: int(s))
        self.containers_templates = self._load_json(CONTAINERS_JSON, {})
        self.container_ids = sorted(self.containers_templates.keys())
        self.items_data = self._load_json(ITEMS_JSON, {})
        self.actors_data = self._load_json(ACTORS_JSON, {})
        # NPC — только те, у кого id начинается с id_act_npc_
        self.npc_ids = sorted(
            k for k in self.actors_data.keys() if k.startswith("id_act_npc_")
        )

        # --- Карта ---
        self.map_width = 18
        self.map_height = 14
        self.grid = [[0] * self.map_width for _ in range(self.map_height)]

        # Контейнеры: dict[id_уникальный -> {template_id, x, y, items:[(item_id,qty)...]}]
        # Уникальный id = template_id + "_" + n, чтобы на карте можно было
        # ставить несколько одинаковых шаблонов.
        self.containers = {}   # instance_id -> dict
        self._next_container_n = {}  # template_id -> счётчик

        # NPC: dict[instance_id -> {template_id, x, y}]
        self.npcs = {}
        self._next_npc_n = {}  # template_id -> счётчик

        # Переходы между локациями.
        # instance_id -> dict(id, x, y, target_location, target_exit_id,
        #                     spawn_x, spawn_y)
        self.exits = {}
        self._next_exit_n = 0


        self.current_file_path = None

        # --- Состояние рисования ---
        self.mode_var = tk.StringVar(value="tiles")  # tiles | containers | npcs
        self.is_drawing = False
        self.draw_button = None
        self.stroke_history = []       # история для Ctrl+Z (только тайлы)
        self.current_stroke = []

        # --- UI ---
        self._build_ui()
        self._redraw_canvas()

    # =========================================================================
    # JSON
    # =========================================================================

    def _load_json(self, path, default):
        if not os.path.exists(path):
            return default
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            messagebox.showerror("Ошибка чтения", f"{path}:\n{e}")
            return default

    # =========================================================================
    # UI
    # =========================================================================

    def _build_ui(self):
        # ============ ВЕРХНЯЯ ПАНЕЛЬ ============
        top = ttk.Frame(self.root)
        top.pack(fill=tk.X, padx=5, pady=5)

        ttk.Button(top, text="📄 Новый", command=self._new_map).pack(side=tk.LEFT, padx=3)
        ttk.Button(top, text="📂 Открыть", command=self._open_map).pack(side=tk.LEFT, padx=3)
        ttk.Button(top, text="💾 Сохранить", command=self._save_map).pack(side=tk.LEFT, padx=3)
        ttk.Button(top, text="💾 Сохранить как…", command=self._save_map_as).pack(side=tk.LEFT, padx=3)

        ttk.Separator(top, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)

        ttk.Label(top, text="Ширина:").pack(side=tk.LEFT)
        self.width_var = tk.StringVar(value=str(self.map_width))
        ttk.Spinbox(top, from_=1, to=300, textvariable=self.width_var,
                    width=5).pack(side=tk.LEFT, padx=(2, 6))

        ttk.Label(top, text="Высота:").pack(side=tk.LEFT)
        self.height_var = tk.StringVar(value=str(self.map_height))
        ttk.Spinbox(top, from_=1, to=300, textvariable=self.height_var,
                    width=5).pack(side=tk.LEFT, padx=(2, 6))

        ttk.Button(top, text="Применить размер",
                   command=self._apply_size).pack(side=tk.LEFT, padx=3)

        ttk.Separator(top, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)

        self.coords_var = tk.StringVar(value="—")
        ttk.Label(top, textvariable=self.coords_var).pack(side=tk.RIGHT)

        # ============ ПАНЕЛЬ ИНСТРУМЕНТОВ ============
        tools = ttk.Frame(self.root)
        tools.pack(fill=tk.X, padx=5, pady=5)

        # Радиокнопки режима
        ttk.Label(tools, text="Режим:").pack(side=tk.LEFT)
        ttk.Radiobutton(tools, text="Тайлы", value="tiles",
                        variable=self.mode_var,
                        command=self._on_mode_change).pack(side=tk.LEFT, padx=3)
        ttk.Radiobutton(tools, text="Контейнеры", value="containers",
                        variable=self.mode_var,
                        command=self._on_mode_change).pack(side=tk.LEFT, padx=3)
        ttk.Radiobutton(tools, text="NPC", value="npcs",
                        variable=self.mode_var,
                        command=self._on_mode_change).pack(side=tk.LEFT, padx=3)

        ttk.Radiobutton(tools, text="Переходы", value="exits",
                        variable=self.mode_var,
                        command=self._on_mode_change).pack(side=tk.LEFT, padx=3)

        ttk.Separator(tools, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)

        # Контекстные элементы (показываются по режиму)
        self.tiles_frame = ttk.Frame(tools)
        ttk.Label(self.tiles_frame, text="Тайл:").pack(side=tk.LEFT)
        self.tile_var = tk.StringVar()
        self.tile_combo = ttk.Combobox(self.tiles_frame, textvariable=self.tile_var,
                                       state="readonly", width=40)
        self.tile_combo.pack(side=tk.LEFT, padx=3)
        self._refresh_tile_combo()
        if self.tile_ids:
            self.tile_var.set(self._tile_label(self.tile_ids[0]))
        self.tiles_frame.pack(side=tk.LEFT)

        self.containers_frame = ttk.Frame(tools)
        ttk.Label(self.containers_frame, text="Контейнер:").pack(side=tk.LEFT)
        self.container_var = tk.StringVar()
        self.container_combo = ttk.Combobox(
            self.containers_frame, textvariable=self.container_var,
            state="readonly", width=40)
        self.container_combo.pack(side=tk.LEFT, padx=3)
        self._refresh_container_combo()
        if self.container_ids:
            self.container_var.set(self._container_label(self.container_ids[0]))
        ttk.Button(self.containers_frame, text="✎ Наполнить",
                   command=self._edit_selected_container_template
                   ).pack(side=tk.LEFT, padx=3)
        ttk.Button(self.containers_frame, text="🗑 Очистить все контейнеры",
                   command=self._clear_containers).pack(side=tk.LEFT, padx=3)
        # Показываем только в нужном режиме (см. _on_mode_change)

        self.npcs_frame = ttk.Frame(tools)
        ttk.Label(self.npcs_frame, text="NPC:").pack(side=tk.LEFT)
        self.npc_var = tk.StringVar()
        self.npc_combo = ttk.Combobox(
            self.npcs_frame, textvariable=self.npc_var,
            state="readonly", width=40)
        self.npc_combo.pack(side=tk.LEFT, padx=3)
        self._refresh_npc_combo()
        if self.npc_ids:
            self.npc_var.set(self._npc_label(self.npc_ids[0]))
        ttk.Button(self.npcs_frame, text="🗑 Очистить NPC",
                   command=self._clear_npcs).pack(side=tk.LEFT, padx=3)

        # --- Панель «Переходы» ---
        self.exits_frame = ttk.Frame(tools)

        ttk.Label(self.exits_frame, text="ID:").pack(side=tk.LEFT)
        self.exit_id_var = tk.StringVar()
        ttk.Entry(self.exits_frame, textvariable=self.exit_id_var,
                  width=14).pack(side=tk.LEFT, padx=(2, 6))

        ttk.Label(self.exits_frame, text="→ Локация:").pack(side=tk.LEFT)
        self.exit_target_var = tk.StringVar()
        ttk.Entry(self.exits_frame, textvariable=self.exit_target_var,
                  width=14).pack(side=tk.LEFT, padx=(2, 6))

        ttk.Label(self.exits_frame, text="ID выхода:").pack(side=tk.LEFT)
        self.exit_target_id_var = tk.StringVar()
        ttk.Entry(self.exits_frame, textvariable=self.exit_target_id_var,
                  width=16).pack(side=tk.LEFT, padx=(2, 6))

        ttk.Label(self.exits_frame, text="spawn:").pack(side=tk.LEFT)
        self.exit_spawn_x_var = tk.StringVar(value="1")
        ttk.Spinbox(self.exits_frame, from_=0, to=300,
                    textvariable=self.exit_spawn_x_var,
                    width=4).pack(side=tk.LEFT, padx=(2, 0))
        ttk.Label(self.exits_frame, text=",").pack(side=tk.LEFT)
        self.exit_spawn_y_var = tk.StringVar(value="1")
        ttk.Spinbox(self.exits_frame, from_=0, to=300,
                    textvariable=self.exit_spawn_y_var,
                    width=4).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(self.exits_frame, text="🗑 Очистить переходы",
                   command=self._clear_exits).pack(side=tk.LEFT, padx=3)

        ttk.Separator(tools, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        self.hint_var = tk.StringVar()
        # Сохраняем САМ ВИДЖЕТ (не StringVar!), чтобы pack(before=...) работал.
        self.hint_label = ttk.Label(tools, textvariable=self.hint_var,
                                    foreground="gray")
        self.hint_label.pack(side=tk.LEFT)

        self._on_mode_change()  # выставить видимость фреймов

        # ============ CANVAS ============
        mid = ttk.Frame(self.root)
        mid.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.canvas = tk.Canvas(mid, bg="#1a1a1a", highlightthickness=0)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        vbar = ttk.Scrollbar(mid, orient=tk.VERTICAL, command=self.canvas.yview)
        vbar.pack(side=tk.RIGHT, fill=tk.Y)
        hbar = ttk.Scrollbar(self.root, orient=tk.HORIZONTAL, command=self.canvas.xview)
        hbar.pack(fill=tk.X, padx=5)
        self.canvas.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)

        # События мыши
        self.canvas.bind("<ButtonPress-1>", lambda e: self._on_mouse_down(e, 1))
        self.canvas.bind("<ButtonPress-3>", lambda e: self._on_mouse_down(e, 3))
        self.canvas.bind("<B1-Motion>", lambda e: self._on_mouse_drag(e, 1))
        self.canvas.bind("<B3-Motion>", lambda e: self._on_mouse_drag(e, 3))
        self.canvas.bind("<ButtonRelease-1>", lambda e: self._on_mouse_up(e, 1))
        self.canvas.bind("<ButtonRelease-3>", lambda e: self._on_mouse_up(e, 3))
        self.canvas.bind("<Motion>", self._on_mouse_motion)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Shift-MouseWheel>", self._on_wheel_shift)
        self.canvas.bind("<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind("<Button-5>", lambda e: self.canvas.yview_scroll(1, "units"))

        # Горячие клавиши
        self.root.bind("<Control-s>", lambda e: self._save_map())
        self.root.bind("<Control-z>", lambda e: self._undo())

    def _on_mode_change(self):
        """Показывает нужный фрейм с инструментами и обновляет подсказку."""
        mode = self.mode_var.get()

        for f in (self.tiles_frame, self.containers_frame, self.npcs_frame, self.exits_frame):
            f.pack_forget()

        if mode == "tiles":
            self.tiles_frame.pack(side=tk.LEFT, before=self.hint_label)
            self.hint_var.set("ЛКМ — тайл, ПКМ — тайл 0. Зажать+вести — линия.")
        elif mode == "containers":
            self.containers_frame.pack(side=tk.LEFT, before=self.hint_label)
            self.hint_var.set("ЛКМ — поставить контейнер, ПКМ — удалить. "
                              "«Наполнить» — предметы выбранного шаблона.")
        elif mode == "npcs":
            self.npcs_frame.pack(side=tk.LEFT, before=self.hint_label)
            self.hint_var.set("ЛКМ — поставить NPC, ПКМ — удалить.")

        elif mode == "exits":
            self.exits_frame.pack(side=tk.LEFT, before=self.hint_label)
            self.hint_var.set(
                "Заполни поля и ЛКМ по клетке — поставить переход. "
                "ПКМ — удалить."
            )

    # =========================================================================
    # ПОДПИСИ / ID
    # =========================================================================

    def _tile_label(self, tid):
        return f"{tid} — {self.tiles_data.get(tid, {}).get('name', '?')}"

    def _container_label(self, cid):
        name = self.containers_templates.get(cid, {}).get("name", "?")
        return f"{cid} — {name}"

    def _npc_label(self, nid):
        return f"{nid} — {self.actors_data.get(nid, {}).get('name', '?')}"

    def _selected_tile_id(self) -> int:
        label = self.tile_var.get()
        return int(label.split(" — ")[0]) if " — " in label else 0

    def _selected_container_template(self) -> str:
        label = self.container_var.get()
        return label.split(" — ")[0] if " — " in label else ""

    def _selected_npc_template(self) -> str:
        label = self.npc_var.get()
        return label.split(" — ")[0] if " — " in label else ""

    def _refresh_tile_combo(self):
        self.tile_combo["values"] = [self._tile_label(t) for t in self.tile_ids]

    def _refresh_container_combo(self):
        self.container_combo["values"] = [
            self._container_label(c) for c in self.container_ids
        ]

    def _refresh_npc_combo(self):
        self.npc_combo["values"] = [self._npc_label(n) for n in self.npc_ids]

    # =========================================================================
    # НОВЫЙ / ОТКРЫТЬ / СОХРАНИТЬ
    # =========================================================================

    def _new_map(self):
        if not messagebox.askyesno("Новая карта", "Сбросить текущую карту?"):
            return
        try:
            w = int(self.width_var.get())
            h = int(self.height_var.get())
        except ValueError:
            w, h = 18, 14
        self.map_width, self.map_height = w, h
        self.grid = [[0] * w for _ in range(h)]
        self.containers.clear()
        self.npcs.clear()
        self._next_container_n.clear()
        self._next_npc_n.clear()
        self.exits.clear()
        self._next_exit_n = 0
        self.current_file_path = None
        self.stroke_history.clear()
        self._redraw_canvas()

    def _open_map(self):
        path = filedialog.askopenfilename(
            title="Открыть карту",
            initialdir=LOCATIONS_DIR,
            filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            messagebox.showerror("Ошибка чтения", str(e))
            return

        tiles = data.get("tiles", [])
        if not tiles:
            messagebox.showwarning("Нет тайлов", "В файле нет поля 'tiles'.")
            return

        self.map_height = len(tiles)
        self.map_width = len(tiles[0]) if self.map_height else 0
        self.grid = [list(row) for row in tiles]
        self.width_var.set(str(self.map_width))
        self.height_var.set(str(self.map_height))

        # Загружаем контейнеры
        self.containers.clear()
        self._next_container_n.clear()
        for c in data.get("containers", []):
            template_id = c.get("id", "")
            if not template_id:
                continue
            # Уникальный instance_id (template_id + счётчик), чтобы
            # несколько одинаковых шаблонов не конфликтовали.
            n = self._next_container_n.get(template_id, 0) + 1
            self._next_container_n[template_id] = n
            inst_id = f"{template_id}_{n}"
            # Загружаем предметы из секции items: это либо list[str],
            # либо list[dict] c id/qty (в нашем формате — список строк).
            raw_items = c.get("items", [])
            items = []
            for it in raw_items:
                if isinstance(it, str):
                    items.append((it, 1))
                elif isinstance(it, dict):
                    items.append((it.get("id"), int(it.get("quantity", 1))))
            self.containers[inst_id] = {
                "template_id": template_id,
                "x": int(c.get("x", 0)),
                "y": int(c.get("y", 0)),
                "items": items,
            }

        # Загружаем NPC
        self.npcs.clear()
        self._next_npc_n.clear()
        for n in data.get("npcs", []):
            template_id = n.get("id", "")
            if not template_id:
                continue
            i = self._next_npc_n.get(template_id, 0) + 1
            self._next_npc_n[template_id] = i
            inst_id = f"{template_id}_{i}"
            self.npcs[inst_id] = {
                "template_id": template_id,
                "x": int(n.get("x", 0)),
                "y": int(n.get("y", 0)),
            }

        # Загружаем переходы
        self.exits.clear()
        self._next_exit_n = 0
        for e in data.get("exits", []):
            exit_id = e.get("id", "")
            if not exit_id:
                continue
            inst_id = exit_id
            k = 1
            while inst_id in self.exits:
                k += 1
                inst_id = f"{exit_id}_{k}"
            self.exits[inst_id] = {
                "id": exit_id,
                "x": int(e.get("x", 0)),
                "y": int(e.get("y", 0)),
                "target_location": e.get("target_location", ""),
                "target_exit_id": e.get("target_exit_id", ""),
                "spawn_x": int(e.get("spawn_x", 1)),
                "spawn_y": int(e.get("spawn_y", 1)),
            }
            self._next_exit_n = max(self._next_exit_n, k)

        self.current_file_path = path
        self.stroke_history.clear()
        self._redraw_canvas()
        self.root.title(f"Last Way — Map Creator — {os.path.basename(path)}")

    def _save_map(self):
        if not self.current_file_path:
            self._save_map_as()
            return
        self._write_json(self.current_file_path)

    def _save_map_as(self):
        path = filedialog.asksaveasfilename(
            title="Сохранить карту",
            initialdir=LOCATIONS_DIR,
            defaultextension=".json",
            filetypes=[("JSON", "*.json")])
        if not path:
            return
        self.current_file_path = path
        self._write_json(path)
        self.root.title(f"Last Way — Map Creator — {os.path.basename(path)}")

    def _write_json(self, path):
        # Контейнеры -> формат world/map.py (list, items — list[str]).
        containers_out = []
        for c in self.containers.values():
            containers_out.append({
                "id": c["template_id"],
                "x": c["x"],
                "y": c["y"],
                "items": [item_id for item_id, _qty in c["items"]],
            })
        npcs_out = []
        for n in self.npcs.values():
            npcs_out.append({
                "id": n["template_id"],
                "x": n["x"],
                "y": n["y"],
            })
        data = {
            "name": os.path.basename(path).replace(".json", ""),
            "width": self.map_width,
            "height": self.map_height,
            "player_start": [1, 1],
            "tiles": self.grid,
            "npcs": npcs_out,
            "containers": containers_out,
            "animals": [],
            "drops": [],
            "hidden_containers": [],
            "exits": [
                        {
                            "id": e["id"],
                            "x": e["x"],
                            "y": e["y"],
                            "target_location": e["target_location"],
                            "target_exit_id": e["target_exit_id"],
                            "spawn_x": e["spawn_x"],
                            "spawn_y": e["spawn_y"],
                        }
                        for e in self.exits.values()
                    ],
        }

        try:
            self._write_json_pretty(path, data)
        except Exception as e:
            messagebox.showerror("Ошибка записи", str(e))
            return
        messagebox.showinfo("Сохранено", f"Карта сохранена:\n{path}")

    def _write_json_pretty(self, path, data):
        """
        Пишет JSON так, чтобы поле 'tiles' шло построчно: каждый ряд
        сетки — одна строка массива. Остальные поля — с отступами indent=2.
        Стандартный json.dump так не умеет (либо всё в одну строку,
        либо всё с отступами), поэтому собираем вручную.
        """
        # 1. Готовим 'tiles' как список строк: "[0,0,0,...]" для каждого ряда.
        tiles = data.get("tiles", [])
        tile_lines = []
        for row in tiles:
            # compact separators — без пробелов: [0,0,0,1,...]
            tile_lines.append(json.dumps(row, ensure_ascii=False,
                                         separators=(",", ":")))
        # Внутри массива 'tiles' каждая строка с отступом 4 пробела,
        # чтобы было читаемо.
        tiles_block = "[\n    " + ",\n    ".join(tile_lines) + "\n  ]"

        # 2. Копируем data без 'tiles' и сериализуем остальное с indent=2.
        #    Но нам нужно вставить tiles_block в нужное место.
        #    Проще: сериализовать data с плейсхолдером вместо tiles.
        placeholder = "__TILES_PLACEHOLDER__"
        data_for_dump = dict(data)
        data_for_dump["tiles"] = placeholder
        text = json.dumps(data_for_dump, ensure_ascii=False, indent=2)

        # 3. Заменяем плейсхолдер на готовый блок.
        #    В json.dumps строка-плейсхолдер будет в кавычках: "\"__TILES...__\"".
        #    Заменяем именно в кавычках.
        text = text.replace(f'"{placeholder}"', tiles_block)

        # 4. Пишем.
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


    # =========================================================================
    # РАЗМЕР
    # =========================================================================

    def _apply_size(self):
        try:
            w = int(self.width_var.get())
            h = int(self.height_var.get())
        except ValueError:
            messagebox.showwarning("Неверный размер", "Введите целые числа.")
            return
        if w < 1 or h < 1:
            return
        new_grid = [[0] * w for _ in range(h)]
        for y in range(min(h, self.map_height)):
            for x in range(min(w, self.map_width)):
                new_grid[y][x] = self.grid[y][x]
        self.grid = new_grid
        self.map_width, self.map_height = w, h
        # Контейнеры/NPC за пределами новой сетки — выкидываем.
        self.containers = {
            k: v for k, v in self.containers.items()
            if 0 <= v["x"] < w and 0 <= v["y"] < h
        }
        self.npcs = {
            k: v for k, v in self.npcs.items()
            if 0 <= v["x"] < w and 0 <= v["y"] < h
        }

        self.exits = {
            k: v for k, v in self.exits.items()
            if 0 <= v["x"] < w and 0 <= v["y"] < h
        }
        self._redraw_canvas()

    # =========================================================================
    # ПРОКРУТКА
    # =========================================================================

    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _on_wheel_shift(self, event):
        self.canvas.xview_scroll(int(-1 * (event.delta / 120)), "units")

    # =========================================================================
    # КООРДИНАТЫ
    # =========================================================================

    def _cell_to_px(self, cx, cy):
        return (CANVAS_PAD + cx * CELL_PX, CANVAS_PAD + cy * CELL_PX)

    def _px_to_cell(self, px, py):
        cx = (px - CANVAS_PAD) // CELL_PX
        cy = (py - CANVAS_PAD) // CELL_PX
        if 0 <= cx < self.map_width and 0 <= cy < self.map_height:
            return int(cx), int(cy)
        return None

    # =========================================================================
    # ОТРИСОВКА
    # =========================================================================

    def _redraw_canvas(self):
        self.canvas.delete("all")

        # 1. Сетка тайлов
        for y in range(self.map_height):
            for x in range(self.map_width):
                tile_id = self.grid[y][x]
                info = self.tiles_data.get(str(tile_id), {})
                color = info.get("color", [80, 80, 80])
                try:
                    r, g, b = color[0], color[1], color[2]
                    fill = f"#{r:02x}{g:02x}{b:02x}"
                except Exception:
                    fill = "#404040"
                x1, y1 = self._cell_to_px(x, y)
                x2, y2 = x1 + CELL_PX, y1 + CELL_PX
                self.canvas.create_rectangle(x1, y1, x2, y2,
                                             fill=fill, outline="#000000")
                self.canvas.create_text(
                    x1 + CELL_PX // 2, y1 + CELL_PX // 2,
                    text=str(tile_id), fill="#ffffff",
                    font=("Consolas", 9)
                )

        # 2. Контейнеры (зелёные прямоугольники + подпись)
        for c in self.containers.values():
            template = self.containers_templates.get(c["template_id"], {})
            cw = int(template.get("width", 1))
            ch = int(template.get("height", 1))
            x1, y1 = self._cell_to_px(c["x"], c["y"])
            x2 = x1 + cw * CELL_PX
            y2 = y1 + ch * CELL_PX
            self.canvas.create_rectangle(x1, y1, x2, y2,
                                         fill="#2e7d32", outline="#a5d6a7",
                                         width=2)
            self.canvas.create_text(
                x1 + (cw * CELL_PX) // 2,
                y1 + (ch * CELL_PX) // 2,
                text=template.get("name", c["template_id"]),
                fill="#ffffff", font=("Arial", 9)
            )

        # 3. NPC (синие квадраты + имя)
        for n in self.npcs.values():
            x1, y1 = self._cell_to_px(n["x"], n["y"])
            self.canvas.create_rectangle(x1, y1, x1 + CELL_PX, y1 + CELL_PX,
                                         fill="#1565c0", outline="#90caf9",
                                         width=2)
            self.canvas.create_text(
                x1 + CELL_PX // 2, y1 + CELL_PX // 2,
                text=self.actors_data.get(n["template_id"], {}).get("name", "?"),
                fill="#ffffff", font=("Arial", 8)
            )

        # 4. Переходы (жёлтые квадраты + подпись)
        for e in self.exits.values():
            x1, y1 = self._cell_to_px(e["x"], e["y"])
            x2, y2 = x1 + CELL_PX, y1 + CELL_PX
            self.canvas.create_rectangle(x1, y1, x2, y2,
                                         fill="#f9a825", outline="#fff59d",
                                         width=2)
            self.canvas.create_text(
                x1 + CELL_PX // 2, y1 + CELL_PX // 2,
                text=f"→{e['target_location']}",
                fill="#000000", font=("Arial", 7)
            )

        # scrollregion
        total_w = CANVAS_PAD * 2 + self.map_width * CELL_PX
        total_h = CANVAS_PAD * 2 + self.map_height * CELL_PX
        self.canvas.configure(scrollregion=(0, 0, total_w, total_h))

    # =========================================================================
    # МЫШЬ
    # =========================================================================

    def _on_mouse_down(self, event, button):
        cell = self._px_to_cell(self.canvas.canvasx(event.x),
                                self.canvas.canvasy(event.y))
        if cell is None:
            return
        cx, cy = cell
        mode = self.mode_var.get()

        if mode == "tiles":
            self.is_drawing = True
            self.draw_button = button
            self.current_stroke = []
            self._paint_tile(cx, cy, button)
        elif mode == "containers":
            if button == 1:
                self._place_container(cx, cy)
            elif button == 3:
                self._remove_container_at(cx, cy)
        elif mode == "npcs":
            if button == 1:
                self._place_npc(cx, cy)
            elif button == 3:
                self._remove_npc_at(cx, cy)

        elif mode == "exits":
            if button == 1:
                self._place_exit(cx, cy)
            elif button == 3:
                self._remove_exit_at(cx, cy)

    def _on_mouse_drag(self, event, button):
        if self.mode_var.get() != "tiles":
            return
        if not self.is_drawing or self.draw_button != button:
            return
        cell = self._px_to_cell(self.canvas.canvasx(event.x),
                                self.canvas.canvasy(event.y))
        if cell is None:
            return
        cx, cy = cell
        if self.current_stroke:
            last = self.current_stroke[-1]
            if last[0] == cx and last[1] == cy:
                return
        self._paint_tile(cx, cy, button)

    def _on_mouse_up(self, event, button):
        if self.mode_var.get() != "tiles":
            return
        if not self.is_drawing or self.draw_button != button:
            return
        self.is_drawing = False
        self.draw_button = None
        if self.current_stroke:
            self.stroke_history.append(self.current_stroke[:])
            if len(self.stroke_history) > 100:
                self.stroke_history.pop(0)
        self.current_stroke = []

    def _on_mouse_motion(self, event):
        cell = self._px_to_cell(self.canvas.canvasx(event.x),
                                self.canvas.canvasy(event.y))
        if cell is None:
            self.coords_var.set("—")
        else:
            self.coords_var.set(f"x={cell[0]}, y={cell[1]}")

    # =========================================================================
    # ДЕЙСТВИЯ: ТАЙЛЫ
    # =========================================================================

    def _paint_tile(self, cx, cy, button):
        new_tile = 0 if button == 3 else self._selected_tile_id()
        old_tile = self.grid[cy][cx]
        if old_tile == new_tile:
            return
        self.grid[cy][cx] = new_tile
        self.current_stroke.append((cx, cy, old_tile, new_tile))
        self._redraw_canvas()

    def _undo(self):
        if not self.stroke_history:
            return
        stroke = self.stroke_history.pop()
        for cx, cy, old, _new in reversed(stroke):
            self.grid[cy][cx] = old
        self._redraw_canvas()

    # =========================================================================
    # ДЕЙСТВИЯ: КОНТЕЙНЕРЫ
    # =========================================================================

    def _place_container(self, cx, cy):
        template_id = self._selected_container_template()
        if not template_id:
            return
        template = self.containers_templates.get(template_id, {})
        cw = int(template.get("width", 1))
        ch = int(template.get("height", 1))
        # Проверка границ и пересечений
        if cx + cw > self.map_width or cy + ch > self.map_height:
            messagebox.showwarning("Не помещается",
                                   "Контейнер выходит за границы карты.")
            return
        for c in self.containers.values():
            t = self.containers_templates.get(c["template_id"], {})
            cw2 = int(t.get("width", 1))
            ch2 = int(t.get("height", 1))
            if not (cx + cw <= c["x"] or c["x"] + cw2 <= cx or
                    cy + ch <= c["y"] or c["y"] + ch2 <= cy):
                messagebox.showwarning("Пересечение",
                                       "Клетки заняты другим контейнером.")
                return

        # Уникальный instance_id
        n = self._next_container_n.get(template_id, 0) + 1
        self._next_container_n[template_id] = n
        inst_id = f"{template_id}_{n}"

        # Предметы — берём из сохранённого ранее «наполнения» шаблона.
        # По умолчанию — пусто.
        items = self._template_default_items(template_id)

        self.containers[inst_id] = {
            "template_id": template_id,
            "x": cx, "y": cy,
            "items": items,
        }
        self._redraw_canvas()

    def _remove_container_at(self, cx, cy):
        for inst_id, c in list(self.containers.items()):
            t = self.containers_templates.get(c["template_id"], {})
            cw = int(t.get("width", 1))
            ch = int(t.get("height", 1))
            if c["x"] <= cx < c["x"] + cw and c["y"] <= cy < c["y"] + ch:
                del self.containers[inst_id]
                self._redraw_canvas()
                return

    def _clear_containers(self):
        if messagebox.askyesno("Очистить контейнеры",
                               "Удалить все контейнеры с карты?"):
            self.containers.clear()
            self._redraw_canvas()

    def _template_default_items(self, template_id):
        """
        Возвращает список предметов по умолчанию для шаблона.
        Хранится в self._template_items (dict[template_id -> list[(id,qty)]]).
        """
        if not hasattr(self, "_template_items"):
            self._template_items = {}
        return list(self._template_items.get(template_id, []))

    def _edit_selected_container_template(self):
        """Открывает окно наполнения выбранного шаблона контейнера."""
        template_id = self._selected_container_template()
        if not template_id:
            return
        ContainerFillerWindow(
            self.root,
            template_id,
            self.items_data,
            self._template_default_items(template_id),
            self._on_template_items_changed,
        )

    def _on_template_items_changed(self, template_id, items):
        if not hasattr(self, "_template_items"):
            self._template_items = {}
        self._template_items[template_id] = items
        # Применяем ко всем экземплярам этого шаблона на карте.
        for c in self.containers.values():
            if c["template_id"] == template_id:
                c["items"] = list(items)
        self._redraw_canvas()

    # =========================================================================
    # ДЕЙСТВИЯ: NPC
    # =========================================================================

    def _place_npc(self, cx, cy):
        template_id = self._selected_npc_template()
        if not template_id:
            return
        # Один NPC на клетку
        for n in self.npcs.values():
            if n["x"] == cx and n["y"] == cy:
                messagebox.showwarning("Занято", "В этой клетке уже есть NPC.")
                return
        n = self._next_npc_n.get(template_id, 0) + 1
        self._next_npc_n[template_id] = n
        inst_id = f"{template_id}_{n}"
        self.npcs[inst_id] = {
            "template_id": template_id,
            "x": cx, "y": cy,
        }
        self._redraw_canvas()

    def _remove_npc_at(self, cx, cy):
        for inst_id, n in list(self.npcs.items()):
            if n["x"] == cx and n["y"] == cy:
                del self.npcs[inst_id]
                self._redraw_canvas()
                return

    def _clear_npcs(self):
        if messagebox.askyesno("Очистить NPC",
                               "Удалить всех NPC с карты?"):
            self.npcs.clear()
            self._redraw_canvas()

    # =========================================================================
    # ДЕЙСТВИЯ: ПЕРЕХОДЫ
    # =========================================================================

    def _place_exit(self, cx, cy):
        """Ставит переход на клетку. Один переход на клетку."""
        # Проверка: клетка уже занята?
        for e in self.exits.values():
            if e["x"] == cx and e["y"] == cy:
                messagebox.showwarning("Занято",
                                       "В этой клетке уже есть переход.")
                return

        # ID: из поля, или авто
        exit_id = self.exit_id_var.get().strip()
        if not exit_id:
            self._next_exit_n += 1
            exit_id = f"to_{self._next_exit_n:03d}"

        target_location = self.exit_target_var.get().strip()
        if not target_location:
            messagebox.showwarning("Нет цели",
                                   "Укажи «→ Локация» (target_location).")
            return

        try:
            spawn_x = int(self.exit_spawn_x_var.get())
            spawn_y = int(self.exit_spawn_y_var.get())
        except ValueError:
            spawn_x, spawn_y = 1, 1

        inst_id = exit_id
        # Если такой ID уже есть — добавим суффикс
        k = 1
        while inst_id in self.exits:
            k += 1
            inst_id = f"{exit_id}_{k}"

        self.exits[inst_id] = {
            "id": exit_id,
            "x": cx, "y": cy,
            "target_location": target_location,
            "target_exit_id": self.exit_target_id_var.get().strip(),
            "spawn_x": spawn_x,
            "spawn_y": spawn_y,
        }
        # Следующий авто-ID — увеличиваем, чтобы не повторялся
        self._next_exit_n += 1
        self._redraw_canvas()

    def _remove_exit_at(self, cx, cy):
        for inst_id, e in list(self.exits.items()):
            if e["x"] == cx and e["y"] == cy:
                del self.exits[inst_id]
                self._redraw_canvas()
                return

    def _clear_exits(self):
        if messagebox.askyesno("Очистить переходы",
                               "Удалить все переходы с карты?"):
            self.exits.clear()
            self._redraw_canvas()


    # =========================================================================
    # ДЕЙСТВИЯ: ПЕРЕХОДЫ
    # =========================================================================

    def _place_exit(self, cx, cy):
        """Ставит переход на клетку. Один переход на клетку."""
        # Проверка: клетка уже занята?
        for e in self.exits.values():
            if e["x"] == cx and e["y"] == cy:
                messagebox.showwarning("Занято",
                                       "В этой клетке уже есть переход.")
                return

        # ID: из поля, или авто
        exit_id = self.exit_id_var.get().strip()
        if not exit_id:
            self._next_exit_n += 1
            exit_id = f"to_{self._next_exit_n:03d}"

        target_location = self.exit_target_var.get().strip()
        if not target_location:
            messagebox.showwarning("Нет цели",
                                   "Укажи «→ Локация» (target_location).")
            return

        try:
            spawn_x = int(self.exit_spawn_x_var.get())
            spawn_y = int(self.exit_spawn_y_var.get())
        except ValueError:
            spawn_x, spawn_y = 1, 1

        inst_id = exit_id
        # Если такой ID уже есть — добавим суффикс
        k = 1
        while inst_id in self.exits:
            k += 1
            inst_id = f"{exit_id}_{k}"

        self.exits[inst_id] = {
            "id": exit_id,
            "x": cx, "y": cy,
            "target_location": target_location,
            "target_exit_id": self.exit_target_id_var.get().strip(),
            "spawn_x": spawn_x,
            "spawn_y": spawn_y,
        }
        # Следующий авто-ID — увеличиваем, чтобы не повторялся
        self._next_exit_n += 1
        self._redraw_canvas()

    def _remove_exit_at(self, cx, cy):
        for inst_id, e in list(self.exits.items()):
            if e["x"] == cx and e["y"] == cy:
                del self.exits[inst_id]
                self._redraw_canvas()
                return

    def _clear_exits(self):
        if messagebox.askyesno("Очистить переходы",
                               "Удалить все переходы с карты?"):
            self.exits.clear()
            self._redraw_canvas()
# =============================================================================
# ОКНО НАПОЛНЕНИЯ КОНТЕЙНЕРА
# =============================================================================

class ContainerFillerWindow(tk.Toplevel):
    """
    Окно для наполнения шаблона контейнера предметами.
    Слева — список доступных предметов (поиск), справа — текущее содержимое.
    """

    def __init__(self, parent, template_id, items_data, current_items, on_close):
        super().__init__(parent)
        self.title(f"Наполнить: {template_id}")
        self.geometry("900x600")
        self.items_data = items_data
        # current_items: list[(item_id, qty)]
        self.result_items = list(current_items)
        self.on_close = on_close
        self.template_id = template_id

        # --- Левая панель: доступные предметы ---
        left = ttk.Frame(self)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)

        ttk.Label(left, text="Предметы:").pack(anchor="w")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self._refresh_available())
        ttk.Entry(left, textvariable=self.search_var).pack(fill=tk.X, pady=2)

        self.avail_list = tk.Listbox(left, font=("Consolas", 10))
        self.avail_list.pack(fill=tk.BOTH, expand=True)
        self.avail_list.bind("<Double-Button-1>", lambda e: self._add_selected())
        self._refresh_available()

        ttk.Button(left, text="→ Добавить", command=self._add_selected).pack(fill=tk.X, pady=2)

        # --- Правая панель: содержимое ---
        right = ttk.Frame(self)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)

        ttk.Label(right, text="Содержимое контейнера:").pack(anchor="w")
        self.result_list = tk.Listbox(right, font=("Consolas", 10))
        self.result_list.pack(fill=tk.BOTH, expand=True)
        self._refresh_result()

        btn_frame = ttk.Frame(right)
        btn_frame.pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="← Удалить",
                   command=self._remove_selected).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="−",
                   command=lambda: self._change_qty(-1)).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="+",
                   command=lambda: self._change_qty(+1)).pack(side=tk.LEFT, padx=2)

        ttk.Button(right, text="✓ Готово",
                   command=self._confirm).pack(fill=tk.X, pady=5)

    def _refresh_available(self):
        self.avail_list.delete(0, tk.END)
        q = self.search_var.get().strip().lower()
        for item_id, data in sorted(self.items_data.items()):
            name = data.get("name", "?")
            if q and q not in item_id.lower() and q not in name.lower():
                continue
            self.avail_list.insert(tk.END, f"{item_id} — {name}")
        self._available_ids = [
            self.avail_list.get(i).split(" — ")[0]
            for i in range(self.avail_list.size())
        ]

    def _refresh_result(self):
        self.result_list.delete(0, tk.END)
        for item_id, qty in self.result_items:
            name = self.items_data.get(item_id, {}).get("name", "?")
            self.result_list.insert(tk.END, f"{item_id} — {name} (x{qty})")

    def _add_selected(self):
        sel = self.avail_list.curselection()
        if not sel:
            return
        item_id = self._available_ids[sel[0]]
        # Если уже есть — увеличиваем количество.
        for i, (iid, qty) in enumerate(self.result_items):
            if iid == item_id:
                self.result_items[i] = (iid, qty + 1)
                self._refresh_result()
                return
        self.result_items.append((item_id, 1))
        self._refresh_result()

    def _remove_selected(self):
        sel = self.result_list.curselection()
        if not sel:
            return
        del self.result_items[sel[0]]
        self._refresh_result()

    def _change_qty(self, delta):
        sel = self.result_list.curselection()
        if not sel:
            return
        i = sel[0]
        iid, qty = self.result_items[i]
        new_qty = max(1, qty + delta)
        self.result_items[i] = (iid, new_qty)
        self._refresh_result()

    def _confirm(self):
        self.on_close(self.template_id, list(self.result_items))
        self.destroy()


# =============================================================================
# ТОЧКА ВХОДА
# =============================================================================

def main():
    root = tk.Tk()
    style = ttk.Style()
    try:
        style.theme_use("vista")
    except tk.TclError:
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
    app = MapCreatorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()