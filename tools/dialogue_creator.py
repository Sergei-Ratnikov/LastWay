# tools/dialogue_creator.py
# =============================================================================
# DIALOGUE CREATOR — редактор ветвящихся диалогов для Last Way
# =============================================================================
# Списки условий/модификаторов/эффектов и их параметров строятся из реестров
# движка (CONDITION_STRATEGIES, MODIFIER_STRATEGIES, EFFECT_COMMANDS) и
# атрибута param_spec у стратегий. Поля DialogueChoice/DialogueNode — из
# dataclasses.fields.
#
# Запуск: python tools/dialogue_creator.py (из корня проекта)
# =============================================================================

import sys
import os
import json
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from dataclasses import fields

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from systems.dialogue.conditions import CONDITION_STRATEGIES
from systems.dialogue.modifiers import MODIFIER_STRATEGIES
from systems.dialogue.effects import EFFECT_COMMANDS
from systems.dialogue.node import DialogueNode, DialogueChoice


# =============================================================================
# УТИЛИТЫ
# =============================================================================

def _spec_to_default(spec_type: str, default):
    if spec_type == "int":
        try:
            return int(default)
        except (TypeError, ValueError):
            return 0
    if spec_type == "bool":
        return bool(default)
    if spec_type == "list":
        return list(default) if default else []
    return str(default) if default is not None else ""


def _render_param_widget(parent, spec_type: str, value, width=25):
    if spec_type == "int":
        var = tk.IntVar(value=int(value) if value not in (None, "") else 0)
        w = ttk.Spinbox(parent, textvariable=var, from_=-9999, to=9999,
                        increment=1, width=width)
        return w, var.get
    if spec_type == "bool":
        var = tk.BooleanVar(value=bool(value))
        w = ttk.Checkbutton(parent, variable=var)
        return w, var.get
    if spec_type == "list":
        var = tk.StringVar(
            value=", ".join(value) if isinstance(value, list) else str(value or ""))
        w = ttk.Entry(parent, textvariable=var, width=width)
        def getter():
            raw = var.get().strip()
            return [s.strip() for s in raw.split(",") if s.strip()]
        return w, getter
    var = tk.StringVar(value=str(value) if value is not None else "")
    w = ttk.Entry(parent, textvariable=var, width=width)
    return w, var.get


# =============================================================================
# РЕДАКТОР БЛОКА (условие / модификатор / эффект)
# =============================================================================

class BlockEditor(ttk.Frame):
    """Один блок: выпадающий тип + поля параметров из param_spec."""

    def __init__(self, parent, registry: dict, block_kind: str, on_change=None):
        super().__init__(parent)
        self.registry = registry
        self.block_kind = block_kind
        self.on_change = on_change
        self.type_key = tk.StringVar()
        self.param_widgets = {}

        self.type_combo = ttk.Combobox(
            self, textvariable=self.type_key, state="readonly",
            values=list(registry.keys()), width=22
        )
        self.type_combo.pack(side=tk.LEFT, padx=(0, 5))
        self.type_combo.bind("<<ComboboxSelected>>", self._on_type_selected)

        self.params_frame = ttk.Frame(self)
        self.params_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.remove_button = ttk.Button(self, text="✕", width=3,
                                        command=self._request_remove)
        self.remove_button.pack(side=tk.LEFT, padx=(5, 0))
        self._remove_callback = None

    def set_remove_callback(self, cb):
        self._remove_callback = cb

    def _request_remove(self):
        if self._remove_callback:
            self._remove_callback(self)

    def _on_type_selected(self, event=None):
        self._rebuild_params()
        if self.on_change:
            self.on_change()

    def _rebuild_params(self):
        for w in self.params_frame.winfo_children():
            w.destroy()
        self.param_widgets.clear()

        key = self.type_key.get()
        strategy = self.registry.get(key)
        if strategy is None:
            return

        spec = getattr(strategy, "param_spec", None)
        if not spec:
            ttk.Label(self.params_frame, text="(нет параметров)",
                      foreground="gray").pack(side=tk.LEFT)
            return

        for name, spec_type, default in spec:
            ttk.Label(self.params_frame, text=f"{name}:").pack(side=tk.LEFT, padx=(5, 2))
            widget, getter = _render_param_widget(
                self.params_frame, spec_type, _spec_to_default(spec_type, default)
            )
            widget.pack(side=tk.LEFT, padx=(0, 5))
            self.param_widgets[name] = (widget, getter, spec_type)

    def set_data(self, data: dict):
        self.type_key.set(data.get("type", ""))
        self._rebuild_params()
        for name, (widget, getter, spec_type) in list(self.param_widgets.items()):
            if name in data:
                self._set_param_value(name, spec_type, data[name])

    def _set_param_value(self, name, spec_type, value):
        widget, getter, _ = self.param_widgets[name]
        parent = widget.master
        widget.destroy()
        new_widget, new_getter = _render_param_widget(parent, spec_type, value)
        new_widget.pack(side=tk.LEFT, padx=(0, 5))
        self.param_widgets[name] = (new_widget, new_getter, spec_type)

    def get_data(self):
        key = self.type_key.get()
        if not key:
            return None
        data = {"type": key}
        for name, (widget, getter, spec_type) in self.param_widgets.items():
            data[name] = getter()
        return data


