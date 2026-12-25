"""Оцінка складу тіла за антропометричними формулами."""
from math import log10


def body_fat_percent(sex, height, neck, waist, hips):
    """Метод ВМС США (метрична версія). Повертає None, якщо даних недостатньо."""
    if sex == "male":
        if not (neck and waist) or waist <= neck:
            return None
        value = 495 / (1.0324 - 0.19077 * log10(waist - neck) + 0.15456 * log10(height)) - 450
    else:
        if not (neck and waist and hips) or waist + hips <= neck:
            return None
        value = 495 / (1.29579 - 0.35004 * log10(waist + hips - neck) + 0.22100 * log10(height)) - 450
    return value if 2 <= value <= 70 else None


def muscle_mass_kg(sex, age, height, weight):
    """Скелетна м'язова маса, формула Lee et al. (2000), без поправки на расу."""
    value = 0.244 * weight + 7.80 * height / 100 - 0.098 * age + 6.6 * (sex == "male") - 3.3
    return value if value > 0 else None


def composition(profile, m):
    result = {"fat_percent": None, "fat_mass_kg": None, "muscle_mass_kg": None}
    if not profile:
        return result
    fat = body_fat_percent(profile["sex"], profile["height_cm"], m["neck_cm"], m["waist_cm"], m["hips_cm"])
    muscle = muscle_mass_kg(profile["sex"], profile["age"], profile["height_cm"], m["weight_kg"])
    if fat is not None:
        result["fat_percent"] = round(fat, 1)
        result["fat_mass_kg"] = round(m["weight_kg"] * fat / 100, 1)
    if muscle is not None:
        result["muscle_mass_kg"] = round(muscle, 1)
    return result
