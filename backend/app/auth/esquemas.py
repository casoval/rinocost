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

    model_config = {"from_attributes": True}