# =============================================================================
# СПИСОК БЛОКОВ
# =============================================================================

class BlockListEditor(ttk.Frame):
    def __init__(self, parent, registry: dict, block_kind: str, on_change=None):
        super().__init__(parent)
        self.registry = registry
        self.block_kind = block_kind
        self.on_change = on_change
        self.blocks = []

        self.inner = ttk.Frame(self)
        self.inner.pack(fill=tk.X)

        ttk.Button(self, text=f"➕ Добавить {block_kind}",
                   command=self._add_block).pack(anchor="w", pady=(3, 0))

    def _add_block(self):
        block = BlockEditor(self.inner, self.registry, self.block_kind,
                            on_change=self.on_change)
        block.set_remove_callback(self._remove_block)
        block.pack(fill=tk.X, pady=1)
        self.blocks.append(block)
        if self.on_change:
            self.on_change()

    def _remove_block(self, block):
        if block in self.blocks:
            self.blocks.remove(block)
        block.destroy()
        if self.on_change:
            self.on_change()

    def clear(self):
        for b in self.blocks:
            b.destroy()
        self.blocks.clear()

    def set_data(self, items: list):
        self.clear()
        for item in items:
            self._add_block()
            self.blocks[-1].set_data(item)

    def get_data(self) -> list:
        result = []
        for b in self.blocks:
            d = b.get_data()
            if d is not None:
                result.append(d)
        return result


# =============================================================================
# РЕДАКТОР ВЫБОРА
# =============================================================================

