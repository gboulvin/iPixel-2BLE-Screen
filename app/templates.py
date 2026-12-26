"""Modèles prêts à l'emploi : nom -> (titre, catégorie, options de compose)."""

TEMPLATES = {
    # Messages
    "bienvenue": ("Bienvenue", "Messages", dict(text="Bienvenue !", fill="rainbow", effect="wave")),
    "bonjour": ("Bonjour", "Messages", dict(text="☀️ Bonjour", fill="gradient", colors=["#ffe040", "#ff6000"])),
    "bonne-nuit": ("Bonne nuit", "Messages", dict(text="🌙 Bonne nuit", color="#a0b8ff", scene="stars")),
    "merci": ("Merci", "Messages", dict(text="❤️ Merci !", fill="letters")),
    "bravo": ("Bravo", "Messages", dict(text="🏆 Bravo !", color="#ffd020", scene="confetti")),
    # Panneaux
    "ouvert": ("Ouvert", "Panneaux", dict(text="Ouvert", color="#30ff50", border="chase", border_color="#30ff50")),
    "ferme": ("Fermé", "Panneaux", dict(text="Fermé", color="#ff3030", border="solid", border_color="#ff3030")),
    "promo": ("Promo", "Panneaux", dict(text="🔥 PROMO", fill="gradient", colors=["#ffe000", "#ff2000"], effect="blink", border="rainbow")),
    "pause": ("Pause café", "Panneaux", dict(text="☕ Pause café, retour dans 10 min", color="#ffc080", mode="scroll")),
    "reunion": ("En réunion", "Panneaux", dict(text="📅 Réunion", color="#ffa020", border="solid", border_color="#ff6000")),
    "silence": ("Ne pas déranger", "Panneaux", dict(text="⛔ Ne pas déranger", color="#ff4040", mode="scroll")),
    "on-air": ("On air", "Panneaux", dict(text="🎙️ ON AIR", color="#ff2020", effect="breathe", border="solid", border_color="#ff2020")),
    "attention": ("Attention", "Panneaux", dict(text="⚠️ Attention", color="#ffd000", effect="blink")),
    # Maison
    "sonnette": ("Sonnette", "Maison", dict(text="🔔 On sonne !", color="#ffe060", effect="blink", border="chase", border_color="#ffe060")),
    "courrier": ("Courrier", "Maison", dict(text="📬 Courrier", color="#60c0ff")),
    "colis": ("Colis", "Maison", dict(text="📦 Colis livré", color="#ffb060")),
    "poubelles": ("Poubelles", "Maison", dict(text="🗑️ Sortir les poubelles", color="#60ff80", mode="scroll")),
    "lessive": ("Lessive", "Maison", dict(text="🧺 Lessive finie", color="#80d0ff")),
    "a-table": ("À table", "Maison", dict(text="🍽️ À table !", fill="letters", effect="wave")),
    # Météo
    "soleil": ("Soleil", "Météo", dict(text="☀️ Soleil", color="#ffd030")),
    "pluie": ("Pluie", "Météo", dict(text="☔ Pluie", color="#80c0ff", scene="rain")),
    "neige": ("Neige", "Météo", dict(text="⛄ Neige", scene="snow")),
    "canicule": ("Canicule", "Météo", dict(text="🥵 Canicule", color="#ffe040", scene="fire")),
    # Fêtes
    "anniversaire": ("Anniversaire", "Fêtes", dict(text="🎂 Joyeux anniversaire ! 🎉", fill="letters", mode="scroll", scene="confetti")),
    "noel": ("Noël", "Fêtes", dict(text="🎄 Joyeux Noël 🎅", fill="letters", colors=["#ff3030", "#30ff50"], mode="scroll", scene="snow")),
    "nouvel-an": ("Nouvel an", "Fêtes", dict(text="🥂 Bonne année !", color="#ffe060", mode="scroll", scene="fireworks")),
    "halloween": ("Halloween", "Fêtes", dict(text="🎃 BOUH ! 👻", color="#ff8000", scene="fire")),
    "saint-valentin": ("Saint-Valentin", "Fêtes", dict(text="💖 Je t'aime 💖", fill="gradient", colors=["#ff2060", "#ffa0c0"], effect="breathe")),
    # Ambiances, sans texte
    "feu": ("Feu", "Ambiances", dict(scene="fire")),
    "matrix": ("Matrix", "Ambiances", dict(scene="matrix")),
    "plasma": ("Plasma", "Ambiances", dict(scene="plasma")),
    "arc-en-ciel": ("Arc-en-ciel", "Ambiances", dict(scene="rainbow")),
    "etoiles": ("Étoiles", "Ambiances", dict(scene="stars")),
    "feux-artifice": ("Feux d'artifice", "Ambiances", dict(scene="fireworks")),
    "confettis": ("Confettis", "Ambiances", dict(scene="confetti")),
}
