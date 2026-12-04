// Rutas de la API, relativas a VITE_API_BASE_URL (que ya incluye /api/v1).
// Centralizarlas evita que un cambio de contrato obligue a buscar strings
// sueltos por todos los features. Las que llevan parametros son funciones,
// para no armar los paths concatenando en cada llamador.
export const ENDPOINTS = {
  auth: {
    // /login y /logout son navegaciones (redirigen a CAS), no fetch: ver
    // features/auth/services/authApi.ts.
    login: "/auth/login",
    logout: "/auth/logout",
    me: "/auth/me",
    // Lo unico que extiende la sesion (ADR 0007): ver useIdleTimer.
    activity: "/auth/activity",
  },
  reactorState: "/reactor-state",
  reactorVariables: "/reactor-data/variables",
  realtimeStatus: "/realtime/status",
  historicals: {
    operations: "/historicals/operations",
    operation: (operationId: string) => `/historicals/operations/${operationId}`,
    operationSamples: (operationId: string) =>
      `/historicals/operations/${operationId}/samples`,
    operationSamplesCsv: (operationId: string) =>
      `/historicals/operations/${operationId}/samples.csv`,
  },
  exportsLog: "/exports/log",
} as const;
