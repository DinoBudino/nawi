"""Common Peruvian given names and surnames, combined at random (never a real person)."""

import numpy as np

FIRST = (
    "María", "Rosa", "Carmen", "Ana", "Juana", "Luz", "Elena", "Gloria", "Patricia", "Milagros",
    "Yolanda", "Teresa", "Flor", "Sonia", "Lucía", "Diana", "Karina", "Silvia", "Norma", "Pilar",
    "José", "Luis", "Carlos", "Juan", "Jorge", "Víctor", "César", "Miguel", "Pedro", "Manuel",
    "Raúl", "Julio", "Óscar", "Walter", "Hugo", "Segundo", "Wilmer", "Edwin", "Fernando", "Iván",
)  # fmt: skip
SURNAMES = (
    "Rodríguez", "Sánchez", "Vásquez", "Castillo", "Mendoza", "Rojas", "Gutiérrez", "Chávez",
    "Ramírez", "Torres", "Díaz", "Flores", "Cruz", "Alvarado", "Reyes", "Paredes", "Zavaleta",
    "Rebaza", "Polo", "Lozada", "Benites", "Otiniano", "Ávalos", "Cabrera", "Gamboa", "Valverde",
    "Burgos", "Miñano", "Lezcano", "Asmat", "Bocanegra", "Carranza", "Esquivel", "Llontop",
)  # fmt: skip


def full_name(rng: np.random.Generator) -> str:
    first = rng.choice(FIRST)
    return f"{first} {rng.choice(SURNAMES)} {rng.choice(SURNAMES)}"


def unique_digits(rng: np.random.Generator, n: int, length: int, taken: set[str]) -> list[str]:
    """n distinct random digit strings, none already in `taken` (which is updated)."""
    out: list[str] = []
    low, high = 10 ** (length - 1), 10**length
    while len(out) < n:
        value = str(int(rng.integers(low, high)))
        if value not in taken:
            taken.add(value)
            out.append(value)
    return out


def phone(rng: np.random.Generator) -> str:
    digits = str(int(rng.integers(10**7, 10**8))).zfill(8)
    return f"9{digits[:2]} {digits[2:5]} {digits[5:]}"
