TITULO 
"SISTEMA WEB PARA LA GESTIÓN DE REGISTROS CLÍNICOS, RESERVA DE CITAS Y SEGUIMIENTO DE UN EJERCICIO TERAPÉUTICO MEDIANTE VISIÓN ARTIFICIAL"

# FIMED — Sistema de gestión clínica, citas y seguimiento terapéutico

FIMED es un sistema web para apoyar la gestión del consultorio de fisioterapia FIMED, ubicado en La Paz, Bolivia. Integra información clínica, solicitudes y administración de citas, un asistente conversacional y herramientas de apoyo al seguimiento de ejercicios terapéuticos. Está desarrollado con Django y SQLite y cuenta con una portada pública y áreas de trabajo según el rol.

> El sistema es un prototipo de apoyo a los procesos del consultorio. Las decisiones clínicas corresponden al fisioterapeuta.

## Descripción del problema

En FIMED, las reservas, la programación de sesiones y otros registros operativos se realizan manualmente. Esto dificulta mantener la información de pacientes, evaluaciones, citas y sesiones organizada y disponible a lo largo del tratamiento. También se necesita una herramienta para apoyar el seguimiento computacional de un ejercicio terapéutico mediante visión artificial.

Las necesidades identificadas son:

- Organizar y consultar registros clínicos.
- Controlar la disponibilidad y las reservas de citas.
- Mantener la continuidad de la información entre sesiones.
- Apoyar el seguimiento computacional de ejercicios terapéuticos.
- Proteger la privacidad de la información de los pacientes.

## Objetivo general

Desarrollar y evaluar un sistema web que integre la gestión de registros clínicos, la reserva de citas mediante un asistente conversacional y el seguimiento computacional de un ejercicio terapéutico seleccionado mediante visión artificial, para apoyar los procesos del consultorio FIMED, manteniendo las decisiones clínicas bajo responsabilidad del fisioterapeuta.

## Beneficiarios

**Directos:** fisioterapeutas titulares y personal administrativo autorizado. Podrán gestionar registros, consultar información, administrar citas y revisar el seguimiento de las sesiones de acuerdo con sus permisos.

**Indirectos:** pacientes adultos de FIMED. Podrán solicitar citas desde el sistema y acceder a sesiones remotas cuando hayan sido previamente evaluados y autorizados por el fisioterapeuta.

## Idea de solución

La solución es una plataforma web integrada que centraliza la gestión de registros clínicos, facilita la solicitud y administración de citas mediante un asistente conversacional e incorpora un módulo de visión artificial para analizar un ejercicio terapéutico seleccionado. Los pacientes pueden solicitar citas desde dispositivos con conexión a Internet; los profesionales autorizados gestionan la información y supervisan el seguimiento de las sesiones.

## Componentes principales

- **Sitio público:** información de FIMED, servicios, imágenes, ubicación y datos de contacto.
- **Asistente conversacional:** recopila solicitudes de cita y consultas de disponibilidad para revisión del personal.
- **Agenda:** consulta de disponibilidad, registro y administración de citas, con estados y avisos.
- **Registros clínicos:** fichas e historial de pacientes para el personal clínico autorizado.
- **Acceso por roles:** vistas diferenciadas para administración, fisioterapeutas, personal administrativo y pacientes.
- **Análisis de movimiento:** estimación en navegador de pose, ángulos y repeticiones para el ejercicio implementado.
- **Grabaciones de ejercicios:** el fisioterapeuta graba una demostración, añade instrucciones y aprueba el material antes de compartirlo con el paciente mediante el portal o un enlace único por sesión.
- **Sesiones remotas:** acceso a videollamada asociado a una cita y sujeto a evaluación, consentimiento y autorización profesional.


## Funcionamiento previsto

1. El visitante consulta la información pública y solicita una cita desde el asistente o el formulario disponible.
2. El sistema registra la solicitud y permite al personal autorizado revisar la disponibilidad y gestionar la cita.
3. El fisioterapeuta consulta la ficha clínica y realiza la evaluación que corresponda durante la atención.
4. Si lo considera adecuado, el fisioterapeuta graba y explica el ejercicio, revisa el material y lo aprueba.
5. El paciente accede a la grabación aprobada desde su portal o mediante el enlace único generado para esa sesión.
6. El análisis computacional ofrece mediciones de apoyo; el fisioterapeuta conserva la responsabilidad de interpretarlas y tomar decisiones clínicas.

## Resultados previstos

Se espera que el prototipo contribuya a centralizar registros y citas, facilite la consulta de disponibilidad, dé continuidad a la información entre sesiones y permita compartir ejercicios previamente revisados por el fisioterapeuta. También se espera disponer de un flujo de seguimiento computacional para el ejercicio seleccionado y de controles de acceso acordes con los roles. Estos son resultados esperados que deberán comprobarse mediante la evaluación del sistema; no representan resultados clínicos demostrados.

