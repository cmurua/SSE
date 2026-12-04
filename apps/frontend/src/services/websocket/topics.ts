// Debe reflejar exactamente app/websocket/events.py::WSTopic del backend.
export const WS_TOPICS = {
  REALTIME_SAMPLES: "realtime.samples",
  REACTOR_STATE: "reactor.state",
} as const;

export type WsTopic = (typeof WS_TOPICS)[keyof typeof WS_TOPICS];

// Endpoint de cada topico, relativo a la base WS (wsBaseUrl() en
// wsClient.ts, que ya incluye /api/v1). Ver la tabla "Topicos" en docs/architecture/websocket-protocol.md.
export const WS_TOPIC_PATHS: Record<WsTopic, string> = {
  [WS_TOPICS.REALTIME_SAMPLES]: "/realtime/ws",
  [WS_TOPICS.REACTOR_STATE]: "/reactor-state/ws",
};

// Debe reflejar app/websocket/events.py::WSEventType. Todo mensaje del
// servidor llega como { type, data }; la forma de `data` segun el tipo esta
// en docs/architecture/websocket-protocol.md.
export const WS_EVENT_TYPES = {
  SAMPLE: "sample", // realtime.samples: una muestra (elegidas + always_variables)
  SUBSCRIBED: "subscribed", // realtime.samples: seleccion vigente + operacion en curso
  STATE_CHANGED: "state_changed", // reactor.state: estado completo del reactor
  ERROR: "error", // realtime.samples: un `subscribe` invalido; la conexion sigue
} as const;

// Debe reflejar app/websocket/events.py::WSCloseCode. Que hacer ante cada
// uno: docs/architecture/websocket-protocol.md.
export const WS_CLOSE_CODES = {
  POLICY_VIOLATION: 1008, // sin sesion, vencida o cerrada (logout, Single Logout): volver al login; con motivo session_idle, cierre por inactividad
  TRY_AGAIN_LATER: 1013, // cliente lento: reconectar con backoff
  REACTOR_NOT_OPERATING: 4409, // realtime.samples: esperar sermo=true en reactor.state
} as const;

// Unico mensaje que el cliente puede mandar, solo en realtime.samples. Ver
// "realtime.samples" en docs/architecture/websocket-protocol.md.
export const WS_CLIENT_MESSAGE_TYPES = {
  SUBSCRIBE: "subscribe", // { type, variables: string[] } (seleccion completa, max 2)
} as const;
