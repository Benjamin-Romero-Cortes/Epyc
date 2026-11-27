"""
Prepara el catálogo para las sugerencias por evento: crea los productos que faltan, deja cada
producto activo con el stock indicado (con su movimiento de inventario) y asigna las fotos.

    python manage.py cargar_catalogo              # solo muestra lo que haría
    python manage.py cargar_catalogo --aplicar
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from Inventario.models import Articulo, Categoria, MovimientoInventario, Negocio

STOCK = 300

ETIQUETAS = {
    "vajilla": "Vajilla", "cristaleria": "Cristalería", "cubiertos": "Cubiertos y servicio",
    "mesas-sillas": "Mesas y sillas", "equipamiento": "Equipamiento", "decoracion": "Decoración",
}

# código, categoría, nombre, precio de arriendo, descripción
NUEVOS = [
    ("vaj-005", "vajilla", "Taza de porcelana con platillo", 600, "Taza blanca de porcelana con platillo, para café o té."),
    ("cris-005", "cristaleria", "Vaso largo", 400, "Vaso alto de vidrio para jugo, bebida o agua."),
    ("cris-006", "cristaleria", "Jarro de vidrio 1,5 L", 1500, "Jarro de vidrio para agua o jugo."),
    ("cub-004", "cubiertos", "Cucharita de té", 200, "Cucharita de acero para té, café y postres."),
    ("mes-003", "mesas-sillas", "Mesa rectangular para 5 personas", 12000, "Mesa rectangular para desayunos y reuniones de hasta 5 personas."),
    ("equ-005", "equipamiento", "Termo dispensador de café", 8000, "Termo para mantener caliente café o agua."),
    ("equ-006", "equipamiento", "Bandeja de servicio", 1500, "Bandeja metálica para servir cócteles y aperitivos."),
    ("dec-001", "decoracion", "Centro de mesa floral", 6000, "Arreglo floral para decorar cada mesa."),
]


class Command(BaseCommand):
    help = "Crea productos faltantes, deja el stock en 300 y asigna fotografías."

    def add_arguments(self, parser):
        parser.add_argument("--aplicar", action="store_true", help="Guardar los cambios.")

    def handle(self, *args, **opciones):
        negocio = Negocio.objects.filter(activo=True).order_by("id").first()
        if negocio is None:
            raise CommandError("No hay un negocio activo.")
        carpeta = settings.BASE_DIR / "Inventario" / "static" / "images" / "productos"

        with transaction.atomic():
            for codigo, categoria, nombre, precio, descripcion in NUEVOS:
                if Articulo.objects.filter(negocio=negocio, codigo=codigo).exists():
                    continue
                grupo, _ = Categoria.objects.get_or_create(negocio=negocio, nombre=categoria)
                Articulo.objects.create(
                    negocio=negocio, categoria=grupo, codigo=codigo, nombre=nombre, descripcion=descripcion,
                    precio_arriendo=precio, stock_total=0, stock_trabajable=0, imagenes=[],
                    categoria_label=ETIQUETAS[categoria],
                )
                self.stdout.write(f"Producto nuevo: {codigo} {nombre} (${precio})")

            cambios_stock = fotos = 0
            for articulo in Articulo.objects.select_for_update().filter(negocio=negocio, activo=True).order_by("codigo"):
                if (articulo.stock_total, articulo.stock_trabajable) != (STOCK, STOCK):
                    anterior, trabajable = articulo.stock_total, articulo.stock_trabajable
                    MovimientoInventario.objects.create(
                        articulo=articulo, tipo="Ajuste", cantidad=STOCK - anterior,
                        stock_anterior=anterior, stock_nuevo=STOCK,
                        motivo=f"Carga de stock: {STOCK} unidades disponibles",
                        observaciones=f"Trabajable: {trabajable} → {STOCK}.", fecha=timezone.now(),
                    )
                    articulo.stock_total = articulo.stock_trabajable = STOCK
                    cambios_stock += 1
                    self.stdout.write(f"Stock {articulo.codigo}: {anterior}/{trabajable} → {STOCK}/{STOCK}")
                if (carpeta / f"{articulo.codigo}.jpg").exists():
                    ruta = f"/static/images/productos/{articulo.codigo}.jpg"
                    if articulo.imagen != ruta:
                        articulo.imagen, articulo.imagenes = ruta, [ruta]
                        fotos += 1
                else:
                    self.stdout.write(self.style.WARNING(f"Sin foto nueva: {articulo.codigo} {articulo.nombre}"))
                articulo.save()

            self.stdout.write(f"Stock actualizado: {cambios_stock} · Fotos asignadas: {fotos}")
            if not opciones["aplicar"]:
                transaction.set_rollback(True)
                self.stdout.write(self.style.WARNING("Simulacro: no se guardó nada. Usa --aplicar."))
            else:
                self.stdout.write(self.style.SUCCESS("Cambios guardados."))
