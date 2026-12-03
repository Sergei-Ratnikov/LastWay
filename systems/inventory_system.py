# systems/inventory_system.py
'''
СИСТЕМА ИНВЕНТАРЯ
Единая точка правил и действий: взять, выбросить, надеть, снять,
использовать, переложить в источник. UI и GameEngine зовут только
методы этого класса. Inventory — «склад фактов», без правил.

ПРАВИЛА ХРАНЕНИЯ (зафиксированы):
  АРХИВ (storage_type=archive): document, key.
      - Безлимит. Не группируются: каждый экземпляр — отдельная запись.
      - «Группируются между собой» = лежат в одной секции, не более.
  ЛАРЕЦ (storage_type=casket): jewelry, valuable, quest.
      - Безлимит. Не группируются.
  ПОКЛАЖА (storage_type=burden): clothing, weapon, consumable,
  ingredient, tool.
      - Ровно 10 ячеек, жёстко. Каждое добавление проверяет свободные.
      - clothing: суммарно (поклажа + Paper Doll) <= 2, не стакается.
      - weapon:   суммарно (поклажа + Paper Doll) <= 2, не стакается.
      - consumable, ingredient: стакаются по id, БЕЗ лимита на размер
        стака. Один стак = одна ячейка (независимо от количества).
      - tool: одна ячейка на предмет.
      - Ячейка: не-стак = 1; стак = 1.
      - Нет места -> отказ целиком, сообщение «Нет места».
        Частичного взятия нет.
'''

from objects.item import Item, ItemCategory, PaperDollSlot, GenderRestriction
from logger import log


# Категории, которые лежат в поклаже (для удобства проверок)
BURDEN_CATEGORIES = {
    ItemCategory.CLOTHING,
    ItemCategory.WEAPON,
    ItemCategory.CONSUMABLE,
    ItemCategory.INGREDIENT,
    ItemCategory.TOOL,
}

# Категории, которые стакаются по id (один стак = одна ячейка)
STACKABLE_CATEGORIES = {
    ItemCategory.CONSUMABLE,
    ItemCategory.INGREDIENT,
}

# Жёсткий лимит ячеек поклажи
BURDEN_MAX_CELLS = 10

# Лимит на clothing/weapon суммарно (поклажа + Paper Doll)
GEAR_LIMIT = 2


