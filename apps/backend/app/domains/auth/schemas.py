from pydantic import BaseModel, Field


class AuthenticatedUser(BaseModel):
    """Quien hizo el request, segun su sesion de servidor.

    Los datos son los que dio CAS al iniciar la sesion: no hay tabla de
    usuarios donde buscar mas, porque puede entrar toda persona que CAS
    autentique. No hay roles (confirmado), asi que tampoco hay permisos que
    representar.

    Es tambien la respuesta de GET /auth/me.
    """

    # sha256 de la cookie: identifica la sesion (p. ej. para cerrarla) sin ser
    # la cookie misma. Excluido de la serializacion: no sale en /me ni en el
    # OpenAPI.
    session_id: str = Field(exclude=True)
    # `_id` de CAS: la identidad estable del usuario en la UNC.
    id: str
    names: str | None
    last_names: str | None
    full_name: str
