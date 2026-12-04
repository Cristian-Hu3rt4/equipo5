
import tkinter as tk
import csv
import hashlib
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
import mysql.connector


DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "",
    "database": "escuela_nezahualcoyotl3"
}


def conectar():
    return mysql.connector.connect(**DB_CONFIG)


def crear_tablas():
    """Crea las tablas necesarias y adapta docentes para usar grupo."""
    tablas = [
        """CREATE TABLE IF NOT EXISTS alumnos (
            id VARCHAR(50) PRIMARY KEY,
            nombre VARCHAR(255) NOT NULL,
            grupo VARCHAR(50) NOT NULL,
            numero_lista INT NULL,
            tutor VARCHAR(255) DEFAULT '',
            telefono_tutor VARCHAR(30) DEFAULT ''
        )""",
        """CREATE TABLE IF NOT EXISTS docentes (
            id VARCHAR(50) PRIMARY KEY,
            nombre VARCHAR(255) NOT NULL,
            grupo VARCHAR(50) NOT NULL,
            correo VARCHAR(255) DEFAULT '',
            password_hash VARCHAR(64) DEFAULT ''
        )""",
        """CREATE TABLE IF NOT EXISTS asistencias (
            fecha DATE NOT NULL,
            matricula VARCHAR(50) NOT NULL,
            estado VARCHAR(30) NOT NULL,
            PRIMARY KEY (fecha, matricula)
        )""",
        """CREATE TABLE IF NOT EXISTS incidencias (
            id INT AUTO_INCREMENT PRIMARY KEY,
            fecha DATE NOT NULL,
            matricula VARCHAR(50) NOT NULL,
            alumno VARCHAR(255) NOT NULL,
            tipo VARCHAR(80) NOT NULL,
            descripcion TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS justificantes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            matricula VARCHAR(50) NOT NULL,
            fecha DATE NOT NULL,
            motivo TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS reportes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            fecha DATE NOT NULL,
            titulo VARCHAR(255) NOT NULL,
            responsable VARCHAR(100) NOT NULL,
            contenido TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS cartas (
            id INT AUTO_INCREMENT PRIMARY KEY,
            fecha DATE NOT NULL,
            alumno VARCHAR(255) NOT NULL,
            tutor VARCHAR(255) NOT NULL,
            grupo VARCHAR(50) NOT NULL,
            motivo TEXT NOT NULL,
            texto LONGTEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS notificaciones (
            id INT AUTO_INCREMENT PRIMARY KEY,
            fecha DATE NOT NULL,
            tipo VARCHAR(50) NOT NULL,
            titulo VARCHAR(255) NOT NULL,
            mensaje TEXT NOT NULL,
            matricula VARCHAR(50) NULL,
            leida TINYINT(1) NOT NULL DEFAULT 0
        )"""
    ]

    con = conectar()
    cur = con.cursor()
    try:
        for sql in tablas:
            cur.execute(sql)

        # Agrega campos nuevos sin afectar registros de instalaciones anteriores.
        for tabla, columna, definicion in (
            ("alumnos", "tutor", "VARCHAR(255) DEFAULT ''"),
            ("alumnos", "telefono_tutor", "VARCHAR(30) DEFAULT ''"),
            ("docentes", "password_hash", "VARCHAR(64) DEFAULT ''")
        ):
            cur.execute("""SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s""",
                (tabla, columna))
            if cur.fetchone()[0] == 0:
                cur.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {definicion}")

        # Compatibilidad con instalaciones anteriores que tenían `materia`.
        cur.execute("""
            SELECT COUNT(*)
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'docentes'
              AND COLUMN_NAME = 'grupo'
        """)
        if cur.fetchone()[0] == 0:
            cur.execute("ALTER TABLE docentes ADD COLUMN grupo VARCHAR(50) NULL")

        cur.execute("""
            SELECT COUNT(*)
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'docentes'
              AND COLUMN_NAME = 'materia'
        """)
        if cur.fetchone()[0] > 0:
            # Conserva la columna antigua para no perder datos históricos,
            # pero ya no se muestra ni se utiliza en el sistema.
            cur.execute("ALTER TABLE docentes MODIFY COLUMN materia VARCHAR(255) NULL")

        # Los docentes existentes sin grupo reciben uno inicial editable.
        cur.execute("UPDATE docentes SET grupo = 'Por asignar' WHERE grupo IS NULL OR grupo = ''")

        con.commit()
    finally:
        cur.close()
        con.close()


# =====================================================
# DATOS
# =====================================================

def datos_iniciales():
    return {
        "alumnos": [],
        "docentes": [],
        "asistencias": {},
        "incidencias": [],
        "justificantes": [],
        "reportes": [],
        "cartas": [],
        "notificaciones": []
    }


def convertir_fecha(fecha):
    if hasattr(fecha, "strftime"):
        return fecha.strftime("%Y-%m-%d")
    return str(fecha)


def cargar_datos():
    datos = datos_iniciales()

    try:
        con = conectar()
        cur = con.cursor(dictionary=True)

        # ALUMNOS
        cur.execute("SELECT * FROM alumnos")
        datos["alumnos"] = cur.fetchall()

        # Asignar números faltantes
        grupos = sorted(set(a["grupo"] for a in datos["alumnos"]))

        for grupo_actual in grupos:
            alumnos_grupo = [
                a for a in datos["alumnos"]
                if a["grupo"] == grupo_actual
            ]

            alumnos_grupo.sort(
                key=lambda a: a["nombre"].casefold()
            )

            numeros = [
                a["numero_lista"]
                for a in alumnos_grupo
                if a["numero_lista"] is not None
            ]

            siguiente = max(numeros, default=0) + 1

            for a in alumnos_grupo:
                if a["numero_lista"] is None:
                    a["numero_lista"] = siguiente

                    cur.execute(
                        """
                        UPDATE alumnos
                        SET numero_lista = %s
                        WHERE id = %s
                        """,
                        (siguiente, a["id"])
                    )

                    siguiente += 1

        con.commit()

        # DOCENTES
        cur.execute("SELECT * FROM docentes")
        datos["docentes"] = cur.fetchall()

        # ASISTENCIAS
        cur.execute("SELECT * FROM asistencias")

        for r in cur.fetchall():
            fecha = convertir_fecha(r["fecha"])
            datos["asistencias"].setdefault(fecha, {})[
                r["matricula"]
            ] = r["estado"]

        # INCIDENCIAS
        cur.execute("SELECT * FROM incidencias")

        for r in cur.fetchall():
            datos["incidencias"].append({
                "fecha": convertir_fecha(r["fecha"]),
                "matricula": r["matricula"],
                "alumno": r["alumno"],
                "tipo": r["tipo"],
                "descripcion": r["descripcion"]
            })

        # JUSTIFICANTES
        cur.execute("SELECT * FROM justificantes")

        for r in cur.fetchall():
            alumno_registrado = next(
                (a for a in datos["alumnos"] if str(a["id"]) == str(r["matricula"])),
                None
            )
            datos["justificantes"].append({
                "matricula": r["matricula"],
                "alumno": f"{alumno_registrado['nombre']} — {alumno_registrado['grupo']}" if alumno_registrado else "Alumno",
                "fecha": convertir_fecha(r["fecha"]),
                "motivo": r["motivo"]
            })

        # REPORTES
        cur.execute("SELECT * FROM reportes")

        for r in cur.fetchall():
            datos["reportes"].append({
                "fecha": convertir_fecha(r["fecha"]),
                "titulo": r["titulo"],
                "responsable": r["responsable"],
                "contenido": r["contenido"]
            })

        # CARTAS
        cur.execute("SELECT * FROM cartas")

        for r in cur.fetchall():
            datos["cartas"].append({
                "fecha": convertir_fecha(r["fecha"]),
                "alumno": r["alumno"],
                "tutor": r["tutor"],
                "grupo": r["grupo"],
                "motivo": r["motivo"],
                "texto": r["texto"]
            })

        # NOTIFICACIONES PARA DIRECCION
        cur.execute("SELECT * FROM notificaciones ORDER BY id DESC")
        for r in cur.fetchall():
            datos["notificaciones"].append({
                "fecha": convertir_fecha(r["fecha"]),
                "tipo": r["tipo"],
                "titulo": r["titulo"],
                "mensaje": r["mensaje"],
                "matricula": r["matricula"],
                "leida": bool(r["leida"])
            })

        cur.close()
        con.close()

    except Exception as e:
        messagebox.showerror(
            "Error MySQL",
            f"No se pudieron cargar los datos:\n{e}"
        )

    return datos


# =====================================================
# GUARDAR DATOS
# =====================================================

def guardar_datos():
    try:
        con = conectar()
        cur = con.cursor()

        # ALUMNOS
        cur.execute("DELETE FROM alumnos")

        for a in datos["alumnos"]:
            cur.execute(
                """
                INSERT INTO alumnos
                (id, nombre, grupo, numero_lista, tutor, telefono_tutor)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    a["id"],
                    a["nombre"],
                    a["grupo"],
                    a.get("numero_lista"),
                    a.get("tutor", ""),
                    a.get("telefono_tutor", "")
                )
            )

        # DOCENTES
        cur.execute("DELETE FROM docentes")

        for d in datos["docentes"]:
            cur.execute(
                """
                INSERT INTO docentes
                (id, nombre, grupo, correo, password_hash)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    d["id"],
                    d["nombre"],
                    d["grupo"],
                    d.get("correo", ""),
                    d.get("password_hash", "")
                )
            )

        # ASISTENCIAS
        cur.execute("DELETE FROM asistencias")

        for fecha, registros in datos["asistencias"].items():
            for matricula, estado in registros.items():
                cur.execute(
                    """
                    INSERT INTO asistencias
                    (fecha, matricula, estado)
                    VALUES (%s, %s, %s)
                    """,
                    (fecha, matricula, estado)
                )

        # INCIDENCIAS
        cur.execute("DELETE FROM incidencias")

        for r in datos["incidencias"]:
            cur.execute(
                """
                INSERT INTO incidencias
                (fecha, matricula, alumno, tipo, descripcion)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    r["fecha"], r["matricula"],
                    r["alumno"], r["tipo"], r["descripcion"]
                )
            )

        # JUSTIFICANTES
        cur.execute("DELETE FROM justificantes")

        for r in datos["justificantes"]:
            cur.execute(
                """
                INSERT INTO justificantes
                (matricula, fecha, motivo)
                VALUES (%s, %s, %s)
                """,
                (r["matricula"], r["fecha"], r["motivo"])
            )

        # REPORTES
        cur.execute("DELETE FROM reportes")

        for r in datos["reportes"]:
            cur.execute(
                """
                INSERT INTO reportes
                (fecha, titulo, responsable, contenido)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    r["fecha"], r["titulo"],
                    r["responsable"], r["contenido"]
                )
            )

        # CARTAS
        cur.execute("DELETE FROM cartas")

        for r in datos["cartas"]:
            cur.execute(
                """
                INSERT INTO cartas
                (fecha, alumno, tutor, grupo, motivo, texto)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    r["fecha"], r["alumno"], r["tutor"],
                    r["grupo"], r["motivo"], r["texto"]
                )
            )

        # NOTIFICACIONES
        cur.execute("DELETE FROM notificaciones")
        for n in datos["notificaciones"]:
            cur.execute(
                """
                INSERT INTO notificaciones
                (fecha, tipo, titulo, mensaje, matricula, leida)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    n["fecha"], n["tipo"], n["titulo"], n["mensaje"],
                    n.get("matricula"), int(n.get("leida", False))
                )
            )

        con.commit()
        cur.close()
        con.close()
        return True

    except Exception as e:
        try:
            con.rollback()
            con.close()
        except Exception:
            pass

        messagebox.showerror(
            "Error al guardar en MySQL",
            str(e)
        )
        return False


