"""Caja Trujillo branches in Trujillo metropolitan area.

Source: the bank's public branch network page
(https://www.cajatrujillo.com.pe/canaleselectronicos_reddeagencias.html), where each branch
links to Google Maps; coordinates are the place pins of those links (December 2026).
They match the 16 offices that the SBS lists for Caja Trujillo in the province.

Pilot and control flags follow the application (pilot in 5 branches against 5 controls):
the pilot sits in the north (La Esperanza, El Porvenir, Alto Trujillo), the controls in
comparable central and southern branches. To be agreed with Caja Trujillo.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class BranchSeed:
    name: str
    address: str
    lat: float
    lng: float
    is_pilot: bool = False
    is_control: bool = False


TRUJILLO_BRANCHES: tuple[BranchSeed, ...] = (
    BranchSeed("Sede Institucional", "Jr. Pizarro 460", -8.1121228, -79.0280295),
    BranchSeed("Ag. España", "Av. España 2611", -8.1165954, -79.0290087, is_control=True),
    BranchSeed(
        "Ag. La Hermelinda", "Av. América Norte 1275", -8.0941075, -79.0240034, is_pilot=True
    ),
    BranchSeed("Ag. Óvalo Larco", "Av. América Sur 4144", -8.12269, -79.0396, is_control=True),
    BranchSeed("Ag. La Esperanza", "Av. Condorcanqui 1252", -8.081044, -79.0451552, is_pilot=True),
    BranchSeed("Ag. Av. Perú", "Av. Perú 346", -8.1055898, -79.0203361, is_control=True),
    BranchSeed(
        "Ag. El Porvenir", "Jr. Micaela Bastidas 1253", -8.0852714, -79.0025132, is_pilot=True
    ),
    BranchSeed("Ag. Mercado Zonal Palermo", "Calle Sinchi Roca", -8.111411, -79.0207675),
    BranchSeed("Ag. Laredo", "Calle La Merced 302", -8.0889471, -78.9600901),
    BranchSeed(
        "Ag. Alto Trujillo",
        "Prolong. Av. 12 de Noviembre Mz. Q Lt. 25",
        -8.0686552,
        -79.0217393,
        is_pilot=True,
    ),
    BranchSeed(
        "Ag. Capricornio",
        "Av. José Gabriel Condorcanqui 2115",
        -8.070413,
        -79.049994,
        is_pilot=True,
    ),
    BranchSeed("Ag. El Milagro", "Av. Miguel Grau 815", -8.024088, -79.064645),
    BranchSeed("Ag. Av. Vallejo", "Av. César Vallejo 264", -8.1114152, -79.0184144),
    BranchSeed("Ag. La Noria", "Av. América Sur 454", -8.1041568, -79.0106581, is_control=True),
    BranchSeed("Ag. Mall Plaza Trujillo", "Av. América Oeste 750", -8.10198, -79.048286),
    BranchSeed(
        "Ag. Húsares de Junín", "Av. Húsares de Junín 1270", -8.127934, -79.0367083, is_control=True
    ),
)
