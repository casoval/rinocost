import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { CintaProvider } from './cintaContexto';
import { CapaAvisos } from './components/CapaAvisos';
import { IndicadorActividad } from './components/IndicadorActividad';
import { ProveedorSesion } from './sesion';
import './styles.css';
import './estilos-tematicos.css';
import './animaciones.css';
import './responsive.css';
import './movil.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ProveedorSesion>
      <CintaProvider>
        <App />
      </CintaProvider>
      {/* Mensajes de la app (avisos y cuadros de diálogo) y aviso de espera: una sola vez, para toda la app */}
      <CapaAvisos />
      <IndicadorActividad />
    </ProveedorSesion>
  </StrictMode>,
);