# =====================================================
# FUNCIONES GENERALES
# =====================================================

def hoy():
    return datetime.now().strftime("%Y-%m-%d")


def fecha_bonita(fecha):
    try:
        return datetime.strptime(
            fecha, "%Y-%m-%d"
        ).strftime("%d/%m/%Y")
    except (ValueError, TypeError):
        return str(fecha)


def nuevo_id_alumno():
    existentes = {str(a.get("id", "")) for a in datos["alumnos"]}
    numero = 1
    while f"A{numero:06d}" in existentes:
        numero += 1
    return f"A{numero:06d}"


def etiqueta_alumno(alumno):
    return f"{alumno['nombre']} — {alumno['grupo']}"


def alumno_por_id(alumno_id):
    return next((a for a in datos["alumnos"] if str(a.get("id")) == str(alumno_id)), None)


def siguiente_numero_lista(grupo):
    numeros = [
        a["numero_lista"]
        for a in datos["alumnos"]
        if a["grupo"] == grupo
        and a.get("numero_lista") is not None
    ]

    return max(numeros, default=0) + 1


def ordenar_alumnos():
    return sorted(
        datos["alumnos"],
        key=lambda a: (
            a.get("grupo", ""),
            a.get("numero_lista") or 999999,
            a.get("nombre", "").casefold()
        )
    )


def ordenar_docentes():
    return sorted(
        datos["docentes"],
        key=lambda d: d.get("nombre", "").casefold()
    )


def agregar_notificacion(tipo, titulo_notificacion, mensaje, matricula=None):
    """Agrega una notificacion persistente para el panel de Direccion."""
    datos.setdefault("notificaciones", []).append({
        "fecha": hoy(),
        "tipo": tipo,
        "titulo": titulo_notificacion,
        "mensaje": mensaje,
        "matricula": matricula,
        "leida": False
    })


def revisar_alerta_inasistencias(matricula):
    """Notifica una sola vez cuando el alumno acumula tres faltas."""
    faltas = sum(
        1
        for registros in datos["asistencias"].values()
        if registros.get(matricula) == "Falta"
    )
    ya_notificada = any(
        n.get("tipo") == "Inasistencias"
        and str(n.get("matricula")) == str(matricula)
        for n in datos.get("notificaciones", [])
    )
    if faltas >= 3 and not ya_notificada:
        alumno = alumno_por_id(matricula)
        if alumno:
            agregar_notificacion(
                "Inasistencias",
                "Alumno con tres inasistencias",
                f"{alumno['nombre']} ({alumno['grupo']}) acumula {faltas} inasistencias.",
                matricula
            )


# =====================================================
# COLORES
# =====================================================

AZUL = "#0f2c61"
DORADO = "#c9a86a"
FONDO = "#eef2f7"
BLANCO = "#ffffff"
GRIS = "#64748b"
GRIS_SUAVE = "#e2e8f0"
GRIS_MAT = "#94a3b8"
INPUT_BG = "#f8fafc"
VERDE = "#22c55e"
VERDE_H = "#16a34a"
ROJO = "#f87171"
ROJO_H = "#ef4444"
AZUL_BTN = "#60a5fa"
AZUL_BTN_H = "#3b82f6"


# =====================================================
# INICIAR MYSQL
# =====================================================

try:
    crear_tablas()
    datos = cargar_datos()
except Exception as e:
    messagebox.showerror(
        "MySQL",
        f"No se pudo iniciar la base de datos:\n{e}"
    )
    datos = datos_iniciales()


# =====================================================
# VENTANA PRINCIPAL
# =====================================================

root = tk.Tk()
root.title(
    "Escuela Primaria Nezahualcoyotl | Sistema de Gestion Academica"
)
root.geometry("1360x820")
root.minsize(1050, 700)
root.configure(bg=FONDO)

try:
    root.tk.call("tk", "scaling", 1.25)
except Exception:
    pass

style = ttk.Style()

try:
    style.theme_use("clam")
except tk.TclError:
    pass

style.configure(
    "Treeview",
    font=("Segoe UI", 10),
    rowheight=34,
    background=BLANCO,
    fieldbackground=BLANCO,
    borderwidth=0
)

style.configure(
    "Treeview.Heading",
    font=("Segoe UI", 9, "bold"),
    background="#f1f5f9",
    foreground=AZUL,
    borderwidth=0
)

style.configure(
    "TCombobox",
    font=("Segoe UI", 10),
    padding=6
)


# =====================================================
# PANTALLAS
# =====================================================

pantalla_login = tk.Frame(root, bg=FONDO)
aplicacion = tk.Frame(root, bg=FONDO)


def limpiar(frame):
    for w in frame.winfo_children():
        w.destroy()


def titulo(parent, texto, subtitulo=""):
    tk.Label(
        parent,
        text=texto,
        bg=BLANCO,
        fg=AZUL,
        font=("Segoe UI", 19, "bold")
    ).pack(anchor="w", padx=24, pady=(18, 2))

    if subtitulo:
        tk.Label(
            parent,
            text=subtitulo,
            bg=BLANCO,
            fg=GRIS,
            font=("Segoe UI", 10)
        ).pack(anchor="w", padx=24)

    tk.Frame(
        parent,
        bg=GRIS_SUAVE,
        height=1
    ).pack(fill="x", padx=24, pady=(10, 12))


def boton(parent, texto, comando, color=AZUL, fg=BLANCO, padx=16):
    return tk.Button(
        parent,
        text=texto,
        command=comando,
        bg=color,
        fg=fg,
        activebackground=DORADO,
        activeforeground=AZUL,
        font=("Segoe UI", 10, "bold"),
        relief="flat",
        cursor="hand2",
        padx=padx,
        pady=9,
        bd=0
    )


def entrada_estilo(parent, placeholder=""):
    e = tk.Entry(
        parent,
        font=("Segoe UI", 10),
        bg=INPUT_BG,
        relief="flat",
        highlightbackground="#cbd5e1",
        highlightthickness=1
    )

    e.pack(fill="x", ipady=8)

    if placeholder:
        e.insert(0, placeholder)

    return e


def label_campo(parent, texto):
    tk.Label(
        parent,
        text=texto,
        bg=BLANCO,
        fg=AZUL,
        font=("Segoe UI", 9, "bold")
    ).pack(anchor="w", pady=(10, 4))


def crear_pastilla(canvas, x1, y1, x2, y2, radio, color):
    canvas.create_rectangle(
        x1 + radio, y1, x2 - radio, y2,
        fill=color, outline=color
    )

    canvas.create_oval(
        x1, y1, x1 + radio * 2, y2,
        fill=color, outline=color
    )

    canvas.create_oval(
        x2 - radio * 2, y1, x2, y2,
        fill=color, outline=color
    )


def boton_pastilla(parent, texto, comando, color, hover, bg_padre=BLANCO):
    w, h = 122, 32

    c = tk.Canvas(
        parent,
        width=w,
        height=h,
        bg=bg_padre,
        highlightthickness=0,
        cursor="hand2"
    )

    def pintar(col):
        c.delete("all")

        crear_pastilla(
            c, 1, 2, w - 1, h, 15, col
        )

        c.create_text(
            w // 2,
            h // 2 + 1,
            text=texto,
            fill="white",
            font=("Segoe UI", 8, "bold")
        )

    pintar(color)

    c.bind("<Button-1>", lambda e: comando())
    c.bind("<Enter>", lambda e: pintar(hover))
    c.bind("<Leave>", lambda e: pintar(color))

    return c


def badge_estado(parent, estado, bg_padre=BLANCO):
    mapa = {
        "Presente": ("#dcfce7", "#166534", "● Presente"),
        "Falta": ("#fee2e2", "#991b1b", "● Falta"),
        "Justificada": ("#dbeafe", "#1e40af", "● Justificada"),
        "Retardo": ("#fef3c7", "#92400e", "● Retardo")
    }

    fondo, letra, texto = mapa.get(
        estado,
        ("#f1f5f9", GRIS, "○ Sin registrar")
    )

    c = tk.Canvas(
        parent,
        width=118,
        height=28,
        bg=bg_padre,
        highlightthickness=0
    )

    crear_pastilla(c, 0, 0, 118, 28, 14, fondo)

    c.create_text(
        59, 14,
        text=texto,
        fill=letra,
        font=("Segoe UI", 8, "bold")
    )

    return c


def crear_tabla(parent, columnas, anchos=None):
    marco = tk.Frame(parent, bg=BLANCO)
    marco.pack(fill="both", expand=True, padx=20, pady=10)

    tabla = ttk.Treeview(
        marco,
        columns=columnas,
        show="headings"
    )

    for i, col in enumerate(columnas):
        tabla.heading(col, text=col)
        tabla.column(
            col,
            width=anchos[i] if anchos else 130,
            anchor="center"
        )

    scroll = ttk.Scrollbar(
        marco,
        orient="vertical",
        command=tabla.yview
    )

    tabla.configure(yscrollcommand=scroll.set)

    tabla.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    return tabla


def crear_scroll(parent):
    canvas = tk.Canvas(
        parent,
        bg=BLANCO,
        highlightthickness=0
    )

    scroll = ttk.Scrollbar(
        parent,
        orient="vertical",
        command=canvas.yview
    )

    frame = tk.Frame(canvas, bg=BLANCO)

    canvas.configure(yscrollcommand=scroll.set)

    canvas.pack(
        side="left",
        fill="both",
        expand=True,
        padx=24,
        pady=8
    )

    scroll.pack(side="right", fill="y", padx=(0, 8))

    ventana = canvas.create_window(
        (0, 0),
        window=frame,
        anchor="nw"
    )

    canvas.bind(
        "<Configure>",
        lambda e: canvas.itemconfigure(ventana, width=e.width)
    )

    frame.bind(
        "<Configure>",
        lambda e: canvas.configure(
            scrollregion=canvas.bbox("all")
        )
    )

    return frame


