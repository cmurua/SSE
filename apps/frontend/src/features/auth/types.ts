/** Quien tiene la sesion, con los datos que dio CAS al iniciarla. */
export interface AuthUser {
  // `_id` de CAS: la identidad estable del usuario en la UNC.
  id: string;
  // CAS puede no mandarlos; `fullName` siempre viene.
  names: string | null;
  lastNames: string | null;
  fullName: string;
}

/** Respuesta de GET /auth/me (app/domains/auth/schemas.py::AuthenticatedUser). */
export interface MeResponse {
  id: string;
  names: string | null;
  last_names: string | null;
  full_name: string;
}

export function toAuthUser(response: MeResponse): AuthUser {
  return {
    id: response.id,
    names: response.names,
    lastNames: response.last_names,
    fullName: response.full_name,
  };
}
