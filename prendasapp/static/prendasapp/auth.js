async function renovarAccess() {
    const respuesta = await fetch('/api/token/refresh/', { method: 'POST' });
    if (!respuesta.ok) return null;
    const datos = await respuesta.json();
    sessionStorage.setItem('access', datos.access);
    return datos.access;
}

// fetch que agrega el Bearer token y, si el access venció, lo renueva y reintenta una vez
async function fetchAuth(url, opciones = {}) {
    const enviar = (access) => fetch(url, {
        ...opciones,
        headers: { ...(opciones.headers || {}), 'Authorization': `Bearer ${access}` }
    });

    let access = sessionStorage.getItem('access') || await renovarAccess();
    if (!access) return irAlLogin();

    let respuesta = await enviar(access);
    if (respuesta.status === 401) {
        access = await renovarAccess();
        if (!access) return irAlLogin();
        respuesta = await enviar(access);
    }
    return respuesta;
}

function irAlLogin() {
    sessionStorage.removeItem('access');
    window.location.href = '/';
    return new Response(JSON.stringify({ error: 'Sesión expirada.' }), { status: 401 });
}