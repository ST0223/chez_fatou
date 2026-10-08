"""Données de départ partagées par init_db.py et migrations/migrer_v3.py (fichier sans effet quand on l'importe)."""

# Les 5 livreurs (fictifs) : nom, téléphone, véhicule, zones d'intervention, position connue, disponible
LIVREURS = [
    ("Moussa Diop", "+221 77 000 00 01", "Moto", "Plateau,Médina,Fann – Point E", "Plateau", True),
    ("Ibrahima Fall", "+221 77 000 00 02", "Moto", "Mermoz,Ouakam,Almadies", "Ouakam", True),
    ("Awa Ndiaye", "+221 77 000 00 03", "Moto", "Sicap Liberté,HLM,Grand Yoff", "HLM", True),
    ("Cheikh Sarr", "+221 77 000 00 04", "Moto", "Parcelles Assainies,Yoff,Grand Yoff", "Parcelles Assainies", True),
    ("Mamadou Ba", "+221 77 000 00 05", "Moto", "Pikine,Guédiawaye,Parcelles Assainies", "Pikine", False),
]
