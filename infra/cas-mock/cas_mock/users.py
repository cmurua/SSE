# Usuarios precargados del mock. Cubren los casos que el SSE tiene que
# manejar: nombres con tildes y enie (el XML tiene que llegar en UTF-8 sin
# romperse) y una persona sin `names` ni `lastNames`, porque todavia no se
# sabe si CAS los entrega (ADR 0003, "Pendiente de confirmar con PSI"); en
# ese caso el SSE muestra el `user` de CAS.
#
# El formato real del `_id` de la UNC no esta confirmado; estos son valores
# de prueba con la forma de un ObjectId de MongoDB.
from dataclasses import dataclass


@dataclass(frozen=True)
class MockUser:
    # Principal de CAS: va en <cas:user>.
    user: str
    # Atributo `_id`: el identificador que usa el SSE.
    id: str
    names: str | None = None
    last_names: str | None = None

    @property
    def display_name(self) -> str:
        full = " ".join(part for part in (self.names, self.last_names) if part)
        return full or self.user


PRESET_USERS: dict[str, MockUser] = {
    user.user: user
    for user in (
        MockUser(
            user="mgonzalez",
            id="64f1a2b3c4d5e6f7a8b9c001",
            names="María José",
            last_names="González",
        ),
        MockUser(
            user="jnunez",
            id="64f1a2b3c4d5e6f7a8b9c002",
            names="Juan Ignacio",
            last_names="Núñez Peña",
        ),
        MockUser(user="lperez", id="64f1a2b3c4d5e6f7a8b9c003"),
    )
}
