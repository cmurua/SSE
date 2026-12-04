// Tabla de rutas. Nombres alineados 1:1 con las pantallas del prototipo
// (Home, Realtime, Histories->Historicals, Help, About). La de Suggestions no
// se porta: el modulo de sugerencias quedo fuera de alcance (tarea 6.1).
import { Routes, Route } from "react-router-dom";
import { AppShell } from "./AppShell";
import { ProtectedRoute } from "./ProtectedRoute";
import { LoginPage } from "@/features/auth/pages/LoginPage";
import { HomePage } from "@/features/home/pages/HomePage";
import { RealtimePage } from "@/features/realtime/pages/RealtimePage";
import { HistoricalsPage } from "@/features/historicals/pages/HistoricalsPage";
import { OperationDetailPage } from "@/features/historicals/pages/OperationDetailPage";
import { HelpPage } from "@/features/help/pages/HelpPage";
import { AboutPage } from "@/features/about/pages/AboutPage";

export function AppRoutes() {
  return (
    <Routes>
      {/* Publica. No hay ruta de callback: CAS vuelve a
          /api/v1/auth/validate, que atiende el backend. */}
      <Route path="/login" element={<LoginPage />} />
      {/* Todo lo demas requiere sesion: sin ella, ProtectedRoute lleva a
          /login?to=<ruta pedida>. */}
      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route path="/" element={<HomePage />} />
          <Route path="/realtime" element={<RealtimePage />} />
          <Route path="/historicals" element={<HistoricalsPage />} />
          <Route path="/historicals/:operationId" element={<OperationDetailPage />} />
          {/* Una ruta por seccion de la Ayuda. /help a secas y una seccion
              inexistente llevan a la Introduccion (helpRedirect, en HelpPage). */}
          <Route path="/help" element={<HelpPage />} />
          <Route path="/help/:section" element={<HelpPage />} />
          <Route path="/about" element={<AboutPage />} />
        </Route>
      </Route>
    </Routes>
  );
}
