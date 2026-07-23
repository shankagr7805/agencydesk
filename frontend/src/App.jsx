import { useState } from "react";
import { getContext, clearSession } from "./lib/api";
import LoginFlow from "./pages/LoginFlow";
import StaffShell from "./pages/StaffShell";
import ClientShell from "./pages/ClientShell";
import AcceptInvite from "./pages/AcceptInvite";

function getInviteTokenFromUrl() {
  const params = new URLSearchParams(window.location.search);
  return params.get("token");
}

export default function App() {
  const [context, setContext] = useState(getContext());
  const [inviteToken, setInviteToken] = useState(
    window.location.pathname === "/accept-invite" ? getInviteTokenFromUrl() : null
  );

  function handleLoggedIn(ctx) {
    setContext(ctx);
    setInviteToken(null);
    window.history.replaceState({}, "", "/");
  }

  function handleLogout() {
    clearSession();
    setContext(null);
  }

  if (inviteToken) {
    return (
      <AcceptInvite
        token={inviteToken}
        onAccepted={handleLoggedIn}
        onCancel={() => { setInviteToken(null); window.history.replaceState({}, "", "/"); }}
      />
    );
  }

  if (!context) {
    return <LoginFlow onLoggedIn={handleLoggedIn} />;
  }

  if (context.context_type === "staff") {
    return <StaffShell context={context} onLogout={handleLogout} onSwitchContext={handleLoggedIn} />;
  }

  return <ClientShell context={context} onLogout={handleLogout} onSwitchContext={handleLoggedIn} />;
}
