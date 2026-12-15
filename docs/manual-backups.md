# Manual de backups — Hockey Bariloche

Guía práctica para quien administra el servidor (VPS): qué se guarda, cómo revisar que el
backup anda y qué hacer para recuperar datos o fotos. El detalle técnico (cómo funciona
cada script por dentro) está en `documentacion-tecnica.md` → «Backups» y «Fotos de
noticias».

Todos los comandos se corren **en el VPS, como `root`, desde la carpeta del proyecto**:

```bash
cd /root/proyectos/pagina-hockey-bariloche
```

---

## Índice

1. [Qué se guarda, dónde y cuándo](#1-qué-se-guarda-dónde-y-cuándo)
2. [Lo que tiene que estar guardado fuera del servidor](#2-lo-que-tiene-que-estar-guardado-fuera-del-servidor)
3. [Rutina: revisar que el backup anda](#3-rutina-revisar-que-el-backup-anda)
4. [Hacer un backup a mano](#4-hacer-un-backup-a-mano)
5. [Recuperar: qué hacer en cada caso](#5-recuperar-qué-hacer-en-cada-caso)
6. [Mensajes de error y qué hacer](#6-mensajes-de-error-y-qué-hacer)
7. [Prueba de restauración (una vez por mes)](#7-prueba-de-restauración-una-vez-por-mes)
8. [Cambios en la configuración](#8-cambios-en-la-configuración)
9. [Referencia: archivos y variables](#9-referencia-archivos-y-variables)

---

## 1. Qué se guarda, dónde y cuándo

Todas las noches a la **1:00** el servidor corre `backups/backup_diario.sh`, que hace tres
cosas en este orden:

| Paso | Qué hace | Dónde queda |
|---|---|---|
| 1. Limpieza de fotos | Borra del disco las fotos de noticias borradas, las que se sacaron de una noticia y las que se subieron y nunca se guardaron (más de 24 h) | — |
| 2. Base de datos | Copia completa de la base (torneos, partidos, personas, usuarios, noticias…), **cifrada** | Google Drive, carpeta `backups/hockey-bari`. **Un archivo por día, se guardan los últimos 30 días** |
| 3. Fotos de noticias | Copia la carpeta de fotos tal como está esa noche | Google Drive, carpeta `backups/fotos-hockey`. **Solo la copia de anoche**: sin historial |

Las copias se suben con la cuenta de Google configurada en rclone como el remoto `drive`.

Tres ideas que conviene tener claras:

- **La base y las fotos van juntas.** Las fotos solas son archivos con nombres al azar; la
  base es la que sabe qué foto es de qué noticia. Para recuperar, se usan **del mismo día**.
- **Borrar es definitivo.** Una noticia borrada en el panel se va con sus fotos esa misma
  noche, también de Drive. El backup protege contra perder el servidor o romper datos, no
  contra un borrado hecho a propósito.
- **La base guarda 30 días, las fotos no.** Se puede volver la base a como estaba hace dos
  semanas, pero las fotos de Drive son siempre las de anoche.

---

## 2. Lo que tiene que estar guardado fuera del servidor

Si se pierde el VPS, para recuperar todo hacen falta estas tres cosas. **Ninguna puede
estar solamente en el VPS.**

| Qué | Para qué | Dónde guardarlo |
|---|---|---|
| **La passphrase de los backups** (`BACKUP_PASSPHRASE`) | Sin ella los backups de la base **no se pueden abrir**, nunca. No hay forma de recuperarla | Gestor de contraseñas, anotando desde qué fecha rige |
| **Acceso a la cuenta de Google** dueña de las carpetas de Drive | Bajar los backups | Gestor de contraseñas |
| **Los `.env`** (`.env` y `backups/.env.vps`) | Configurar el servidor nuevo | Una copia en el gestor de contraseñas (tienen secretos) |

---

## 3. Rutina: revisar que el backup anda

### Cada tanto (o si Uptime Kuma avisa)

```bash
tail -n 40 backups/backup.log
```

Una noche que salió bien termina así:

```
[2026-12-16_01-00-58] [diario] ===== Backup diario completo =====
```

Si dice `Backup diario con errores: …`, nombra qué paso falló (`limpieza`, `base` o
`fotos`). El motivo está más arriba en el mismo log: buscarlo en la
[tabla de errores](#6-mensajes-de-error-y-qué-hacer).

### Ver qué hay en Drive

```bash
rclone lsl drive:backups/hockey-bari     # dumps de la base, uno por día
rclone lsl drive:backups/fotos-hockey    # fotos (la copia de anoche)
```

### Aviso automático por Telegram (recomendado)

Si en `backups/.env.vps` está `KUMA_PUSH_URL`, Uptime Kuma avisa por Telegram si una noche
falla algún paso **o si el backup no corrió** (por ejemplo, el cron dejó de andar). Sin
eso, un backup roto pasa desapercibido hasta que se lo necesita. Cómo crear el monitor:
`documentacion-tecnica.md` → «Backup automático en el VPS».

### Ver la línea del cron

```bash
crontab -l
```

Tiene que estar esta línea (es una sola):

```
0 1 * * * /root/proyectos/pagina-hockey-bariloche/backups/backup_diario.sh vps >> /root/proyectos/pagina-hockey-bariloche/backups/backup.log 2>&1
```

---

## 4. Hacer un backup a mano

Antes de algo delicado (un deploy con migraciones, una carga masiva, borrar muchas cosas):

```bash
./backups/backup_diario.sh vps      # todo: limpieza, base y fotos
./backups/backup_hockey.sh vps      # solo la base (más rápido)
```

Al correrlo a mano, lo que hace se ve en pantalla (no va al `backup.log`). Tiene que
terminar en `Backup diario completo` o `Backup finalizado correctamente`.

---

## 5. Recuperar: qué hacer en cada caso

| Qué pasó | Qué se restaura | Ver |
|---|---|---|
| Se rompieron datos (una migración, una carga equivocada) | Solo la base, con un dump de antes del problema | [5.1](#51-se-rompieron-datos-restaurar-la-base) |
| Se perdieron o dañaron fotos | Solo las fotos | [5.2](#52-se-perdieron-fotos-restaurar-las-fotos) |
| Se perdió el servidor entero | Todo | [5.3](#53-se-perdió-el-servidor-restaurar-todo) |
| Se borró una noticia por error | Se vuelve a cargar a mano | [5.4](#54-se-borró-una-noticia-por-error) |

### 5.1 Se rompieron datos: restaurar la base

> **Esto reemplaza la base entera** por la del día elegido. Todo lo cargado después de ese
> backup (partidos, planillas, noticias…) se pierde.

1. Ver qué backups hay y elegir el de **antes** del problema:
   ```bash
   rclone lsl drive:backups/hockey-bari
   ```
2. Bajarlo:
   ```bash
   rclone copy drive:backups/hockey-bari/backup_hockey_db_2026-12-15_01-00-01.dump.gpg /tmp/
   ```
3. Restaurarlo. Pide la passphrase (se ve al escribirla, a propósito) y una confirmación
   (`s`):
   ```bash
   ./backups/restore_hockey.sh vps /tmp/backup_hockey_db_2026-12-15_01-00-01.dump.gpg
   ```
   No hace falta bajar la página: el script corta las conexiones solo.
4. Leer el final de la salida:
   - `OK: todas las fotos que la base espera están en la carpeta` → listo.
   - `ATENCIÓN: N fotos de la carpeta no son de ninguna noticia de la base restaurada` →
     son fotos de noticias creadas **después** de ese backup. **Esa noche la limpieza las
     borra**, también de Drive. Si el dump elegido era el correcto, está bien. Si no,
     restaurar el correcto **antes de la 1:00**, o comentar la línea del cron
     (`crontab -e`, poner `#` adelante) hasta resolverlo.
5. Borrar el archivo bajado: `rm /tmp/backup_hockey_db_*.dump.gpg`

Si la passphrase es incorrecta o el archivo está dañado, el script se detiene **sin tocar
la base**.

### 5.2 Se perdieron fotos: restaurar las fotos

No borra nada: solo trae lo que falta. Pide confirmación (`s`).

```bash
./backups/restore_media.sh vps
```

Al final compara con la base e informa si alguna foto que la base espera no estaba en el
backup.

**Sin rclone, o con las fotos bajadas a mano** desde la web de Drive (botón derecho sobre
`backups/fotos-hockey` → Descargar; descomprimir todos los `.zip` en la misma carpeta):

```bash
./backups/restore_media.sh vps --desde /tmp/fotos-bajadas/fotos-hockey
```

`--desde` tiene que apuntar a la carpeta que **contiene** las carpetas de los años
(`2026/`, `2027/`…).

### 5.3 Se perdió el servidor: restaurar todo

1. Servidor nuevo con Docker, `rclone` (configurar el remoto `drive` con la cuenta de
   Google, guía: https://rclone.org/drive/) y `gpg` (`apt install gnupg`).
2. Clonar el repositorio en `/root/proyectos/pagina-hockey-bariloche`.
3. Copiar `.env` y `backups/.env.vps` (desde el gestor de contraseñas) y dejarlos privados:
   ```bash
   chmod 600 .env backups/.env.vps
   ```
4. Crear la carpeta de fotos y levantar la página:
   ```bash
   mkdir -p /srv/media/hockey
   docker compose up -d --build
   ```
5. Restaurar todo. Pide confirmación (`s`) y la passphrase:
   ```bash
   ./backups/restore_completo.sh vps
   ```
   Trae las fotos de Drive, después el **último** dump de la base, y al final revisa que
   coincidan. Tiene que terminar en `OK: todas las fotos que la base espera están en la
   carpeta`.
6. Volver a poner la línea del cron (ver [sección 3](#ver-la-línea-del-cron)).
7. Correr un backup a mano para confirmar que todo anda: `./backups/backup_diario.sh vps`

### 5.4 Se borró una noticia por error

Borrar una noticia es definitivo y sus fotos se van esa misma noche (también de Drive).
Restaurar la base entera por una noticia no conviene: se pierde todo lo cargado después.

Lo práctico es **volver a cargarla**. El texto se puede sacar de un backup de la base de
antes del borrado, sin restaurar nada:

```bash
rclone copy drive:backups/hockey-bari/backup_hockey_db_2026-12-15_01-00-01.dump.gpg /tmp/
gpg --decrypt --output /tmp/viejo.dump /tmp/backup_hockey_db_2026-12-15_01-00-01.dump.gpg
docker exec -i hockey_db pg_restore --data-only -t noticias -f - < /tmp/viejo.dump | less
rm /tmp/viejo.dump /tmp/backup_hockey_db_*.dump.gpg
```

Cada noticia es una línea: id, título, enlace de imagen, epígrafe, texto, enlace externo y
fechas. Las fotos propias hay que subirlas de nuevo desde el original.

---

## 6. Mensajes de error y qué hacer

| Mensaje en el log | Qué significa | Qué hacer |
|---|---|---|
| `el backup borraría N archivos de Drive y son más que el tope` o `… más de la mitad del backup` | Esa noche se iban a borrar muchas fotos del backup, y como protección **no se borró nada**. Con pocas fotos salta seguido: borrar una noticia puede ser más de la mitad | Si fue a propósito (se borraron noticias): `MEDIA_PERMITIR_BORRADO_MASIVO=1 ./backups/backup_media.sh vps`. Si nadie borró nada, revisar qué pasó con la carpeta `/srv/media/hockey` **antes** de correrlo |
| `no está /srv/media/hockey/.media-raiz` | La carpeta de fotos no está donde se espera (disco no montado, ruta mal escrita) | Revisar la carpeta. Crear el testigo (`touch /srv/media/hockey/.media-raiz`) **solo** si la carpeta es la correcta |
| `fotos vigentes con archivos faltantes` | Hay fotos publicadas cuyo archivo desapareció del disco | Restaurar las fotos ([5.2](#52-se-perdieron-fotos-restaurar-las-fotos)) |
| `BACKUP OBSOLETO` | No hay ningún backup de la base de menos de 48 horas | El cron no está corriendo o falló varias noches: revisar `crontab -l` y el log |
| `BACKUP_PATH no existe` | La carpeta de los dumps no está (se movió el proyecto) | Corregir `BACKUP_PATH` en `backups/.env.vps` |
| `falta la variable … (o quedó vacía)` | `backups/.env.vps` o el `.env` del proyecto tiene un error | `bash -n .env && bash -n backups/.env.vps`. Un valor con espacios o paréntesis sin comillas rompe la lectura |
| `ya hay un backup diario corriendo` | Se lanzó un backup mientras otro seguía | Esperar a que termine el primero |
| `no se pudo descifrar (¿passphrase incorrecta…?)` | Al restaurar, la passphrase no es la de ese backup | Usar la passphrase vigente **cuando se hizo ese backup** (si se rotó, la vieja) |
| `tiene permisos 664 y contiene la passphrase` | El archivo de configuración lo puede leer cualquiera | `chmod 600 backups/.env.vps .env` |

---

## 7. Prueba de restauración (una vez por mes)

Un backup que nunca se probó no es un backup. Sin tocar nada de la página:

**Fotos** (tiene sentido cuando hay al menos una noticia con fotos):

```bash
./backups/restore_media.sh vps --hacia /tmp/prueba-fotos
rclone check /srv/media/hockey /tmp/prueba-fotos --exclude ".subiendo-*" && echo IDÉNTICAS
rm -rf /tmp/prueba-fotos
```

Tiene que decir `IDÉNTICAS`.

**Passphrase y base:** bajar el último backup y comprobar que abre, **escribiendo la
passphrase desde el gestor de contraseñas** (no copiándola del `.env`: la prueba es
justamente que la copia guardada afuera sirva):

```bash
rclone lsl drive:backups/hockey-bari | sort -k2,3 | tail -1
rclone copy drive:backups/hockey-bari/<archivo>.dump.gpg /tmp/
gpg --decrypt --output /tmp/prueba.dump /tmp/<archivo>.dump.gpg
docker exec -i hockey_db pg_restore -l < /tmp/prueba.dump | grep -c "TABLE DATA"
rm /tmp/prueba.dump /tmp/<archivo>.dump.gpg
```

Si muestra un número (cantidad de tablas con datos, alrededor de 28), el backup abre y está
completo.

---

## 8. Cambios en la configuración

| Si se cambia… | Hacer además |
|---|---|
| **La passphrase** | Guardar la nueva en el gestor, **sin borrar la vieja** mientras haya backups hechos con ella (30 días). Correr `./backups/backup_hockey.sh vps` para tener uno con la nueva |
| **La carpeta del proyecto** | Actualizar `BACKUP_PATH` y `PROJECT_PATH` en `backups/.env.vps` y la línea del cron. Probar la línea completa del cron a mano (ver abajo) |
| **La cuenta de Google o el remoto** | `DRIVE_REMOTE` en `backups/.env.vps`. Las carpetas de Drive no se comparten con la otra página (AAH): cada una tiene las suyas |
| **El espacio para fotos** | `MEDIA_CUOTA_BYTES` en el `.env` del proyecto y `docker compose up -d api` |

Probar la línea del cron tal como la corre el servidor (con la redirección al log
incluida, que es donde suele estar el error):

```bash
bash -c 'cd / && /root/proyectos/pagina-hockey-bariloche/backups/backup_diario.sh vps >> /root/proyectos/pagina-hockey-bariloche/backups/backup.log 2>&1'
echo "exit=$?"     # 0 = salió bien
```

---

## 9. Referencia: archivos y variables

### Scripts (`backups/`)

| Script | Para qué |
|---|---|
| `backup_diario.sh` | Lo que corre el cron: limpieza → base → fotos |
| `backup_hockey.sh` | Backup de la base |
| `backup_media.sh` | Backup de las fotos |
| `restore_hockey.sh` | Restaurar la base |
| `restore_media.sh` | Restaurar las fotos |
| `restore_completo.sh` | Restaurar todo (servidor nuevo) |

Son los mismos scripts que usa la página de AAH en el mismo servidor. Si se corrige uno,
copiar el arreglo a la otra página.

### Carpetas

| Qué | Dónde |
|---|---|
| Proyecto | `/root/proyectos/pagina-hockey-bariloche` |
| Fotos de noticias | `/srv/media/hockey` (con el archivo testigo `.media-raiz` y el índice `indice-fotos.csv`) |
| Dumps locales de la base | `/root/proyectos/pagina-hockey-bariloche/backups` (30 días) |
| Log del backup | `/root/proyectos/pagina-hockey-bariloche/backups/backup.log` |
| Drive: base | `drive:backups/hockey-bari` |
| Drive: fotos | `drive:backups/fotos-hockey` |

### `backups/.env.vps`

```bash
PROJECT_PATH="/root/proyectos/pagina-hockey-bariloche"
source "$PROJECT_PATH/.env"

CONTAINER_NAME="hockey_db"
DB_USER=$POSTGRES_USER
DB_NAME=$POSTGRES_DB
BACKUP_PATH="/root/proyectos/pagina-hockey-bariloche/backups"

DRIVE_REMOTE="drive"
DRIVE_FOLDER="backups/hockey-bari"
RETENTION_DAYS=30

BACKUP_PASSPHRASE='...'          # comillas SIMPLES

API_CONTAINER="hockey_api"
MEDIA_HOST_DIR="/srv/media/hockey"
MEDIA_DRIVE_FOLDER="backups/fotos-hockey"
#MEDIA_MAX_BORRADOS=300
#KUMA_PUSH_URL="http://localhost:3001/api/push/XXXXXXXX"
```

### El índice de fotos

`/srv/media/hockey/indice-fotos.csv` (también en Drive) dice qué foto es de qué noticia. Se
abre con Excel o LibreOffice. Sirve en un solo caso: **se perdieron los backups de la base
pero quedaron las fotos** (por ejemplo, se perdió la passphrase). Con él se sabe qué fotos
volver a subir en cada noticia.
