# Identidad que devuelve CAS al validar un service ticket.
from pydantic import BaseModel, ConfigDict


class CasIdentity(BaseModel):
    """Quien es el usuario, segun CAS.

    `user_id` es el atributo `_id`: la identidad estable del usuario en la UNC.
    `cas_user` es `<cas:user>`, lo que la persona escribio al loguearse; no se
    usa como clave porque no esta garantizado que sea estable.
    """

    model_config = ConfigDict(frozen=True)

    user_id: str
    cas_user: str
    names: str | None = None
    last_names: str | None = None

    @property
    def full_name(self) -> str:
        return full_name(self.names, self.last_names, self.cas_user)


def full_name(names: str | None, last_names: str | None, cas_user: str) -> str:
    """`"names last_names"`; si CAS no mando ninguno de los dos, `cas_user`.

    Si llega uno solo, se usa ese: es mas util que el usuario de CAS. Es una
    funcion suelta porque la usan tanto la identidad recien validada como la
    sesion guardada, que tiene los mismos datos en columnas.
    """
    parts = [part for part in (names, last_names) if part]
    return " ".join(parts) if parts else cas_user