def cambiar_pantalla(frame):
    for f in (
        pantalla_login,
        aplicacion
    ):
        f.pack_forget()

    frame.pack(fill="both", expand=True)


def entrada_login(parent, nombre, valor="", password=False):
    tk.Label(
        parent,
        text=nombre,
        bg=BLANCO,
        fg=GRIS,
        font=("Segoe UI", 9, "bold")
    ).pack(anchor="w", pady=(8, 4))

    e = tk.Entry(
        parent,
        font=("Segoe UI", 11),
        bg=INPUT_BG,
        relief="flat",
        highlightbackground="#cbd5e1",
        highlightthickness=1,
        show="*" if password else ""
    )

    e.pack(fill="x", ipady=10)
    e.insert(0, valor)

    return e


# =====================================================
# LOGIN UNICO PARA DIRECTOR Y DOCENTES
# =====================================================

# Se conserva el correo institucional configurado para el director.
CORREO_DIRECTOR = "direccion@nezahualcoyotl.edu.mx"

pantalla_login.configure(bg=AZUL)
pantalla_login.columnconfigure(0, weight=1)
pantalla_login.rowconfigure(0, weight=1)

tarjeta = tk.Frame(
    pantalla_login,
    bg=BLANCO,
    highlightbackground=DORADO,
    highlightthickness=2
)
tarjeta.grid(row=0, column=0, padx=40, pady=40, sticky="nsew")
tarjeta.columnconfigure(0, weight=1)

form_login = tk.Frame(tarjeta, bg=BLANCO)
form_login.grid(row=0, column=0, sticky="nsew", padx=50, pady=35)
form_login.columnconfigure(0, weight=1)

tk.Label(
    form_login, text="◆", bg=BLANCO, fg=DORADO,
    font=("Segoe UI", 30, "bold")
).pack(pady=(0, 10))

tk.Label(
    form_login, text="ESCUELA NEZAHUALCOYOTL",
    bg=BLANCO, fg=AZUL, font=("Segoe UI", 17, "bold")
).pack(pady=(0, 14))

etiqueta_login = tk.Label(
    form_login, text="ACCESO AL SISTEMA", bg=AZUL, fg=BLANCO,
    font=("Segoe UI", 9, "bold"), padx=22, pady=9
)
etiqueta_login.pack(pady=(0, 18))

campos_login = tk.Frame(form_login, bg=BLANCO)
campos_login.pack(fill="x")
campos_login.columnconfigure(0, weight=1)

usuario_login = entrada_login(campos_login, "NOMBRE DE USUARIO")
correo_login = entrada_login(campos_login, "CORREO INSTITUCIONAL")
contrasena_login = entrada_login(
    campos_login, "CONTRASEÑA", password=True
)


# =====================================================
# ENCABEZADO Y MENU
# =====================================================

encabezado = tk.Frame(
    aplicacion,
    bg=AZUL,
    height=72
)

encabezado.pack(fill="x")
encabezado.pack_propagate(False)

tk.Label(
    encabezado,
    text="◆ ESCUELA PRIMARIA NEZAHUALCOYOTL",
    bg=AZUL,
    fg=BLANCO,
    font=("Segoe UI", 13, "bold")
).pack(side="left", padx=22)

tk.Label(
    encabezado,
    text=datetime.now().strftime("%d/%m/%Y"),
    bg=AZUL,
    fg="#cbd5e1",
    font=("Segoe UI", 9)
).pack(side="right", padx=20)

area = tk.Frame(aplicacion, bg=FONDO)

area.pack(
    fill="both",
    expand=True,
    padx=14,
    pady=14
)

area.columnconfigure(1, weight=1)
area.rowconfigure(0, weight=1)

menu = tk.Frame(
    area,
    bg=BLANCO,
    highlightbackground=GRIS_SUAVE,
    highlightthickness=1,
    width=200
)

menu.grid(
    row=0,
    column=0,
    sticky="ns",
    padx=(0, 12)
)

menu.grid_propagate(False)

contenido = tk.Frame(
    area,
    bg=BLANCO,
    highlightbackground=GRIS_SUAVE,
    highlightthickness=1
)

contenido.grid(
    row=0,
    column=1,
    sticky="nsew"
)

contenido.columnconfigure(0, weight=1)
contenido.rowconfigure(0, weight=1)

rol_actual = "docente"


# =====================================================
# NAVEGACION
# =====================================================

def abrir_app(rol, seccion):
    global rol_actual

    rol_actual = rol

    cambiar_pantalla(aplicacion)
    mostrar_seccion(seccion)


def cerrar_sesion():
    guardar_datos()
    cambiar_pantalla(pantalla_login)


def construir_menu(seccion):
    limpiar(menu)

    tk.Label(
        menu,
        text="MENU PRINCIPAL",
        bg=BLANCO,
        fg=GRIS,
        font=("Segoe UI", 9, "bold")
    ).pack(
        anchor="w",
        padx=14,
        pady=(16, 10)
    )

    if rol_actual == "docente":
        opciones = [
            ("Listas", "● Pasar lista"),
            ("Incidencias", "● Incidencias"),
            ("Justificantes", "● Justificantes")
        ]
    else:
        opciones = [
            ("Resumen", "● Resumen general"),
            ("Alumnos y Docentes", "● Alumnos y Docentes"),
            ("Asistencias", "● Asistencias"),
            ("Notificaciones", "● Notificaciones"),
            ("Cartas", "● Cartas compromiso")
        ]

    for nombre, texto in opciones:
        boton(
            menu,
            texto,
            lambda n=nombre: mostrar_seccion(n),
            color=AZUL if nombre == seccion else BLANCO,
            fg=BLANCO if nombre == seccion else AZUL
        ).pack(fill="x", padx=8, pady=3)

    tk.Frame(
        menu,
        bg=GRIS_SUAVE,
        height=1
    ).pack(fill="x", padx=10, pady=12)

    boton(
        menu,
        "Cerrar sesion",
        cerrar_sesion,
        color="#fee2e2",
        fg="#991b1b"
    ).pack(fill="x", padx=8, pady=5)


def mostrar_seccion(seccion):
    construir_menu(seccion)
    limpiar(contenido)

    if rol_actual == "docente":
        vistas = {
            "Listas": vista_listas,
            "Incidencias": vista_incidencias,
            "Justificantes": vista_justificantes
        }
    else:
        vistas = {
            "Resumen": vista_resumen,
            "Alumnos y Docentes": vista_alumnos_docentes_director,
            "Asistencias": vista_asistencias_director,
            "Notificaciones": vista_notificaciones_director,
            "Cartas": vista_cartas
        }

    if seccion in vistas:
        vistas[seccion](contenido)


def entrar_sesion():
    nombre = usuario_login.get().strip()
    correo = correo_login.get().strip().lower()
    contrasena = contrasena_login.get().strip()

    if not correo:
        messagebox.showwarning(
            "Acceso",
            "Escribe tu correo institucional."
        )
        return

    # El correo configurado para el director abre el panel directivo.
    if correo == CORREO_DIRECTOR.strip().lower():
        if not nombre or not contrasena:
            messagebox.showwarning(
                "Datos incompletos",
                "Para entrar como director, completa el nombre de usuario y la contraseña."
            )
            return

        # Se conserva la validación existente del correo del director.
        # El proyecto aún no almacena una contraseña directiva para compararla.
        abrir_app("director", "Resumen")
        return

    # Los docentes siguen entrando con su correo registrado.
    docente = next(
        (
            d for d in datos["docentes"]
            if str(d.get("correo", "")).strip().lower() == correo
            and d.get("password_hash", "") == hashlib.sha256(contrasena.encode("utf-8")).hexdigest()
        ),
        None
    )

    if docente:
        abrir_app("docente", "Listas")
    else:
        messagebox.showerror(
            "Acceso denegado",
            "Correo o contraseña incorrectos, o el docente aún no tiene contraseña asignada."
        )


boton_login = tk.Button(
    form_login,
    text="Acceder",
    command=entrar_sesion,
    bg=AZUL, fg=BLANCO, activebackground=AZUL,
    activeforeground=BLANCO, font=("Segoe UI", 10, "bold"),
    relief="flat", cursor="hand2", width=18, pady=13
)
boton_login.pack(anchor="center", pady=(22, 10))


# =====================================================
# FILA DE ALUMNO
# =====================================================

def fila_alumno(
    lista_frame,
    fila,
    alumno_id,
    nombre,
    extra_texto,
    extra_es_estado,
    marcar_fn,
    mostrar_estado=True
):
    card = tk.Frame(
        lista_frame,
        bg=BLANCO,
        highlightbackground=GRIS_SUAVE,
        highlightthickness=1
    )
    card.grid(row=fila, column=0, sticky="ew", pady=5, padx=2)

    # La tarjeta ocupa todo el ancho disponible para mantener los botones
    # a la derecha del nombre, en la misma fila.
    card.columnconfigure(0, weight=1)
    card.columnconfigure(1, weight=0)

    tk.Label(
        card,
        text=nombre,
        bg=BLANCO,
        fg=AZUL,
        font=("Segoe UI", 11, "bold"),
        anchor="w"
    ).grid(row=0, column=0, sticky="ew", padx=12, pady=9)

    acciones = tk.Frame(card, bg=BLANCO)
    acciones.grid(row=0, column=1, sticky="e", padx=8, pady=7)

    boton_pastilla(
        acciones, "✓ Asistencia",
        lambda: marcar_fn(alumno_id, "Presente"), VERDE, VERDE_H
    ).grid(row=0, column=0, padx=3)
    boton_pastilla(
        acciones, "✕ Inasistencia",
        lambda: marcar_fn(alumno_id, "Falta"), ROJO, ROJO_H
    ).grid(row=0, column=1, padx=3)
    boton_pastilla(
        acciones, "◐ Justificar",
        lambda: marcar_fn(alumno_id, "Justificada"), AZUL_BTN, AZUL_BTN_H
    ).grid(row=0, column=2, padx=3)

    if mostrar_estado:
        badge_estado(card, extra_texto, BLANCO).grid(
            row=1, column=0, sticky="w", padx=12, pady=(0, 7)
        )
    else:
        tk.Label(
            card,
            text=f"Grupo: {extra_texto}",
            bg=BLANCO,
            fg=GRIS,
            font=("Segoe UI", 9)
        ).grid(row=1, column=0, sticky="w", padx=12, pady=(0, 7))

    return card


# =====================================================
# VISTA LISTAS
# =====================================================

