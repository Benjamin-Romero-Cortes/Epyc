"""Configuración de Gunicorn (se carga sola al ejecutar gunicorn desde la raíz del proyecto)."""

# Varios hilos: una solicitud lenta no detiene a las demás.
workers = 2
threads = 3

# Margen para la primera solicitud después de que el servicio estuvo inactivo.
timeout = 60