class InventorySystem:
    """Механика инвентаря. Живёт в GameEngine всё время."""

    def __init__(self, engine):
        self.engine = engine

    # -------------------------------------------------------------------------
    # ВНУТРЕННИЕ ХЕЛПЕРЫ
    # -------------------------------------------------------------------------

    def _inv(self):
        """
        Инвентарь актора. Раньше был единый game_state.inventory,
        теперь — у каждого Person свой. InventorySystem работает
        с инвентарём игрока по умолчанию (для UI), но методы можно
        вызывать и для NPC, передав его инвентарь.
        """
        return self.engine.game_state.player.inventory

    def _actor(self):
        return self.engine.game_state.player

    def _remove_from_source(self, item, source, source_type):
        """
        Удаляет предмет из источника.
        - container: source.remove_item(item)
        - drop:      source.take_item(item)
        - npc:       source.inventory.remove_item(item)
        """
        if source_type == "npc":
            source.inventory.remove_item(item)
        elif source_type == "container":
            source.remove_item(item)
        else:  # drop
            source.take_item(item)

    def _add_to_source(self, item, source, source_type):
        """
        Кладёт предмет в источник.
        - container: source.add_item(item)
        - drop:      source.add_item(item)
        - npc:       source.inventory.add_item(item)
        """
        if source_type == "npc":
            source.inventory.add_item(item)
        else:
            source.add_item(item)

    def _count_by_category(self, category: ItemCategory) -> int:
        """Считает предметы категории в инвентаре + экипировке."""
        inv = self._inv()
        n = sum(1 for it in inv.items if it.category == category)
        n += sum(1 for it in inv.equipped.values() if it.category == category)
        return n

    def _burden_cells_used(self) -> int:
        """
        Сколько ячеек поклажи занято.
        Стак (consumable/ingredient) = 1 ячейка, независимо от quantity.
        Остальное = 1 ячейка на предмет.
        """
        inv = self._inv()
        cells = 0
        for it in inv.items:
            if it.storage_type.value != "burden":
                continue
            cells += 1  # и стак, и одиночный предмет = 1 ячейка
        return cells

    # -------------------------------------------------------------------------
    # ПРОВЕРКА «ПОМЕСТИТСЯ ЛИ» (единая точка)
    # -------------------------------------------------------------------------

    def can_pick_up(self, item: Item) -> tuple[bool, str]:
        """
        Можно ли положить item в инвентарь с учётом правил хранения.
        Возвращает (ok, reason). reason — пустая строка при ok.
        """
        inv = self._inv()

        # Архив и Ларец — безлимит
        if item.storage_type.value in ("archive", "casket"):
            return True, ""

        # Поклажа
        if item.category == ItemCategory.CLOTHING:
            if self._count_by_category(ItemCategory.CLOTHING) >= GEAR_LIMIT:
                return False, "Лимит одежды (2)"
            if self._burden_cells_used() >= BURDEN_MAX_CELLS:
                return False, "Нет места"
            return True, ""

        if item.category == ItemCategory.WEAPON:
            if self._count_by_category(ItemCategory.WEAPON) >= GEAR_LIMIT:
                return False, "Лимит оружия (2)"
            if self._burden_cells_used() >= BURDEN_MAX_CELLS:
                return False, "Нет места"
            return True, ""

        if item.category in STACKABLE_CATEGORIES:
            # Если есть стак того же id — место не нужно (объединим)
            for it in inv.items:
                if it.id == item.id and it.storage_type.value == "burden":
                    return True, ""
            # Иначе нужна свободная ячейка
            if self._burden_cells_used() >= BURDEN_MAX_CELLS:
                return False, "Нет места"
            return True, ""

        # tool и прочее в поклаже — одна ячейка
        if self._burden_cells_used() >= BURDEN_MAX_CELLS:
            return False, "Нет места"
        return True, ""

    # -------------------------------------------------------------------------
    # ВЗЯТЬ ИЗ ИСТОЧНИКА (контейнер / дроп)
    # -------------------------------------------------------------------------

    def pick_up_from_source(self, item: Item, source, source_type: str, actor) -> tuple[int, str]:
        """
        Берёт предмет из контейнера/дропа целиком.
        Стаки consumable/ingredient объединяются по id без лимита:
        n в инвентаре + m в источнике -> n+m в инвентаре.
        Возвращает (сколько взято, сообщение).
        """
        inv = self._inv()

        ok, reason = self.can_pick_up(item)
        if not ok:
            return 0, reason

        # Стаки: ищем существующий стак того же id в поклаже
        if item.category in STACKABLE_CATEGORIES:
            for existing in inv.items:
                if existing.id == item.id and existing.storage_type.value == "burden":
                    existing.quantity += item.quantity
                    self._remove_from_source(item, source, source_type)
                    total = existing.quantity
                    log.info(f"ИНВЕНТАРЬ: стак {item.name} -> {total} (из {source_type})")
                    return item.quantity, f"Взято: {item.name} (x{item.quantity})"

        inv.add_item(item)
        self._remove_from_source(item, source, source_type)

        log.info(f"ИНВЕНТАРЬ: взято {item.name} из {source_type}")
        return item.quantity, f"Взято: {item.name}" + (f" (x{item.quantity})" if item.quantity > 1 else "")

    # -------------------------------------------------------------------------
    # ПЕРЕЛОЖИТЬ В ИСТОЧНИК (инвентарь -> контейнер/дроп)
    # -------------------------------------------------------------------------
    def transfer_to_source(self, item: Item, source, source_type: str, actor) -> tuple[bool, str]:
        inv = self._inv()

        if item.category == ItemCategory.QUEST:
            log.info(f"ИНВЕНТАРЬ: отказ в переносе квестового {item.name} в {source_type}")
            return False, "Этот предмет слишком важен, чтобы оставлять его здесь"

        removed = inv.remove_item(item)
        if not removed:
            return False, "Предмет не найден в инвентаре"
        self._add_to_source(item, source, source_type)
        return True, f"Положено: {item.name}"

    # -------------------------------------------------------------------------
    # ВЫБРОСИТЬ
    # -------------------------------------------------------------------------

    def drop_item(self, item: Item, actor) -> tuple[bool, str, object | None]:
        """
        Выбрасывает предмет под ноги. Возвращает (ok, msg, drop).
        drop — дроп, в который положен предмет (для авто-перехода UI в exchange).
        Квестовые не выбрасываются.
        """
        inv = self._inv()

        if item.category == ItemCategory.QUEST:
            log.info(f"ИНВЕНТАРЬ: отказ в выбросе квестового {item.name}")
            return False, "Этот предмет слишком важен", None

        for slot, eq in list(inv.equipped.items()):
            if eq is item:
                inv.unequip(slot)
                break

        if item not in inv.items:
            return False, "Предмет не найден", None
        inv.remove_item(item)

        self.engine.current_map.add_or_update_drop(actor.x, actor.y, item)
        drop = self.engine.current_map.get_drop_at(actor.x, actor.y)
        log.info(f"ИНВЕНТАРЬ: выброшено {item.name} на ({actor.x},{actor.y})")
        return True, f"Выброшено: {item.name}", drop

    # -------------------------------------------------------------------------
    # ЭКИПИРОВКА
    # -------------------------------------------------------------------------

    def can_equip(self, item: Item, actor) -> tuple[bool, str]:
        """Проверки перед надеванием: equippable, slot, пол, требования."""
        if not item.equippable:
            return False, "Этот предмет нельзя надеть"
        if getattr(item, 'slot', None) is None:
            return False, "У предмета не указан слот"

        if item.gender_restrict != GenderRestriction.ANY:
            if getattr(actor, 'gender', 'any') != item.gender_restrict.value:
                return False, "Не подходит по полу"

        req = getattr(item, 'requirements', {}) or {}
        if "class" in req:
            allowed = req["class"]
            if isinstance(allowed, str):
                allowed = [allowed]
            if getattr(actor, 'player_class', None) not in allowed:
                return False, "Не подходит по классу"

        return True, ""

    def equip_item(self, item: Item, actor) -> tuple[bool, str]:
        ok, reason = self.can_equip(item, actor)
        if not ok:
            return False, reason
        if self._inv().equip(item):
            return True, f"Надето: {item.name}"
        return False, "Не удалось надеть"

    def unequip_item(self, slot: PaperDollSlot, actor) -> tuple[bool, str]:
        """
        Снимает предмет в поклажу. Если поклажа заполнена (10 ячеек)
        и снимаемый предмет — clothing/weapon/tool, нужна свободная ячейка.
        Лимит 2 на clothing/weapon при снятии не нарушается: предмет
        возвращается туда, откуда был взят.
        """
        inv = self._inv()
        item = inv.get_equipped(slot)
        if item is None:
            return False, "Слот пуст"

        # Снятие занимает ячейку поклажи (clothing/weapon/tool — не стаки)
        if item.category in (ItemCategory.CLOTHING, ItemCategory.WEAPON, ItemCategory.TOOL):
            if self._burden_cells_used() >= BURDEN_MAX_CELLS:
                return False, "Нет места (поклажа заполнена)"

        inv.unequip(slot)
        return True, f"Снято: {item.name}"

    # -------------------------------------------------------------------------
    # ИСПОЛЬЗОВАТЬ
    # -------------------------------------------------------------------------

    def use_item(self, item: Item, actor) -> tuple[bool, str]:
        """Диспетчеризация по категории. Документ — viewer, расходник — effects."""
        inv = self._inv()

        if item.category == ItemCategory.DOCUMENT:
            ok = item.use(actor, self.engine)
            return ok, ""

        if item.category == ItemCategory.CONSUMABLE:
            ok = item.use(actor, self.engine)
            if ok and item.quantity <= 0:
                inv.remove_item(item)
            return ok, f"Использовано: {item.name}"

        item.use(actor, self.engine)
        return True, f"Использование {item.name} (скоро)"