def vista_listas(parent):
    titulo(
        parent,
        "Control de asistencia",
        "Marca asistencia, inasistencia o justificante directamente en cada alumno."
    )

    barra = tk.Frame(parent, bg=BLANCO)
    barra.pack(fill="x", padx=24, pady=(0, 6))

    tk.Label(
        barra,
        text="Fecha:",
        bg=BLANCO,
        fg=AZUL,
        font=("Segoe UI", 10, "bold")
    ).pack(side="left")

    fecha = tk.Entry(
        barra,
        width=13,
        font=("Segoe UI", 10),
        bg=INPUT_BG,
        relief="flat"
    )

    fecha.insert(0, hoy())
    fecha.pack(side="left", padx=8, ipady=6)

    tk.Label(
        barra,
        text="Grupo:",
        bg=BLANCO,
        fg=AZUL,
        font=("Segoe UI", 10, "bold")
    ).pack(side="left", padx=(14, 4))

    grupo = ttk.Combobox(
        barra,
        width=10,
        values=sorted({a["grupo"] for a in datos["alumnos"]}) or ["5° A", "5° B", "5° C"],
        state="readonly"
    )

    grupo.set("5° B" if "5° B" in grupo["values"] else grupo["values"][0])
    grupo.pack(side="left")

    lista_frame = crear_scroll(parent)

    def marcar(matricula, estado):
        dia = fecha.get().strip()

        try:
            datetime.strptime(dia, "%Y-%m-%d")
        except ValueError:
            messagebox.showerror(
                "Fecha incorrecta",
                "Usa el formato AAAA-MM-DD."
            )
            return

        datos["asistencias"].setdefault(dia, {})
        estado_anterior = datos["asistencias"][dia].get(matricula)
        total_notificaciones_anterior = len(datos["notificaciones"])
        datos["asistencias"][dia][matricula] = estado
        revisar_alerta_inasistencias(matricula)

        if guardar_datos():
            actualizar()
        else:
            datos["asistencias"][dia][matricula] = estado_anterior
            if estado_anterior is None:
                datos["asistencias"][dia].pop(matricula, None)
            del datos["notificaciones"][total_notificaciones_anterior:]

    def actualizar():
        for w in lista_frame.winfo_children():
            w.destroy()

        lista_frame.columnconfigure(0, weight=1)
        lista_frame.columnconfigure(1, weight=0)

        for txt, col in [
            ("NOMBRE DEL ALUMNO", 0),
            ("ACCIONES", 1)
        ]:
            tk.Label(
                lista_frame,
                text=txt,
                bg=BLANCO,
                fg=GRIS,
                font=("Segoe UI", 8, "bold")
            ).grid(
                row=0,
                column=col,
                sticky="w",
                padx=10,
                pady=(0, 8)
            )

        dia = fecha.get().strip()
        fila = 1

        for a in ordenar_alumnos():
            if a["grupo"] != grupo.get():
                continue

            estado = datos["asistencias"].get(
                dia, {}
            ).get(a["id"], "Sin registrar")

            fila_alumno(
                lista_frame,
                fila,
                a["id"],
                a["nombre"],
                estado,
                True,
                marcar
            )

            fila += 1

    boton(
        barra,
        "↻ Actualizar",
        actualizar,
        color="#eef2f7",
        fg=AZUL
    ).pack(side="right")

    actualizar()


# =====================================================
# VISTA ALUMNOS DOCENTE
# =====================================================

def vista_alumnos(parent):
    titulo(
        parent,
        "Registro de alumnos",
        "Agrega alumnos y controla su asistencia desde aquí."
    )

    def marcar(matricula, estado):
        dia = hoy()

        datos["asistencias"].setdefault(dia, {})
        estado_anterior = datos["asistencias"][dia].get(matricula)
        total_notificaciones_anterior = len(datos["notificaciones"])
        datos["asistencias"][dia][matricula] = estado
        revisar_alerta_inasistencias(matricula)

        if guardar_datos():
            actualizar()
            messagebox.showinfo(
                "Listo",
                f"Se registro: {estado}"
            )
        else:
            datos["asistencias"][dia][matricula] = estado_anterior
            if estado_anterior is None:
                datos["asistencias"][dia].pop(matricula, None)
            del datos["notificaciones"][total_notificaciones_anterior:]

    def actualizar():
        for w in lista_frame.winfo_children():
            w.destroy()

        lista_frame.columnconfigure(0, weight=1)
        lista_frame.columnconfigure(1, weight=0)

        for col, txt in enumerate([
            "NOMBRE DEL ALUMNO",
            "GRUPO"
        ]):
            tk.Label(
                lista_frame,
                text=txt,
                bg=BLANCO,
                fg=GRIS,
                font=("Segoe UI", 8, "bold")
            ).grid(
                row=0,
                column=col,
                sticky="w",
                padx=10,
                pady=(0, 8)
            )

        for i, a in enumerate(ordenar_alumnos(), start=1):
            fila_alumno(
                lista_frame,
                i,
                a["id"],
                a["nombre"],
                a["grupo"],
                False,
                marcar,
                mostrar_estado=False
            )

    def agregar():
        v = tk.Toplevel(root)
        v.title("Agregar alumno")
        v.geometry("380x250")
        v.configure(bg=BLANCO)
        v.transient(root)
        v.grab_set()

        tk.Label(v, text="Nombre completo", bg=BLANCO, fg=AZUL).pack(
            anchor="w", padx=20, pady=(20, 4)
        )
        nombre = tk.Entry(v)
        nombre.pack(fill="x", padx=20, ipady=6)

        tk.Label(v, text="Grupo", bg=BLANCO, fg=AZUL).pack(
            anchor="w", padx=20, pady=(12, 4)
        )
        grupo = ttk.Combobox(v, values=["5° A", "5° B", "5° C"], state="readonly")
        grupo.set("5° B")
        grupo.pack(fill="x", padx=20)

        def guardar():
            n = nombre.get().strip()
            g = grupo.get().strip()
            if not n or not g:
                messagebox.showwarning(
                    "Datos incompletos", "Escribe el nombre y selecciona el grupo.", parent=v
                )
                return

            numero = siguiente_numero_lista(g)
            datos["alumnos"].append({
                "id": nuevo_id_alumno(),
                "nombre": n,
                "grupo": g,
                "numero_lista": numero,
                "tutor": tutor,
                "telefono_tutor": telefono_tutor
            })
            if guardar_datos():
                actualizar()
                v.destroy()
                messagebox.showinfo(
                    "Alumno registrado",
                    f"{n} se registró correctamente.\nNúmero de lista: {numero}"
                )
            else:
                datos["alumnos"].pop()

        boton(v, "Guardar alumno", guardar).pack(pady=18)

    boton(
        parent,
        "+ Agregar alumno",
        agregar,
        color=VERDE
    ).pack(anchor="w", padx=24, pady=5)

    lista_frame = crear_scroll(parent)
    actualizar()


# =====================================================
# VISTA ALUMNOS Y DOCENTES DIRECCION
# =====================================================