## Evaluación futura

La evaluación prevista contempla tres áreas:

### Pruebas funcionales

Se comprobará el registro, consulta y actualización de información; la reserva, modificación y cancelación de citas; la validación de disponibilidad; los permisos por rol; el funcionamiento del asistente conversacional; y el acceso y continuidad de las videollamadas.

### Evaluación de usabilidad

Se aplicará un cuestionario de diez afirmaciones con escala de cinco puntos:

| Valor | Respuesta |
| --- | --- |
| 1 | Totalmente en desacuerdo |
| 2 | En desacuerdo |
| 3 | Ni de acuerdo ni en desacuerdo |
| 4 | De acuerdo |
| 5 | Totalmente de acuerdo |

Se analizarán las respuestas, los promedios descriptivos y las observaciones de los participantes.

### Evaluación de visión artificial

Los resultados de MediaPipe Pose se compararán con una referencia manual revisada por el fisioterapeuta. Se considerarán el error absoluto medio (MAE) expresado en grados, la comparación de ángulos y repeticiones manuales y automáticos, las omisiones y repeticiones adicionales, y la identificación de fotogramas descartados.

## Limitaciones

| Limitación | Descripción |
| --- | --- |
| Alcance del ejercicio | La visión artificial se limita a flexión-extensión de codo. |
| Calidad de captura | Los resultados dependen de la iluminación, la cámara, el encuadre y la visibilidad de las articulaciones. |
| Conectividad | Se requiere conexión a Internet para acceder al sistema y realizar videollamadas. |
| Dispositivos | El funcionamiento depende de la compatibilidad y capacidad de los equipos utilizados. |
| Muestra | El muestreo por conveniencia y su tamaño limitan la generalización de los resultados. |
| Privacidad | El uso requiere consentimiento, control de acceso y protección de datos clínicos y audiovisuales. |
| Alcance clínico | El sistema no diagnostica, no prescribe tratamientos ni determina la eficacia terapéutica. |
| Atención remota | La atención remota no reemplaza la atención presencial cuando esta sea necesaria. |

## Tecnologías

- Python y Django.
- SQLite para el almacenamiento local predeterminado.
- HTML, CSS y JavaScript para la interfaz.
- MediaPipe Pose en el navegador para el análisis de movimiento.
- WebRTC para videollamadas.
- Bootstrap y bibliotecas de apoyo cargadas desde CDN.

No se necesita Node.js para instalar o ejecutar el proyecto.

## Requisitos

- Python 3.10 o superior.
- Navegador web actualizado.
- Conexión a Internet para cargar bibliotecas y recursos externos.
- Cámara y micrófono para grabación de ejercicios y videollamadas.

La dependencia Python declarada en `requirements.txt` es Django (`Django>=5.1,<6.0`).

## Instalación local

### Windows (PowerShell)

