"""Données de départ partagées par init_db.py et migrations/migrer_v3.py (fichier sans effet quand on l'importe)."""

# Les 5 livreurs (fictifs) : nom, téléphone, véhicule, zones d'intervention, position connue, disponible
LIVREURS = [
    ("Moussa Diop", "+221 77 000 00 01", "Moto", "Plateau,Médina,Fann – Point E", "Plateau", True),
    ("Ibrahima Fall", "+221 77 000 00 02", "Moto", "Mermoz,Ouakam,Almadies", "Ouakam", True),
    ("Awa Ndiaye", "+221 77 000 00 03", "Moto", "Sicap Liberté,HLM,Grand Yoff", "HLM", True),
    ("Cheikh Sarr", "+221 77 000 00 04", "Moto", "Parcelles Assainies,Yoff,Grand Yoff", "Parcelles Assainies", True),
    ("Mamadou Ba", "+221 77 000 00 05", "Moto", "Pikine,Guédiawaye,Parcelles Assainies", "Pikine", False),
]

# La carte de départ : nom, prix, description, image, note, remise, catégorie
PLATS = [
    ("Thiéboudienne", 2500,
     "Le plat national : riz rouge parfumé, poisson farci au persil, légumes fondants et sauce tomate.",
     None, 4.9, 0, "plat"),
    ("Yassa poulet", 2000,
     "Poulet mariné au citron et à la moutarde, confit d'oignons, olives et piment doux.",
     None, 4.7, 10, "plat"),
    ("Mafé", 2000,
     "Viande mijotée dans une sauce onctueuse à la pâte d'arachide, servie avec du riz blanc.",
     None, 4.6, 0, "plat"),
    ("Thiou boulettes", 1500,
     "Boulettes de poisson dans une sauce tomate aux légumes, servies avec du riz.",
     None, 4.4, 20, "plat"),
]

# Boissons et desserts maison (ajoutés aussi à une base existante par mettre_a_jour_db.py)
BOISSONS_ET_DESSERTS = [
    ("Bissap", 500, "Jus de fleurs d'hibiscus à la menthe, bien frais (50 cl).", None, 4.8, 0, "boisson"),
    ("Bouye", 700, "Jus onctueux de pain de singe, le fruit du baobab (50 cl).", None, 4.7, 0, "boisson"),
    ("Gingembre", 500, "Jus de gingembre pressé, citron et ananas : ça pique juste ce qu'il faut (50 cl).", None, 4.6, 0, "boisson"),
    ("Thiakry", 1000, "Semoule de mil au lait caillé sucré, vanille et muscade.", None, 4.7, 0, "dessert"),
    ("Ngalakh", 1000, "Dessert de mil à la pâte d'arachide et au pain de singe, la douceur des fêtes.", None, 4.5, 0, "dessert"),
]
