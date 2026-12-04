import React from "react";
import ReactDOM from "react-dom/client";
import { App } from "./App";
// Tipografias del prototipo (Inter para la UI, JetBrains Mono para datos e
// IDs), servidas por el propio SSE y no por Google Fonts: asi ninguna visita
// le pasa la IP del usuario a un tercero, la pagina no depende de que la red
// del reactor tenga salida a internet y la CSP de nginx puede limitarse a
// 'self'. Solo los pesos que usa tokens.css; cada archivo trae todos los
// alfabetos, y el navegador baja solo los que necesita (unicode-range).
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/jetbrains-mono/400.css";
import "@fontsource/jetbrains-mono/500.css";
import "./styles/globals.css";
import "./i18n";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
