"""
Módulo de conexión a MySQL / MariaDB usando PyMySQL.
Soporta:
  - XAMPP local (puertos 3306 y 3307 sin SSL).
  - Bases de datos MySQL en la nube (Aiven, TiDB Cloud, Railway, Clever Cloud) con SSL
    y bases de datos pre-creadas (ej. defaultdb).
"""
from datetime import datetime, date
from decimal import Decimal
import pymysql
from pymysql.cursors import DictCursor
from werkzeug.security import generate_password_hash
from config import Config

_puerto_activo = Config.DB_PORT


def _ssl_config():
    """Activa SSL automáticamente si DB_SSL=true o si el host es remoto (no localhost)."""
    es_remoto = Config.DB_HOST not in ("localhost", "127.0.0.1")
    if Config.DB_SSL or es_remoto:
        return {"ssl": {}}
    return {}


def _conectar_servidor(incluir_bd=True):
    """Conecta a MySQL en la nube o prueba puertos 3306/3307 en XAMPP local."""
    global _puerto_activo
    es_remoto = Config.DB_HOST not in ("localhost", "127.0.0.1")
    puertos = [Config.DB_PORT] if es_remoto else [_puerto_activo, Config.DB_PORT, 3306, 3307]
    puertos_unicos = list(dict.fromkeys(puertos))

    ultimo_error = None
    for puerto in puertos_unicos:
        try:
            kwargs = {
                "host": Config.DB_HOST,
                "port": puerto,
                "user": Config.DB_USER,
                "password": Config.DB_PASSWORD,
                "charset": "utf8mb4",
                "cursorclass": DictCursor,
                "autocommit": False,
                "connect_timeout": 5,
                **_ssl_config(),
            }
            if incluir_bd:
                kwargs["database"] = Config.DB_NAME
            conn = pymysql.connect(**kwargs)
            _puerto_activo = puerto
            return conn
        except pymysql.err.OperationalError as e:
            ultimo_error = e
            if e.args and e.args[0] not in (2003, 2002):
                raise
    raise ultimo_error


def get_connection():
    """Crea y devuelve una conexión activa a la base de datos."""
    return _conectar_servidor(incluir_bd=True)


def get_active_port():
    """Devuelve el puerto MySQL actualmente conectado."""
    return _puerto_activo


def limpiar_valor(valor):
    """Convierte Decimal y datetime/date a tipos estándar de Python para jsonify()."""
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d %H:%M")
    if isinstance(valor, date):
        return valor.strftime("%Y-%m-%d")
    return valor


def limpiar_fila(fila):
    if fila is None:
        return None
    return {k: limpiar_valor(v) for k, v in fila.items()}


def limpiar_filas(filas):
    return [limpiar_fila(f) for f in filas]


