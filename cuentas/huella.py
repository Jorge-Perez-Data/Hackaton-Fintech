"""Ingreso con huella / Face ID mediante passkeys (WebAuthn).

La biometría nunca sale del teléfono: el equipo firma un desafío con una llave privada que solo
desbloquea su dueño, y aquí verificamos esa firma con la llave pública guardada. No guardamos
ni recibimos datos biométricos.
Verificación mínima según WebAuthn nivel 2, sin dependencias nuevas (solo `cryptography`).
"""
import base64
import hashlib
import json
import secrets
import struct

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from django.conf import settings

SESION_REGISTRO = "huella_desafio_registro"
SESION_INGRESO = "huella_desafio_ingreso"
ALG_ES256, ALG_RS256 = -7, -257


class HuellaError(Exception):
    pass


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def desde_b64u(texto: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))
    except (ValueError, TypeError) as exc:
        raise HuellaError("Dato mal formado.") from exc


# --- CBOR mínimo (lo que usan attestationObject y las llaves COSE) ---
def _cbor(data: bytes, i: int = 0):
    if i >= len(data):
        raise HuellaError("CBOR incompleto.")
    mayor, info = data[i] >> 5, data[i] & 0x1F
    i += 1
    if info < 24:
        largo = info
    elif info in (24, 25, 26, 27):
        n = 1 << (info - 24)
        largo = int.from_bytes(data[i:i + n], "big")
        i += n
    else:
        raise HuellaError("CBOR no soportado.")
    if mayor == 0:
        return largo, i
    if mayor == 1:
        return -1 - largo, i
    if mayor in (2, 3):
        trozo = data[i:i + largo]
        if len(trozo) != largo:
            raise HuellaError("CBOR incompleto.")
        return (trozo if mayor == 2 else trozo.decode()), i + largo
    if mayor == 4:
        lista = []
        for _ in range(largo):
            v, i = _cbor(data, i)
            lista.append(v)
        return lista, i
    if mayor == 5:
        mapa = {}
        for _ in range(largo):
            k, i = _cbor(data, i)
            v, i = _cbor(data, i)
            mapa[k] = v
        return mapa, i
    if mayor == 7 and info in (20, 21, 22):
        return {20: False, 21: True, 22: None}[info], i
    raise HuellaError("CBOR no soportado.")


def cbor_decode(data: bytes):
    return _cbor(data, 0)


# --- configuración del sitio (rp) ---
def rp_id(request) -> str:
    return getattr(settings, "WEBAUTHN_RP_ID", "") or request.get_host().split(":")[0]


def origenes(request) -> set:
    extra = {o.strip() for o in getattr(settings, "WEBAUTHN_ORIGINS", "").split(",") if o.strip()}
    return extra | {f"{request.scheme}://{request.get_host()}"}


def nuevo_desafio(request, clave: str) -> str:
    d = b64u(secrets.token_bytes(32))
    request.session[clave] = d
    return d


# --- verificación ---
def _client_data(request, client_data_b64: str, tipo: str, clave_sesion: str) -> bytes:
    crudo = desde_b64u(client_data_b64)
    try:
        cd = json.loads(crudo)
    except ValueError as exc:
        raise HuellaError("Respuesta del equipo inválida.") from exc
    esperado = request.session.pop(clave_sesion, None)  # un solo uso
    if cd.get("type") != tipo:
        raise HuellaError("Tipo de operación inválido.")
    if not esperado or not secrets.compare_digest(str(cd.get("challenge", "")), esperado):
        raise HuellaError("El desafío venció. Inténtalo de nuevo.")
    if cd.get("origin") not in origenes(request):
        raise HuellaError("Origen no permitido.")
    return crudo


def _auth_data(request, ad: bytes) -> dict:
    if len(ad) < 37:
        raise HuellaError("Datos del autenticador incompletos.")
    if ad[:32] != hashlib.sha256(rp_id(request).encode()).digest():
        raise HuellaError("La llave es de otro sitio.")
    flags = ad[32]
    if not flags & 0x01 or not flags & 0x04:
        raise HuellaError("El equipo no verificó tu huella o rostro.")
    out = {"flags": flags, "sign_count": struct.unpack(">I", ad[33:37])[0]}
    if flags & 0x40:  # incluye la credencial nueva
        largo = int.from_bytes(ad[53:55], "big")
        out["credential_id"] = ad[55:55 + largo]
        out["cose"], _ = _cbor(ad, 55 + largo)
        out["cose_bytes"] = ad[55 + largo:_]
    return out


def _llave_publica(cose: dict):
    alg = cose.get(3)
    if cose.get(1) == 2 and alg == ALG_ES256 and cose.get(-1) == 1:
        x, y = cose.get(-2), cose.get(-3)
        return ec.EllipticCurvePublicNumbers(int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1()).public_key()
    if cose.get(1) == 3 and alg == ALG_RS256:
        return rsa.RSAPublicNumbers(int.from_bytes(cose[-2], "big"), int.from_bytes(cose[-1], "big")).public_key()
    raise HuellaError("Tipo de llave no soportado.")


def verificar_registro(request, datos: dict) -> dict:
    """Devuelve credential_id (b64u), public_key (bytes COSE) y sign_count."""
    _client_data(request, datos.get("clientDataJSON", ""), "webauthn.create", SESION_REGISTRO)
    att, _ = cbor_decode(desde_b64u(datos.get("attestationObject", "")))
    if not isinstance(att, dict) or "authData" not in att:
        raise HuellaError("Respuesta del equipo inválida.")
    ad = _auth_data(request, att["authData"])
    if "credential_id" not in ad:
        raise HuellaError("El equipo no entregó la llave.")
    _llave_publica(ad["cose"])  # valida que sea un tipo soportado
    return {"credential_id": b64u(ad["credential_id"]), "public_key": ad["cose_bytes"], "sign_count": ad["sign_count"]}


def verificar_ingreso(request, datos: dict, public_key: bytes, sign_count: int) -> int:
    """Verifica la firma del equipo. Devuelve el nuevo contador."""
    crudo = _client_data(request, datos.get("clientDataJSON", ""), "webauthn.get", SESION_INGRESO)
    ad_bytes = desde_b64u(datos.get("authenticatorData", ""))
    ad = _auth_data(request, ad_bytes)
    cose, _ = cbor_decode(public_key)
    llave = _llave_publica(cose)
    firmado = ad_bytes + hashlib.sha256(crudo).digest()
    firma = desde_b64u(datos.get("signature", ""))
    try:
        if isinstance(llave, ec.EllipticCurvePublicKey):
            llave.verify(firma, firmado, ec.ECDSA(hashes.SHA256()))
        else:
            llave.verify(firma, firmado, padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature as exc:
        raise HuellaError("La firma del equipo no es válida.") from exc
    nuevo = ad["sign_count"]
    if nuevo and sign_count and nuevo <= sign_count:
        raise HuellaError("Esta llave parece clonada. Entra con tu PIN.")
    return nuevo