def vista_alumnos_docentes_director(parent):
    # Toda la pantalla es desplazable para que los botones nunca queden
    # fuera de la ventana, incluso en monitores con poca altura.
    pagina = tk.Frame(parent, bg=BLANCO)
    pagina.pack(fill="both", expand=True)

    canvas = tk.Canvas(pagina, bg=BLANCO, highlightthickness=0)
    barra_vertical = ttk.Scrollbar(pagina, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=barra_vertical.set)
    barra_vertical.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)

    contenido = tk.Frame(canvas, bg=BLANCO)
    ventana_canvas = canvas.create_window((0, 0), window=contenido, anchor="nw")

    def ajustar_region(_event=None):
        canvas.configure(scrollregion=canvas.bbox("all"))

    def ajustar_ancho(event):
        canvas.itemconfigure(ventana_canvas, width=event.width)

    contenido.bind("<Configure>", ajustar_region)
    canvas.bind("<Configure>", ajustar_ancho)

    # Rueda del mouse para desplazarse por la pantalla.
    def rueda_mouse(event):
        canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    canvas.bind_all("<MouseWheel>", rueda_mouse)

    titulo(
        contenido,
        "Alumnos y Docentes",
        "Solo Direccion puede agregar, ver y eliminar alumnos y docentes."
    )

    contenedor = tk.Frame(contenido, bg=BLANCO)

    contenedor.pack(
        fill="both",
        expand=True,
        padx=20,
        pady=5
    )

    contenedor.columnconfigure(0, weight=1)
    contenedor.columnconfigure(1, weight=1)

    # COLUMNA ALUMNOS
    col_a = tk.Frame(
        contenedor,
        bg=BLANCO,
        highlightbackground=GRIS_SUAVE,
        highlightthickness=1
    )

    col_a.grid(
        row=0,
        column=0,
        sticky="nsew",
        padx=(0, 8),
        pady=5
    )

    tk.Label(
        col_a,
        text="AGREGAR ALUMNO NUEVO",
        bg=BLANCO,
        fg=AZUL,
        font=("Segoe UI", 11, "bold")
    ).pack(anchor="w", padx=16, pady=(14, 4))

    tk.Label(
        col_a,
        text="Se agrega a la lista general y a Pasar Lista.",
        bg=BLANCO,
        fg=GRIS,
        font=("Segoe UI", 9)
    ).pack(anchor="w", padx=16)

    form_a = tk.Frame(col_a, bg=BLANCO)
    form_a.pack(fill="x", padx=16, pady=8)

    tk.Label(
        form_a,
        text="Nombre completo",
        bg=BLANCO,
        fg=AZUL
    ).pack(anchor="w")

    e_nombre_a = tk.Entry(form_a, bg=INPUT_BG)
    e_nombre_a.pack(fill="x", ipady=7, pady=(2, 8))

    tk.Label(form_a, text="Nombre del tutor", bg=BLANCO, fg=AZUL).pack(anchor="w")
    e_tutor_a = tk.Entry(form_a, bg=INPUT_BG)
    e_tutor_a.pack(fill="x", ipady=7, pady=(2, 8))

    tk.Label(form_a, text="Teléfono del tutor", bg=BLANCO, fg=AZUL).pack(anchor="w")
    e_telefono_tutor_a = tk.Entry(form_a, bg=INPUT_BG)
    e_telefono_tutor_a.pack(fill="x", ipady=7, pady=(2, 8))

    tk.Label(
        form_a,
        text="Grupo",
        bg=BLANCO,
        fg=AZUL
    ).pack(anchor="w")

    e_grupo_a = ttk.Combobox(
        form_a,
        values=["5° A", "5° B", "5° C"],
        state="readonly"
    )

    e_grupo_a.set("5° B")
    e_grupo_a.pack(fill="x", pady=(2, 8))

    tabla_a = ttk.Treeview(
        col_a,
        columns=("Numero", "Nombre", "Grupo"),
        show="headings",
        height=5
    )

    tabla_a.heading("Numero", text="No. Lista")
    tabla_a.heading("Nombre", text="Nombre")
    tabla_a.heading("Grupo", text="Grupo")

    tabla_a.column("Numero", width=75, anchor="center")
    tabla_a.column("Nombre", width=200, anchor="w")
    tabla_a.column("Grupo", width=70, anchor="center")

    tabla_a.pack(
        fill="x",
        expand=False,
        padx=12,
        pady=6
    )

    def actualizar_alumnos():
        tabla_a.delete(*tabla_a.get_children())

        for a in ordenar_alumnos():
            tabla_a.insert(
                "",
                "end",
                iid=a["id"],
                values=(
                    a["numero_lista"],
                    a["nombre"],
                    a["grupo"]
                )
            )

    estado_edicion_alumno = {"id": None}

    def guardar_alumno():
        n = e_nombre_a.get().strip()
        tutor = e_tutor_a.get().strip()
        telefono_tutor = e_telefono_tutor_a.get().strip()
        g = e_grupo_a.get().strip()

        if not n or not tutor or not telefono_tutor or not g:
            messagebox.showwarning(
                "Datos incompletos",
                "Escribe el nombre del alumno, nombre y teléfono del tutor, y selecciona el grupo."
            )
            return

        alumno_id = estado_edicion_alumno["id"]
        if alumno_id:
            alumno = alumno_por_id(alumno_id)
            if alumno:
                grupo_anterior = alumno["grupo"]
                alumno["nombre"] = n
                alumno["grupo"] = g
                alumno["tutor"] = tutor
                alumno["telefono_tutor"] = telefono_tutor
                if grupo_anterior != g:
                    alumno["numero_lista"] = siguiente_numero_lista(g)
                numero = alumno["numero_lista"]
            titulo_accion = "Alumno actualizado"
            mensaje_accion = f"{n} se actualizó correctamente.\nNúmero de lista: {numero}"
        else:
            numero = siguiente_numero_lista(g)
            datos["alumnos"].append({
                "id": nuevo_id_alumno(),
                "nombre": n,
                "grupo": g,
                "numero_lista": numero,
                "tutor": tutor,
                "telefono_tutor": telefono_tutor
            })
            titulo_accion = "Alumno agregado"
            mensaje_accion = f"{n} se agregó correctamente.\nNúmero de lista: {numero}"

        if guardar_datos():
            estado_edicion_alumno["id"] = None
            actualizar_alumnos()
            e_nombre_a.delete(0, "end")
            e_tutor_a.delete(0, "end")
            e_telefono_tutor_a.delete(0, "end")
            e_grupo_a.set("5° B")
            messagebox.showinfo(titulo_accion, mensaje_accion)

    def borrar_alumno():
        sel = tabla_a.selection()

        if not sel:
            messagebox.showwarning(
                "Selecciona",
                "Selecciona un alumno para borrar."
            )
            return

        mat = sel[0]

        confirmar = messagebox.askyesno(
            "Eliminar alumno",
            "¿Seguro que deseas eliminar este alumno?"
        )

        if not confirmar:
            return

        anterior = datos["alumnos"]

        datos["alumnos"] = [
            a for a in anterior
            if a["id"] != mat
        ]

        if guardar_datos():
            actualizar_alumnos()
            messagebox.showinfo(
                "Eliminado",
                "Alumno eliminado."
            )
        else:
            datos["alumnos"] = anterior

    def editar_alumno():
        sel = tabla_a.selection()
        if not sel:
            messagebox.showwarning("Selecciona", "Selecciona un alumno para editar.")
            return
        alumno = alumno_por_id(sel[0])
        if not alumno:
            return
        estado_edicion_alumno["id"] = alumno["id"]
        e_nombre_a.delete(0, "end")
        e_nombre_a.insert(0, alumno["nombre"])
        e_grupo_a.set(alumno["grupo"])
        e_tutor_a.delete(0, "end")
        e_tutor_a.insert(0, alumno.get("tutor", ""))
        e_telefono_tutor_a.delete(0, "end")
        e_telefono_tutor_a.insert(0, alumno.get("telefono_tutor", ""))
        messagebox.showinfo("Editar alumno", "Modifica los datos y pulsa Agregar / Guardar cambios.")

    def carga_masiva_alumnos():
        ruta = filedialog.askopenfilename(
            title="Seleccionar archivo de alumnos",
            filetypes=[("Archivos CSV", "*.csv"), ("Todos los archivos", "*.*")]
        )
        if not ruta:
            return

        agregados = 0
        omitidos = []
        nuevos = []
        try:
            # El archivo debe contener encabezados: Nombre y Grupo.
            with open(ruta, "r", encoding="utf-8-sig", newline="") as archivo:
                muestra = archivo.read(2048)
                archivo.seek(0)
                try:
                    dialecto = csv.Sniffer().sniff(muestra, delimiters=",;\\t")
                except csv.Error:
                    dialecto = csv.excel
                lector = csv.DictReader(archivo, dialect=dialecto)
                if not lector.fieldnames:
                    raise ValueError("El CSV debe incluir encabezados Nombre y Grupo.")

                encabezados = {h.strip().lower(): h for h in lector.fieldnames if h}
                campo_nombre = encabezados.get("nombre") or encabezados.get("nombre completo")
                campo_grupo = encabezados.get("grupo")
                if not campo_nombre or not campo_grupo:
                    raise ValueError("Faltan columnas. Usa los encabezados: Nombre, Grupo.")

                for numero_fila, fila_csv in enumerate(lector, start=2):
                    nombre = (fila_csv.get(campo_nombre) or "").strip()
                    grupo_csv = (fila_csv.get(campo_grupo) or "").strip()
                    if not nombre or not grupo_csv:
                        omitidos.append(f"Fila {numero_fila}: falta nombre o grupo")
                        continue
                    if grupo_csv not in ("5° A", "5° B", "5° C"):
                        omitidos.append(f"Fila {numero_fila}: grupo no válido ({grupo_csv})")
                        continue
                    if any(a["nombre"].strip().casefold() == nombre.casefold()
                           and a["grupo"] == grupo_csv for a in datos["alumnos"]) or any(
                           a["nombre"].strip().casefold() == nombre.casefold()
                           and a["grupo"] == grupo_csv for a in nuevos):
                        omitidos.append(f"Fila {numero_fila}: alumno duplicado ({nombre})")
                        continue

                    numero_lista = siguiente_numero_lista(grupo_csv)
                    # Considera también los alumnos agregados en este mismo archivo.
                    numero_lista += sum(1 for a in nuevos if a["grupo"] == grupo_csv)
                    nuevos.append({
                        "id": nuevo_id_alumno(),
                        "nombre": nombre,
                        "grupo": grupo_csv,
                        "numero_lista": numero_lista
                    })
                    agregados += 1

            if not nuevos:
                detalle = "\\n".join(omitidos[:12]) or "No se encontraron alumnos válidos."
                messagebox.showwarning("Carga masiva", detalle)
                return

            anteriores = list(datos["alumnos"])
            datos["alumnos"].extend(nuevos)
            if guardar_datos():
                actualizar_alumnos()
                resumen = f"Se agregaron {agregados} alumnos."
                if omitidos:
                    resumen += f"\\nSe omitieron {len(omitidos)} filas."
                    resumen += "\\n" + "\\n".join(omitidos[:8])
                messagebox.showinfo("Carga masiva terminada", resumen)
            else:
                datos["alumnos"] = anteriores
        except Exception as e:
            messagebox.showerror("Error en carga masiva", str(e))

    def descargar_plantilla_csv():
        ruta = filedialog.asksaveasfilename(
            title="Guardar plantilla de alumnos",
            defaultextension=".csv",
            initialfile="plantilla_alumnos.csv",
            filetypes=[("Archivos CSV", "*.csv")]
        )
        if ruta:
            with open(ruta, "w", encoding="utf-8-sig", newline="") as archivo:
                escritor = csv.writer(archivo)
                escritor.writerow(["Nombre", "Grupo"])
                escritor.writerow(["Ejemplo Apellido", "5° A"])
            messagebox.showinfo("Plantilla", "Plantilla CSV guardada correctamente.")

    # Barra de acciones en dos columnas para que TODOS los botones se vean.
    # Alumnos y docentes usan exactamente el mismo orden y distribución.
    btns_a = tk.Frame(col_a, bg=BLANCO)
    btns_a.pack(fill="x", padx=12, pady=(0, 12))
    btns_a.grid_columnconfigure(0, weight=1, uniform="acciones_alumnos")
    btns_a.grid_columnconfigure(1, weight=1, uniform="acciones_alumnos")

    boton(btns_a, "Carga masiva CSV", carga_masiva_alumnos,
          color="#dbeafe", fg=AZUL).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
    boton(btns_a, "Plantilla CSV", descargar_plantilla_csv,
          color="#eef2f7", fg=AZUL).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
    boton(btns_a, "Agregar / Guardar cambios", guardar_alumno,
          color=VERDE).grid(row=1, column=0, sticky="ew", padx=3, pady=3)
    boton(btns_a, "Editar", editar_alumno,
          color="#fef3c7", fg="#92400e").grid(row=1, column=1, sticky="ew", padx=3, pady=3)
    boton(btns_a, "Borrar", borrar_alumno,
          color="#fee2e2", fg="#991b1b").grid(row=2, column=0, columnspan=2, sticky="ew", padx=3, pady=3)

    # COLUMNA DOCENTES
    col_d = tk.Frame(
        contenedor,
        bg=BLANCO,
        highlightbackground=GRIS_SUAVE,
        highlightthickness=1
    )

    col_d.grid(
        row=0,
        column=1,
        sticky="nsew",
        padx=(8, 0),
        pady=5
    )

    tk.Label(
        col_d,
        text="AGREGAR DOCENTE NUEVO",
        bg=BLANCO,
        fg=AZUL,
        font=("Segoe UI", 11, "bold")
    ).pack(anchor="w", padx=16, pady=(14, 4))

    tk.Label(
        col_d,
        text="Registra docentes para que aparezcan en el sistema.",
        bg=BLANCO,
        fg=GRIS,
        font=("Segoe UI", 9)
    ).pack(anchor="w", padx=16)

    form_d = tk.Frame(col_d, bg=BLANCO)
    form_d.pack(fill="x", padx=16, pady=8)

    tk.Label(
        form_d,
        text="Nombre completo",
        bg=BLANCO,
        fg=AZUL
    ).pack(anchor="w")

    e_nombre_d = tk.Entry(form_d, bg=INPUT_BG)
    e_nombre_d.pack(fill="x", ipady=7, pady=(2, 8))

    tk.Label(
        form_d,
        text="Grupo",
        bg=BLANCO,
        fg=AZUL
    ).pack(anchor="w")

    e_grupo_d = ttk.Combobox(
        form_d,
        values=["Por asignar", "5° A", "5° B", "5° C"],
        state="readonly"
    )
    e_grupo_d.set("Por asignar")
    e_grupo_d.pack(fill="x", pady=(2, 8))

    tk.Label(
        form_d,
        text="Correo institucional",
        bg=BLANCO,
        fg=AZUL
    ).pack(anchor="w")

    e_correo_d = tk.Entry(form_d, bg=INPUT_BG)
    e_correo_d.pack(fill="x", ipady=7, pady=(2, 8))

    tk.Label(form_d, text="Contraseña de acceso", bg=BLANCO, fg=AZUL).pack(anchor="w")
    e_contrasena_d = tk.Entry(form_d, bg=INPUT_BG, show="*")
    e_contrasena_d.pack(fill="x", ipady=7, pady=(2, 8))

    tabla_d = ttk.Treeview(
        col_d,
        columns=("Nombre", "Grupo", "Correo"),
        show="headings",
        height=5
    )

    for c in ("Nombre", "Grupo", "Correo"):
        tabla_d.heading(c, text=c)

    tabla_d.column("Nombre", width=160, anchor="w")
    tabla_d.column("Grupo", width=110, anchor="center")
    tabla_d.column("Correo", width=180, anchor="w")

    tabla_d.pack(
        fill="x",
        expand=False,
        padx=12,
        pady=6
    )

    def actualizar_docentes():
        tabla_d.delete(*tabla_d.get_children())

        for d in ordenar_docentes():
            tabla_d.insert(
                "",
                "end",
                iid=d["id"],
                values=(
                    d["nombre"],
                    d["grupo"],
                    d["correo"]
                )
            )

    estado_edicion_docente = {"id": None}

    def guardar_docente():
        n = e_nombre_d.get().strip()
        grupo_docente = e_grupo_d.get().strip()
        cor = e_correo_d.get().strip()
        contrasena_docente = e_contrasena_d.get().strip()

        if not n or not grupo_docente or not cor:
            messagebox.showwarning("Datos incompletos", "Escribe nombre, grupo y correo institucional.")
            return

        if not estado_edicion_docente["id"] and not contrasena_docente:
            messagebox.showwarning("Contraseña requerida", "Asigna una contraseña para que el docente pueda ingresar.")
            return

        if contrasena_docente and len(contrasena_docente) < 6:
            messagebox.showwarning("Contraseña débil", "La contraseña debe tener al menos 6 caracteres.")
            return

        if not n or not grupo_docente:
            messagebox.showwarning(
                "Datos incompletos",
                "Escribe el nombre y selecciona el grupo."
            )
            return

        docente_id = estado_edicion_docente["id"]
        if docente_id:
            docente = next((d for d in datos["docentes"] if d["id"] == docente_id), None)
            if docente:
                docente.update({"nombre": n, "grupo": grupo_docente, "correo": cor})
                if contrasena_docente:
                    docente["password_hash"] = hashlib.sha256(contrasena_docente.encode("utf-8")).hexdigest()
            titulo_accion = "Docente actualizado"
            mensaje_accion = f"{n} se actualizó correctamente."
        else:
            nuevo_id = f"D{len(datos['docentes']) + 1:03d}"
            while any(d["id"] == nuevo_id for d in datos["docentes"]):
                nuevo_id = f"D{int(nuevo_id[1:]) + 1:03d}"
            datos["docentes"].append({
                "id": nuevo_id,
                "nombre": n,
                "grupo": grupo_docente,
                "correo": cor,
                "password_hash": hashlib.sha256(contrasena_docente.encode("utf-8")).hexdigest()
            })
            titulo_accion = "Docente agregado"
            mensaje_accion = f"{n} se agregó correctamente."

        if guardar_datos():
            estado_edicion_docente["id"] = None
            actualizar_docentes()
            e_nombre_d.delete(0, "end")
            e_correo_d.delete(0, "end")
            e_contrasena_d.delete(0, "end")
            e_grupo_d.set("Por asignar")
            messagebox.showinfo(titulo_accion, mensaje_accion)

    def borrar_docente():
        sel = tabla_d.selection()

        if not sel:
            messagebox.showwarning(
                "Selecciona",
                "Selecciona un docente para borrar."
            )
            return

        docente_id = sel[0]

        anterior = datos["docentes"]

        datos["docentes"] = [
            d for d in anterior
            if d["id"] != docente_id
        ]

        if guardar_datos():
            actualizar_docentes()
            messagebox.showinfo(
                "Eliminado",
                "Docente eliminado."
            )
        else:
            datos["docentes"] = anterior

    def editar_docente():
        sel = tabla_d.selection()
        if not sel:
            messagebox.showwarning("Selecciona", "Selecciona un docente para editar.")
            return
        docente_id = sel[0]
        docente = next((d for d in datos["docentes"] if d["id"] == docente_id), None)
        if not docente:
            return
        estado_edicion_docente["id"] = docente_id
        e_nombre_d.delete(0, "end")
        e_nombre_d.insert(0, docente["nombre"])
        e_grupo_d.set(docente.get("grupo", "Por asignar"))
        e_correo_d.delete(0, "end")
        e_correo_d.insert(0, docente.get("correo", ""))
        e_contrasena_d.delete(0, "end")
        messagebox.showinfo("Editar docente", "Puedes dejar la contraseña vacía para conservar la actual; escribe una nueva para cambiarla.")
        return
        messagebox.showinfo("Editar docente", "Modifica los datos y pulsa Agregar / Guardar cambios.")

    def carga_masiva_docentes():
        ruta = filedialog.askopenfilename(
            title="Seleccionar archivo de docentes",
            filetypes=[("Archivos CSV", "*.csv"), ("Todos los archivos", "*.*")]
        )
        if not ruta:
            return
        nuevos = []
        omitidos = []
        try:
            with open(ruta, "r", encoding="utf-8-sig", newline="") as archivo:
                muestra = archivo.read(2048)
                archivo.seek(0)
                try:
                    dialecto = csv.Sniffer().sniff(muestra, delimiters=",;\t")
                except csv.Error:
                    dialecto = csv.excel
                lector = csv.DictReader(archivo, dialect=dialecto)
                if not lector.fieldnames:
                    raise ValueError("El CSV debe incluir Nombre, Grupo y Correo.")
                encabezados = {h.strip().lower(): h for h in lector.fieldnames if h}
                campo_nombre = encabezados.get("nombre") or encabezados.get("nombre completo")
                campo_grupo = encabezados.get("grupo")
                campo_correo = encabezados.get("correo") or encabezados.get("correo institucional")
                if not campo_nombre or not campo_grupo:
                    raise ValueError("Usa los encabezados: Nombre, Grupo, Correo. Correo puede quedar vacío.")
                for fila_num, fila in enumerate(lector, start=2):
                    nombre = (fila.get(campo_nombre) or "").strip()
                    grupo = (fila.get(campo_grupo) or "Por asignar").strip() or "Por asignar"
                    correo = (fila.get(campo_correo) or "").strip() if campo_correo else ""
                    if not nombre:
                        omitidos.append(f"Fila {fila_num}: falta nombre")
                        continue
                    if grupo not in ("Por asignar", "5° A", "5° B", "5° C"):
                        omitidos.append(f"Fila {fila_num}: grupo no válido ({grupo})")
                        continue
                    repetido = any(d["nombre"].strip().casefold() == nombre.casefold() for d in datos["docentes"] + nuevos)
                    if repetido:
                        omitidos.append(f"Fila {fila_num}: docente duplicado ({nombre})")
                        continue
                    nuevo_id = f"D{len(datos['docentes']) + len(nuevos) + 1:03d}"
                    while any(d["id"] == nuevo_id for d in datos["docentes"] + nuevos):
                        nuevo_id = f"D{int(nuevo_id[1:]) + 1:03d}"
                    nuevos.append({"id": nuevo_id, "nombre": nombre, "grupo": grupo, "correo": correo})
            if not nuevos:
                messagebox.showwarning("Carga masiva", "No se encontraron docentes válidos.\n" + "\n".join(omitidos[:10]))
                return
            anteriores = list(datos["docentes"])
            datos["docentes"].extend(nuevos)
            if guardar_datos():
                actualizar_docentes()
                resumen = f"Se agregaron {len(nuevos)} docentes."
                if omitidos:
                    resumen += f"\nSe omitieron {len(omitidos)} filas.\n" + "\n".join(omitidos[:8])
                messagebox.showinfo("Carga masiva terminada", resumen)
            else:
                datos["docentes"] = anteriores
        except Exception as e:
            messagebox.showerror("Error en carga masiva", str(e))

    def plantilla_docentes_csv():
        ruta = filedialog.asksaveasfilename(
            title="Guardar plantilla de docentes", defaultextension=".csv",
            initialfile="plantilla_docentes.csv", filetypes=[("Archivos CSV", "*.csv")]
        )
        if ruta:
            with open(ruta, "w", encoding="utf-8-sig", newline="") as archivo:
                escritor = csv.writer(archivo)
                escritor.writerow(["Nombre", "Grupo", "Correo"])
                escritor.writerow(["Ejemplo Docente", "5° A", "docente@escuela.com"])
            messagebox.showinfo("Plantilla", "Plantilla CSV de docentes guardada correctamente.")

    # Mismos cinco botones y misma distribución que en Alumnos.
    btns_d = tk.Frame(col_d, bg=BLANCO)
    btns_d.pack(fill="x", padx=12, pady=(0, 12))
    btns_d.grid_columnconfigure(0, weight=1, uniform="acciones_docentes")
    btns_d.grid_columnconfigure(1, weight=1, uniform="acciones_docentes")

    boton(btns_d, "Carga masiva CSV", carga_masiva_docentes,
          color="#dbeafe", fg=AZUL).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
    boton(btns_d, "Plantilla CSV", plantilla_docentes_csv,
          color="#eef2f7", fg=AZUL).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
    boton(btns_d, "Agregar / Guardar cambios", guardar_docente,
          color=AZUL_BTN).grid(row=1, column=0, sticky="ew", padx=3, pady=3)
    boton(btns_d, "Editar", editar_docente,
          color="#fef3c7", fg="#92400e").grid(row=1, column=1, sticky="ew", padx=3, pady=3)
    boton(btns_d, "Borrar", borrar_docente,
          color="#fee2e2", fg="#991b1b").grid(row=2, column=0, columnspan=2, sticky="ew", padx=3, pady=3)

    actualizar_alumnos()
    actualizar_docentes()