def init_database():
    """
    Crea las 6 tablas y los datos iniciales si aún no existen.
    Si el hosting en la nube no permite CREATE DATABASE, se conecta directo a DB_NAME.
    """
    conn = None
    try:
        try:
            conn = _conectar_servidor(incluir_bd=False)
            with conn.cursor() as cursor:
                cursor.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{Config.DB_NAME}` "
                    "DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci"
                )
                cursor.execute(f"USE `{Config.DB_NAME}`")
        except Exception:
            if conn:
                conn.close()
            conn = _conectar_servidor(incluir_bd=True)

        with conn.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS productos (
                    id INT(11) NOT NULL AUTO_INCREMENT,
                    nombre VARCHAR(100) NOT NULL,
                    categoria VARCHAR(50) NOT NULL,
                    stock_terminado INT(11) NOT NULL DEFAULT 0,
                    PRIMARY KEY (id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS ingredientes (
                    id INT(11) NOT NULL AUTO_INCREMENT,
                    nombre VARCHAR(100) NOT NULL,
                    unidad_medida VARCHAR(20) NOT NULL,
                    stock_actual DECIMAL(10,2) NOT NULL DEFAULT 0.00,
                    PRIMARY KEY (id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS recetas (
                    id INT(11) NOT NULL AUTO_INCREMENT,
                    producto_id INT(11) NOT NULL,
                    ingrediente_id INT(11) NOT NULL,
                    cantidad_requerida DECIMAL(10,2) NOT NULL,
                    PRIMARY KEY (id),
                    UNIQUE KEY uk_producto_ingrediente (producto_id, ingrediente_id),
                    KEY ingrediente_id (ingrediente_id),
                    CONSTRAINT recetas_ibfk_1 FOREIGN KEY (producto_id) REFERENCES productos (id),
                    CONSTRAINT recetas_ibfk_2 FOREIGN KEY (ingrediente_id) REFERENCES ingredientes (id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS lotes_produccion (
                    id INT(11) NOT NULL AUTO_INCREMENT,
                    producto_id INT(11) NOT NULL,
                    cantidad_producida INT(11) NOT NULL,
                    fecha_produccion DATETIME DEFAULT CURRENT_TIMESTAMP,
                    responsable VARCHAR(100) NOT NULL,
                    estado ENUM('en_proceso','finalizado','cancelado') DEFAULT 'finalizado',
                    PRIMARY KEY (id),
                    KEY producto_id (producto_id),
                    CONSTRAINT lotes_produccion_ibfk_1 FOREIGN KEY (producto_id) REFERENCES productos (id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS consumo_ingredientes (
                    id INT(11) NOT NULL AUTO_INCREMENT,
                    lote_id INT(11) NOT NULL,
                    ingrediente_id INT(11) NOT NULL,
                    cantidad_usada DECIMAL(10,2) NOT NULL,
                    fecha_registro DATETIME DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (id),
                    KEY lote_id (lote_id),
                    KEY ingrediente_id (ingrediente_id),
                    CONSTRAINT consumo_ingredientes_ibfk_1 FOREIGN KEY (lote_id) REFERENCES lotes_produccion (id),
                    CONSTRAINT consumo_ingredientes_ibfk_2 FOREIGN KEY (ingrediente_id) REFERENCES ingredientes (id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS usuarios (
                    id INT(11) NOT NULL AUTO_INCREMENT,
                    nombre VARCHAR(100) NOT NULL,
                    username VARCHAR(50) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    rol ENUM('admin', 'panadero') NOT NULL DEFAULT 'panadero',
                    fecha_creacion DATETIME DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
                """
            )

            cursor.execute("SELECT COUNT(*) AS total FROM productos")
            if cursor.fetchone()["total"] == 0:
                cursor.executemany(
                    "INSERT INTO productos (id, nombre, categoria, stock_terminado) VALUES (%s, %s, %s, %s)",
                    [
                        (1, "Marraqueta", "Panes", 100),
                        (2, "Pan de Molde", "Panes", 20),
                        (3, "Empanada de Queso", "Masitas", 50),
                    ],
                )
                cursor.executemany(
                    "INSERT INTO ingredientes (id, nombre, unidad_medida, stock_actual) VALUES (%s, %s, %s, %s)",
                    [
                        (1, "Harina de trigo", "g", 50000.00),
                        (2, "Levadura fresca", "g", 5000.00),
                        (3, "Sal", "g", 5000.00),
                        (4, "Azúcar", "g", 20000.00),
                        (5, "Mantequilla", "g", 10000.00),
                        (6, "Queso", "g", 8000.00),
                    ],
                )
                cursor.executemany(
                    "INSERT INTO recetas (id, producto_id, ingrediente_id, cantidad_requerida) VALUES (%s, %s, %s, %s)",
                    [
                        (1, 1, 1, 60.00),
                        (2, 1, 2, 2.00),
                        (3, 1, 3, 1.50),
                        (4, 2, 1, 350.00),
                        (5, 2, 2, 10.00),
                        (6, 2, 4, 20.00),
                        (7, 2, 5, 30.00),
                        (8, 3, 1, 70.00),
                        (9, 3, 5, 20.00),
                        (10, 3, 6, 50.00),
                    ],
                )
                cursor.executemany(
                    "INSERT INTO lotes_produccion (id, producto_id, cantidad_producida, fecha_produccion, responsable, estado) VALUES (%s, %s, %s, %s, %s, %s)",
                    [
                        (1, 1, 100, "2026-11-24 06:00:00", "Juan Mamani", "finalizado"),
                        (2, 2, 20, "2026-11-24 08:30:00", "María Quispe", "finalizado"),
                        (3, 3, 50, "2026-11-25 07:15:00", "Carlos López", "finalizado"),
                    ],
                )
                cursor.executemany(
                    "INSERT INTO consumo_ingredientes (id, lote_id, ingrediente_id, cantidad_usada, fecha_registro) VALUES (%s, %s, %s, %s, %s)",
                    [
                        (1, 1, 1, 6000.00, "2026-11-24 06:00:00"),
                        (2, 1, 2, 200.00, "2026-11-24 06:00:00"),
                        (3, 1, 3, 150.00, "2026-11-24 06:00:00"),
                        (4, 2, 1, 7000.00, "2026-11-24 08:30:00"),
                        (5, 2, 2, 200.00, "2026-11-24 08:30:00"),
                        (6, 2, 4, 400.00, "2026-11-24 08:30:00"),
                        (7, 2, 5, 600.00, "2026-11-24 08:30:00"),
                        (8, 3, 1, 3500.00, "2026-11-25 07:15:00"),
                        (9, 3, 5, 1000.00, "2026-11-25 07:15:00"),
                        (10, 3, 6, 2500.00, "2026-11-25 07:15:00"),
                    ],
                )

            cursor.execute("SELECT COUNT(*) AS total FROM usuarios")
            if cursor.fetchone()["total"] == 0:
                cursor.execute(
                    """
                    INSERT INTO usuarios (nombre, username, password_hash, rol)
                    VALUES (%s, %s, %s, %s), (%s, %s, %s, %s)
                    """,
                    (
                        "Administrador General",
                        "admin",
                        generate_password_hash("admin123", method="pbkdf2:sha256"),
                        "admin",
                        "Juan Mamani (Panadero)",
                        "panadero",
                        generate_password_hash("panadero123", method="pbkdf2:sha256"),
                        "panadero",
                    ),
                )

        conn.commit()
        return True, f"Conectado a MySQL en puerto {_puerto_activo} (BD: {Config.DB_NAME})"
    except Exception as e:
        return False, str(e)
    finally:
        if conn:
            conn.close()