Abre PowerShell en la carpeta del proyecto y ejecuta:

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py createsuperuser
.\venv\Scripts\python.exe manage.py runserver
```

Abre <http://127.0.0.1:8000/>. La raíz muestra la página pública; selecciona **Iniciar sesión** para entrar al sistema. `createsuperuser` crea la primera cuenta de administración. El proyecto no define contraseñas predeterminadas.

Para detener el servidor, pulsa `Ctrl+C` en PowerShell.

### Linux o macOS

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Abre <http://127.0.0.1:8000/> en el navegador.

## Configuración

La aplicación puede leer variables de entorno desde `.env`. Para crear el archivo local a partir de la plantilla:

```powershell
Copy-Item .env.example .env
```

En desarrollo puedes dejar `FIMED_PUBLIC_BASE_URL` vacío; los enlaces se construyen con la dirección usada para acceder al sitio.

| Variable | Uso |
| --- | --- |
| `FIMED_PUBLIC_BASE_URL` | URL pública incluida en enlaces de ejercicios y videollamadas. En producción debe usar HTTPS. |
| `FIMED_STUN_SERVER` | Servidor STUN para videollamadas WebRTC. |
| `FIMED_BUSINESS_START` / `FIMED_BUSINESS_END` | Inicio y fin del horario de atención en formato `HH:MM`; por defecto, 09:00–16:00. |
| `FIMED_EMAIL_HOST`, `FIMED_EMAIL_PORT`, `FIMED_EMAIL_USE_TLS`, `FIMED_EMAIL_USE_SSL` | Configuración SMTP para enviar enlaces y avisos por correo. |
| `FIMED_EMAIL_USER`, `FIMED_EMAIL_PASSWORD`, `FIMED_DEFAULT_FROM_EMAIL` | Cuenta SMTP y dirección remitente. Para Gmail se recomienda una contraseña de aplicación. |
| `FIMED_SECRET_KEY` | Secreto de Django; utiliza un valor privado en producción. |
| `FIMED_DEBUG` | Mantén `true` solo durante el desarrollo local. |
| `FIMED_ALLOWED_HOSTS` | Dominios permitidos, separados por comas. |

No compartas ni subas `.env` al repositorio. Para cambiar la contraseña de una cuenta existente:

```powershell
.\venv\Scripts\python.exe manage.py changepassword nombre_de_usuario
```

## Primer inicio y guía de uso

1. Inicia sesión con el superusuario creado durante la instalación.
2. En **Usuarios**, crea las cuentas y asigna sus roles. También está disponible la administración estándar de Django en <http://127.0.0.1:8000/admin/>.
3. Para cada cuenta de paciente, vincula la ficha clínica correspondiente.
4. Entrega las credenciales por un canal privado y utiliza contraseñas seguras.

### Paciente o visitante

- La portada pública presenta servicios, imágenes, ubicación y contacto de FIMED; el asistente permite consultar disponibilidad y solicitar una cita.
- Las solicitudes quedan pendientes hasta su gestión por el consultorio.
- Un paciente con cuenta vinculada puede consultar su portal y los ejercicios aprobados. También puede abrir el enlace único de una sesión que haya sido aprobada.

### Personal administrativo

- Consulta y gestiona citas y avisos de nuevas solicitudes o consultas de disponibilidad.
- Puede registrar, reprogramar o actualizar citas de acuerdo con sus permisos.
- Este rol no tiene acceso al listado general ni a los expedientes clínicos de pacientes.

### Fisioterapeuta

- Consulta las fichas e historiales clínicos y las citas correspondientes.
- Para registrar un ejercicio, abre una cita confirmada o atendida y selecciona **Grabar ejercicio**.
- Activa la cámara y el micrófono, pulsa **Grabar** y explica el ejercicio durante la demostración. Al finalizar, añade el nombre y las indicaciones, guarda el borrador y revisa el video.
- Selecciona **Aprobar ejercicio y compartir** para que el paciente pueda acceder desde su portal. Si tiene correo registrado, recibirá el enlace único de esa sesión.
- El material queda como borrador hasta su aprobación por el fisioterapeuta.

### Administración

Cuenta con acceso completo a paneles, pacientes, citas, historiales, análisis de movimiento y gestión de usuarios.

## Citas, análisis y sesiones remotas

El horario predeterminado es de lunes a viernes, de 09:00 a 16:00, en intervalos de 30 minutos. Se configura con `FIMED_BUSINESS_START` y `FIMED_BUSINESS_END`. El sistema comprueba que la cita sea futura, esté dentro del horario y no coincida con otra cita activa del mismo fisioterapeuta. Las solicitudes desde la portada quedan pendientes de confirmación; al confirmar, se envían avisos por correo si SMTP está configurado.

El análisis de movimiento usa MediaPipe Pose en el navegador para estimar ángulos y contar ciclos. La cámara necesita permiso del usuario y un contexto seguro: `localhost` en desarrollo o HTTPS en producción. La videollamada usa WebRTC y puede requerir un servidor TURN en ciertas redes; requiere cita confirmada, evaluación previa, consentimiento y autorización profesional para teleconsulta.

## Datos y archivos

- La base local SQLite se guarda en `db.sqlite3`.
- Los archivos privados, documentos y grabaciones se guardan en `private_uploads/`; conserva esa carpeta si necesitas esos archivos.
- Después de actualizar el código, aplica las migraciones:

  ```powershell
  .\venv\Scripts\python.exe manage.py migrate
  ```

- Para revisar la configuración local:

  ```powershell
  .\venv\Scripts\python.exe manage.py check
  ```

## Despliegue

`runserver` es para desarrollo local. Antes de desplegar, configura `FIMED_DEBUG=false`, un `FIMED_SECRET_KEY` aleatorio, `FIMED_ALLOWED_HOSTS`, HTTPS, SMTP si se enviarán correos, una base de datos y almacenamiento persistente con copias de seguridad. Configura también `STATIC_ROOT` y el servicio de archivos estáticos de la plataforma de despliegue. No publiques datos reales de pacientes en repositorios ni entornos de demostración.
=======
# SISTEMAWEBPARALAGESTI-NDEREGISTROSCL-NICOSRESERVADECITASYSEGUIMIENTODEUNEJERCICIOTERAP-UTICO
“SISTEMA WEB PARA LA GESTIÓN DE REGISTROS CLÍNICOS, RESERVA DE CITAS Y SEGUIMIENTO DE UN EJERCICIO TERAPÉUTICO MEDIANTE VISIÓN ARTIFICIAL”
>>>>>>> 86decb761675ad07b643a702f50370342d619112
