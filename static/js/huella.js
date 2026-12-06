/* Huella / Face ID con passkeys (WebAuthn). La biometría la valida el teléfono; aquí solo viaja una firma. */
(function () {
  const b2u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const u2b = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), (c) => c.charCodeAt(0));
  const csrf = () => (document.querySelector("[name=csrfmiddlewaretoken]") || {}).value || "";
  const MARCA = "sdpay_huella";

  async function post(url, body) {
    const r = await fetch(url, { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() }, body: JSON.stringify(body || {}) });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(data.error || "No pudimos validar. Usa tu PIN."); e.data = data; throw e; }
    return data;
  }

  function mensaje(e) {
    if (e && (e.name === "NotAllowedError" || e.name === "AbortError")) return "Cancelaste la verificación. Puedes entrar con tu PIN.";
    if (e && e.name === "InvalidStateError") return "Este equipo ya estaba activado.";
    return (e && e.message) || "No pudimos validar. Usa tu PIN.";
  }

  async function disponible() {
    try { return !!(window.PublicKeyCredential && (await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable())); }
    catch (_) { return false; }
  }

  async function activar(pin) {
    const o = await post("/cuentas/huella/registro/opciones/", { pin });
    const cred = await navigator.credentials.create({ publicKey: {
      ...o, challenge: u2b(o.challenge), user: { ...o.user, id: u2b(o.user.id) },
      excludeCredentials: o.excludeCredentials.map((c) => ({ ...c, id: u2b(c.id) })) } });
    const res = await post("/cuentas/huella/registro/", {
      id: cred.id, clientDataJSON: b2u(cred.response.clientDataJSON), attestationObject: b2u(cred.response.attestationObject) });
    localStorage.setItem(MARCA, "1");
    return res;
  }

  async function entrar(next) {
    const o = await post("/cuentas/huella/opciones/" + (next ? "?next=" + encodeURIComponent(next) : ""));
    const cred = await navigator.credentials.get({ publicKey: { ...o, challenge: u2b(o.challenge) } });
    try {
      return await post("/cuentas/huella/entrar/" + (next ? "?next=" + encodeURIComponent(next) : ""), {
        id: cred.id, clientDataJSON: b2u(cred.response.clientDataJSON),
        authenticatorData: b2u(cred.response.authenticatorData), signature: b2u(cred.response.signature) });
    } catch (e) { if (e.data && e.data.olvidar) localStorage.removeItem(MARCA); throw e; }
  }

  window.Huella = { disponible, activar, entrar, mensaje, activada: () => localStorage.getItem(MARCA) === "1",
                    olvidar: () => localStorage.removeItem(MARCA) };
})();
