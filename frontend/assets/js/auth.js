function requireAuth(allowedRoles = []) {
  const token = getToken();
  const user = getStoredUser();
  if (!token || !user) {
    window.location.href = "/login.html";
    return null;
  }
  if (allowedRoles.length && !allowedRoles.includes(user.rol)) {
    window.location.href =
      user.rol === "CLIENTE" ? "/cliente/agendar.html" : "/panel/agenda.html";
    return null;
  }
  return user;
}

function logout() {
  clearSession();
  window.location.href = "/login.html";
}
