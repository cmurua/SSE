# Paginas HTML del mock. Todo valor que llega del request (el service, lo
# que se escribio en el formulario) se escapa: el service es una URL
# arbitraria y se muestra en la pagina.
from html import escape

from cas_mock.users import PRESET_USERS

_STYLE = """
body { font-family: system-ui, sans-serif; max-width: 34rem; margin: 2rem auto;
       padding: 0 1rem; color: #1f2933; }
.aviso { background: #fff4ce; border: 1px solid #e0b100; padding: .6rem .8rem;
         border-radius: 6px; font-size: .9rem; }
.error { background: #fde2e1; border: 1px solid #c0392b; padding: .6rem .8rem;
         border-radius: 6px; }
code { word-break: break-all; }
fieldset { border: 1px solid #cbd2d9; border-radius: 6px; margin: 1rem 0; }
button { display: block; width: 100%; text-align: left; margin: .4rem 0;
         padding: .5rem .7rem; cursor: pointer; }
label { display: block; margin: .5rem 0; }
input[type=text] { width: 100%; box-sizing: border-box; padding: .35rem; }
small { color: #52606d; }
"""


def _page(title: str, body: str) -> str:
    return (
        '<!doctype html>\n<html lang="es">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{escape(title)} · CAS simulado</title>\n<style>{_STYLE}</style>\n"
        f"</head>\n<body>\n<h1>{escape(title)}</h1>\n"
        '<p class="aviso"><strong>CAS simulado, solo para desarrollo.</strong> '
        "No pide contraseña: no tiene que estar nunca en un despliegue.</p>\n"
        f"{body}\n</body>\n</html>\n"
    )


def login_form(service: str | None, error: str | None = None) -> str:
    service_field = (
        f'<input type="hidden" name="service" value="{escape(service)}">' if service else ""
    )
    destination = (
        f"<p>Servicio: <code>{escape(service)}</code></p>"
        if service
        else "<p>Sin <code>service</code>: se inicia la sesión simulada sin volver a ningún "
        "sistema.</p>"
    )
    error_block = f'<p class="error">{escape(error)}</p>' if error else ""
    presets = "".join(
        f'<button type="submit" name="preset" value="{escape(user.user)}">'
        f"<strong>{escape(user.display_name)}</strong><br>"
        f"<small>user: {escape(user.user)} · _id: {escape(user.id)}"
        f"{'' if user.names or user.last_names else ' · sin names ni lastNames'}"
        "</small></button>"
        for user in PRESET_USERS.values()
    )
    body = f"""
{destination}
{error_block}
<form method="post" action="login">
  {service_field}
  <fieldset>
    <legend>Usuarios de prueba</legend>
    {presets}
  </fieldset>
</form>
<form method="post" action="login">
  {service_field}
  <fieldset>
    <legend>Otro usuario</legend>
    <label>_id (obligatorio)<input type="text" name="_id" required></label>
    <label>names<input type="text" name="names"></label>
    <label>lastNames<input type="text" name="lastNames"></label>
    <small>Si se dejan vacíos, la respuesta no trae esos atributos. El user de CAS es
    el _id.</small>
    <button type="submit">Ingresar</button>
  </fieldset>
</form>
"""
    return _page("Iniciar sesión", body)


def logged_in(display_name: str) -> str:
    return _page(
        "Sesión iniciada",
        f"<p>Hay una sesión simulada abierta como <strong>{escape(display_name)}</strong>.</p>"
        '<p><a href="logout">Cerrar la sesión simulada</a></p>',
    )


def logged_out() -> str:
    return _page("Sesión cerrada", "<p>Se cerró la sesión simulada.</p>")


def invalid_service(service: str) -> str:
    return _page(
        "Servicio no autorizado",
        f'<p class="error">El service <code>{escape(service)}</code> no es una URL http '
        "ni https.</p>",
    )
