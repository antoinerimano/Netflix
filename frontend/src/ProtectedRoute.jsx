// ProtectedRoute.js
import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { hasSession } from "./utils/session";

// fallback: shown to a signed-out visitor instead of the sign-in page
export default function ProtectedRoute({ children, requireProfile = true, fallback = null }) {
  const location = useLocation();

  if (!hasSession()) {
    return fallback || <Navigate to="/login" replace state={{ from: location }} />;
  }
  // signed in but no profile chosen: "Who's watching?", then back here
  if (requireProfile && !localStorage.getItem("activeProfileId")) {
    return <Navigate to="/profiles" replace state={{ from: location }} />;
  }

  return children;
}
