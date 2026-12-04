#!/usr/bin/env python3
"""Seed de la demo final de Discordia (SCRUM-183).

Deja la plataforma con datos para mostrar todo sin armarlos en vivo. Habla solo
con la API pública, a través del gateway: nada contra las bases, para que los
eventos entre servicios se publiquen igual que con un usuario real.

Es idempotente por nombre: cada recurso se busca antes de crearlo, así que
se puede correr las veces que haga falta sin duplicar nada.

Las contraseñas salen solo de variables de entorno, nunca de argumentos:
  SEED_PASSWORD        la misma para los usuarios de demo (el equipo, ver EQUIPO)
  SEED_STAFF_PASSWORD  la del usuario staff que crea la migración de identity
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import httpx
import websockets
from websockets.exceptions import ConnectionClosed, InvalidStatus

# --- Datos de la demo --------------------------------------------------------

DOMINIO = "demo.discordia.dev"
EMAIL_STAFF = "staff@discordia.dev"

# Los seis del equipo: clave interna -> nombre visible. El email es
# "<clave>@demo.discordia.dev" y cada uno entra con su cuenta desde su dispositivo.
EQUIPO = {
    "felipe": "Felipe",
    "bruno": "Bruno",
    "milton": "Milton",
    "franco": "Franco",
    "tomas": "Tomás",
    "luiyi": "Luiyi",
}

# Quién cumple cada papel en la demo. Cambiar el owner, el moderador o el blanco
# de expulsar, banear y silenciar es tocar una de estas tres líneas (la clave
# tiene que estar en EQUIPO).
DUENO = "felipe"       # owner del servidor: lo crea y lo administra
MODERADOR = "bruno"    # recibe el rol Moderador
BLANCO = "franco"      # blanco de expulsar, banear y silenciar: queda solo con `everyone`

NOMBRE_SERVIDOR = "Discordia Demo"
DESCRIPCION_SERVIDOR = "Servidor de la demo final de Discordia."

# El reporte pendiente que ven los moderadores en «Reportes» (SCRUM-66): un miembro
# reporta al blanco. Si en la demo alguien lo marca como revisado, la corrida
# siguiente crea otro, así siempre hay uno pendiente.
REPORTANTE = "luiyi"
MOTIVO_REPORTE = "Manda links de spam en #general durante la demo."

# Nombres tal como los expone el contrato de community (permissions.BY_NAME).
# Los roles van de arriba hacia abajo, y es el orden que el seed deja y mantiene.
# Se suman a `everyone`, el rol por defecto que community crea con cada
# servidor, así que solo llevan lo que `everyone` no tiene.
ROL_MODERADOR = "Moderador"
ROLES = [
    (
        "Administrador",
        ["MANAGE_ROLES", "MANAGE_CHANNELS", "MANAGE_SERVER", "MODERATE_MEMBERS",
         "VIEW_AUDIT_LOG", "MENTION_EVERYONE"],
        ["milton", "tomas"],
    ),
    (
        ROL_MODERADOR,
        ["KICK_MEMBERS", "BAN_MEMBERS", "MODERATE_MEMBERS", "MANAGE_MESSAGES",
         "MANAGE_ROLES", "VIEW_AUDIT_LOG", "MENTION_EVERYONE"],
        [MODERADOR],
    ),
    ("Colaborador", ["MENTION_EVERYONE"], ["luiyi"]),
]
# Los del rol por defecto de community (permissions.DEFAULT_ROLE_PERMISSIONS).
PERMISOS_EVERYONE = ["VIEW_CHANNEL", "SEND_MESSAGES", "CONNECT", "ADD_REACTIONS", "ATTACH_FILES"]

# (categoría, [(canal, tipo)]) en el orden en que se muestran.
ESTRUCTURA = [
    ("General", [("general", "text"), ("anuncios", "text")]),
    ("Moderación", [("moderadores", "text")]),
    ("Voz", [("Sala 1", "voice")]),
]

# community crea todo servidor con un canal de voz llamado así. La demo pide
# "Sala 1": se lo renombra en vez de borrarlo (el seed nunca borra).
CANAL_DE_VOZ_POR_DEFECTO = "voz-general"

# La conversación de #general, #anuncios y #moderadores, en orden. Los papeles salen
# de las constantes de arriba: @everyone y la mención al rol piden MENTION_EVERYONE,
# que tienen el dueño y el moderador. Los textos pueden llevar {u_<clave>} (el ID
# del usuario) y {rol_moderador}; los IDs reales salen de las secciones anteriores.
# (canal, autor, texto, adjunto en assets/ o None)
CONVERSACION = [
    ("general", DUENO, "¡Bienvenidos a Discordia Demo! Este es el canal general.", None),
    ("general", MODERADOR, "Hola a todos, soy moderador del servidor. Cualquier cosa me avisan.", None),
    ("general", "milton", "¡Buenas! ¿Ya probaron el canal de voz?", None),
    ("general", DUENO, "Sí, entren a Sala 1 cuando quieran. <@{u_milton}>, te toca mostrar los reportes y el registro de auditoría.", None),
    ("general", "franco", "Les dejo el logo del proyecto.", "logo.png"),
    ("general", "tomas", "Genial. Yo me ocupo de mostrar el estado de la plataforma.", None),
    ("general", "franco", "Y las reglas del servidor, para que las tengan a mano.", "reglas.pdf"),
    ("general", "luiyi", "Perdón por llegar tarde, ¿qué me perdí?", None),
    ("general", DUENO, "<@&{rol_moderador}> por favor tengan un ojo en el canal durante la demo.", None),
    ("general", DUENO, "@everyone la demo arranca en cinco minutos.", None),
    ("anuncios", DUENO, "La demo final es el jueves. Revisen el guion antes de entrar.", None),
    ("moderadores", MODERADOR, "Acá coordinamos la moderación durante la demo.", None),
]
CANALES_CON_MENSAJES = ("general", "anuncios", "moderadores")
CARPETA_ASSETS = Path(__file__).parent / "assets"
TIPOS_ASSETS = {".png": "image/png", ".pdf": "application/pdf"}
TIMEOUT_ACK = 10  # segundos esperando el message.ack

MAX_REINTENTOS_429 = 6
MAX_REINTENTOS_RED = 3
ESPERA_MAXIMA_429 = 120  # segundos; un Retry-After más largo se trata como error


# --- Errores -----------------------------------------------------------------


class Salteo(Exception):
    """Una sección no se puede hacer ahora; el seed sigue con las demás."""


class NoDesplegado(Salteo):
    """El gateway o el servicio no tienen esa ruta: la historia no está desplegada."""


class ErrorApi(Exception):
    """Cualquier otra respuesta de error: corta el seed con el pedido a la vista."""


# --- Registro de resultados --------------------------------------------------

CREADO = "creado"
YA_ESTABA = "ya estaba"
CORREGIDO = "corregido"
SALTEADO = "salteado"


class Registro:
    """Cuenta, por sección, lo que se creó, lo que ya estaba, lo que se corrigió y lo salteado.

    `corregido` es el estado deseado: algo existía pero estaba movido y el seed
    lo devolvió a su lugar (un baneo levantado, por ejemplo). Los pasos siguientes
    suman secciones llamando a estos métodos; la tabla final sale sola.
    """

    def __init__(self) -> None:
        self._secciones: dict[str, dict] = {}

    def _seccion(self, nombre: str) -> dict:
        return self._secciones.setdefault(
            nombre, {CREADO: 0, YA_ESTABA: 0, CORREGIDO: 0, SALTEADO: 0, "motivos": []}
        )

    def creado(self, seccion: str, detalle: str) -> None:
        self._seccion(seccion)[CREADO] += 1
        print(f"  [{seccion}] creado: {detalle}")

    def ya_estaba(self, seccion: str, detalle: str) -> None:
        self._seccion(seccion)[YA_ESTABA] += 1
        print(f"  [{seccion}] ya estaba: {detalle}")

    def corregido(self, seccion: str, detalle: str) -> None:
        self._seccion(seccion)[CORREGIDO] += 1
        print(f"  [{seccion}] corregido: {detalle}")

    def salteado(self, seccion: str, motivo: str) -> None:
        fila = self._seccion(seccion)
        fila[SALTEADO] += 1
        fila["motivos"].append(motivo)
        print(f"  [{seccion}] salteado: {motivo}")

    def hay_salteos(self) -> bool:
        return any(fila[SALTEADO] for fila in self._secciones.values())

    def imprimir_tabla(self) -> None:
        nombres = list(self._secciones)
        ancho = max([len("Sección")] + [len(n) for n in nombres])
        print()
        print(f"{'Sección':<{ancho}} | creado | ya estaba | corregido | salteado")
        print(f"{'-' * ancho}-+--------+-----------+-----------+---------")
        for nombre in nombres:
            fila = self._secciones[nombre]
            print(
                f"{nombre:<{ancho}} | {fila[CREADO]:>6} | {fila[YA_ESTABA]:>9} | "
                f"{fila[CORREGIDO]:>9} | {fila[SALTEADO]:>8}"
            )
        for nombre in nombres:
            for motivo in self._secciones[nombre]["motivos"]:
                print(f"  salteado ({nombre}): {motivo}")


# --- Cliente HTTP ------------------------------------------------------------


def _ruta_ausente(respuesta: httpx.Response) -> bool:
    """Distingue "esta ruta no está desplegada" de "este recurso no existe".

    Un 404 de recurso lo escribe la aplicación con un detalle propio ("Servidor no
    encontrado"). Cuando falta la ruta, en cambio, contesta el framework o el
    gateway, y su cuerpo es reconocible:
      - gateway (Go): problem+json con detail "No route matches <MÉTODO> <path> ...";
      - FastAPI de community e identity: su detail "Not Found" se traduce a
        "El recurso solicitado no fue encontrado.";
      - un router por defecto sin JSON (por ejemplo el texto plano de Go).
    Un 405 nunca es de recurso: el método no existe en esa ruta.
    """
    if respuesta.status_code == 405:
        return True
    if respuesta.status_code != 404:
        return False
    if "json" not in respuesta.headers.get("content-type", ""):
        return True
    try:
        cuerpo = respuesta.json()
    except ValueError:
        return True
    detalle = str(cuerpo.get("detail", "")) if isinstance(cuerpo, dict) else ""
    return detalle.startswith("No route matches") or detalle == (
        "El recurso solicitado no fue encontrado."
    )


def _sin_secretos(contenido: dict | None) -> dict | None:
    """Copia del cuerpo del pedido apta para imprimir: sin contraseñas."""
    if not contenido:
        return contenido
    return {k: ("***" if "password" in k.lower() else v) for k, v in contenido.items()}


class Cliente:
    """Un cliente chico sobre httpx con las reglas del seed.

    - `Authorization: Bearer` por usuario: el token se pasa en cada pedido.
    - Reintento solo ante 429 (respetando Retry-After) y errores de red.
    - `NoDesplegado` si la ruta no existe; `ErrorApi` ante cualquier otro error.
    """

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._http = httpx.Client(timeout=30.0)

    def cerrar(self) -> None:
        self._http.close()

    def pedir(
        self,
        metodo: str,
        ruta: str,
        *,
        token: str | None = None,
        json: dict | None = None,
        campos: dict[str, str] | None = None,
        archivos: dict[str, tuple[str, bytes, str]] | None = None,
        params: dict | None = None,
        cabeceras: dict[str, str] | None = None,
        aceptar: tuple[int, ...] = (),
    ) -> httpx.Response:
        """Hace el pedido y devuelve la respuesta.

        `campos` se manda como multipart/form-data, igual que `FormData` en la web.
        `archivos` suma partes de archivo al multipart: {campo: (nombre, bytes, tipo)}.
        `aceptar` lista códigos de error que el llamador espera (por ejemplo 409) y
        quiere recibir en vez de una excepción.
        """
        url = self.base_url + ruta
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        headers.update(cabeceras or {})
        # httpx solo arma multipart si hay `files`: (None, valor) manda un campo de texto.
        files = {k: (None, str(v)) for k, v in campos.items()} if campos else {}
        files.update(archivos or {})
        files = files or None

        intentos_429 = 0
        intentos_red = 0
        while True:
            try:
                respuesta = self._http.request(
                    metodo, url, headers=headers, json=json, files=files, params=params
                )
            except httpx.TransportError as exc:
                intentos_red += 1
                if intentos_red > MAX_REINTENTOS_RED:
                    raise ErrorApi(f"{metodo} {url}: error de red: {exc}") from exc
                espera = 2**intentos_red
                print(f"  (error de red en {metodo} {ruta}; reintento en {espera}s)")
                time.sleep(espera)
                continue

            if respuesta.status_code == 429:
                intentos_429 += 1
                espera = _espera_retry_after(respuesta)
                if intentos_429 > MAX_REINTENTOS_429 or espera > ESPERA_MAXIMA_429:
                    raise ErrorApi(self._describir(metodo, url, json, campos, respuesta))
                print(f"  (429 en {metodo} {ruta}; espero {espera}s por Retry-After)")
                time.sleep(espera)
                continue

            if respuesta.status_code < 400 or respuesta.status_code in aceptar:
                return respuesta
            if _ruta_ausente(respuesta):
                raise NoDesplegado(f"{metodo} {ruta} no está desplegada")
            raise ErrorApi(self._describir(metodo, url, json, campos, respuesta))

    @staticmethod
    def _describir(metodo, url, json, campos, respuesta: httpx.Response) -> str:
        pedido = _sin_secretos(json) or _sin_secretos(campos)
        return (
            f"{metodo} {url}"
            + (f"  cuerpo={pedido}" if pedido else "")
            + f"\n  respuesta: {respuesta.status_code} {respuesta.text[:500]}"
        )


def _espera_retry_after(respuesta: httpx.Response) -> int:
    try:
        return max(1, int(respuesta.headers.get("Retry-After", "5")))
    except ValueError:
        return 5


# --- Estado compartido entre secciones --------------------------------------


@dataclass
class Demo:
    """Lo que las secciones se van pasando: tokens e IDs reales (no se inventa ninguno)."""

    cliente: Cliente
    registro: Registro
    password: str
    password_staff: str
    tokens: dict[str, str] = field(default_factory=dict)  # claves de EQUIPO y "staff"
    usuarios: dict[str, str] = field(default_factory=dict)  # clave -> userId
    servidor_id: str | None = None
    roles: dict[str, str] = field(default_factory=dict)  # nombre -> roleId
    categorias: dict[str, str] = field(default_factory=dict)  # nombre -> categoryId
    canales: dict[str, str] = field(default_factory=dict)  # nombre -> channelId
    codigo_invitacion: str | None = None
    sin_adjuntos: bool = False  # --sin-adjuntos: #general se escribe sin los dos archivos

    def requerir(self, valor, de_donde: str):
        """Devuelve `valor` o saltea la sección si la anterior no lo dejó."""
        if not valor:
            raise Salteo(f"depende de «{de_donde}», que no se completó")
        return valor

    def pedir(self, usuario: str, metodo: str, ruta: str, **kwargs) -> httpx.Response:
        return self.cliente.pedir(metodo, ruta, token=self.tokens[usuario], **kwargs)


# --- Secciones ---------------------------------------------------------------

SEC_USUARIOS = "Usuarios"
SEC_SERVIDOR = "Servidor"
SEC_ROLES = "Roles"
SEC_CANALES = "Categorías y canales"
SEC_MEMBRESIAS = "Invitación y membresías"
SEC_MENSAJES = "Mensajes"
SEC_ESTADO = "Estado deseado"
SEC_ESTADO_ROLES = "Estado deseado: roles"
SEC_REPORTE = "Reporte de ejemplo"


def _email(clave: str) -> str:
    return f"{clave}@{DOMINIO}"


def _sesion(respuesta: httpx.Response, email: str) -> dict:
    cuerpo = respuesta.json()["data"]
    if "accessToken" not in cuerpo:
        raise ErrorApi(f"{email} tiene 2FA activado; el seed no puede iniciar sesión.")
    return cuerpo


def _login(demo: Demo, email: str, password: str) -> dict:
    return _sesion(
        demo.cliente.pedir(
            "POST", "/api/v1/sessions", json={"email": email, "password": password}
        ),
        email,
    )


def seccion_usuarios(demo: Demo) -> None:
    """Login de los seis del equipo (registro solo si el login falla) y del staff.

    Login primero: así las corridas siguientes no gastan el límite de 5 por minuto
    de `POST /users`. Si el login falla y el registro da 409, el usuario existe con
    otra contraseña y no hay nada que el seed pueda hacer.
    """
    for clave, nombre in EQUIPO.items():
        email = _email(clave)
        # 401: el email no existe o la contraseña no coincide; se distingue al registrar.
        respuesta = demo.cliente.pedir(
            "POST",
            "/api/v1/sessions",
            json={"email": email, "password": demo.password},
            aceptar=(401,),
        )
        if respuesta.status_code == 401:
            registro = demo.cliente.pedir(
                "POST",
                "/api/v1/users",
                json={"name": nombre, "email": email, "password": demo.password},
                aceptar=(409,),
            )
            if registro.status_code == 409:
                raise ErrorApi(
                    f"{email} ya existe pero con otra contraseña: SEED_PASSWORD no coincide "
                    "con la que se usó cuando se creó. Corregí la variable (o la cuenta) y "
                    "volvé a correr."
                )
            sesion = registro.json()["data"]
            demo.registro.creado(SEC_USUARIOS, email)
        else:
            sesion = _sesion(respuesta, email)
            demo.registro.ya_estaba(SEC_USUARIOS, email)
        demo.tokens[clave] = sesion["accessToken"]
        demo.usuarios[clave] = sesion["user"]["id"]

    # El staff no se crea: lo deja la migración de identity en cada entorno.
    try:
        sesion = _login(demo, EMAIL_STAFF, demo.password_staff)
    except ErrorApi as exc:
        raise ErrorApi(
            f"No se pudo iniciar sesión como {EMAIL_STAFF}; revisá SEED_STAFF_PASSWORD "
            f"(ver el README).\n{exc}"
        ) from exc
    demo.tokens["staff"] = sesion["accessToken"]
    demo.usuarios["staff"] = sesion["user"]["id"]
    demo.registro.ya_estaba(SEC_USUARIOS, f"{EMAIL_STAFF} (staff)")


def _detalle_servidor(demo: Demo) -> dict:
    return demo.pedir(DUENO, "GET", f"/api/v1/servers/{demo.servidor_id}").json()["data"]


def seccion_servidor(demo: Demo) -> None:
    """Busca «Discordia Demo» en los servidores del dueño; si no está, lo crea."""
    servidores = demo.pedir(DUENO, "GET", "/api/v1/servers/").json()["data"]
    existente = next((s for s in servidores if s["name"] == NOMBRE_SERVIDOR), None)
    if existente:
        demo.servidor_id = existente["id"]
        demo.registro.ya_estaba(SEC_SERVIDOR, f"{NOMBRE_SERVIDOR} ({demo.servidor_id})")
        return
    # Multipart, como lo arma la web (createServer en @discordia/api).
    creado = demo.pedir(
        DUENO,
        "POST",
        "/api/v1/servers/",
        campos={"name": NOMBRE_SERVIDOR, "description": DESCRIPCION_SERVIDOR},
    ).json()["data"]
    demo.servidor_id = creado["id"]
    demo.registro.creado(SEC_SERVIDOR, f"{NOMBRE_SERVIDOR} ({demo.servidor_id})")


def seccion_roles(demo: Demo) -> None:
    """Crea los roles que falten, de arriba hacia abajo, encima de `everyone`.

    community crea todo servidor con `everyone` como rol por defecto y en la
    posición más baja. Un rol nuevo nace justo encima del más bajo, así que en un
    servidor nuevo, creados en este orden (Administrador, Moderador, Colaborador),
    quedan bien ordenados sin tocar nada. Permisos, asignaciones y orden de los que
    ya existían los corrige «Estado deseado: roles».
    """
    servidor = demo.requerir(demo.servidor_id, SEC_SERVIDOR)
    base = f"/api/v1/servers/{servidor}/roles/"
    existentes = {r["name"]: r for r in demo.pedir(DUENO, "GET", base).json()["data"]}
    for nombre, permisos, _ in ROLES:
        if nombre in existentes:
            demo.roles[nombre] = existentes[nombre]["id"]
            demo.registro.ya_estaba(SEC_ROLES, nombre)
            continue
        rol = demo.pedir(DUENO, "POST", base, campos={"name": nombre}).json()["data"]
        # El rol nace sin permisos; se los da el PATCH, que va en JSON.
        demo.pedir(DUENO, "PATCH", f"{base}{rol['id']}", json={"permissions": permisos})
        demo.roles[nombre] = rol["id"]
        demo.registro.creado(SEC_ROLES, f"{nombre} ({', '.join(permisos)})")


def seccion_canales(demo: Demo) -> None:
    """Categorías y canales de la demo, buscados por nombre dentro del servidor."""
    servidor = demo.requerir(demo.servidor_id, SEC_SERVIDOR)
    detalle = _detalle_servidor(demo)
    categorias = {c["name"]: c["id"] for c in detalle.get("categories", [])}
    canales = {c["name"]: c for c in detalle.get("channels", [])}

    for nombre_categoria, canales_de_la_categoria in ESTRUCTURA:
        if nombre_categoria in categorias:
            demo.registro.ya_estaba(SEC_CANALES, f"categoría {nombre_categoria}")
        else:
            creada = demo.pedir(
                DUENO,
                "POST",
                f"/api/v1/servers/{servidor}/categories/",
                campos={"name": nombre_categoria},
            ).json()["data"]
            categorias[nombre_categoria] = creada["id"]
            demo.registro.creado(SEC_CANALES, f"categoría {nombre_categoria}")
        demo.categorias[nombre_categoria] = categorias[nombre_categoria]
        id_categoria = categorias[nombre_categoria]

        for nombre_canal, tipo in canales_de_la_categoria:
            canal = canales.get(nombre_canal)
            if canal is None and tipo == "voice" and CANAL_DE_VOZ_POR_DEFECTO in canales:
                # Se aprovecha el canal de voz que ya trae el servidor.
                canal = canales[CANAL_DE_VOZ_POR_DEFECTO]
                _editar_canal(demo, servidor, canal["id"], name=nombre_canal, category_id=id_categoria)
                demo.registro.creado(
                    SEC_CANALES, f"canal {nombre_canal} (renombrado desde {CANAL_DE_VOZ_POR_DEFECTO})"
                )
            elif canal is None:
                canal = demo.pedir(
                    DUENO,
                    "POST",
                    f"/api/v1/servers/{servidor}/channels/",
                    campos={"name": nombre_canal, "type": tipo, "category_id": id_categoria},
                ).json()["data"]
                demo.registro.creado(SEC_CANALES, f"canal {nombre_canal} ({tipo})")
            elif canal.get("category_id") != id_categoria:
                # El «general» que trae el servidor nace sin categoría.
                _editar_canal(demo, servidor, canal["id"], category_id=id_categoria)
                demo.registro.creado(SEC_CANALES, f"canal {nombre_canal} (movido a {nombre_categoria})")
            else:
                demo.registro.ya_estaba(SEC_CANALES, f"canal {nombre_canal}")
            demo.canales[nombre_canal] = canal["id"]


def _editar_canal(demo: Demo, servidor: str, canal_id: str, **campos: str) -> None:
    demo.pedir(
        DUENO, "PATCH", f"/api/v1/servers/{servidor}/channels/{canal_id}", campos=campos
    )


def seccion_membresias(demo: Demo) -> None:
    """Invitación sin vencimiento y membresías de los otros cinco, con su rol al entrar.

    Solo les da rol a los que entran en esta corrida: si a alguien que ya era miembro
    le falta uno, lo repone «Estado deseado: roles» y lo cuenta como corregido.
    """
    servidor = demo.requerir(demo.servidor_id, SEC_SERVIDOR)
    for nombre, _, _ in ROLES:
        demo.requerir(demo.roles.get(nombre), SEC_ROLES)
    ruta_invitaciones = f"/api/v1/servers/{servidor}/invitations/"
    ruta_miembros = f"/api/v1/servers/{servidor}/members/"

    invitaciones = demo.pedir(DUENO, "GET", ruta_invitaciones).json()["data"]
    sin_limites = next(
        (i for i in invitaciones if i["expires_at"] is None and i["max_uses"] is None), None
    )
    if sin_limites:
        demo.codigo_invitacion = sin_limites["code"]
        demo.registro.ya_estaba(SEC_MEMBRESIAS, "invitación sin vencimiento ni límite de usos")
    else:
        # Sin campos: ni vencimiento ni máximo de usos.
        creada = demo.pedir(DUENO, "POST", ruta_invitaciones).json()["data"]
        demo.codigo_invitacion = creada["code"]
        demo.registro.creado(SEC_MEMBRESIAS, "invitación sin vencimiento ni límite de usos")

    ya_miembros = {m["user_id"] for m in demo.pedir(DUENO, "GET", ruta_miembros).json()["data"]}
    for clave in EQUIPO:
        if clave == DUENO:
            continue
        if demo.usuarios[clave] in ya_miembros:
            demo.registro.ya_estaba(SEC_MEMBRESIAS, f"{clave} es miembro")
            continue
        if clave == BLANCO and _lo_corrige_estado_deseado(demo, servidor, demo.usuarios[clave]):
            print(f"  ({clave} no es miembro: lo resuelve la sección «{SEC_ESTADO}»)")
            continue
        demo.pedir(clave, "POST", f"/api/v1/invites/{demo.codigo_invitacion}/accept")
        demo.registro.creado(SEC_MEMBRESIAS, f"{clave} aceptó la invitación")
        for nombre, _, quienes in ROLES:
            if clave in quienes:
                demo.pedir(
                    DUENO,
                    "PUT",
                    f"/api/v1/servers/{servidor}/roles/{demo.roles[nombre]}/members/{demo.usuarios[clave]}",
                )
                demo.registro.creado(SEC_MEMBRESIAS, f"{clave} recibió {nombre}")


def _lo_corrige_estado_deseado(demo: Demo, servidor: str, usuario_id: str) -> bool:
    """¿El blanco que no es miembro lo devuelve «Estado deseado» y no esta sección?

    Sí cuando está baneado (aceptar la invitación daría 403) o cuando la conversación
    ya está escrita: ahí no hay apuro por que entre antes de los mensajes y volver es
    una corrección. En un servidor recién armado tiene que entrar ahora, porque
    escribe en #general.
    """
    if _baneado(demo, servidor, usuario_id):
        return True
    general = demo.canales.get("general")
    if not general:
        return False
    return bool(demo.pedir(DUENO, "GET", f"/api/v1/channels/{general}/messages").json()["data"])


def _baneado(demo: Demo, servidor: str, usuario_id: str) -> bool:
    baneos = demo.pedir(DUENO, "GET", f"/api/v1/servers/{servidor}/bans/").json()["data"]
    return any(b["user_id"] == usuario_id for b in baneos)


# --- Mensajes -----------------------------------------------------------------


def _subir_adjuntos(demo: Demo) -> dict[str, dict] | None:
    """Sube los archivos de assets/ (SCRUM-48). None si `/files/upload` no está desplegada."""
    subidos = {}
    nombres = sorted({adjunto for *_, adjunto in CONVERSACION if adjunto})
    for nombre in nombres:
        archivo = CARPETA_ASSETS / nombre
        tipo = TIPOS_ASSETS[archivo.suffix]
        try:
            respuesta = demo.pedir(
                "franco",
                "POST",
                "/api/v1/files/upload",
                archivos={"file": (nombre, archivo.read_bytes(), tipo)},
            )
        except NoDesplegado:
            return None
        subidos[nombre] = respuesta.json()["data"]  # {url, filename, contentType}
    return subidos


def _url_websocket(base_url: str, ticket: str) -> str:
    esquema = "wss://" if base_url.startswith("https://") else "ws://"
    resto = base_url.split("://", 1)[1]
    return f"{esquema}{resto}/api/v1/ws?ticket={quote(ticket, safe='')}"


async def _esperar_ack(ws, client_message_id: str, descripcion: str) -> None:
    """Lee frames hasta el message.ack de este mensaje; un ErrorFrame corta con su código."""
    while True:
        try:
            crudo = await ws.recv()
        except ConnectionClosed as exc:
            raise ErrorApi(f"{descripcion}: el socket se cerró antes del ack ({exc})") from exc
        try:
            frame = json.loads(crudo)
        except ValueError:
            continue
        tipo = frame.get("type")
        if tipo == "error":
            error = frame.get("error", {})
            raise ErrorApi(f"{descripcion}: ErrorFrame {error.get('code')}: {error.get('message')}")
        if tipo == "message.ack" and frame.get("clientMessageId") == client_message_id:
            return
        # Cualquier otro frame (message.created, mention, invalidate, ...) no es de este mensaje.


async def _enviar_conversacion(base_url: str, tickets: dict[str, str], mensajes: list[dict]) -> None:
    """Manda los mensajes en orden, uno por vez, esperando el ack de cada uno.

    Hay un socket por autor (el ticket es de un solo uso y la conexión es del
    usuario), pero los mensajes salen en el orden de la conversación aunque se
    intercalen autores.
    """
    conexiones = {}
    try:
        for autor, ticket in tickets.items():
            try:
                conexiones[autor] = await websockets.connect(
                    _url_websocket(base_url, ticket), open_timeout=TIMEOUT_ACK
                )
            except InvalidStatus as exc:
                if exc.response.status_code in (404, 405):
                    raise NoDesplegado("GET /ws no está desplegada") from exc
                raise ErrorApi(f"GET /ws de {autor}: el handshake dio {exc.response.status_code}") from exc
            except (OSError, asyncio.TimeoutError) as exc:
                raise ErrorApi(f"GET /ws de {autor}: no se pudo abrir el socket ({exc})") from exc

        for mensaje in mensajes:
            ws = conexiones[mensaje["autor"]]
            client_message_id = str(uuid.uuid4())
            frame = {
                "type": "message.send",
                "channelId": mensaje["canal_id"],
                "content": mensaje["texto"],
                "clientMessageId": client_message_id,
            }
            if mensaje.get("adjunto"):
                frame["attachments"] = [mensaje["adjunto"]]
            await ws.send(json.dumps(frame))
            descripcion = f"#{mensaje['canal']} / {mensaje['autor']}"
            try:
                await asyncio.wait_for(
                    _esperar_ack(ws, client_message_id, descripcion), TIMEOUT_ACK
                )
            except asyncio.TimeoutError as exc:
                raise ErrorApi(f"{descripcion}: sin message.ack en {TIMEOUT_ACK} s") from exc
    finally:
        for ws in conexiones.values():
            await ws.close()


def seccion_mensajes(demo: Demo) -> None:
    """Escribe la conversación por el WebSocket, solo en los canales sin mensajes.

    #general depende de los adjuntos (SCRUM-48): si `/files/upload` no está desplegada
    no se escribe y queda vacío, así la primera corrida con SCRUM-48 lo escribe completo.
    Con --sin-adjuntos se escribe igual, sin los dos archivos, y no cuenta como salteado.
    #anuncios y #moderadores no dependen de los adjuntos: solo piden estar vacíos.
    """
    demo.requerir(demo.servidor_id, SEC_SERVIDOR)
    ids_canal = {c: demo.requerir(demo.canales.get(c), SEC_CANALES) for c in CANALES_CON_MENSAJES}

    pendientes = []
    general_con_adjuntos = False
    for canal in CANALES_CON_MENSAJES:
        historial = demo.pedir(DUENO, "GET", f"/api/v1/channels/{ids_canal[canal]}/messages").json()
        if historial["data"]:
            demo.registro.ya_estaba(SEC_MENSAJES, f"#{canal} ya tiene mensajes")
            if canal == "general":
                general_con_adjuntos = any(m.get("attachments") for m in historial["data"])
                if not general_con_adjuntos and not demo.sin_adjuntos:
                    demo.registro.salteado(
                        SEC_MENSAJES,
                        "#general tiene mensajes pero ninguno con adjunto (se escribió sin "
                        "SCRUM-48): hay que vaciarlo para que se escriba completo",
                    )
        else:
            pendientes.append(canal)

    adjuntos: dict[str, dict] = {}
    if "general" in pendientes and not demo.sin_adjuntos:
        subidos = _subir_adjuntos(demo)
        if subidos is None:
            pendientes.remove("general")
            demo.registro.salteado(
                SEC_MENSAJES,
                "SCRUM-48 no desplegada: #general queda vacío hasta que lo esté "
                "(o correr con --sin-adjuntos)",
            )
        else:
            adjuntos = subidos
    if not pendientes:
        return

    ids = {f"u_{clave}": demo.usuarios[clave] for clave in EQUIPO}
    ids["rol_moderador"] = demo.requerir(demo.roles.get(ROL_MODERADOR), SEC_ROLES)
    mensajes = [
        {
            "canal": canal,
            "canal_id": ids_canal[canal],
            "autor": autor,
            "texto": texto.format(**ids),
            "adjunto": adjuntos.get(adjunto) if adjunto else None,
        }
        for canal, autor, texto, adjunto in CONVERSACION
        if canal in pendientes
    ]

    # Un ticket por autor: POST /ws-ticket (30 s de vida, un solo uso).
    tickets = {
        autor: demo.pedir(autor, "POST", "/api/v1/ws-ticket").json()["data"]["ticket"]
        for autor in dict.fromkeys(m["autor"] for m in mensajes)
    }
    asyncio.run(_enviar_conversacion(demo.cliente.base_url, tickets, mensajes))

    for canal in pendientes:
        cantidad = sum(1 for m in mensajes if m["canal"] == canal)
        nota = " (sin adjuntos)" if canal == "general" and demo.sin_adjuntos else ""
        demo.registro.creado(SEC_MENSAJES, f"#{canal}: {cantidad} mensajes{nota}")


# --- Estado deseado del blanco de la demo --------------------------------


def _silencio_vigente(miembro: dict) -> bool:
    hasta = miembro.get("muted_until")
    if not hasta:
        return False
    momento = datetime.fromisoformat(hasta.replace("Z", "+00:00"))
    if momento.tzinfo is None:  # community guarda UTC sin zona
        momento = momento.replace(tzinfo=timezone.utc)
    return momento > datetime.now(timezone.utc)


def seccion_estado_deseado(demo: Demo) -> None:
    """Deja al blanco como miembro, sin baneo ni silencio. Informa qué corrigió.

    La demo lo expulsa, banea y silencia en vivo; correr el seed lo devuelve a su lugar.
    Va al final de todo, y obra el dueño: no depende de la jerarquía del moderador.
    """
    servidor = demo.requerir(demo.servidor_id, SEC_SERVIDOR)
    codigo = demo.requerir(demo.codigo_invitacion, SEC_MEMBRESIAS)
    blanco = demo.usuarios[BLANCO]
    base = f"/api/v1/servers/{servidor}"

    # 1. Baneo: sin esto, volver a aceptar la invitación da 403.
    if _baneado(demo, servidor, blanco):
        demo.pedir(DUENO, "DELETE", f"{base}/bans/{blanco}")
        demo.registro.corregido(SEC_ESTADO, f"{BLANCO}: baneo levantado")
    else:
        demo.registro.ya_estaba(SEC_ESTADO, f"{BLANCO} sin baneo")

    # 2. Membresía.
    miembros = demo.pedir(DUENO, "GET", f"{base}/members/").json()["data"]
    if not any(m["user_id"] == blanco for m in miembros):
        demo.pedir(BLANCO, "POST", f"/api/v1/invites/{codigo}/accept")
        demo.registro.corregido(SEC_ESTADO, f"{BLANCO}: volvió a aceptar la invitación")
        miembros = demo.pedir(DUENO, "GET", f"{base}/members/").json()["data"]
    else:
        demo.registro.ya_estaba(SEC_ESTADO, f"{BLANCO} es miembro")

    # 3. Silencio (el silencio sobrevive a irse y volver, por eso va después de volver).
    miembro = next(m for m in miembros if m["user_id"] == blanco)
    if _silencio_vigente(miembro):
        demo.pedir(DUENO, "DELETE", f"{base}/mutes/{blanco}")
        demo.registro.corregido(SEC_ESTADO, f"{BLANCO}: silencio levantado")
    else:
        demo.registro.ya_estaba(SEC_ESTADO, f"{BLANCO} sin silencio")


def _orden_deseado(actuales: list[dict], ids_nuestros: dict[str, str]) -> list[str]:
    """Los ids en el orden pedido: de abajo hacia arriba, como los devuelve el GET.

    Los tres roles de la demo quedan Colaborador < Moderador < Administrador, en los
    mismos lugares que ya ocupaban; cualquier otro rol se queda donde está.
    """
    nuestros = set(ids_nuestros.values())
    de_abajo_hacia_arriba = [ids_nuestros[nombre] for nombre, *_ in reversed(ROLES)]
    por_poner = iter(de_abajo_hacia_arriba)
    return [next(por_poner) if r["id"] in nuestros else r["id"] for r in actuales]


def seccion_estado_roles(demo: Demo) -> None:
    """Deja los roles como los pide el guion: permisos, asignaciones y orden.

    Lo corrige el dueño, que no depende de la jerarquía. Todo lo que arregla queda
    como «corregido». El orden usa PUT /roles/order (SCRUM-65): si no está
    desplegado, esa parte queda salteada.
    """
    servidor = demo.requerir(demo.servidor_id, SEC_SERVIDOR)
    for nombre, _, _ in ROLES:
        demo.requerir(demo.roles.get(nombre), SEC_ROLES)
    base = f"/api/v1/servers/{servidor}/roles/"
    respuesta = demo.pedir(DUENO, "GET", base)
    roles = respuesta.json()["data"]  # de abajo hacia arriba
    version = respuesta.headers.get("etag")  # solo desde SCRUM-65

    # 1. Permisos de los tres roles y de `everyone`.
    esperados = [(nombre, demo.roles[nombre], permisos) for nombre, permisos, _ in ROLES]
    por_defecto = next((r for r in roles if r["is_default"]), None)
    if por_defecto:
        esperados.append(("everyone", por_defecto["id"], PERMISOS_EVERYONE))
    por_id = {r["id"]: r for r in roles}
    for nombre, rol_id, permisos in esperados:
        if set(por_id[rol_id]["permission_names"]) == set(permisos):
            demo.registro.ya_estaba(SEC_ESTADO_ROLES, f"permisos de {nombre}")
            continue
        demo.pedir(DUENO, "PATCH", f"{base}{rol_id}", json={"permissions": permisos})
        demo.registro.corregido(SEC_ESTADO_ROLES, f"permisos de {nombre}: {', '.join(permisos)}")

    # 2. Asignaciones: solo pone las que faltan.
    miembros = demo.pedir(DUENO, "GET", f"/api/v1/servers/{servidor}/members/").json()["data"]
    por_usuario = {m["user_id"]: m for m in miembros}
    for nombre, _, quienes in ROLES:
        for clave in quienes:
            miembro = por_usuario.get(demo.usuarios[clave])
            if miembro is None:
                demo.registro.salteado(SEC_ESTADO_ROLES, f"{clave} no es miembro: no se le puede dar {nombre}")
            elif any(r["id"] == demo.roles[nombre] for r in miembro.get("roles", [])):
                demo.registro.ya_estaba(SEC_ESTADO_ROLES, f"{clave} tiene {nombre}")
            else:
                demo.pedir(
                    DUENO, "PUT", f"{base}{demo.roles[nombre]}/members/{demo.usuarios[clave]}"
                )
                demo.registro.corregido(SEC_ESTADO_ROLES, f"{clave} recibió {nombre}")

    # 3. Orden. Se manda siempre, también cuando ya está bien: si ya está aplicado,
    # community contesta sin cambiar nada, y así se sabe si SCRUM-65 está desplegada.
    actuales = sorted(roles, key=lambda r: (r["position"], r["id"]))
    deseado = _orden_deseado(actuales, {nombre: demo.roles[nombre] for nombre, *_ in ROLES})
    try:
        demo.pedir(
            DUENO,
            "PUT",
            f"{base}order",
            json={"role_ids": deseado},
            cabeceras={"If-Match": version or '"sin-version"'},
        )
    except NoDesplegado:
        demo.registro.salteado(
            SEC_ESTADO_ROLES, "orden de los roles: SCRUM-65 no desplegada (PUT /roles/order)"
        )
        return
    if deseado == [r["id"] for r in actuales]:
        demo.registro.ya_estaba(SEC_ESTADO_ROLES, "orden Administrador > Moderador > Colaborador")
    else:
        demo.registro.corregido(SEC_ESTADO_ROLES, "orden Administrador > Moderador > Colaborador")


def seccion_reporte(demo: Demo) -> None:
    """Deja un reporte pendiente de REPORTANTE sobre BLANCO, para la pantalla de Reportes.

    Va después de «Estado deseado», que deja al blanco como miembro: no se puede
    reportar a alguien que ya no está en el servidor. Si REPORTANTE ya tiene uno
    pendiente sobre él, no hace nada; si no (el anterior se revisó en la demo), crea
    otro. Sin Reportar (SCRUM-66) desplegado, la sección queda salteada.
    """
    servidor = demo.requerir(demo.servidor_id, SEC_SERVIDOR)
    blanco = demo.usuarios[BLANCO]
    base = f"/api/v1/servers/{servidor}/reports"
    try:
        pendiente = demo.pedir(
            REPORTANTE,
            "GET",
            f"{base}/mine",
            params={"targetType": "user", "targetId": blanco},
        ).json()["data"]["pending"]
    except NoDesplegado as exc:
        raise Salteo("Reportar (SCRUM-66) no desplegado") from exc
    if pendiente:
        demo.registro.ya_estaba(SEC_REPORTE, f"{REPORTANTE} reportó a {BLANCO}")
        return
    # Un id nuevo por reporte: el mismo id devolvería el reporte anterior, aunque ya
    # esté revisado.
    demo.pedir(
        REPORTANTE,
        "POST",
        base,
        json={
            "targetType": "user",
            "targetId": blanco,
            "reason": MOTIVO_REPORTE,
            "clientReportId": str(uuid.uuid4()),
        },
    )
    demo.registro.creado(SEC_REPORTE, f"{REPORTANTE} reportó a {BLANCO}")


# Orden de ejecución. Los pasos 2 y 3 agregan sus secciones al final, o donde
# corresponda, sin tocar el resto del programa.
SECCIONES = [
    (SEC_USUARIOS, seccion_usuarios),
    (SEC_SERVIDOR, seccion_servidor),
    (SEC_ROLES, seccion_roles),
    (SEC_CANALES, seccion_canales),
    (SEC_MEMBRESIAS, seccion_membresias),
    (SEC_MENSAJES, seccion_mensajes),
    (SEC_ESTADO_ROLES, seccion_estado_roles),
    # Al final: «antes de terminar» deja todo como estaba.
    (SEC_ESTADO, seccion_estado_deseado),
    # Después del estado deseado, que deja al blanco como miembro.
    (SEC_REPORTE, seccion_reporte),
]


# --- Programa principal ------------------------------------------------------


def _leer_entorno() -> tuple[str, str] | None:
    """Lee las dos contraseñas del entorno; si falta alguna, dice cuál."""
    faltan = [v for v in ("SEED_PASSWORD", "SEED_STAFF_PASSWORD") if not os.environ.get(v)]
    if faltan:
        print(
            "Falta la variable de entorno: " + ", ".join(faltan) + ".\n"
            "Las contraseñas se pasan solo por entorno (ver README), nunca por argumentos.",
            file=sys.stderr,
        )
        return None
    return os.environ["SEED_PASSWORD"], os.environ["SEED_STAFF_PASSWORD"]


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Seed de la demo final de Discordia.")
    parser.add_argument(
        "--base-url",
        default="http://localhost:8080",
        help="URL del gateway (por defecto http://localhost:8080)",
    )
    parser.add_argument(
        "--sin-adjuntos",
        action="store_true",
        help="escribe #general sin los dos adjuntos (por si SCRUM-48 no llega); "
        "sin esta opción #general se saltea mientras /files/upload no esté desplegada",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="termina con código 1 si alguna sección quedó salteada",
    )
    args = parser.parse_args(argv)

    contraseñas = _leer_entorno()
    if contraseñas is None:
        return 1

    cliente = Cliente(args.base_url)
    registro = Registro()
    demo = Demo(
        cliente=cliente,
        registro=registro,
        password=contraseñas[0],
        password_staff=contraseñas[1],
        sin_adjuntos=args.sin_adjuntos,
    )

    print(f"Seed contra {cliente.base_url}")
    try:
        for nombre, funcion in SECCIONES:
            print(f"\n== {nombre}")
            try:
                funcion(demo)
            except Salteo as salteo:
                registro.salteado(nombre, str(salteo))
    except ErrorApi as error:
        print(f"\nError: {error}", file=sys.stderr)
        return 1
    finally:
        cliente.cerrar()

    registro.imprimir_tabla()
    if demo.codigo_invitacion:
        print(f"\nCódigo de invitación sin vencimiento: {demo.codigo_invitacion}")

    if args.strict and registro.hay_salteos():
        print("\n--strict: hay secciones salteadas.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
