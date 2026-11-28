class ApiError(Exception):
    """Error controlado que la API devuelve como {"error": {"code", "message"}}."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


# Mensajes de validación de la solicitud en español (RNF-OTR-001), por tipo de error.
_VALIDATION = {
    "missing": "es obligatorio",
    "extra_forbidden": "no se admite",
    "string_too_short": "necesita al menos {min_length} caracteres",
    "string_too_long": "admite como máximo {max_length} caracteres",
    "string_pattern_mismatch": "no tiene el formato esperado",
    "string_type": "debe ser un texto",
    "too_short": "necesita al menos {min_length} elemento(s)",
    "too_long": "admite como máximo {max_length} elementos",
    "greater_than": "debe ser mayor que {gt}",
    "greater_than_equal": "debe ser {ge} o más",
    "less_than_equal": "debe ser {le} o menos",
    "literal_error": "no es un valor admitido",
    "uuid_parsing": "no es un identificador válido",
    "int_parsing": "debe ser un número entero",
    "int_from_float": "debe ser un número entero",
    "float_parsing": "debe ser un número",
    "bool_parsing": "debe ser verdadero o falso",
    "date_parsing": "no es una fecha válida",
    "date_from_datetime_parsing": "no es una fecha válida",
    "datetime_parsing": "no es una fecha y hora válida",
    "datetime_from_date_parsing": "no es una fecha y hora válida",
    "timezone_aware": "debe indicar la zona horaria",
    "json_invalid": "la solicitud no es JSON válido",
    "model_attributes_type": "la solicitud debe ser un objeto JSON",
}


def validation_message(error: dict) -> str:
    """Texto de un error de validación, sin repetir nunca el valor recibido."""
    template = _VALIDATION.get(error["type"])
    if template:
        return template.format(**error.get("ctx", {}))
    # Los mensajes propios ya están en español.
    if error["type"] == "value_error":
        return str(error["msg"]).removeprefix("Value error, ")
    return "no es válido"
