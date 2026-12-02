# Servicio de autenticacion. Stub: el inicio de sesion con CAS de la UNC
# (validacion del ticket y sesion de servidor) se implementa en las tareas
# siguientes (ver docs/plan-integracion-cas.md). La verificacion de
# credenciales y el bloqueo por intentos fallidos (RF03) son de CAS, no del SSE.
class AuthService:
    def __init__(self, token_repository):
        self._token_repository = token_repository

    def refresh(self, refresh_token: str):
        raise NotImplementedError

    def logout(self, refresh_token: str) -> None:
        raise NotImplementedError
