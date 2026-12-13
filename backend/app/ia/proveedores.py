"""Proveedores de modelos de IA detrás de una interfaz común. El resto del sistema no sabe qué proveedor hay debajo.

  * GeminiProveedor: SDK `google-genai`. Lee el uso REAL de cada respuesta (entrada, salida y razonamiento) para poder cobrar.
  * FalsoProveedor: respuestas de mentira para las pruebas; ninguna prueba llama a internet.
Variables de entorno: GEMINI_API_KEY (obligatoria para usar Gemini).
"""
import json
import os
import time
from dataclasses import dataclass
from typing import Callable, Optional, Protocol

from .costos import estimar_tokens


class ErrorProveedor(Exception):
    """El proveedor falló (clave inválida, límite, caída…). `reintentable` dice si tiene sentido volver a intentar."""

    def __init__(self, mensaje: str, reintentable: bool = False):
        super().__init__(mensaje)
        self.reintentable = reintentable


@dataclass
class Declaracion:
    """Una herramienta tal como se le presenta al modelo: nombre, para qué sirve y qué argumentos acepta (JSON Schema)."""
    nombre: str
    descripcion: str
    parametros: dict


@dataclass
class Llamada:
    """El modelo pide ejecutar una herramienta."""
    nombre: str
    args: dict
    id: Optional[str] = None


@dataclass
class Resultado:
    """Lo que devolvió una herramienta, de vuelta al modelo."""
    nombre: str
    contenido: dict
    id: Optional[str] = None


@dataclass
class Mensaje:
    rol: str  # user | model
    texto: str = ""
    llamadas: Optional[list[Llamada]] = None  # (rol model) herramientas que pidió
    resultados: Optional[list[Resultado]] = None  # (rol user) lo que respondieron
    audio: Optional[tuple[bytes, str]] = None  # (contenido, tipo MIME) de una nota de voz
    crudo: object = None  # la respuesta original del proveedor: Gemini 3 exige devolverla íntegra (firmas de razonamiento) en el turno siguiente

    def tamano(self) -> int:
        """Caracteres, para estimar tokens antes de llamar."""
        n = len(self.texto)
        if self.audio:
            n += len(self.audio[0]) // 40  # ≈ 1 token cada 120 bytes de audio comprimido (estimación prudente)
        for l in self.llamadas or ():
            n += len(l.nombre) + len(json.dumps(l.args, ensure_ascii=False, default=str))
        for r in self.resultados or ():
            n += len(r.nombre) + len(json.dumps(r.contenido, ensure_ascii=False, default=str))
        return n


@dataclass
class RespuestaIA:
    texto: str
    tokens_entrada: int
    tokens_salida: int  # incluye el razonamiento: el proveedor lo cobra como salida
    estimado: bool = False  # True si el proveedor no informó el uso y se estimó por tamaño
    llamadas: Optional[list[Llamada]] = None
    crudo: object = None


class Proveedor(Protocol):
    def generar(self, *, modelo_id: str, nivel: str, sistema: str, mensajes: list[Mensaje], max_salida: int, temperatura: float,
                herramientas: Optional[list[Declaracion]] = None) -> RespuestaIA: ...


# ---- Gemini ---------------------------------------------------------------------------------------------

_ESPERAS = (1.0, 3.0)  # reintentos ante 429/503, con espera creciente


def _config_razonamiento(types, modelo_id: str, nivel: str):
    """Cuánto «piensa» el modelo según su familia (el razonamiento se cobra como salida, así que se acota)."""
    m = modelo_id.lower()
    if "gemini-2.5" in m:
        return types.ThinkingConfig(thinking_budget={"rapido": 0, "estandar": 1024}.get(nivel, -1))
    nivel_g = {"rapido": types.ThinkingLevel.MINIMAL, "estandar": types.ThinkingLevel.MEDIUM}.get(nivel, types.ThinkingLevel.HIGH)
    return types.ThinkingConfig(thinking_level=nivel_g)


def _codigo(e: Exception) -> Optional[int]:
    c = getattr(e, "code", None) or getattr(e, "status_code", None)
    return c if isinstance(c, int) else None


