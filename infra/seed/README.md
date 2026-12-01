# Seed de la demo final

Script que deja la plataforma desplegada con datos para mostrar todo sin armarlos en vivo (SCRUM-183). Habla solo con la **API pública, a través del gateway**: no toca ninguna base. Así los eventos entre servicios se publican igual que con un usuario real (si se insertara un miembro directo en la base de `community`, `chat` nunca se enteraría y ese usuario no podría escribir).

> **Estado:** esta versión cubre usuarios, servidor, roles, categorías, canales, invitación y membresías. Mensajes, menciones, adjuntos, el estado deseado de Luiyi, el canal con permisos propios y el incidente se suman en pasos siguientes.

## Qué deja

| Qué | Detalle |
| --- | --- |
| Usuarios | Los seis del equipo, cada uno con su cuenta para entrar desde su dispositivo: `felipe@demo.discordia.dev` (owner), `bruno@…` (Moderador), `milton@…`, `franco@…` y `tomas@…` (miembros) y `luiyi@…` (miembro, blanco de expulsar, banear y silenciar). Quién cumple cada papel está en las constantes `DUENO`, `MODERADOR` y `BLANCO`, al principio de `seed.py` |
| Servidor | «Discordia Demo», de Felipe |
| Roles | **Moderador** (`KICK_MEMBERS`, `BAN_MEMBERS`, `MODERATE_MEMBERS`, `MANAGE_MESSAGES`, `MENTION_EVERYONE`), por encima de `everyone`, que sigue como rol por defecto (no se crea un Miembro aparte). Bruno tiene Moderador |
| Categorías y canales | **General**: `#general`, `#anuncios` · **Moderación**: `#moderadores` · **Voz**: `Sala 1` (voz) |
| Invitación | Un código sin vencimiento ni límite de usos, impreso al final |

Todo servidor nuevo trae de fábrica un canal `general`, un canal de voz `voz-general` y un rol por defecto `everyone`. El seed **no borra nada** y los reusa: mueve `general` a la categoría General, renombra `voz-general` a `Sala 1` y deja `everyone` como rol por defecto.

## Requisitos

- Python 3.10 o más nuevo.
- Instalar las dependencias, de preferencia en un entorno virtual:

```bash
cd infra/seed
python -m venv .venv
source .venv/bin/activate      # en PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Variables de entorno

Las contraseñas **no van en el repo, ni en este README, ni en argumentos**: solo en el entorno.

| Variable | Qué es |
| --- | --- |
| `SEED_PASSWORD` | La contraseña de los seis usuarios de demo. La elegís vos; tiene que cumplir la política de identity (8 caracteres o más, con al menos una mayúscula, una minúscula y un número) |
| `SEED_STAFF_PASSWORD` | La del usuario `staff@discordia.dev`. **No la elegís**: la fija la migración `fce9c4964707_staff_user.py` de `identity`, que crea ese usuario en cada entorno (local y AWS). Se lee de ahí |

Si falta alguna, el seed sale con código 1 y dice cuál.

## Cómo correrlo

Contra el stack local (`docs/infra`, con el gateway en `http://localhost:8080`):

```bash
export SEED_PASSWORD='...'
export SEED_STAFF_PASSWORD='...'
python seed.py
```

En PowerShell: `$env:SEED_PASSWORD = '...'`.

Contra AWS:

```bash
python seed.py --base-url https://api.discordia-g16.me --strict
```

| Opción | Qué hace |
| --- | --- |
| `--base-url URL` | Gateway al que le habla. Por defecto `http://localhost:8080` |
| `--strict` | Termina con código 1 si alguna sección quedó salteada. Es la que se usa contra AWS para confirmar que está todo desplegado |

## Cómo leer el resumen

Al final imprime una tabla con una fila por sección y tres estados:

| Estado | Significa |
| --- | --- |
| `creado` | No estaba y lo creó (o lo corrigió, como mover `general` a su categoría) |
| `ya estaba` | Lo encontró por nombre y no hizo nada |
| `salteado` | La ruta no está desplegada (el gateway o el servicio contestan que no existe, o `405`), o la sección depende de otra que se salteó. Imprime el motivo y sigue con las demás. Con `--strict` cuenta como error |

Un `404` de **recurso** (por ejemplo, un servidor que no existe) no es un salteo: es un error y corta el seed con el pedido y la respuesta a la vista.

## Es seguro correrlo varias veces

Cada recurso se busca por su nombre y se crea solo si no está. Con los usuarios pasa al revés que en un alta común: primero intenta el login y solo registra si falla, así las corridas siguientes no gastan el límite de `POST /users`. Si el registro da `409`, la cuenta existe con otra contraseña: el seed corta y lo dice. Correrlo dos veces seguidas da todo en `ya estaba` y no duplica servidores, roles, canales ni membresías. Reintenta únicamente ante `429` (respetando `Retry-After`) y errores de red. El login y el registro del gateway tienen un límite de 5 por minuto cada uno, así que puede hacer pausas de unos segundos.
