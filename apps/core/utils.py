import re


def normalizar_telefone(telefone):
    original = str(telefone or "")
    digitos = re.sub(r"\D", "", original)

    if original.startswith("+"):
        return digitos or None
    if len(digitos) in (10, 11):
        return f"55{digitos}"
    if digitos.startswith("55") and len(digitos) in (12, 13):
        return digitos
    return None