class ChoiceEditor(ttk.LabelFrame):
    def __init__(self, parent, on_change=None, on_remove=None):
        super().__init__(parent, text="Выбор")
        self.on_change = on_change
        self.on_remove = on_remove

        simple_fields = [
            ("text", "Текст ответа"),
            ("next_node", "Следующий узел (ID или 'close')"),
            ("base_skill", "Базовый навык"),
            ("base_attribute", "Базовый атрибут"),
            ("base_difficulty", "Базовая сложность"),
        ]
        self.simple_vars = {}
        for i, (fname, flabel) in enumerate(simple_fields):
            ttk.Label(self, text=flabel + ":").grid(
                row=i, column=0, sticky="w", padx=5, pady=2)
            var = tk.StringVar()

            # Поле + (для next_node) кликабельный 'close' справа.
            row_frame = ttk.Frame(self)
            row_frame.grid(row=i, column=1, sticky="ew", padx=5, pady=2)
            row_frame.columnconfigure(0, weight=1)

            if fname == "base_difficulty":
                widget = ttk.Spinbox(row_frame, textvariable=var,
                                     from_=0, to=999, width=10)
                widget.grid(row=0, column=0, sticky="w")
            else:
                widget = ttk.Entry(row_frame, textvariable=var, width=40)
                widget.grid(row=0, column=0, sticky="ew")

            if fname == "next_node":
                # Кликабельный 'close': подчёркнутый текст, курсор-рука.
                close_label = tk.Label(
                    row_frame, text="close",
                    fg="#1565c0", cursor="hand2",
                    font=("TkDefaultFont", 9, "underline"),
                )
                close_label.grid(row=0, column=1, padx=(6, 0))
                # По клику — вставить 'close' в поле.
                close_label.bind(
                    "<Button-1>",
                    lambda e, v=var: v.set("close")
                )

            var.trace_add("write", lambda *a: self._changed())
            self.simple_vars[fname] = var


        row = len(simple_fields)
        ttk.Label(self, text="Жёсткие условия:").grid(
            row=row, column=0, sticky="nw", padx=5, pady=(5, 0))
        self.conditions_editor = BlockListEditor(
            self, CONDITION_STRATEGIES, "условие", on_change=self._changed)
        self.conditions_editor.grid(row=row, column=1, sticky="ew", padx=5, pady=(5, 0))
        row += 1

        ttk.Label(self, text="Мягкие модификаторы:").grid(
            row=row, column=0, sticky="nw", padx=5, pady=(5, 0))
        self.modifiers_editor = BlockListEditor(
            self, MODIFIER_STRATEGIES, "модификатор", on_change=self._changed)
        self.modifiers_editor.grid(row=row, column=1, sticky="ew", padx=5, pady=(5, 0))
        row += 1

        ttk.Label(self, text="Эффекты при выборе:").grid(
            row=row, column=0, sticky="nw", padx=5, pady=(5, 0))
        self.effects_editor = BlockListEditor(
            self, EFFECT_COMMANDS, "эффект", on_change=self._changed)
        self.effects_editor.grid(row=row, column=1, sticky="ew", padx=5, pady=(5, 0))
        row += 1

        ttk.Button(self, text="🗑 Удалить выбор",
                   command=lambda: self.on_remove and self.on_remove(self)).grid(
            row=row, column=0, columnspan=2, sticky="w", padx=5, pady=5)
        self.columnconfigure(1, weight=1)

    def _changed(self):
        if self.on_change:
            self.on_change()

    def set_data(self, choice_data: dict):
        self.simple_vars["text"].set(choice_data.get("text", ""))
        self.simple_vars["next_node"].set(choice_data.get("next_node", "close"))
        self.simple_vars["base_skill"].set(choice_data.get("base_skill", ""))
        self.simple_vars["base_attribute"].set(choice_data.get("base_attribute", ""))
        self.simple_vars["base_difficulty"].set(
            str(choice_data.get("base_difficulty", 0)))
        self.conditions_editor.set_data(choice_data.get("conditions", []))
        self.modifiers_editor.set_data(choice_data.get("modifiers", []))
        self.effects_editor.set_data(choice_data.get("effects", []))

    def get_data(self) -> dict:
        return {
            "text": self.simple_vars["text"].get(),
            "next_node": self.simple_vars["next_node"].get(),
            "base_skill": self.simple_vars["base_skill"].get(),
            "base_attribute": self.simple_vars["base_attribute"].get(),
            "base_difficulty": int(self.simple_vars["base_difficulty"].get() or 0),
            "conditions": self.conditions_editor.get_data(),
            "modifiers": self.modifiers_editor.get_data(),
            "effects": self.effects_editor.get_data(),
        }


# =============================================================================
# РЕДАКТОР УЗЛА
# =============================================================================

