"""Caja Trujillo's credit products, by family. The synthetic portfolio draws from this list."""

PERSONAL = "Créditos personales"
BUSINESS = "Créditos para negocios"

PRODUCTS: dict[str, tuple[str, ...]] = {
    PERSONAL: (
        "Credijoya",
        "Crédito con garantía de depósito en efectivo",
        "Descuento por planilla",
        "Disfruta+",
        "Disfruta+ MYPE",
        "Emprende+",
        "Mejorando vidas",
    ),
    BUSINESS: (
        "+Negocios",
        "Agrícola Emprendedor",
        "Microemprendedor Caja Trujillo",
        "Pecuario Emprendedor",
        "Facilito",
        "Mi Local Comercial",
        "Mejorando vidas",
        "Empodérate Mujer",
    ),
}
