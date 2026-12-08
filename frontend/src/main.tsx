import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { CintaProvider } from './cintaContexto';
import { ProveedorSesion } from './sesion';
import './styles.css';
import './estilos-tematicos.css';
import './animaciones.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ProveedorSesion>
      <CintaProvider>
        <App />
      </CintaProvider>
    </ProveedorSesion>
  </StrictMode>,
);