class NodeEditor(ttk.Frame):
    def __init__(self, parent, on_change=None, on_remove=None, on_id_change=None):
        super().__init__(parent)
        self.on_change = on_change
        self.on_remove = on_remove
        self.on_id_change = on_id_change

        top = ttk.Frame(self)
        top.pack(fill=tk.X, padx=5, pady=5)

        ttk.Label(top, text="ID узла:").pack(side=tk.LEFT)

        self.id_var = tk.StringVar()
        self.id_var.trace_add("write", lambda *a: self._on_id_var_changed())

        ttk.Entry(top, textvariable=self.id_var, width=25).pack(side=tk.LEFT, padx=5)

        ttk.Label(top, text="Текст реплики:").pack(side=tk.LEFT, padx=(20, 0))
        self.text_var = tk.StringVar()
        self.text_var.trace_add("write", lambda *a: self._changed())
        ttk.Entry(top, textvariable=self.text_var, width=60).pack(side=tk.LEFT, padx=5)

        ef_frame = ttk.LabelFrame(self, text="Эффекты при входе в узел (entry_effects)")
        ef_frame.pack(fill=tk.X, padx=5, pady=5)
        self.entry_effects_editor = BlockListEditor(
            ef_frame, EFFECT_COMMANDS, "эффект", on_change=self._changed)
        self.entry_effects_editor.pack(fill=tk.X)

        ch_frame = ttk.LabelFrame(self, text="Выборы игрока (choices)")
        ch_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.choices_container = ttk.Frame(ch_frame)
        self.choices_container.pack(fill=tk.BOTH, expand=True)
        ttk.Button(ch_frame, text="➕ Добавить выбор",
                   command=self._add_choice).pack(anchor="w", padx=5, pady=3)
        self.choice_editors = []

        ttk.Button(self, text="🗑 Удалить узел",
                   command=lambda: self.on_remove and self.on_remove(self)).pack(
            anchor="w", padx=5, pady=5)

    def _changed(self):
        if self.on_change:
            self.on_change()

    def _add_choice(self):
        ed = ChoiceEditor(self.choices_container,
                          on_change=self._changed,
                          on_remove=self._remove_choice)
        ed.pack(fill=tk.X, padx=3, pady=3)
        self.choice_editors.append(ed)

    def _remove_choice(self, ed):
        if ed in self.choice_editors:
            self.choice_editors.remove(ed)
        ed.destroy()
        self._changed()

    def _on_id_var_changed(self):
        """Реагирует на любое изменение ID в поле. Сообщает наружу."""
        self._changed()
        if self.on_id_change:
            self.on_id_change(self)

    def set_data(self, node_id: str, node_data: dict):
        self.id_var.set(node_id)
        self.text_var.set(node_data.get("text", ""))
        self.entry_effects_editor.set_data(node_data.get("entry_effects", []))
        for ed in self.choice_editors:
            ed.destroy()
        self.choice_editors.clear()
        for ch in node_data.get("choices", []):
            self._add_choice()
            self.choice_editors[-1].set_data(ch)

    def get_data(self) -> tuple[str, dict]:
        node_id = self.id_var.get().strip()
        return node_id, {
            "text": self.text_var.get(),
            "entry_effects": self.entry_effects_editor.get_data(),
            "choices": [ed.get_data() for ed in self.choice_editors],
        }


# =============================================================================
# ГЛАВНОЕ ОКНО
# =============================================================================

class DialogueCreatorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Last Way — Dialogue Creator")
        self.root.geometry("1400x850")
        self.root.minsize(1100, 700)

        self.node_editors = {}
        self.current_node_id = None
        self.current_file_path = None
        self.current_editor = None

        self._build_ui()

    def _build_ui(self):
        top = ttk.Frame(self.root)
        top.pack(fill=tk.X, padx=5, pady=5)
        ttk.Button(top, text="📂 Открыть JSON", command=self._open_json).pack(side=tk.LEFT, padx=3)
        ttk.Button(top, text="💾 Сохранить JSON", command=self._save_json).pack(side=tk.LEFT, padx=3)
        ttk.Button(top, text="📄 Новый диалог", command=self._new_dialog).pack(side=tk.LEFT, padx=3)
        self.status_var = tk.StringVar(value="Готов к работе")
        ttk.Label(top, textvariable=self.status_var, foreground="gray").pack(side=tk.RIGHT)

        paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # --- Левая панель: список узлов (строки с кнопками) ---
        left = ttk.Frame(paned, width=280)
        paned.add(left, weight=0)
        ttk.Label(left, text="Узлы диалога",
                  font=("Arial", 11, "bold")).pack(pady=5)

        # Прокручиваемый контейнер для строк узлов
        nodes_list_frame = ttk.Frame(left)
        nodes_list_frame.pack(fill=tk.BOTH, expand=True, padx=3, pady=3)

        self.nodes_canvas = tk.Canvas(nodes_list_frame, highlightthickness=0)
        nodes_scroll = ttk.Scrollbar(nodes_list_frame, orient=tk.VERTICAL,
                                     command=self.nodes_canvas.yview)
        self.nodes_canvas.configure(yscrollcommand=nodes_scroll.set)
        self.nodes_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        nodes_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Внутренний фрейм — сюда пакуются строки узлов.
        self.nodes_list_host = ttk.Frame(self.nodes_canvas)
        self._nodes_window_id = self.nodes_canvas.create_window(
            (0, 0), window=self.nodes_list_host, anchor="nw"
        )
        self.nodes_list_host.bind(
            "<Configure>",
            lambda e: self.nodes_canvas.configure(
                scrollregion=self.nodes_canvas.bbox("all"))
        )
        self.nodes_canvas.bind(
            "<Configure>",
            lambda e: self.nodes_canvas.itemconfigure(
                self._nodes_window_id, width=e.width)
        )
        # Колесо мыши над списком узлов
        self.nodes_canvas.bind(
            "<Enter>",
            lambda e: self.nodes_canvas.bind_all(
                "<MouseWheel>", self._on_nodes_mousewheel))
        self.nodes_canvas.bind(
            "<Leave>",
            lambda e: self.nodes_canvas.unbind_all("<MouseWheel>"))

        # Список «строк узлов»: каждый элемент — dict с виджетами.
        # Формат: {"id": str, "frame": Frame, "btn": Button, "label": Label}
        self.node_rows = []

        ttk.Button(left, text="➕ Добавить узел",
                   command=self._add_node).pack(fill=tk.X, padx=3, pady=2)


        # --- Правая панель: редактор (с прокруткой) + предпросмотр JSON ---
        right = ttk.Frame(paned)
        paned.add(right, weight=1)

        right_paned = ttk.PanedWindow(right, orient=tk.VERTICAL)
        right_paned.pack(fill=tk.BOTH, expand=True)

        # Контейнер редактора: LabelFrame -> Canvas + Scrollbar -> inner Frame
        editor_frame = ttk.LabelFrame(right_paned, text="Редактор узла")
        right_paned.add(editor_frame, weight=3)

        # Обёртка: canvas + вертикальный скроллбар
        editor_wrap = ttk.Frame(editor_frame)
        editor_wrap.pack(fill=tk.BOTH, expand=True)

        self.editor_canvas = tk.Canvas(editor_wrap, highlightthickness=0)
        editor_scroll = ttk.Scrollbar(editor_wrap, orient=tk.VERTICAL,
                                      command=self.editor_canvas.yview)
        self.editor_canvas.configure(yscrollcommand=editor_scroll.set)

        self.editor_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        editor_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Внутренний фрейм — сюда пакуются NodeEditor'ы.
        self.editor_host = ttk.Frame(self.editor_canvas)
        self._editor_window_id = self.editor_canvas.create_window(
            (0, 0), window=self.editor_host, anchor="nw"
        )

        # Пересчёт scrollregion при изменении размеров inner frame.
        self.editor_host.bind(
            "<Configure>",
            lambda e: self.editor_canvas.configure(
                scrollregion=self.editor_canvas.bbox("all"))
        )
        # Растягиваем inner frame по ширине canvas, чтобы поля не сжимались.
        self.editor_canvas.bind(
            "<Configure>",
            lambda e: self.editor_canvas.itemconfigure(
                self._editor_window_id, width=e.width)
        )

        # Колесо мыши — только когда курсор над canvas.
        self.editor_canvas.bind("<Enter>", self._bind_editor_mousewheel)
        self.editor_canvas.bind("<Leave>", self._unbind_editor_mousewheel)

        # Предпросмотр JSON
        json_frame = ttk.LabelFrame(right_paned, text="Предпросмотр JSON")
        right_paned.add(json_frame, weight=1)
        self.json_text = tk.Text(json_frame, height=12, font=("Consolas", 9))
        self.json_text.pack(fill=tk.BOTH, expand=True, padx=3, pady=3)
        ttk.Button(json_frame, text="🔄 Обновить предпросмотр",
                   command=self._update_json_preview).pack(anchor="e", padx=3, pady=2)

    def _bind_editor_mousewheel(self, event=None):
        """Включает прокрутку колесом мыши, когда курсор над редактором."""
        self.editor_canvas.bind_all("<MouseWheel>", self._on_editor_mousewheel)

    def _unbind_editor_mousewheel(self, event=None):
        """Отключает прокрутку колесом, когда курсор ушёл из редактора."""
        self.editor_canvas.unbind_all("<MouseWheel>")

    def _on_editor_mousewheel(self, event):
        """Прокрутка canvas колесом мыши (Windows/macOS: event.delta)."""
        # На Windows delta = ±120 на «щелчок»; делим на 120.
        # На Linux может быть Button-4/5 — обрабатываем отдельно при желании.
        self.editor_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _on_nodes_mousewheel(self, event):
        """Прокрутка списка узлов колесом мыши."""
        self.nodes_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    # -------------------------------------------------------------------------
    # УЗЛЫ
    # -------------------------------------------------------------------------

    def _add_node(self):
        # Первый узел в пустом диалоге — всегда 'start'.
        if "start" not in self.node_editors:
            new_id = "start"
        else:
            base = "node"
            i = 1
            while f"{base}_{i}" in self.node_editors:
                i += 1
            new_id = f"{base}_{i}"
        ed = NodeEditor(self.editor_host,
                        on_change=self._update_json_preview,
                        on_remove=self._remove_node_by_editor,
                        on_id_change=self._on_node_id_changed)
        ed.set_data(new_id, {"text": "", "choices": []})
        self.node_editors[new_id] = ed
        self._refresh_nodes_list()
        self._select_node(new_id)

    def _open_node(self, node_id: str):
        """Открывает редактор узла. Вызывается из кнопки ✎ и двойного клика."""        
        if node_id not in self.node_editors:
            return
        # Если уже открыт этот же редактор — не перепаковываем.
        if self.current_editor is self.node_editors[node_id]:
            return
        self._show_node_editor(node_id)



    def _refresh_nodes_list(self):
        """
        Перестраивает список узлов слева.
        - 'start' — первым, зелёным.
        - Остальные — по алфавиту ID.
        - Узлы, где хотя бы один выбор ведёт в 'close', — красным.
        """
        for row in self.node_rows:
            row["frame"].destroy()
        self.node_rows.clear()

        # Сортируем: 'start' первым, остальные — по алфавиту.
        def sort_key(nid):
            return (0 if nid == "start" else 1, nid)

        for nid in sorted(self.node_editors.keys(), key=sort_key):
            ed = self.node_editors[nid]
            # Определяем, есть ли в узле close.
            _, node_data = ed.get_data()
            has_close = any(
                ch.get("next_node") == "close"
                for ch in node_data.get("choices", [])
            )

            row = ttk.Frame(self.nodes_list_host)
            row.pack(fill=tk.X, pady=1)

            btn = ttk.Button(row, text="✎", width=3,
                             command=lambda n=nid: self._open_node(n))
            btn.pack(side=tk.LEFT, padx=(0, 5))

            if nid == "start":
                color = "#2e7d32"      # зелёный
                font_style = ("Consolas", 10, "bold")
            elif has_close:
                color = "#c62828"      # красный
                font_style = ("Consolas", 10)
            else:
                color = "#000000"      # обычный
                font_style = ("Consolas", 10)

            label = tk.Label(row, text=nid, fg=color,
                             font=font_style, anchor="w")
            label.pack(side=tk.LEFT, fill=tk.X, expand=True)
            # Двойной клик по метке тоже открывает редактор.
            label.bind("<Double-Button-1>", lambda e, n=nid: self._open_node(n))

            self.node_rows.append({
                "id": nid, "frame": row, "btn": btn, "label": label,
                "base_color": color,
            })


    def _on_node_id_changed(self, ed):
        """
        Пользователь изменил ID узла в редакторе. Переносим ключ
        в self.node_editors (старый -> новый), чтобы список и JSON
        сразу отражали новое имя.
        """
        # Найти старый ключ для этого редактора.
        old_id = None
        for nid, editor in self.node_editors.items():
            if editor is ed:
                old_id = nid
                break
        if old_id is None:
            return
        new_id = ed.get_data()[0]  # текущее значение id_var
        if not new_id or new_id == old_id:
            return
        if new_id in self.node_editors:
            # Конфликт: такой ID уже есть. Откатывать не будем (пользователь
            # ещё печатает), но подсветим в статусе.
            self.status_var.set(f"⚠ ID '{new_id}' уже существует")
            return
        # Переносим ключ.
        self.node_editors[new_id] = self.node_editors.pop(old_id)
        if self.current_node_id == old_id:
            self.current_node_id = new_id
        self._refresh_nodes_list()
        self._select_node(new_id)
        self._update_json_preview()

    def _select_node(self, node_id: str):
        """Программно открывает редактор узла (вызывается после добавления)."""
        self._open_node(node_id)

    def _show_node_editor(self, node_id: str):
        """Показывает редактор узла в правой панели."""
        ed = self.node_editors.get(node_id)
        if ed is None:
            return
        # Скрываем все остальные, показываем нужный
        for e in self.node_editors.values():
            e.pack_forget()
        ed.pack(fill=tk.BOTH, expand=True)
        self.current_node_id = node_id
        self.current_editor = ed
        self._update_json_preview()
        self.status_var.set(f"Узел: {node_id}")

        # Подсветка активной строки: жирный, но с сохранением цвета.
        for row in self.node_rows:
            nid = row["id"]
            if nid == node_id:
                row["label"].configure(
                    font=("Consolas", 10, "bold"),
                    fg=row["base_color"])
            else:
                row["label"].configure(
                    font=("Consolas", 10),
                    fg=row["base_color"])

        # Сбросить прокрутку редактора в начало
        self.editor_canvas.yview_moveto(0)

    def _delete_selected_node(self):
        """
        Удаляет узел, который сейчас открыт в редакторе.
        (Кнопка «Удалить узел» под списком теперь удаляет ТЕКУЩИЙ узел.)
        """
        if self.current_node_id:
            self._remove_node(self.current_node_id)

    def _remove_node_by_editor(self, ed):
        for nid, editor in list(self.node_editors.items()):
            if editor is ed:
                self._remove_node(nid)
                return

    def _remove_node(self, node_id: str):
        if node_id in ("start",):
            if not messagebox.askyesno(
                "Удаление стартового узла",
                "Удалить узел 'start'? Диалог не сможет загрузиться без него."):
                return
        ed = self.node_editors.pop(node_id, None)
        if ed is not None:
            if ed is self.current_editor:
                ed.pack_forget()
                self.current_editor = None
                self.current_node_id = None
            ed.destroy()
        self._refresh_nodes_list()
        self._update_json_preview()

    # -------------------------------------------------------------------------
    # JSON
    # -------------------------------------------------------------------------

    def _collect_json(self) -> dict:
        result = {}
        for nid, ed in self.node_editors.items():
            node_id, node_data = ed.get_data()
            if not node_id:
                continue
            result[node_id] = node_data
        return result

    def _update_json_preview(self):
        if not hasattr(self, "json_text"):
            return
        try:
            data = self._collect_json()
            text = json.dumps(data, ensure_ascii=False, indent=2)
        except Exception as e:
            text = f"// Ошибка сборки JSON: {e}"
        self.json_text.delete("1.0", tk.END)
        self.json_text.insert("1.0", text)

    def _open_json(self):
        path = filedialog.askopenfilename(
            title="Открыть диалог",
            initialdir=os.path.join(PROJECT_ROOT, "data", "locations"),
            filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            messagebox.showerror("Ошибка чтения", f"Не удалось прочитать:\n{e}")
            return

        # Удалить старые
        for ed in list(self.node_editors.values()):
            ed.destroy()
        self.node_editors.clear()
        self.current_editor = None
        self.current_node_id = None

        # Создать новые
        for node_id, node_data in data.items():
            ed = NodeEditor(self.editor_host,
                            on_change=self._update_json_preview,
                            on_remove=self._remove_node_by_editor,
                            on_id_change=self._on_node_id_changed)
            ed.set_data(node_id, node_data)
            self.node_editors[node_id] = ed

        self._refresh_nodes_list()
        if self.node_editors:
            first_id = next(iter(self.node_editors))
            self._select_node(first_id)
        self.current_file_path = path
        self.status_var.set(f"Открыт: {path}")

    def _save_json(self):
        data = self._collect_json()
        if "start" not in data:
            messagebox.showwarning("Нет стартового узла",
                                   "Диалог должен содержать узел 'start'.")
            return
        path = self.current_file_path or filedialog.asksaveasfilename(
            title="Сохранить диалог",
            initialdir=os.path.join(PROJECT_ROOT, "data", "locations"),
            defaultextension=".json",
            filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            messagebox.showerror("Ошибка записи", f"Не удалось сохранить:\n{e}")
            return
        self.current_file_path = path
        self.status_var.set(f"Сохранено: {path}")

    def _new_dialog(self):
        for ed in list(self.node_editors.values()):
            ed.destroy()
        self.node_editors.clear()
        self.current_editor = None
        self.current_node_id = None
        self.current_file_path = None
        # Первый узел всегда 'start'.

        ed = NodeEditor(self.editor_host,
                        on_change=self._update_json_preview,
                        on_remove=self._remove_node_by_editor,
                        on_id_change=self._on_node_id_changed)
        ed.set_data("start", {"text": "", "choices": []})

        self.node_editors["start"] = ed
        self._refresh_nodes_list()
        self._select_node("start")
        self.status_var.set("Новый диалог")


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
    app = DialogueCreatorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()