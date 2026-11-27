"""
Productos sugeridos según el tipo de evento y la cantidad de invitados.

Cada evento define qué productos (por código) lleva y cómo se calcula la cantidad:
- ("persona", f): f unidades por invitado, redondeando hacia arriba.
- ("cada", n):    1 unidad cada n invitados, redondeando hacia arriba (mesas, manteles, jarros).
- ("fijo", n):    n unidades sin importar la cantidad de invitados.

Los productos se agregan aunque no haya stock suficiente: el panel avisa cuántos faltan y
permite cambiarlos. La reserva no se puede confirmar mientras falten unidades.
"""
import math

from Inventario.models import Articulo, DetalleServicio

UNO = ("persona", 1)

# "Otro" no tiene kit: no se puede saber qué necesita.
KITS = {
    "Desayuno": {
        "vaj-005": UNO,              # taza
        "vaj-002": UNO,              # plato pequeño
        "cub-004": UNO,              # cucharita
        "cris-005": UNO,             # vaso de jugo
        "cris-006": ("cada", 10),    # jarro
        "man-004": UNO,              # servilleta
        "mes-003": ("cada", 5),      # mesa de 5
        "man-002": ("cada", 5),      # mantel rectangular
        "sil-001": UNO,
        "equ-005": ("cada", 25),     # termo de café
    },
    "Cumpleaños": {
        "vaj-001": UNO,
        "vaj-002": UNO,
        "cub-001": UNO,
        "cris-005": UNO,
        "cris-006": ("cada", 10),
        "man-004": UNO,
        "mes-001": ("cada", 10),
        "man-001": ("cada", 10),
        "sil-001": UNO,
    },
    "Matrimonio": {
        "vaj-004": UNO,
        "vaj-001": UNO,
        "vaj-002": UNO,
        "cub-001": UNO,
        "cris-001": UNO,
        "cris-002": UNO,
        "cris-003": ("persona", 1.05),
        "cris-005": UNO,
        "man-004": UNO,
        "mes-001": ("cada", 10),
        "man-001": ("cada", 10),
        "sil-001": UNO,
        "dec-001": ("cada", 10),     # centro de mesa
        "equ-002": ("fijo", 1),
        "equ-003": ("fijo", 1),
    },
    "Cena / Banquete": {
        "vaj-004": UNO,
        "vaj-001": UNO,
        "vaj-002": UNO,
        "cub-001": UNO,
        "cris-001": UNO,
        "cris-002": UNO,
        "cris-005": UNO,
        "man-004": UNO,
        "mes-002": ("cada", 10),
        "man-002": ("cada", 10),
        "sil-002": UNO,
        "dec-001": ("cada", 10),
    },
    "Evento empresarial": {
        "vaj-005": UNO,
        "vaj-002": UNO,
        "cub-004": UNO,
        "cris-005": UNO,
        "man-004": UNO,
        "mes-002": ("cada", 10),
        "man-002": ("cada", 10),
        "sil-001": UNO,
        "equ-005": ("cada", 25),
        "equ-003": ("fijo", 1),
    },
    "Evento familiar": {
        "vaj-001": UNO,
        "vaj-002": UNO,
        "cub-001": UNO,
        "cris-005": UNO,
        "cris-006": ("cada", 10),
        "man-004": UNO,
        "mes-001": ("cada", 10),
        "man-001": ("cada", 10),
        "sil-001": UNO,
    },
    "Celebración": {
        "cris-003": UNO,
        "cris-004": UNO,
        "vaj-002": UNO,
        "man-004": UNO,
        "equ-006": ("cada", 10),     # bandeja de servicio
        "mes-001": ("cada", 10),
        "man-001": ("cada", 10),
        "sil-001": ("persona", 0.5),
        "equ-004": ("fijo", 1),
        "equ-002": ("fijo", 1),
    },
}

# Si el cliente pide una categoría que el kit de su evento no incluye, se sugiere esto.
EXTRAS_POR_CATEGORIA = {
    "carpas-exteriores": {"car-001": ("cada", 80)},
    "equipamiento": {"equ-002": ("fijo", 1)},
    "decoracion": {"dec-001": ("cada", 10)},
}


def cantidad_sugerida(regla, invitados):
    tipo, valor = regla
    if invitados < 1:
        return 0
    if tipo == "persona":
        return math.ceil(round(invitados * valor, 6))
    if tipo == "cada":
        return math.ceil(invitados / valor)
    return valor


def reglas_del_servicio(servicio):
    """
    Código → regla para este servicio. Si el cliente eligió categorías, se respetan;
    si no las eligió o aún no está seguro/a, se usa el kit completo del evento.
    """
    kit = KITS.get(servicio.tipo_servicio)
    if kit is None:
        return {}, set()
    categorias = set()
    if not servicio.categorias_por_definir:
        categorias = set(servicio.categorias_solicitadas.values_list("nombre", flat=True))
    return dict(kit), categorias


def agregar_sugeridos(servicio):
    """
    Agrega al servicio los productos sugeridos que aún no tenga. Devuelve la lista de detalles creados.
    No revisa stock a propósito: los faltantes se muestran en la cotización.
    """
    reglas, categorias = reglas_del_servicio(servicio)
    invitados = servicio.cantidad_personas or 0
    if not reglas or invitados < 1:
        return []

    extras = {}
    for nombre in categorias:
        extras.update(EXTRAS_POR_CATEGORIA.get(nombre, {}))

    articulos = {
        a.codigo: a
        for a in Articulo.objects.select_related("categoria").filter(
            negocio=servicio.negocio, activo=True, categoria__activo=True,
            codigo__in=[*reglas, *extras],
        )
    }
    if categorias:
        elegidas = {c: r for c, r in reglas.items()
                    if c in articulos and articulos[c].categoria.nombre in categorias}
        cubiertas = {articulos[c].categoria.nombre for c in elegidas}
        for codigo, regla in extras.items():
            if codigo in articulos and articulos[codigo].categoria.nombre not in cubiertas:
                elegidas[codigo] = regla
        reglas = elegidas

    existentes = set(DetalleServicio.objects.filter(servicio=servicio).values_list("articulo__codigo", flat=True))
    nuevos = []
    for codigo, regla in reglas.items():
        articulo = articulos.get(codigo)
        cantidad = cantidad_sugerida(regla, invitados)
        if articulo is None or codigo in existentes or cantidad < 1:
            continue
        nuevos.append(DetalleServicio(
            servicio=servicio, articulo=articulo, cantidad=cantidad,
            precio_unitario=articulo.precio_arriendo, subtotal=articulo.precio_arriendo * cantidad,
        ))
    DetalleServicio.objects.bulk_create(nuevos)
    return nuevos
