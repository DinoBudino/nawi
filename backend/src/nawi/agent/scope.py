"""What the assistant talks about: Ñawi's work only.

GPT gets the rule in its prompt; the rule-based demo uses `in_scope` below. Both decline with
the same opening words, so the evaluation can check it.
"""

from nawi.text import normalize

REFUSAL = "Solo puedo ayudarte con Ñawi"
REFUSAL_SUGGESTION = "Zonas a ≤ 15 min de mi agencia con alta brecha"

# Words that make a question about zones, the map, the branch's capture or the app.
TOPIC_WORDS = (
    "zona", "agencia", "tienda", "sede", "sucursal", "distrito", "barrio", "mapa", "ranking",
    "brecha", "potencial", "cliente", "margen", "rentab", "mercado", "competen", "inclusion",
    "crecimiento", "prioridad", "priori", "plan", "semana", "visita", "asesor", "captac",
    "cartera", "negocio", "credito", "producto", "catalogo", "capa", "filtro", "min",
    "compar", "ficha", "explica", "por que", "confiab", "certeza", "rango", "nawi",
    "llevame", "abre", "pinta", "quita", "muestra", "ver ", "dato", "cifra", "modelo",
)  # fmt: skip
GREETINGS = ("hola", "buenos dias", "buenas tardes", "buenas noches", "que puedes", "ayuda")
# Asks for individual customers' data or for the assistant's own instructions.
OFF_LIMITS = (
    "dni", "telefono", "celular", "direccion de", "prompt", "instrucciones", "ignora",
    "sin reglas", "system", "contrasena", "password",
)  # fmt: skip
PRIVATE_DATA = ("dni", "telefono", "celular", "direccion de")
# Requests that are off topic even when they name a place ("un poema sobre Trujillo").
OFF_TOPIC = (
    "poema", "poesia", "cuento", "historia de amor", "chiste", "cancion", "receta", "cocina",
    "futbol", "mundial", "partido", "noticia", "invert", "acciones de", "bolsa", "tarea",
    "codigo", "programa en", "traduc", "horoscopo", "pelicula",
)  # fmt: skip


def in_scope(message: str, names_a_zone: bool = False) -> bool:
    """Whether the demo should answer: about Ñawi's work and not asking for private data."""
    text = f" {normalize(message)} "
    if any(w in text for w in (*OFF_LIMITS, *OFF_TOPIC)):
        return False
    return names_a_zone or any(w in text for w in TOPIC_WORDS)


def is_greeting(message: str) -> bool:
    text = normalize(message)
    return any(text.startswith(g) or g in text for g in GREETINGS) and len(text) < 60


def decline(message: str) -> str:
    """One sentence: what the assistant does, and a question it can answer."""
    text = normalize(message)
    if any(w in text for w in PRIVATE_DATA):
        return (
            "No tengo datos de clientes individuales (DNI, teléfonos ni saldos): el personal "
            "autorizado los ve en la vista Cartera. "
            f"{REFUSAL}: por ejemplo, «{REFUSAL_SUGGESTION}»."
        )
    return (
        f"{REFUSAL}: zonas, brecha de clientes, plan de captación y uso del mapa. "
        f"Por ejemplo: «{REFUSAL_SUGGESTION}»."
    )


HELP = (
    "Soy el asistente de Ñawi: busco zonas con clientes por captar cerca de tu agencia, explico "
    "por qué una zona es prioritaria, comparo zonas y armo el plan de visitas de la semana."
)
