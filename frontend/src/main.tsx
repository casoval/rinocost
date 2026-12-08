import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { CintaProvider } from './cintaContexto';
import './styles.css';
import './estilos-tematicos.css';
import './animaciones.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <CintaProvider>
      <App />
    </CintaProvider>
  </StrictMode>,
);