# =====================================================
# INCIDENCIAS
# =====================================================

def vista_incidencias(parent):
    titulo(
        parent,
        "Registro de incidencias",
        "Registra el nivel de gravedad de la incidencia y consultalo abajo."
    )

    form = tk.Frame(parent, bg=BLANCO)
    form.pack(fill="x", padx=24)

    label_campo(form, "Alumno")

    alumnos_incidente = {etiqueta_alumno(a): a["id"] for a in ordenar_alumnos()}
    alumno = ttk.Combobox(
        form,
        width=40,
        values=list(alumnos_incidente.keys()),
        state="readonly"
    )

    alumno.pack(fill="x", ipady=4)

    label_campo(form, "Nivel de incidencia")

    tipo = ttk.Combobox(
        form,
        values=[
            "Intermedio",
            "Medio",
            "Alto"
        ],
        state="readonly"
    )

    tipo.set("Intermedio")
    tipo.pack(fill="x", ipady=4)

    label_campo(form, "Descripcion")

    desc = tk.Text(
        form,
        height=3,
        bg=INPUT_BG,
        relief="flat"
    )

    desc.pack(fill="x", pady=2)

    tabla = crear_tabla(
        parent,
        ("Fecha", "Alumno", "Tipo", "Descripcion"),
        [100, 210, 110, 350]
    )

    def actualizar():
        tabla.delete(*tabla.get_children())

        for r in reversed(datos["incidencias"]):
            tabla.insert(
                "",
                "end",
                values=(
                    fecha_bonita(r["fecha"]),
                    r["alumno"],
                    r["tipo"],
                    r["descripcion"]
                )
            )

    def guardar():
        sel = alumno.get().strip()
        descripcion = desc.get("1.0", "end").strip()

        if not sel or not descripcion:
            messagebox.showwarning(
                "Datos incompletos",
                "Selecciona un alumno y escribe la descripcion."
            )
            return

        datos["incidencias"].append({
            "fecha": hoy(),
            "matricula": alumnos_incidente[sel],
            "alumno": sel,
            "tipo": tipo.get(),
            "descripcion": descripcion
        })

        if guardar_datos():
            desc.delete("1.0", "end")
            actualizar()

            messagebox.showinfo(
                "Incidencia guardada",
                "El registro se guardo correctamente."
            )

    boton(
        form,
        "Guardar incidencia",
        guardar
    ).pack(anchor="e", pady=12)

    actualizar()


