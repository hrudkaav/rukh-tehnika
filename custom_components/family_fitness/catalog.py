"""Shared server-authoritative catalog and scene anchors."""

ROOM_NAMES = [
    ("sofa_cream", "Кремовий диван", "sofa", 0, 1),
    ("sofa_lavender", "Лавандовий диван", "sofa", 80, 1),
    ("sofa_apricot", "Абрикосовий диван", "sofa", 100, 2),
    ("sofa_sage", "Шавлієвий диван", "sofa", 120, 3),
    ("rug_woven", "Плетений килим", "rug", 0, 1),
    ("rug_lavender", "Лавандовий килим", "rug", 40, 1),
    ("rug_gold", "Килим переможця", "rug", 100, 3),
    ("mat_mint", "М’ятний килимок", "rug", 30, 1),
    ("lamp", "Теплий торшер", "tall", 0, 1),
    ("monstera", "Монстера", "tall", 30, 1),
    ("table", "Столик для затишку", "table", 60, 1),
    ("bookcase", "Книжкова шафа", "tall", 100, 2),
    ("trophy", "Полиця чемпіона", "wall", 100, 3),
    ("painting", "Гори на світанку", "wall", 40, 1),
    ("flowers", "Квітучий настрій", "small", 20, 1),
    ("dumbbells", "Спортивний набір", "small", 50, 2),
]
ISLAND_NAMES = [
    ("tree", "Зелене дерево", "tree", 0, 1),
    ("cherry", "Квітуча сакура", "tree", 100, 2),
    ("bench", "Садова лавка", "garden", 80, 1),
    ("lantern", "Вечірній ліхтар", "garden", 30, 1),
    ("flowerbed", "Квіткова клумба", "garden", 40, 1),
    ("planter", "Маленький город", "garden", 60, 2),
    ("arch", "Святкова арка", "large", 150, 3),
    ("gym", "Власний спортмайданчик", "large", 180, 4),
]
CATALOG = {
    item_id: {"id": item_id, "name": name, "kind": kind, "price": price,
              "level": level, "scene": scene, "sprite": i,
              "sheet": f"{scene}-items.png", "cols": 4, "rows": rows}
    for scene, rows, items in [("room", 4, ROOM_NAMES), ("island", 2, ISLAND_NAMES)]
    for i, (item_id, name, kind, price, level) in enumerate(items)
}
PET_NAMES = [
    ("pet_cat", "Рудий котик", 0, 1),
    ("pet_dog", "Вірний песик", 30, 1),
    ("pet_rabbit", "Пухнастий кролик", 20, 1),
    ("pet_budgie", "Веселий папужка", 40, 1),
    ("pet_fox", "Лісове лисеня", 80, 2),
    ("pet_hamster", "Маленький хом’ячок", 20, 1),
]
CATALOG.update({
    item_id: {"id": item_id, "name": name, "kind": "pet", "price": price,
              "level": level, "scene": "both", "sprite": i,
              "sheet": "pets.png", "cols": 3, "rows": 2}
    for i, (item_id, name, price, level) in enumerate(PET_NAMES)
})
# Percentage coordinates, bottom-centered; layer is painter's order.
SLOTS = {
    "room": {
        "pet": {"label": "Тваринка", "kinds": ["pet"], "x": 66, "y": 86, "w": 17, "layer": 9},
        "sofa": {"label": "Диван", "kinds": ["sofa"], "x": 30, "y": 75, "w": 32, "layer": 4},
        "rug": {"label": "Килим", "kinds": ["rug"], "x": 51, "y": 84, "w": 34, "layer": 1},
        "left": {"label": "Лівий кут", "kinds": ["tall"], "x": 15, "y": 73, "w": 17, "layer": 3},
        "right": {"label": "Правий кут", "kinds": ["tall"], "x": 79, "y": 70, "w": 21, "layer": 3},
        "table": {"label": "Столик", "kinds": ["table"], "x": 44, "y": 82, "w": 23, "layer": 6},
        "wall": {"label": "Стіна", "kinds": ["wall"], "x": 65, "y": 45, "w": 18, "layer": 2},
        "decor": {"label": "Прикраса", "kinds": ["small"], "x": 79, "y": 82, "w": 13, "layer": 7},
        "extra": {"label": "Другий декор", "kinds": ["small"], "x": 26, "y": 87, "w": 12, "layer": 8},
    },
    "island": {
        "pet": {"label": "Тваринка надворі", "kinds": ["pet"], "x": 67, "y": 77, "w": 15, "layer": 9},
        "tree": {"label": "Дерево", "kinds": ["tree"], "x": 19, "y": 57, "w": 24, "layer": 2},
        "tree2": {"label": "Друге дерево", "kinds": ["tree"], "x": 80, "y": 55, "w": 22, "layer": 2},
        "garden": {"label": "Сад", "kinds": ["garden"], "x": 25, "y": 76, "w": 21, "layer": 5},
        "garden2": {"label": "Двір", "kinds": ["garden"], "x": 72, "y": 75, "w": 20, "layer": 5},
        "light": {"label": "Біля будинку", "kinds": ["garden"], "x": 62, "y": 64, "w": 15, "layer": 4},
        "large": {"label": "Майданчик", "kinds": ["large"], "x": 47, "y": 83, "w": 27, "layer": 6},
    },
}
STARTER_ITEMS = [k for k, v in CATALOG.items() if v["price"] == 0]


def starter_layout():
    return {"room": {"sofa": "sofa_cream", "rug": "rug_woven", "left": "lamp"},
            "island": {"tree": "tree"}}
