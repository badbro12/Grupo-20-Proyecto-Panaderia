"""#JOSHUA MORALES
Archivo de configuración del Sistema de Control de Producción para una Panadería.
Funciona tanto en local (XAMPP) como en la nube (Vercel + Aiven / TiDB Cloud).
"""
import os
from datetime import timedelta


class Config:
    # Conexión a MySQL / MariaDB (lee variables de entorno en Vercel o usa XAMPP en local)
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", 3306))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "panaderia_api")
    DB_SSL = os.getenv("DB_SSL", "false").lower() in ("1", "true", "yes")

    # Seguridad JWT (JSON Web Token)
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "clave-secreta-panaderia-umsa-2026")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=8)