# =====================================================
# JUSTIFICANTES
# =====================================================

def vista_justificantes(parent):
    titulo(
        parent,
        "Justificantes de faltas",
        "Al guardar, la falta pasa automaticamente a Justificada."
    )

    form = tk.Frame(parent, bg=BLANCO)
    form.pack(fill="x", padx=24)

    label_campo(form, "Alumno")
    alumnos_justificante = {etiqueta_alumno(a): a["id"] for a in ordenar_alumnos()}
    alumno_justificante = ttk.Combobox(
        form,
        values=list(alumnos_justificante.keys()),
        state="readonly"
    )
    alumno_justificante.pack(fill="x", ipady=4)

    label_campo(form, "Fecha de la falta (AAAA-MM-DD)")
    fecha = entrada_estilo(form, hoy())

    label_campo(form, "Motivo")

    motivo = tk.Text(
        form,
        height=3,
        bg=INPUT_BG,
        relief="flat"
    )

    motivo.pack(fill="x")

    tabla = crear_tabla(
        parent,
        ("Registro", "Alumno", "Fecha de falta", "Motivo"),
        [90, 220, 150, 350]
    )

    def actualizar():
        tabla.delete(*tabla.get_children())

        for i, r in enumerate(
            reversed(datos["justificantes"]), 1
        ):
            tabla.insert(
                "",
                "end",
                values=(
                    i,
                    r.get("alumno", (alumno_por_id(r["matricula"]) or {}).get("nombre", "Alumno")),
                    fecha_bonita(r["fecha"]),
                    r["motivo"]
                )
            )

    def guardar():
        seleccion = alumno_justificante.get().strip()
        m = alumnos_justificante.get(seleccion)
        f = fecha.get().strip()
        mot = motivo.get("1.0", "end").strip()

        if not m:
            messagebox.showwarning(
                "Alumno",
                "Selecciona un alumno de la lista."
            )
            return

        try:
            datetime.strptime(f, "%Y-%m-%d")
        except ValueError:
            messagebox.showerror(
                "Fecha",
                "Usa el formato AAAA-MM-DD."
            )
            return

        if not mot:
            messagebox.showwarning(
                "Motivo",
                "Escribe el motivo."
            )
            return

        datos["justificantes"].append({
            "matricula": m,
            "alumno": seleccion,
            "fecha": f,
            "motivo": mot
        })

        datos["asistencias"].setdefault(f, {})
        datos["asistencias"][f][m] = "Justificada"

        if guardar_datos():
            motivo.delete("1.0", "end")
            actualizar()

            messagebox.showinfo(
                "Justificante",
                "Justificante registrado correctamente."
            )

    boton(
        form,
        "Guardar justificante",
        guardar
    ).pack(anchor="e", pady=12)

    actualizar()


# =====================================================
# REPORTES
# =====================================================

def vista_reportes(parent):
    titulo(
        parent,
        "Reportes escolares",
        "Crea reportes y exportalos a TXT para imprimir."
    )

    form = tk.Frame(parent, bg=BLANCO)
    form.pack(fill="x", padx=24)

    label_campo(form, "Titulo del reporte")
    titulo_reporte = entrada_estilo(form)

    label_campo(form, "Contenido")

    contenido_reporte = tk.Text(
        form,
        height=4,
        bg=INPUT_BG,
        relief="flat"
    )

    contenido_reporte.pack(fill="x")

    tabla = crear_tabla(
        parent,
        ("Fecha", "Titulo", "Responsable", "Contenido"),
        [100, 200, 130, 350]
    )

    def actualizar():
        tabla.delete(*tabla.get_children())

        for r in reversed(datos["reportes"]):
            tabla.insert(
                "",
                "end",
                values=(
                    fecha_bonita(r["fecha"]),
                    r["titulo"],
                    r["responsable"],
                    r["contenido"]
                )
            )

    def crear():
        t = titulo_reporte.get().strip()
        c = contenido_reporte.get("1.0", "end").strip()

        if not t or not c:
            messagebox.showwarning(
                "Reporte",
                "Escribe titulo y contenido."
            )
            return

        datos["reportes"].append({
            "fecha": hoy(),
            "titulo": t,
            "responsable": (
                "Direccion"
                if rol_actual == "director"
                else "Docente"
            ),
            "contenido": c
        })

        reporte = datos["reportes"][-1]
        agregar_notificacion(
            "Reporte",
            f"Nuevo reporte: {t}",
            f"Se registró un reporte por {reporte['responsable']}: {c}"
        )

        if guardar_datos():
            titulo_reporte.delete(0, "end")
            contenido_reporte.delete("1.0", "end")
            actualizar()

            messagebox.showinfo(
                "Reporte",
                "Reporte guardado correctamente. Se notificó a Direccion."
            )
        else:
            datos["reportes"].pop()
            datos["notificaciones"].pop()

    botones = tk.Frame(form, bg=BLANCO)
    botones.pack(fill="x", pady=10)

    boton(
        botones,
        "Guardar reporte",
        crear
    ).pack(side="left")

    def exportar():
        sel = tabla.selection()

        if sel:
            v = tabla.item(sel[0], "values")

            texto = (
                "REPORTE ESCOLAR\n"
                "Escuela Primaria Nezahualcoyotl\n\n"
                f"Fecha: {v[0]}\n"
                f"Titulo: {v[1]}\n"
                f"Responsable: {v[2]}\n\n"
                f"{v[3]}\n"
            )
        else:
            texto = "REPORTES ESCOLARES\n\n"

            for r in datos["reportes"]:
                texto += (
                    f"Fecha: {r['fecha']}\n"
                    f"Titulo: {r['titulo']}\n"
                    f"Responsable: {r['responsable']}\n"
                    f"{r['contenido']}\n\n"
                    + "-" * 40 + "\n"
                )

        ruta = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Archivo de texto", "*.txt")],
            title="Guardar reporte"
        )

        if ruta:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(texto)

            messagebox.showinfo(
                "Exportacion",
                "Reporte exportado."
            )

    boton(
        botones,
        "Exportar reporte",
        exportar,
        color="#eef2f7",
        fg=AZUL
    ).pack(side="left", padx=8)

    actualizar()


# =====================================================
# RESUMEN DE DIRECCION
# =====================================================

def vista_resumen(parent):
    titulo(
        parent,
        "Resumen general de Direccion",
        "Vista rapida de asistencia de hoy."
    )

    total = len(datos["alumnos"])

    presentes = sum(
        1
        for a in datos["alumnos"]
        if datos["asistencias"].get(
            hoy(), {}
        ).get(a["id"]) in ("Presente", "Retardo")
    )

    porcentaje = (
        round(presentes * 100 / total)
        if total else 0
    )

    tarjetas = tk.Frame(parent, bg=BLANCO)
    tarjetas.pack(fill="x", padx=18, pady=10)

    for nombre, valor, color in [
        ("ALUMNOS REGISTRADOS", str(total), AZUL),
        ("DOCENTES", str(len(datos["docentes"])), AZUL_BTN),
        ("ASISTENCIAS DE HOY", f"{porcentaje}%", "#16a34a")
    ]:
        c = tk.Frame(
            tarjetas,
            bg="#f8fafc",
            highlightbackground=GRIS_SUAVE,
            highlightthickness=1
        )

        c.pack(
            side="left",
            fill="both",
            expand=True,
            padx=5
        )

        tk.Frame(
            c,
            bg=color,
            height=4
        ).pack(fill="x")

        tk.Label(
            c,
            text=nombre,
            bg="#f8fafc",
            fg=GRIS,
            font=("Segoe UI", 8, "bold")
        ).pack(anchor="w", padx=10, pady=(10, 2))

        tk.Label(
            c,
            text=valor,
            bg="#f8fafc",
            fg=AZUL,
            font=("Segoe UI", 18, "bold")
        ).pack(anchor="w", padx=10, pady=(0, 10))

    tk.Label(
        parent,
        text="Asistencia de hoy por estado",
        bg=BLANCO,
        fg=AZUL,
        font=("Segoe UI", 12, "bold")
    ).pack(anchor="w", padx=20, pady=(12, 0))

    grafica = tk.Canvas(
        parent,
        bg=BLANCO,
        height=240,
        highlightthickness=0
    )

    grafica.pack(fill="x", padx=20, pady=10)

    estados = [
        "Presente",
        "Retardo",
        "Falta",
        "Justificada"
    ]

    colores = [
        "#16a34a",
        "#d97706",
        "#dc2626",
        "#2563eb"
    ]

    registros = datos["asistencias"].get(hoy(), {})

    conteos = [
        sum(1 for v in registros.values() if v == e)
        for e in estados
    ]

    maximo = max(conteos + [1])

    def dibujar(event=None):
        grafica.delete("all")

        ancho = max(grafica.winfo_width(), 400)

        grafica.create_line(
            35, 190, ancho - 15, 190,
            fill="#cbd5e1"
        )

        espacio = (ancho - 70) / len(estados)

        for i, estado in enumerate(estados):
            x = 40 + i * espacio
            alto = conteos[i] / maximo * 125

            grafica.create_rectangle(
                x + 10,
                185 - alto,
                x + espacio - 15,
                185,
                fill=colores[i],
                outline=""
            )

            grafica.create_text(
                x + espacio / 2,
                175 - alto,
                text=str(conteos[i]),
                fill=AZUL,
                font=("Segoe UI", 10, "bold")
            )

            grafica.create_text(
                x + espacio / 2,
                205,
                text=estado,
                fill=GRIS,
                font=("Segoe UI", 8)
            )

    grafica.bind("<Configure>", dibujar)
    dibujar()

    tk.Label(
        parent,
        text="Los datos de la grafica se calculan con la asistencia registrada para hoy.",
        bg=BLANCO,
        fg=GRIS,
        font=("Segoe UI", 9)
    ).pack(anchor="w", padx=20, pady=5)


