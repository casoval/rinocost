from datetime import date
from typing import Optional

from pydantic import BaseModel, Field


class RegistroIn(BaseModel):
    correo: str = Field(max_length=254)
    nombre: str = Field(max_length=120)
    clave: str = Field(max_length=128)


class LoginIn(BaseModel):
    correo: str = Field(max_length=254)
    clave: str = Field(max_length=128)


class CambiarClaveIn(BaseModel):
    actual: str = Field(max_length=128)
    nueva: str = Field(max_length=128)


class UsuarioOut(BaseModel):
    id: int
    correo: str
    nombre: str
    rol: str
    correo_verificado: bool = True
    perfil_completo: bool = True  # False: la app le pide completar sus datos antes de seguir

    model_config = {"from_attributes": True}


# --- Registro con verificación de correo ---
# Los largos son holgados a propósito: los mensajes claros («tus nombres son demasiado largos») salen del servicio, no de aquí.
class SolicitarRegistroIn(BaseModel):
    correo: str = Field(max_length=254)
    nombres: str = Field(max_length=200)
    apellidos: str = Field(max_length=200)
    clave: str = Field(max_length=128)


class ReenviarCodigoIn(BaseModel):
    correo: str = Field(max_length=254)


class VerificarCodigoIn(BaseModel):
    correo: str = Field(max_length=254)
    codigo: str = Field(max_length=20)


class EnvioOut(BaseModel):
    correo: str
    vence_en_seg: int
    reenviar_en_seg: int


class PerfilIn(BaseModel):
    nombres: str = Field(max_length=200)
    apellidos: str = Field(max_length=200)
    pais: str = Field(max_length=8)
    ciudad: Optional[str] = Field(default=None, max_length=300)
    telefono: str = Field(max_length=40)  # en E.164 («+59171234567») o como lo escribe la persona; se valida contra `telefono_pais`
    telefono_pais: str = Field(max_length=8)
    fecha_nacimiento: Optional[date] = None
    profesion: str = Field(max_length=40)
    profesion_otro: Optional[str] = Field(default=None, max_length=300)
    como_supo: str = Field(max_length=40)
    como_supo_detalle: Optional[str] = Field(default=None, max_length=300)
    empresa: Optional[str] = Field(default=None, max_length=300)
    acepta_novedades: bool = False
    acepto_terminos: bool = False


class PerfilOut(BaseModel):
    nombres: str = ""
    apellidos: str = ""
    pais: Optional[str] = None
    ciudad: Optional[str] = None
    telefono: Optional[str] = None
    telefono_pais: Optional[str] = None
    fecha_nacimiento: Optional[date] = None
    profesion: Optional[str] = None
    profesion_otro: Optional[str] = None
    como_supo: Optional[str] = None
    como_supo_detalle: Optional[str] = None
    empresa: Optional[str] = None
    acepta_novedades: bool = False
    acepto_terminos: bool = False  # True solo si aceptó la versión vigente de los términos
    completo: bool = False
    faltan: list[str] = []


# --- Recuperar la contraseña ---
class SolicitarRecuperacionIn(BaseModel):
    correo: str = Field(max_length=254)


class RestablecerClaveIn(BaseModel):
    correo: str = Field(max_length=254)
    codigo: str = Field(max_length=20)
    clave: str = Field(max_length=128)