class GeminiProveedor:
    def __init__(self, api_key: Optional[str] = None):
        self._key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self._cliente = None

    def _client(self):
        if not self._key:
            raise ErrorProveedor("Falta configurar GEMINI_API_KEY en el servidor.")
        if self._cliente is None:
            from google import genai  # se importa aquí: sin la IA configurada, la app arranca igual
            self._cliente = genai.Client(api_key=self._key)
        return self._cliente

    @staticmethod
    def _contenido(types, m: Mensaje):
        if m.crudo is not None:
            return m.crudo  # el turno del modelo tal cual llegó (con sus firmas de razonamiento)
        if m.resultados:
            return types.Content(role="user", parts=[types.Part.from_function_response(name=r.nombre, response=r.contenido) for r in m.resultados])
        partes = [types.Part(text=m.texto)]
        if m.audio:
            partes.append(types.Part.from_bytes(data=m.audio[0], mime_type=m.audio[1]))
        return types.Content(role=m.rol, parts=partes)

    def generar(self, *, modelo_id, nivel, sistema, mensajes, max_salida, temperatura, herramientas=None) -> RespuestaIA:
        from google.genai import types
        cliente = self._client()
        contenido = [self._contenido(types, m) for m in mensajes]
        tools = [types.Tool(function_declarations=[types.FunctionDeclaration(name=h.nombre, description=h.descripcion, parameters_json_schema=h.parametros)
                                                   for h in herramientas])] if herramientas else None

        def llamar(con_razonamiento: bool):
            cfg = dict(system_instruction=sistema, max_output_tokens=max_salida, temperature=temperatura)
            if tools:
                cfg["tools"] = tools
                cfg["automatic_function_calling"] = types.AutomaticFunctionCallingConfig(disable=True)  # las herramientas las ejecuta NUESTRO servidor, no el SDK
            if con_razonamiento:
                cfg["thinking_config"] = _config_razonamiento(types, modelo_id, nivel)
            return cliente.models.generate_content(model=modelo_id, contents=contenido, config=types.GenerateContentConfig(**cfg))

        razonar = True
        for intento in range(len(_ESPERAS) + 1):
            try:
                r = llamar(razonar)
                break
            except Exception as e:  # noqa: BLE001 — el SDK lanza varias clases; se decide por el código HTTP
                cod = _codigo(e)
                if cod == 400 and razonar and "think" in str(e).lower():
                    razonar = False  # ese modelo no admite ese ajuste de razonamiento: se reintenta sin él
                    continue
                if cod in (429, 500, 503) and intento < len(_ESPERAS):
                    time.sleep(_ESPERAS[intento])
                    continue
                raise ErrorProveedor(f"Gemini respondió con error{f' {cod}' if cod else ''}: {str(e)[:200]}", reintentable=cod in (429, 500, 503)) from e
        crudo = r.candidates[0].content if getattr(r, "candidates", None) else None
        partes = list(getattr(crudo, "parts", None) or [])
        texto = "".join(p.text for p in partes if getattr(p, "text", None) and not getattr(p, "thought", False)).strip()
        llamadas = [Llamada(p.function_call.name, dict(p.function_call.args or {}), getattr(p.function_call, "id", None)) for p in partes if getattr(p, "function_call", None)]
        u = getattr(r, "usage_metadata", None)
        if u is None or u.prompt_token_count is None:
            ent = sum(estimar_tokens(m.texto) + m.tamano() // 3 for m in mensajes) + estimar_tokens(sistema)
            return RespuestaIA(texto, ent, estimar_tokens(texto), estimado=True, llamadas=llamadas or None, crudo=crudo)
        entrada = (u.prompt_token_count or 0) + (u.tool_use_prompt_token_count or 0)
        salida = (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)
        return RespuestaIA(texto, entrada, salida, llamadas=llamadas or None, crudo=crudo)


# ---- Pruebas ---------------------------------------------------------------------------------------------

class FalsoProveedor:
    """Responde lo que se le configure y lleva la cuenta de lo que recibió. Para pruebas."""

    def __init__(self, texto: str = "respuesta de prueba", tokens_entrada: int = 100, tokens_salida: int = 50,
                 error: Optional[Exception] = None, demora: float = 0.0, guion: Optional[list] = None):
        """`guion`: respuestas en orden; cada una es un RespuestaIA o una función (mensajes) -> RespuestaIA. Sin guion repite `texto`."""
        self.texto, self.tokens_entrada, self.tokens_salida, self.error, self.demora = texto, tokens_entrada, tokens_salida, error, demora
        self.guion = list(guion) if guion else None
        self.llamadas: list[dict] = []

    def generar(self, *, modelo_id, nivel, sistema, mensajes, max_salida, temperatura, herramientas=None) -> RespuestaIA:
        self.llamadas.append(dict(modelo_id=modelo_id, nivel=nivel, sistema=sistema, mensajes=list(mensajes), max_salida=max_salida,
                                  herramientas=[h.nombre for h in herramientas or ()]))
        if self.demora:
            time.sleep(self.demora)
        if self.error:
            raise self.error
        if self.guion:
            paso = self.guion.pop(0)
            return paso(mensajes) if callable(paso) else paso
        return RespuestaIA(self.texto, self.tokens_entrada, self.tokens_salida)


# ---- Registro --------------------------------------------------------------------------------------------

_FABRICAS: dict[str, Callable[[], Proveedor]] = {"gemini": GeminiProveedor}
_CACHE: dict[str, Proveedor] = {}


def obtener(nombre: str) -> Proveedor:
    if nombre not in _CACHE:
        if nombre not in _FABRICAS:
            raise ErrorProveedor(f"Proveedor de IA desconocido: {nombre}")
        _CACHE[nombre] = _FABRICAS[nombre]()
    return _CACHE[nombre]


def registrar(nombre: str, proveedor: Optional[Proveedor]) -> None:
    """Para pruebas: reemplaza (o con None, quita) el proveedor de ese nombre."""
    if proveedor is None:
        _CACHE.pop(nombre, None)
    else:
        _CACHE[nombre] = proveedor