# =====================================================
# ASISTENCIAS DIRECCION
# =====================================================

def vista_asistencias_director(parent):
    titulo(
        parent,
        "Consulta global de asistencias",
        "Consulta el estado de todos los alumnos por fecha."
    )

    barra = tk.Frame(parent, bg=BLANCO)
    barra.pack(fill="x", padx=24)

    tk.Label(
        barra,
        text="Fecha (AAAA-MM-DD):",
        bg=BLANCO,
        fg=AZUL,
        font=("Segoe UI", 10, "bold")
    ).pack(side="left")

    fecha = tk.Entry(
        barra,
        width=14,
        bg=INPUT_BG,
        relief="flat"
    )

    fecha.insert(0, hoy())
    fecha.pack(side="left", padx=8, ipady=6)

    tabla = crear_tabla(
        parent,
        ("Alumno", "Grupo", "Estado"),
        [320, 120, 160]
    )

    def actualizar():
        tabla.delete(*tabla.get_children())

        dia = fecha.get().strip()

        try:
            datetime.strptime(dia, "%Y-%m-%d")
        except ValueError:
            messagebox.showerror(
                "Fecha incorrecta",
                "Usa el formato AAAA-MM-DD."
            )
            return

        registros = datos["asistencias"].get(dia, {})

        for a in ordenar_alumnos():
            tabla.insert(
                "",
                "end",
                values=(
                    a["nombre"],
                    a["grupo"],
                    registros.get(a["id"], "Sin registrar")
                )
            )

    boton(
        barra,
        "Consultar",
        actualizar
    ).pack(side="left", padx=8)

    actualizar()


# =====================================================
# NOTIFICACIONES DIRECCION
# =====================================================

def vista_notificaciones_director(parent):
    titulo(
        parent,
        "Notificaciones de Direccion",
        "Avisos automaticos por tres inasistencias y por cada reporte registrado."
    )

    barra = tk.Frame(parent, bg=BLANCO)
    barra.pack(fill="x", padx=24, pady=(0, 6))

    tabla = crear_tabla(
        parent,
        ("Fecha", "Tipo", "Notificacion", "Detalle", "Estado"),
        [105, 120, 230, 430, 90]
    )

    def actualizar():
        tabla.delete(*tabla.get_children())
        for indice, n in enumerate(datos.get("notificaciones", [])):
            estado = "Leida" if n.get("leida") else "Nueva"
            tabla.insert(
                "",
                "end",
                iid=str(indice),
                values=(
                    fecha_bonita(n["fecha"]),
                    n["tipo"],
                    n["titulo"],
                    n["mensaje"],
                    estado
                )
            )

    def marcar_leida():
        seleccion = tabla.selection()
        if not seleccion:
            messagebox.showwarning("Notificaciones", "Selecciona una notificacion.")
            return
        indice = int(seleccion[0])
        datos["notificaciones"][indice]["leida"] = True
        if guardar_datos():
            actualizar()
        else:
            datos["notificaciones"][indice]["leida"] = False

    def marcar_todas():
        anteriores = [n.get("leida", False) for n in datos["notificaciones"]]
        for n in datos["notificaciones"]:
            n["leida"] = True
        if guardar_datos():
            actualizar()
        else:
            for n, valor in zip(datos["notificaciones"], anteriores):
                n["leida"] = valor

    boton(barra, "Marcar seleccionada como leida", marcar_leida,
          color="#dbeafe", fg=AZUL).pack(side="left", padx=(0, 8))
    boton(barra, "Marcar todas como leidas", marcar_todas,
          color="#eef2f7", fg=AZUL).pack(side="left")
    boton(barra, "Actualizar", actualizar).pack(side="right")

    actualizar()


# =====================================================
# CARTAS COMPROMISO
# =====================================================

def vista_cartas(parent):
    titulo(
        parent,
        "Crear carta compromiso",
        "Llena los datos y se genera el archivo para imprimir."
    )

    form = tk.Frame(parent, bg=BLANCO)
    form.pack(fill="x", padx=24, pady=5)

    campos = {}

    for i, (nombre, txt) in enumerate([
        ("alumno", "Nombre del alumno"),
        ("tutor", "Nombre del padre, madre o tutor"),
        ("grupo", "Grupo"),
        ("motivo", "Motivo de la carta")
    ]):
        tk.Label(
            form,
            text=txt,
            bg=BLANCO,
            fg=AZUL,
            font=("Segoe UI", 10, "bold")
        ).grid(
            row=i,
            column=0,
            sticky="w",
            pady=7
        )

        if nombre == "motivo":
            campo = tk.Text(
                form,
                height=4,
                width=40,
                bg=INPUT_BG,
                relief="flat"
            )
        else:
            campo = tk.Entry(
                form,
                font=("Segoe UI", 10),
                bg=INPUT_BG,
                relief="flat"
            )

        campo.grid(
            row=i,
            column=1,
            sticky="ew",
            padx=10,
            pady=5
        )

        campos[nombre] = campo

    form.columnconfigure(1, weight=1)

    def valor(n):
        c = campos[n]

        if n == "motivo":
            return c.get("1.0", "end").strip()

        return c.get().strip()

    def crear():
        alumno = valor("alumno")
        tutor = valor("tutor")
        grupo = valor("grupo")
        motivo = valor("motivo")

        if not all([alumno, tutor, grupo, motivo]):
            messagebox.showwarning(
                "Carta compromiso",
                "Completa todos los campos."
            )
            return

        texto = (
            "ESCUELA PRIMARIA NEZAHUALCOYOTL\n"
            "CARTA COMPROMISO\n\n"
            f"Fecha: {fecha_bonita(hoy())}\n\n"
            f"Alumno(a): {alumno}\n"
            f"Padre, madre o tutor: {tutor}\n"
            f"Grupo: {grupo}\n\n"
            "MOTIVO Y ACUERDOS\n"
            f"{motivo}\n\n"
            "Por medio de la presente, la familia y el alumno "
            "se comprometen a dar seguimiento a los acuerdos "
            "establecidos y mantener comunicacion con la escuela.\n\n"
            "Firma del padre, madre o tutor: ____________________\n\n"
            "Firma del alumno(a): _______________________________\n\n"
            "Firma de Direccion: ________________________________\n\n"
            "Sello de la escuela: ________________________________\n"
        )

        datos["cartas"].append({
            "fecha": hoy(),
            "alumno": alumno,
            "tutor": tutor,
            "grupo": grupo,
            "motivo": motivo,
            "texto": texto
        })

        if not guardar_datos():
            datos["cartas"].pop()
            return

        ruta = filedialog.asksaveasfilename(
            title="Guardar carta compromiso",
            defaultextension=".txt",
            initialfile="carta_compromiso.txt",
            filetypes=[
                ("Archivo de texto", "*.txt")
            ]
        )

        if ruta:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(texto)

            messagebox.showinfo(
                "Carta creada",
                "La carta se guardo correctamente.\n"
                "Puedes abrir el archivo e imprimirlo."
            )
        else:
            messagebox.showinfo(
                "Carta guardada",
                "La carta quedo registrada en el sistema."
            )

        actualizar()

    boton(
        form,
        "Crear y guardar carta",
        crear
    ).grid(
        row=4,
        column=1,
        sticky="e",
        pady=12
    )

    tk.Label(
        parent,
        text="Cartas registradas",
        bg=BLANCO,
        fg=AZUL,
        font=("Segoe UI", 12, "bold")
    ).pack(anchor="w", padx=24, pady=(10, 0))

    tabla = crear_tabla(
        parent,
        ("Fecha", "Alumno", "Tutor", "Grupo", "Motivo"),
        [100, 180, 180, 80, 250]
    )

    def actualizar():
        tabla.delete(*tabla.get_children())

        for c in reversed(datos["cartas"]):
            tabla.insert(
                "",
                "end",
                values=(
                    fecha_bonita(c["fecha"]),
                    c["alumno"],
                    c["tutor"],
                    c["grupo"],
                    c["motivo"]
                )
            )

    actualizar()


cambiar_pantalla(pantalla_login)

root.mainloop()



# =====================================================
# BASE DE DATOS MYSQL
# Copia el contenido SQL de las comillas y pegalo en MySQL.
# =====================================================

MYSQL_SQL = r"""
CREATE DATABASE IF NOT EXISTS escuela_nezahualcoyotl
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

USE escuela_nezahualcoyotl5;

CREATE TABLE IF NOT EXISTS alumnos (
    id VARCHAR(50) PRIMARY KEY,
    nombre VARCHAR(255) NOT NULL,
    grupo VARCHAR(50) NOT NULL,
    numero_lista INT NULL
);

CREATE TABLE IF NOT EXISTS docentes (
    id VARCHAR(50) PRIMARY KEY,
    nombre VARCHAR(255) NOT NULL,
    grupo VARCHAR(50) NOT NULL,
    correo VARCHAR(255) DEFAULT ''
);

CREATE TABLE IF NOT EXISTS asistencias (
    fecha DATE NOT NULL,
    matricula VARCHAR(50) NOT NULL,
    estado VARCHAR(30) NOT NULL,
    PRIMARY KEY (fecha, matricula)
);

CREATE TABLE IF NOT EXISTS incidencias (
    id INT AUTO_INCREMENT PRIMARY KEY,
    fecha DATE NOT NULL,
    matricula VARCHAR(50) NOT NULL,
    alumno VARCHAR(255) NOT NULL,
    tipo VARCHAR(80) NOT NULL,
    descripcion TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS justificantes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    matricula VARCHAR(50) NOT NULL,
    fecha DATE NOT NULL,
    motivo TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reportes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    fecha DATE NOT NULL,
    titulo VARCHAR(255) NOT NULL,
    responsable VARCHAR(100) NOT NULL,
    contenido TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cartas (
    id INT AUTO_INCREMENT PRIMARY KEY,
    fecha DATE NOT NULL,
    alumno VARCHAR(255) NOT NULL,
    tutor VARCHAR(255) NOT NULL,
    grupo VARCHAR(50) NOT NULL,
    motivo TEXT NOT NULL,
    texto LONGTEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notificaciones (
    id INT AUTO_INCREMENT PRIMARY KEY,
    fecha DATE NOT NULL,
    tipo VARCHAR(50) NOT NULL,
    titulo VARCHAR(255) NOT NULL,
    mensaje TEXT NOT NULL,
    matricula VARCHAR(50) NULL,
    leida TINYINT(1) NOT NULL DEFAULT 0
);
"""
